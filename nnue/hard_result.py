"""Results of nnue/hard.py: gain of each way over the search of 2 s, in points of winning chance per difficult decision."""
import sys
import numpy as np
from hard import HALF, LONG, OUT, SHORT, STOPS, positions, read

quick, raw, strong = read(OUT / "quick.pkl"), read(OUT / "raw.pkl"), read(OUT / "strong.pkl")
P = positions()
at, sums = {}, {}
j = 0
for d in P:
    at[d["s"]] = range(j, j + len(d["plays"])); j += len(d["plays"])
lots = np.array(list(strong.values())) if strong else np.zeros((0, j))
assert lots.shape[1] == j
truths = {}
if raw: truths["games of the deep net"] = lambda d: raw.get(d["s"])
if len(lots): truths["games between searchers"] = lambda d: lots[:, at[d["s"]]].mean(0)
truths["very long search"] = lambda d: d["looks"][LONG][2][d["plays"]]
P = [d for d in P if d["s"] in quick and (not raw or d["s"] in raw)]
print(f"{len(P)} difficult positions, {len(lots) * 40} games between searchers for each play")


def candidates(d):
    """those of the short search: its play and up to two others"""
    best, n, v = d["looks"][SHORT]
    near = [k for k in np.argsort(-np.nan_to_num(v)) if k != best and n[k] >= SHORT // 100 and v[k] > v[best] - 0.015][:2]
    return [d["plays"].index(k) for k in [best, *near]]


def ways(d):
    c, v = candidates(d), d["looks"][SHORT][2]
    out = {"search 0.5 s": 0, "search 2 s": d["plays"].index(d["looks"][HALF][0]), "very long search": d["plays"].index(d["looks"][LONG][0])}
    m = np.array([v[d["plays"][i]] for i in c])
    out["always the second play"] = c[1]
    if raw:
        for w in (0, 0.3, 0.5, 0.7): out[f"deep games, search counts {w}"] = c[int(np.argmax(w * m + (1 - w) * raw[d["s"]][c]))]
    for stop in STOPS:
        g = quick[d["s"]][stop]["parts"][c].mean(1)
        for w in (0, 0.3, 0.5, 0.7): out[f"{f'{stop} turns' if stop else 'whole games'}, search counts {w}"] = c[int(np.argmax(w * m + (1 - w) * g))]
    return out


W = [ways(d) for d in P]
print(f"{'gain over the search of 2 s, points per decision':52}" + "".join(f"{k:>28}" for k in truths) + "   other play")
for name in W[0]:
    line = f"{name:52}"
    for f in truths.values():
        x = []
        for d, w in zip(P, W):
            t = f(d); g = 100 * (t[w[name]] - t[w["search 2 s"]]); x.append(g)
        x = np.array(x, float); ok = np.isfinite(x)
        line += f"{x[ok].mean():+17.3f} ± {1.96 * x[ok].std() / ok.sum()**0.5:.3f}  "
    print(line + f"   {100 * np.mean([w[name] != w['search 2 s'] for w in W]):.0f}%")
# How well does each estimate order the plays? Correlation of the differences with the truth of the searchers
if len(lots):
    T = [lots[:, at[d["s"]]] for d in P]
    pair = lambda f: np.array([f(d)[candidates(d)[1]] - f(d)[candidates(d)[0]] for d in P])
    a, b = np.array([(t[::2, candidates(d)[1]] - t[::2, candidates(d)[0]]).mean() for d, t in zip(P, T)]), np.array([(t[1::2, candidates(d)[1]] - t[1::2, candidates(d)[0]]).mean() for d, t in zip(P, T)])
    y = (a + b) / 2; sd = max(1e-9, np.cov(a, b)[0, 1]) ** 0.5
    print(f"true difference between the first two plays: deviation about {100 * sd:.2f} points, average {100 * y.mean():.2f}")
    est = {"search 0.5 s": lambda d: d["looks"][SHORT][2][d["plays"]], "search 2 s": lambda d: d["looks"][HALF][2][d["plays"]], "very long search": lambda d: d["looks"][LONG][2][d["plays"]]}
    if raw: est["deep games"] = lambda d: raw[d["s"]]
    for s in STOPS: est[f"small net, {s or 'all'} turns"] = lambda d, s=s: quick[d["s"]][s]["parts"].mean(1)
    for k, f in est.items():
        x = pair(f); ok = np.isfinite(x)
        slope = np.cov(x[ok], y[ok])[0, 1] / x[ok].var(ddof=1)
        e = y[ok] - y[ok].mean() - slope * (x[ok] - x[ok].mean())
        print(f"  {k:24} correlation with the truth, its noise taken off {np.corrcoef(x[ok], y[ok])[0, 1] * y[ok].std(ddof=1) / sd:.2f}, slope {slope:.2f} ± {1.96 * e.std() / x[ok].std() / ok.sum()**0.5:.2f}")
