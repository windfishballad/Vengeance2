"""The network on the graphics card for the live search. It is made of about a hundred small programs, and starting
them takes longer than running them. Here they are recorded once for each size of batch (a CUDA graph) and started
all together. start() doesn't wait: the search prepares its next batch meanwhile.
"""
import threading

import numpy as np
import torch

from games import OBS, PLAYS

PER_POSITION = 16       # plays in the list, for each position of the batch; more is rare and goes to a larger size


class Recorded:
    def __init__(self, net, most=1024, sizes=(16, 64, 256, 512)):
        self.net, self.most, self.lock = net, most, threading.Lock()
        self.pool, self.sizes = torch.cuda.graph_pool_handle(), []
        for size in sorted({s for s in sizes if s < most} | {most}, reverse=True): self.sizes.insert(0, self.record(size))

    def compute(self, obs, plays, row, net=None):
        """row = len(obs) for the unused plays of the list"""
        b, net = len(obs), net or self.net
        with torch.autocast("cuda", torch.bfloat16, cache_enabled=False):
            u = net.trunk(obs)
            v, g = net.value(u)
        # As in Net.policy, but for a list whose length is fixed
        s, row = net.scores(u.float(), row.clamp(max=b - 1), plays), row.long()
        top = torch.full((b + 1,), -torch.inf, device=s.device).scatter_reduce(0, row, s, "amax")
        e = (s - top[row]).exp()
        return v.exp(), e / torch.zeros(b + 1, device=s.device).index_add(0, row, e)[row], net.turns(g)

    def record(self, size):
        i = dict(device="cuda")
        x = torch.zeros(size, OBS, dtype=torch.uint8, **i), torch.zeros(size * PER_POSITION, 6, dtype=torch.uint8, **i), torch.full((size * PER_POSITION,), size, dtype=torch.int32, **i)
        with torch.no_grad():
            for _ in range(2): self.compute(*x)
            g = torch.cuda.CUDAGraph()
            with torch.cuda.graph(g, pool=self.pool): y = self.compute(*x)
        return size, x, y, g

    def batch(self): return Batch(self)


class Batch:
    """The search writes in obs, n, plays, row; then start(positions, plays) and wait()"""

    def __init__(self, recorded):
        self.r, m = recorded, recorded.most
        pinned = lambda *shape, t=torch.float32: torch.zeros(shape, dtype=t).pin_memory()
        self.inputs = pinned(m, OBS, t=torch.uint8), pinned(m * PLAYS, 6, t=torch.uint8), pinned(m * PLAYS, t=torch.int32)
        self.outputs = pinned(m, 4), pinned(m * PLAYS), pinned(m)
        self.obs, self.plays, self.row = (a.numpy() for a in self.inputs)
        self.n, self.done = np.zeros(m, np.int32), torch.cuda.Event()

    def start(self, k, plays):
        r = self.r
        self.k, self.count = k, plays
        fits = next((s for s in r.sizes if k <= s[0] and plays <= s[0] * PER_POSITION), None)
        with r.lock, torch.no_grad():       # one card: the graphs share their memory, and run in the order given
            if fits:
                size, x, y, g = fits
                self.row[plays:size * PER_POSITION] = size
                for a, b, n in zip(x, self.inputs, (k, plays, size * PER_POSITION)): a[:n].copy_(b[:n], non_blocking=True)
                g.replay()
            else: y = r.compute(*(a[:n].cuda(non_blocking=True) for a, n in zip(self.inputs, (k, plays, plays))), net=getattr(r.net, "net", None))      # not compiled: any size
            for a, b, n in zip(self.outputs, y, (k, plays, k)): a[:n].copy_(b[:n], non_blocking=True)
            self.done.record()

    def wait(self):
        """Win chances from the player to move, probabilities of the plays in the list, turns left"""
        self.done.synchronize()
        v, p, turns = self.outputs
        return v[:self.k].numpy(), p[:self.count].numpy(), turns[:self.k].numpy()
