"""Speed of the engine, length of random games, number of plays per throw."""
import ctypes as C, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from veng import lib

def run(seed, n, limit=1_000_000):
    L, W, H = (C.c_int32 * n)(), (C.c_int32 * n)(), (C.c_int64 * 257)()
    d = lib.v_random_games(seed, n, limit, 0, L, W, H)
    return d, np.array(L), np.array(W), np.array(H)

n, threads = 500, 16
t = time.time(); d, L, W, H = run(1, n); dt = time.time() - t
print(f"1 thread: {n/dt:,.0f} games/s, {d/dt:,.0f} decisions/s, {L.sum()/dt:,.0f} throws/s")
t = time.time()
with ThreadPoolExecutor(threads) as ex:
    rs = list(ex.map(lambda i: run(100 + i, n), range(threads)))
dt = time.time() - t
L = np.concatenate([r[1] for r in rs]); W = np.concatenate([r[2] for r in rs])
H = sum(r[3] for r in rs); D = sum(r[0] for r in rs)
print(f"{threads} threads: {len(L)/dt:,.0f} games/s, {D/dt:,.0f} decisions/s")
print("throws per game: mean %.0f," % L.mean(), {q: int(np.percentile(L, q)) for q in (10, 50, 90, 99, 99.9, 100)})
print("wins per player", [int((W == p).sum()) for p in range(4)], "draws", int((W == 4).sum()), "stopped", int((W == -1).sum()))
c = np.cumsum(H) / H.sum()
print("plays per throw: mean %.1f," % ((H * np.arange(257)).sum() / H.sum()),
      {q: int(np.searchsorted(c, q / 100)) for q in (50, 90, 99, 99.9)}, "max", int(np.nonzero(H)[0].max()))
