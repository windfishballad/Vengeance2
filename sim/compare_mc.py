"""Which of two Monte Carlo players chooses better? Much more precise than playing games.

  python sim/compare_mc.py mc1000b10,1,15,0:careful_slopes mc1000x3b10,1,15,0:careful_slopes

Both decide with the same luck in decisions taken from real games. Where they choose differently,
both plays are tried in other simulated games.
"""
import argparse, ctypes as C, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import arena

ap = argparse.ArgumentParser()
ap.add_argument("a")
ap.add_argument("b")
ap.add_argument("--seconds", type=float, default=50)
ap.add_argument("--threads", type=int, default=12)
ap.add_argument("--check", type=int, default=2000)
ap.add_argument("--seed", type=int, default=1)
o = ap.parse_args()
lib, names = arena.load()
a, b = arena.parse(o.a, names), arena.parse(o.b, names)
lib.a_compare.argtypes = [arena.Player, arena.Player, C.c_uint64, C.c_int, C.c_int, C.POINTER(C.c_double)]
lib.a_compare.restype = None
end = time.time() + o.seconds


def work(t):
    rows, i = [], 0
    while time.time() < end:
        buf = (C.c_double * 4)()
        lib.a_compare(a, b, o.seed * 10**9 + t * 10**6 + i, 40, o.check, buf)
        rows.append(list(buf)); i += 1
    return rows


with ThreadPoolExecutor(o.threads) as ex:
    d = np.array([r for rs in ex.map(work, range(o.threads)) for r in rs])
gain = 100 * d[:, 3] / o.check
print(f"{len(d)} decisions, different choice in {100 * d[:, 2].mean():.1f}%")
print(f"simulated games per decision: {d[:, 0].mean():.0f} and {d[:, 1].mean():.0f}")
print(f"second player better by {gain.mean():+.3f} \u00b1 {1.96 * gain.std() / len(d) ** .5:.3f} points of win rate per decision")
