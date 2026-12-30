"""Speed and exactness of the ways of running the network:  python ai/speed.py runs/net-small-clean-8h.pt <games of nnue/teach.py: a .rec.npy file>"""
import sys, time
from pathlib import Path
import numpy as np
import torch
sys.path.insert(0, str(Path(__file__).resolve().parent)); sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nnue"))
from data import lib as D, RECORD
from games import OBS, lib
from match import load
from recorded import PER_POSITION, Recorded
from fast import Fast
import ctypes as C

net = load(sys.argv[1])
rec = np.load(sys.argv[2], mmap_mode="r")
N = 4096
pick = np.sort(np.random.default_rng(1).permutation(len(rec))[:N * 8])
S = rec["s"][pick]
play = np.zeros((256, 142), np.uint8)


def lot(i, size):
    """a batch as the search or the games make it"""
    obs, plays, row, k = np.zeros((size, OBS), np.uint8), [], [], 0
    for j in range(size):
        s = S[i * size + j].copy(); q = s.ctypes.data
        lib.g_encode(q, obs.ctypes.data + OBS * j)
        n = lib.v_plays(C.c_void_p(q), C.c_void_p(play.ctypes.data)); out = np.zeros((n, 6), np.uint8)
        lib.g_encode_plays(q, play.ctypes.data, n, out.ctypes.data); plays.append(out); row += [j] * n
    return obs, np.concatenate(plays), np.array(row, np.int32)


assert lib.v_sizes(1) == 142
lots = {size: [lot(i, size) for i in range(8 if size > 1024 else 4)] for size in (4096, 1024)}


def exact(l):
    obs, plays, row = (torch.as_tensor(x).cuda() for x in l)
    with torch.no_grad(), torch.autocast("cuda", enabled=False):
        u = net.trunk(obs); v, g = net.value(u); s = net.scores(u, row.long(), plays)
        p = torch.zeros(len(obs), int(row.bincount().max()), device="cuda").fill_(-torch.inf)
        col = torch.arange(len(row), device="cuda") - (row.bincount().cumsum(0) - row.bincount())[row.long()]
        p[row.long(), col] = s
        return v.exp(), p.softmax(-1), col


truth = [exact(l) for l in lots[4096]]
ways = {"as now (bf16)": lambda: net}
for t in (torch.bfloat16, torch.float16):
    for c, h in ((False, False), (True, False), (True, True)):
        ways[f"{str(t)[6:]}{', compiled' * c}{', attention by hand' * h}"] = lambda t=t, c=c, h=h: Fast(net, t, c, h)
only = sys.argv[3:] 
for name, make in ways.items():
    if only and not any(o in name for o in only): continue
    start = time.time()
    line = f"{name:38}"
    for size in (4096, 1024):
        r = Recorded(make(), size, sizes=())
        b = [r.batch() for _ in range(2)]
        def send(b, l):
            b.obs[:size], b.plays[:len(l[1])], b.row[:len(l[2])] = l; b.start(size, len(l[1]))
        if size == 4096:
            same, dv, dp, loss = [], [], [], []
            for l, (v, p, col) in zip(lots[size], truth):
                send(b[0], l); v2, p2, _ = b[0].wait()
                q = torch.zeros_like(p); q[torch.as_tensor(l[2]).long().cuda(), col] = torch.as_tensor(p2).cuda()
                same.append((q.argmax(-1) == p.argmax(-1)).float().mean().item()); dv.append((torch.as_tensor(v2).cuda() - v).abs().mean().item()); dp.append((q - p).abs().sum(-1).mean().item() / 2)
                loss.append((p.max(-1)[0] - p.gather(1, q.argmax(-1, keepdim=True))[:, 0]).max().item())
        for l, x in zip(lots[size], b): send(x, l)
        torch.cuda.synchronize(); t = time.time(); k = 0
        while time.time() - t < 1.5: b[k % 2].start(size, len(lots[size][k % 2][1])); b[k % 2].wait() if k > 1 else 0; k += 1
        torch.cuda.synchronize(); line += f" {size * k / (time.time() - t):9,.0f}/s"
        del r, b
    print(f"{line}   same play {100 * np.mean(same):.2f}%, probabilities moved {100 * np.mean(dp):.3f}%, worst probability given up {100 * max(loss):.2f}%, chances off by {100 * np.mean(dv):.3f}   ({time.time() - start:.0f} s)", flush=True)
