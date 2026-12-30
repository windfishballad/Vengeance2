"""The small network in PyTorch, and its copy in whole numbers for sim/nnue.hpp. See README.md."""
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from data import BUCKETS, FEATURES, KEYS

SHIFT, ONE, W_SCALE, H2 = 2, 127, 64, 32        # as in sim/nnue.hpp


def rounded(x, scale):
    """x rounded to 1/scale, but the gradient is that of x"""
    return x + ((x * scale).round() / scale - x).detach()


class Small(nn.Module):
    """quarter: numbers per quarter; hidden: width of the next layer; place: False = without the godfather's place"""

    def __init__(self, quarter=64, hidden=16, place=True):
        super().__init__()
        self.exact = False          # True: calculates with the rounding of nnue.hpp, to learn with it
        self.config = dict(quarter=quarter, hidden=hidden, place=place)
        q, h = quarter, hidden
        self.shared = nn.Parameter(torch.randn(FEATURES, q) * 0.05)     # the same whatever the place of the godfather
        self.own = nn.Parameter(torch.zeros(KEYS, FEATURES, q), requires_grad=place)
        self.bias = nn.Parameter(torch.full((q,), 0.3))
        self.place = nn.Parameter(torch.randn(KEYS, 1, q) * 0.05)       # an input which is always 1: the place alone
        layer = lambda i, o: nn.Parameter(torch.randn(BUCKETS, o, i) / i ** 0.5)
        self.w1, self.w2, self.w3 = layer(4 * q, h), layer(h, H2), layer(H2, 5)
        self.b1, self.b2, self.b3 = (nn.Parameter(torch.full((BUCKETS, n), c)) for n, c in ((h, 0.3), (H2, 0.3), (5, 0.0)))
        with torch.no_grad():
            for w in (self.w1, self.w2, self.w3): w[:] = w[:1]          # the six sets start equal
            self.w3 *= 0.1

    def table(self):
        """all inputs, key x input. The place alone is put on the input `playing order`, of which one is always 1"""
        t = self.shared + self.own
        return torch.cat([t[:, :-6], t[:, -6:] + self.place], 1).view(KEYS * FEATURES, -1)

    def forward(self, b):
        """b: a batch of data.py on the device. Five numbers for each play: score, then the four chances (logits)"""
        r = rounded if self.exact else lambda x, scale: x
        bags = F.embedding_bag(b["index"], r(self.table(), ONE << SHIFT), b["start"], mode="sum", per_sample_weights=b["sign"].to(self.bias.dtype))
        roots = 4 * len(b["at"])
        before = torch.cat([bags[:roots], bags.new_zeros(1, bags.shape[1])])
        x = bags[roots:] + before.index_select(0, b["parent"]) + r(self.bias, ONE << SHIFT)     # not before[...]: its gradient is 10 times slower
        x = x.view(-1, 4, x.shape[1]).gather(1, b["order"][:, :, None].expand(-1, -1, x.shape[1])).flatten(1)
        return self.last(r(x.clamp(0, 1), ONE), b["sets"], r)

    def last(self, x, sets, r):
        for w, c in ((self.w1, self.b1), (self.w2, self.b2), (self.w3, self.b3)):
            y = (x @ r(w, W_SCALE).view(-1, w.shape[2]).T + r(c, ONE * W_SCALE).view(-1)).view(len(x), BUCKETS, -1)
            x = y.gather(1, sets.long()[:, None, None].expand(-1, 1, y.shape[2]))[:, 0]
            if w is not self.w3: x = r(x.clamp(0, 1), ONE)
        return x

    @torch.no_grad()
    def limit(self):
        for w in (self.w1, self.w2, self.w3): w.clamp_(-ONE / W_SCALE, ONE / W_SCALE)

    @torch.no_grad()
    def whole(self):
        """the weights rounded: a dictionary of integer tensors"""
        r = lambda x, s: (x * s).round().long()
        out = dict(table=r(self.table(), ONE << SHIFT), bias=r(self.bias, ONE << SHIFT))
        for i in "123":
            out["w" + i], out["b" + i] = r(getattr(self, "w" + i), W_SCALE), r(getattr(self, "b" + i), ONE * W_SCALE)
        return out

    @torch.no_grad()
    def forward_whole(self, b):
        """what nnue.hpp calculates, exactly"""
        w = {k: v.double() for k, v in self.whole().items()}            # whole numbers, exact in 64 bits
        bags = F.embedding_bag(b["index"], w["table"], b["start"], mode="sum", per_sample_weights=b["sign"].double())
        roots = 4 * len(b["at"])
        x = bags[roots:] + torch.cat([bags[:roots], bags.new_zeros(1, bags.shape[1])])[b["parent"]] + w["bias"]
        self.largest = x.abs().max().item()
        x = x.view(-1, 4, x.shape[1]).gather(1, b["order"][:, :, None].expand(-1, -1, x.shape[1])).flatten(1)
        x = ((x + (1 << SHIFT - 1)) / (1 << SHIFT)).floor().clamp(0, ONE)
        for i in "123":
            m = w["w" + i]
            y = (x @ m.view(-1, m.shape[2]).T + w["b" + i].view(-1)).view(len(x), BUCKETS, -1)
            x = y[torch.arange(len(x), device=x.device), b["sets"].long()]
            if i != "3": x = ((x + W_SCALE // 2) / W_SCALE).floor().clamp(0, ONE)
        return x

    def write(self, path):
        w = {k: v.cpu().numpy() for k, v in self.whole().items()}
        assert abs(w["table"]).max() < 2 ** 15 and all(abs(w["w" + i]).max() <= 127 for i in "123")
        with open(path, "wb") as f:
            np.array([0x45554E4E, self.config["quarter"], self.config["hidden"]], np.int32).tofile(f)
            w["table"].astype(np.int16).tofile(f)
            w["bias"].astype(np.int16).tofile(f)
            for u in range(BUCKETS):
                for i in "123":
                    w["w" + i][u].astype(np.int8).tofile(f)
                    w["b" + i][u].astype(np.int32).tofile(f)


def loss(out, b, chance=0.5, result=0.3):
    """Cross-entropies with the teacher's play probabilities, and with the winning chances (partly the result of the game
    for the play which was chosen). Also the share of decisions where both prefer the same play."""
    n, at = b["n"], b["at"].long()
    row = torch.repeat_interleave(torch.arange(len(n), device=n.device), n)
    s, p = out[:, 0].float(), b["logp"].float().exp()
    top = torch.full((len(n),), -torch.inf, device=n.device)
    high = top.scatter_reduce(0, row, s.detach(), "amax")
    high_each = high[row]
    norm = torch.zeros(len(n), device=n.device).index_add(0, row, (s - high_each).exp()).log() + high
    plays = -(p * (s - norm.index_select(0, row))).sum() / len(n)
    with torch.no_grad():
        q = top.scatter_reduce(0, row, b["logp"].float(), "amax")
        teacher = -(p * b["logp"].float().clamp_min(-30)).sum() / len(n)
        same = torch.zeros(len(n), device=n.device).index_add(0, row, ((s == high_each) & (b["logp"].float() == q[row])).float()).clamp_max(1).mean()
    goal, won = b["target"].clone(), b["won"]
    known = won[:, 0] >= 0
    goal[known, 0] = (1 - result) * goal[known, 0] + result * won[known]
    lp = out[:, 1:].float().index_select(0, b["chosen"].flatten().long()).view(-1, 2, 4).log_softmax(-1)
    chances = -(goal * lp).sum(-1).mean()
    floor = -(goal * goal.clamp_min(1e-9).log()).sum(-1).mean()
    return plays + chance * chances, dict(plays=plays.detach() - teacher, chances=(chances - floor).detach(), same=same)
