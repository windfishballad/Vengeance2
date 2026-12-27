"""How many of the heuristic's favourite plays are worth simulating?

  python sim/top_moves.py careful_slopes --seconds 50 --threads 12

In decisions taken from real games, Monte Carlo chooses between the best 1, 2, 3... plays. The
gain is measured on other simulated games than those used to choose.
"""
import argparse, ctypes as C, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import arena

ap = argparse.ArgumentParser()
ap.add_argument("heuristic", nargs="?")
ap.add_argument("--seconds", type=float, default=50)
ap.add_argument("--threads", type=int, default=12)
ap.add_argument("--rollouts", type=int, default=1000)
ap.add_argument("--top", type=int, default=6)
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--data", help="analyse this file instead of collecting")
o = ap.parse_args()
K, M = o.rollouts, o.top


def collect():
    lib, names = arena.load()
    lib.a_probe_top.argtypes = [C.c_int, C.c_uint64, C.c_int, C.c_int, C.c_int, C.POINTER(C.c_double)]
    lib.a_probe_top.restype = None
    h, end = names.index(o.heuristic), time.time() + o.seconds

    def work(t):
        rows, i = [], 0
        while time.time() < end:
            buf = (C.c_double * (1 + 3 * M))(*[float("nan")] * (1 + 3 * M))
            lib.a_probe_top(h, o.seed * 10**9 + t * 10**6 + i, 40, K, M, buf)
            rows.append(list(buf)); i += 1
        return rows
    with ThreadPoolExecutor(o.threads) as ex:
        d = np.array([r for rs in ex.map(work, range(o.threads)) for r in rs])
    f = arena.HERE.parent / "runs" / time.strftime(f"top-{o.heuristic}-%Y%m%d-%H%M%S.npy")
    f.parent.mkdir(exist_ok=True)
    np.save(f, d)
    print("saved", f)
    return d


d = np.load(o.data) if o.data else collect()
N, first, other = d[:, 0], 100 * d[:, 2::3] / K, 100 * d[:, 3::3] / K
M, rows = first.shape[1], np.arange(len(d))
pick = [np.nanargmax(first[:, :m], axis=1) for m in range(1, M + 1)]  # equal: the heuristic's preference
gain = np.array([other[rows, p] - other[:, 0] for p in pick])
err = lambda x: 1.96 * x.std() / len(x) ** .5
print(f"{len(d)} decisions, {N.mean():.1f} plays on average. Gain per decision, in points of win rate:")
print("plays simulated   gain over the heuristic   more than one play fewer   chosen: this play")
for m in range(1, M + 1):
    step = gain[m - 1] - gain[m - 2] if m > 1 else gain[0]
    print(f"{m:8}        {gain[m-1].mean():8.3f} ± {err(gain[m-1]):.3f}        {step.mean():8.3f} ± {err(step):.3f}"
          f"        {100 * np.mean(pick[-1] == m - 1):8.1f}%")
