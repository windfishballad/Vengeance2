"""The network: 33 tokens (28 squares, 4 players, the turn), see README.md for the mathematics."""
import math

import torch
import torch.nn as nn
import torch.nn.functional as F

TYPE = [0, 1, 2, 3, 4, 2, 1]          # danger, neutral, shoot, base, safe
BINS = 32
SQ, PL, TU = 28, 4, 1


def relations():
    """r(i, j): which of the 90 entries of the table B applies from token i to token j"""
    r = torch.zeros(33, 33, dtype=torch.long)
    for i in range(33):
        for j in range(33):
            if i == 32: r[i, j] = 88
            elif j == 32: r[i, j] = 89
            elif i < 28 and j < 28: r[i, j] = (j - i) % 28
            elif i >= 28 and j < 28: r[i, j] = 28 + (j - 7 * (i - 28) - 3) % 28
            elif i < 28: r[i, j] = 56 + (i - 7 * (j - 28) - 3) % 28
            else: r[i, j] = 84 + (j - i) % 4
    return r


class Layer(nn.Module):
    def __init__(self, d, heads):
        super().__init__()
        self.heads = heads
        self.n1, self.n2 = nn.LayerNorm(d), nn.LayerNorm(d)
        self.qkv, self.out = nn.Linear(d, 3 * d, bias=False), nn.Linear(d, d, bias=False)
        self.table = nn.Parameter(torch.zeros(heads, 90))
        self.f1, self.f2 = nn.Linear(d, 4 * d), nn.Linear(4 * d, d)

    def forward(self, h, r):
        b, t, d = h.shape
        q, k, v = self.qkv(self.n1(h)).view(b, t, 3, self.heads, d // self.heads).permute(2, 0, 3, 1, 4)
        # softmax(q k / sqrt(d / heads) + table) v
        a = F.scaled_dot_product_attention(q, k, v, attn_mask=self.table[:, r][None].to(q.dtype))
        h = h + self.out(a.transpose(1, 2).reshape(b, t, d))
        return h + self.f2(F.gelu(self.f1(self.n2(h))))


def exact(u):
    """The heads are computed in 32 bits, even inside autocast. Only differences between scores count, so the
    scores drift (to about -300 in net-8h), and there bfloat16 has steps of 2: a factor 7 between two plays"""
    return torch.autocast(u.device.type, enabled=False)


class Net(nn.Module):
    def __init__(self, d=128, layers=4, heads=4):
        super().__init__()
        self.config = dict(d=d, layers=layers, heads=heads)
        self.sq, self.pl, self.tu = nn.Linear(21, d, bias=False), nn.Linear(52, d, bias=False), nn.Linear(14, d)
        self.e_sq, self.e_pl = nn.Parameter(torch.randn(SQ, d) * 0.02), nn.Parameter(torch.randn(PL, d) * 0.02)
        self.layers = nn.ModuleList(Layer(d, heads) for _ in range(layers))
        self.norm = nn.LayerNorm(d)
        self.v1, self.v2 = nn.Linear(d, d), nn.Linear(d, 1)
        self.l1, self.l2 = nn.Linear(d, d), nn.Linear(d, BINS)
        self.p_from, self.p_to = nn.Linear(d, d, bias=False), nn.Linear(d, d, bias=False)
        self.p_gf, self.p_order = nn.Parameter(torch.randn(2, d) * 0.02), nn.Parameter(torch.randn(2, d) * 0.02)
        self.p_sum, self.p_turn = nn.Linear(d, d, bias=False), nn.Linear(d, d)
        self.p_out = nn.Linear(d, 1, bias=False)
        for p in (self.v2.weight, self.v2.bias, self.p_out.weight):
            nn.init.zeros_(p)               # at the start: 25% each, and all plays equal
        for l in self.layers:               # each layer starts as a small correction
            for w in (l.out.weight, l.f2.weight):
                nn.init.normal_(w, std=0.02 / math.sqrt(2 * layers))
        self.register_buffer("r", relations(), persistent=False)
        self.register_buffer("kind", torch.tensor([TYPE[s % 7] for s in range(SQ)]), persistent=False)
        self.register_buffer("centres", 5 * (torch.exp(0.2452 * torch.arange(BINS)) - 1), persistent=False)

    def features(self, obs):
        one = lambda x, n: F.one_hot(x.long(), n)
        b = len(obs)
        s, p, t = obs[:, :140].view(b, SQ, 5), obs[:, 140:160].view(b, PL, 5), obs[:, 160:]
        x = torch.cat([one(self.kind, 5).expand(b, -1, -1), one(s[..., 0], 5), one(s[..., 1], 4), s[..., 2:3],
                       one(s[..., 3], 5), s[..., 4:5]], -1).float()
        y = torch.cat([one(p[..., 0], 9), one(p[..., 1], 9), one(p[..., 2], 29), p[..., 3:4], one(p[..., 4], 4)], -1).float()
        dice = (one(t[:, 0], 7) + one(t[:, 1], 7))[:, 1:]
        z = torch.cat([dice, one(t[:, 2], 3), t[:, 3:4], one(t[:, 4], 4)], -1).float()
        return x, y, z

    def trunk(self, obs):
        x, y, z = self.features(obs)
        h = torch.cat([self.sq(x) + self.e_sq, self.pl(y) + self.e_pl, self.tu(z)[:, None]], 1)
        for l in self.layers:
            h = l(h, self.r)
        return self.norm(h)

    def value(self, u):
        """log-probabilities that each player wins (0: the one to move), and logits of the length"""
        with exact(u): return self._value(u.float())

    def _value(self, u):
        v = self.v2(F.gelu(self.v1(u[:, 28:32]))).squeeze(-1)
        g = self.l2(F.gelu(self.l1(u[:, 32])))
        return F.log_softmax(v.float(), -1), g.float()

    def turns(self, g):
        return (g.softmax(-1) * self.centres).sum(-1)

    def policy(self, u, plays, n):
        """log-probabilities of the legal plays: (batch, most plays), -inf beyond n.
        u: tokens of the decisions; plays: (batch, >= most plays, 6)"""
        with exact(u): return self._policy(u.float(), plays, n)

    def _policy(self, u, plays, n):
        width = int(n.max())
        legal = torch.arange(width, device=n.device) < n[:, None]
        row, col = legal.nonzero(as_tuple=True)
        s = self.scores(u, row, plays[row, col])         # one line for each legal play
        self.raw = s.detach().abs().max()                # for the log: far from 0, small differences are lost
        out = torch.full((len(n), width), -torch.inf, device=n.device)
        return out.index_put((row, col), s).log_softmax(-1)

    def scores(self, u, row, a):
        """a: a list of plays (number, 6); row: the position of each one. Their scores, before the softmax"""
        a, total = a.long(), 0
        for j in (0, 1):
            o, t, f = a[:, 3 * j], a[:, 3 * j + 1], a[:, 3 * j + 2]
            there = (o != 255)
            o, t, f = o * there, t * there, f * there
            m = F.gelu(self.p_from(u)[row, o] + self.p_to(u)[row, t] + self.p_gf[f] + self.p_order[j])
            total = total + m * there[:, None]
        return self.p_out(F.gelu(self.p_sum(total) + self.p_turn(u[:, 32])[row])).squeeze(-1).float()

    def two_hot(self, turns):
        """The length shared between its two nearest centres, so that the average is exact"""
        c = self.centres
        x = turns.clamp(0, float(c[-1]))
        hi = torch.searchsorted(c, x.contiguous()).clamp(1, BINS - 1)
        w = (x - c[hi - 1]) / (c[hi] - c[hi - 1])
        out = torch.zeros(len(x), BINS, device=x.device)
        out.scatter_(1, hi[:, None] - 1, (1 - w)[:, None])
        return out.scatter_(1, hi[:, None], w[:, None])
