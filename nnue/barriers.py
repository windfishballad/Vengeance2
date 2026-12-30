"""The best stopping rules (barriers) of the Monte Carlo player, for a heuristic or a small network.

  python nnue/barriers.py @runs/a-64x16.nnue --threads 24 --seconds 60

Each rule mcNxCbA0,A1,B0,B1 (sim/arena.py) is tried on the same recorded simulated games; the plays it chooses are judged on
other games. Half of the decisions choose the rule, the others measure its gain, in points of winning chance per decision
over the play preferred without simulation."""
import argparse
import ctypes as C
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import arena

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("player")
ap.add_argument("--seconds", type=float, default=60)
ap.add_argument("--threads", type=int, default=12)
ap.add_argument("--games", type=int, default=1000, help="at most, for a decision; as many others judge")
ap.add_argument("--top", type=int, default=5)
ap.add_argument("--rules", type=int, default=3000)
ap.add_argument("--seed", type=int, default=1)
o = ap.parse_args()
lib, names = arena.load()
lib.a_table.argtypes = [C.c_int, C.c_uint64, C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_void_p]
h, K, end = arena.parse(o.player, names).heuristic, o.games, time.time() + o.seconds


def work(t):
    rows, i, start = [], 0, time.thread_time()
    while time.time() < end:
        score, out = np.full(o.top, -np.inf), np.zeros((o.top, 2 * K), np.uint8)
        lib.a_table(h, o.seed * 10**9 + t * 10**6 + i, 40, 2 * K, o.top, score.ctypes.data, out.ctypes.data)
        rows.append((score, np.where(out == 2, 0.25, out).astype(np.float32))); i += 1
    return rows, time.thread_time() - start


with ThreadPoolExecutor(o.threads) as ex:
    r = list(ex.map(work, range(o.threads)))
rows = [x for q, _ in r for x in q]
score, won = np.array([x[0] for x in rows]), np.array([x[1] for x in rows])
D = len(rows)
truth = 100 * won[:, :, K:].mean(2)
truth[np.isinf(score)] = np.nan
ms = 1000 * sum(t for _, t in r) / (np.isfinite(score).sum() * 2 * K)
gap = score[:, 0] - score[:, 1]
print(f"{o.player}: {D} decisions, {1 / ms:.1f} simulated games a millisecond on one thread; gap between the best two: median {np.median(gap):.2f}")
sums = np.cumsum(won[:, :, :K], 2)
base = truth[:, 0]
other = np.where(np.isfinite(score[:, 1:]), sums[:, 1:, -1] - sums[:, :1, -1], -np.inf) / K        # how often is the favourite not the best?
pick = other.argmax(1) + 1
for z in (0, 1, 2, 3):                          # overrides at z standard deviations, all the games used
    d = (won[:, :, :K] - won[:, :1, :K]).std(2)[np.arange(D), pick] / K ** 0.5
    g = np.where(other.max(1) > z * np.maximum(d, 1e-9), truth[np.arange(D), pick] - base, 0)
    print(f"  {K} games for each play, changed when better by {z} deviations: {100 * (g != 0).mean():4.1f}% changed, {np.nanmean(g):+.3f} ± {1.96 * np.nanstd(g) / D ** 0.5:.3f}")


def rule(n, c, a0, a1, b0, b1):
    """gain and simulated games of each decision"""
    kept, used, all_ = np.zeros(D, int), np.zeros(D), np.arange(D)
    for j in range(1, c):
        g = score[all_, kept] - score[:, j]
        yes, no = a0 + a1 * g, b0 - b1 * g
        live = np.isfinite(score[:, j]) & (no > 0)
        d = sums[:, j, :n] - sums[all_, kept, :n]
        up, down = d >= yes[:, None], d <= -no[:, None]
        first = lambda x: np.where(x.any(1), x.argmax(1), n)
        u, w = first(up), first(down)
        used += np.where(live, 2 * np.minimum(np.minimum(u, w) + 1, n), 0)
        kept = np.where(live & (u < w), j, kept)
    return truth[all_, kept] - base, used


rng, unit, found = np.random.default_rng(1), np.median(gap[gap > 0]), []
half = np.arange(D) % 2 == 0
tried = []
for _ in range(o.rules):
    tried.append((int(rng.choice([k for k in (50, 100, 200, 400, 700, 1000) if k <= K])), int(rng.integers(2, o.top + 1)), 20 ** rng.random(), rng.choice([0, 1]) * 10 * rng.random() ** 2 / unit,
                  20 ** rng.random(), rng.choice([0, 1]) * 10 * rng.random() ** 2 / unit))
with ThreadPoolExecutor(o.threads) as ex:
    done = list(ex.map(lambda x: rule(*x), tried))
for x, (g, u) in zip(tried, done):
    found.append((u.mean(), g[half].mean(), g[~half].mean(), 1.96 * g[~half].std() / (~half).sum() ** 0.5, x))
print(f"{'games':>7} {'ms':>7} {'gain':>7} {'measured on the others':>24}   best rule up to this time")
for limit in (10, 20, 50, 100, 200, 500):                    # milliseconds
    ok = [f for f in found if f[0] * ms <= limit]
    if ok:
        u, g, g2, e, (n, c, *b) = max(ok, key=lambda f: f[1])
        print(f"{u:7.0f} {u * ms:7.1f} {g:7.2f} {g2:14.2f} ± {e:.2f}      mc{n}x{c}b{','.join(f'{max(v, 0):.3g}' for v in b)}:{o.player}", flush=True)
