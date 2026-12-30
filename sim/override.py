"""When should Monte Carlo override the heuristic's favourite play?

  python sim/override.py careful6 --seconds 40 --threads 12

Collects decisions, then scores rules "override if Monte Carlo is at least x% certain that the
second play is better" by the size of the points gap. The gain is measured on other simulated
games than those used to decide. Data are kept in runs/, to be analysed again.
"""
import argparse, ctypes as C, math, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import arena

ap = argparse.ArgumentParser()
ap.add_argument("heuristic")
ap.add_argument("--seconds", type=float, default=40)
ap.add_argument("--threads", type=int, default=12)
ap.add_argument("--rollouts", type=int, default=1000)
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--data", help="analyse this file instead of collecting")
o = ap.parse_args()
K = o.rollouts
assert K > 200


def collect():
    lib, names = arena.load()
    lib.a_probe.argtypes = [C.c_int, C.c_uint64, C.c_int, C.c_int, C.c_int, C.POINTER(C.c_double)]
    h, end = arena.parse(o.heuristic, names).heuristic, time.time() + o.seconds

    def work(t):
        rows, i = [], 0
        while time.time() < end:
            buf = (C.c_double * 8)()
            # every=20: the decision comes from anywhere in a game, not only its start
            lib.a_probe(h, o.seed * 10**9 + t * 10**6 + i, 40, K, 1, buf)
            rows.append(list(buf)); i += 1
        return rows
    with ThreadPoolExecutor(o.threads) as ex:
        d = np.array([r for rs in ex.map(work, range(o.threads)) for r in rs])
    f = arena.HERE.parent / "runs" / time.strftime(f"override-{o.heuristic.split(chr(47))[-1]}-%Y%m%d-%H%M%S.npy")
    f.parent.mkdir(exist_ok=True)
    np.save(f, d)
    print("saved", f)
    return d


d = np.load(o.data) if o.data else collect()
gap, hold = d[:, 0], 100 * d[:, 7] / K                    # points of win rate
sure = {}
for j, n in enumerate((50, 200, K)):
    m, q = d[:, 1 + 2 * j] / n, d[:, 2 + 2 * j] / n
    se = np.sqrt(np.maximum(q - m * m, 1 / n) / n)
    sure[n] = np.array([.5 * (1 + math.erf(z / 2 ** .5)) for z in m / se])
edges = np.unique(np.quantile(gap, [0, .2, .4, .6, .8, 1]))
print(f"{len(d)} decisions. Second play really better (other games): {100 * np.mean(hold > 0):.0f}%")
print("mean gain per decision, in points of win rate, if overriding when at least x% certain:")
X = (.5, .6, .7, .8, .9, .95, .99)
for n in sure:
    print(f"\n{n} games per play\n{'points gap':>18} {'cases':>6} " + "".join(f"{100 * x:>7.0f}%" for x in X) + "   always")
    for a, b in [(gap.min(), gap.max())] + list(zip(edges[:-1], edges[1:])):
        i = (gap >= a) & ((gap < b) | (b == gap.max()))
        print(f"{a:8.1f} -{b:8.1f} {i.sum():6} " + "".join(f"{np.where(sure[n][i] > x, hold[i], 0).mean():8.3f}" for x in X)
              + f"{hold[i].mean():9.3f}")
