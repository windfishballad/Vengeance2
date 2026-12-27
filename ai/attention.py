"""What each attention head looks at, in real positions: writes data for runs/attention/index.html

  python ai/attention.py runs/ppo-.../last.pt
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from games import Games
from match import load


def weights(net, obs):
    """(layers, positions, heads, 33, 33): softmax(q k / sqrt(32) + table), the exact weights of the network"""
    x, y, z = net.features(obs)
    h = torch.cat([net.sq(x) + net.e_sq, net.pl(y) + net.e_pl, net.tu(z)[:, None]], 1)
    out = []
    for l in net.layers:
        b, t, d = h.shape
        q, k, v = l.qkv(l.n1(h)).view(b, t, 3, l.heads, d // l.heads).permute(2, 0, 3, 1, 4)
        a = (q @ k.transpose(-1, -2) / (d // l.heads) ** 0.5 + l.table[:, net.r][None]).softmax(-1)
        out.append(a)
        h = h + l.out((a @ v).transpose(1, 2).reshape(b, t, d))
        h = h + l.f2(torch.nn.functional.gelu(l.f1(l.n2(h))))
    assert torch.allclose(net.norm(h), net.trunk(obs), atol=1e-3)   # the same computation as the network's
    return torch.stack(out)


if __name__ == "__main__":
    torch.set_num_threads(2)
    path = sys.argv[1]
    net = load(path, "cpu")
    g = Games(256, 11, threads=1)
    chosen, r = [], np.random.default_rng(3)
    for step in range(260):
        o, p, n = (torch.as_tensor(x) for x in (g.obs, g.plays, g.n))
        with torch.inference_mode():
            u = net.trunk(o); lp = net.policy(u, p, n); v, l = net.value(u)
        if step in (0, 25, 60, 90, 130, 170):
            # a position with men around, and an open game except at the start
            sq = o[:, :140].view(-1, 28, 5)
            busy = ((sq[:, :, 0] > 0).sum(1) + 2 * (sq[:, :, 3] > 0).sum(1) + 3 * (sq[:, :, 2] > 0).sum(1)).float() - 6 * v.exp().max(1).values
            i = 0 if step == 0 else int(busy.argmax())
            best = lp[i, :n[i]].exp().sort(descending=True)
            chosen.append(dict(step=step, obs=o[i].tolist(), value=v[i].exp().tolist(), turns=float(net.turns(l)[i]), length=0,
                               plays=[dict(p=float(q), moves=p[i, k].tolist()) for q, k in zip(best.values[:3], best.indices[:3])]))
        g.step(torch.multinomial(lp.exp(), 1)[:, 0].numpy())
    with torch.inference_mode():
        a = weights(net, torch.tensor([c["obs"] for c in chosen], dtype=torch.uint8))
    for i, c in enumerate(chosen):
        c["a"] = [[[[round(1000 * float(w)) for w in row] for row in head] for head in layer[i]] for layer in a]
    out = Path(__file__).resolve().parents[1] / "runs" / "attention"
    out.mkdir(exist_ok=True)
    (out / "data.js").write_text("const DATA = " + json.dumps(dict(net=str(path), positions=chosen), separators=(",", ":")) + ";\n")
    # Summary over many positions: entropy of each head, and its favourite kind of token
    with torch.inference_mode():
        a = weights(net, torch.as_tensor(g.obs))
    e = torch.exp(-(a * a.clamp(min=1e-9).log()).sum(-1)).mean((1, 3))
    print("tokens looked at (exp of the entropy), layer x head\n", e.numpy().round(1))
    print("share of attention from squares to: squares / players / turn")
    s = a[:, :, :, :28]
    for l in range(len(a)): print(l + 1, [f"{s[l,:,h,:,:28].sum(-1).mean():.2f}/{s[l,:,h,:,28:32].sum(-1).mean():.2f}/{s[l,:,h,:,32].mean():.2f}" for h in range(4)])
    # Where do squares look, by forward distance, on average
    fwd = torch.stack([torch.stack([a[:, :, :, i, (i + k) % 28] for i in range(28)]).mean((0, 2)) for k in range(28)], -1)
    for l in range(len(a)):
        for h in range(4):
            t = fwd[l, h].topk(4); print(f"layer {l+1} head {h+1}: distances", ", ".join(f"{int(k) if k < 14 else int(k) - 28:+d} ({100 * float(w):.0f}%)" for w, k in zip(t.values, t.indices)))
