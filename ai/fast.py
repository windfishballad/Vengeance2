"""The same network, faster, when it only plays: layers in 16 bits and compiled by torch.compile; the heads stay in 32 bits.

    fast = Fast(net)          then as Recorded: Recorded(fast, 4096)
The weights are those of `net`; its answers differ from those of `net` by the rounding only.
"""
import copy

import torch
import torch.nn.functional as F


class Fast:
    def __init__(self, net, dtype=torch.float16, compiled=True, by_hand=False):
        self.net, self.dtype, self.by_hand = net, dtype, by_hand
        self.layers = copy.deepcopy(net.layers).to(dtype).requires_grad_(False)
        self.bias = [l.table[:, net.r][None].detach().contiguous() for l in self.layers]    # what net adds to the attention, already in place
        self.trunk = torch.compile(self._trunk, dynamic=False, fullgraph=True) if compiled else self._trunk
        self.scores = torch.compile(self._scores, dynamic=False, fullgraph=True) if compiled else self._scores
        self.value = torch.compile(self._value, dynamic=False, fullgraph=True) if compiled else self._value
        self.turns = net.turns

    def _trunk(self, obs):
        """The tokens, in 32 bits"""
        n = self.net
        x, y, z = n.features(obs)
        h = torch.cat([F.linear(x, n.sq.weight) + n.e_sq, F.linear(y, n.pl.weight) + n.e_pl, F.linear(z, n.tu.weight, n.tu.bias)[:, None]], 1).to(self.dtype)
        b, t, d = h.shape
        for l, bias in zip(self.layers, self.bias):
            q, k, v = l.qkv(l.n1(h)).view(b, t, 3, l.heads, d // l.heads).permute(2, 0, 3, 1, 4)
            if self.by_hand: a = ((q @ k.transpose(-1, -2)) * (l.heads / d) ** 0.5 + bias).softmax(-1) @ v
            else: a = F.scaled_dot_product_attention(q, k, v, attn_mask=bias)
            h = h + l.out(a.transpose(1, 2).reshape(b, t, d))
            h = h + l.f2(F.gelu(l.f1(l.n2(h))))
        return F.layer_norm(h.float(), (d,), n.norm.weight, n.norm.bias, n.norm.eps)

    def _value(self, u): return self.net._value(u)
    def _scores(self, u, row, a): return self.net.scores(u, row, a)


class Values:
    """Winning chances only, of `size` positions at a time: for the end positions of short games"""

    def __init__(self, fast, size=8192):
        self.size, self.x = size, torch.zeros(size, 165, dtype=torch.uint8, device="cuda")
        run = lambda: fast.value(fast.trunk(self.x).float())[0].exp()
        self.graph = torch.cuda.CUDAGraph()
        with torch.no_grad():
            for _ in range(3): run()
            with torch.cuda.graph(self.graph): self.y = run()

    def __call__(self, obs):
        """(n, 165) bytes -> (n, 4), from the player to move"""
        out = torch.empty(len(obs), 4).pin_memory() if len(obs) else torch.empty(0, 4)
        for i in range(0, len(obs), self.size):
            k = min(self.size, len(obs) - i)
            self.x[:k].copy_(torch.from_numpy(obs[i:i + k]), non_blocking=False)
            self.graph.replay()
            out[i:i + k].copy_(self.y[:k], non_blocking=True)
        torch.cuda.synchronize()
        return out.numpy()
