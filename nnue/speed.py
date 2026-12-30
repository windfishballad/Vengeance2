"""Whole games a second from the start, everybody played by the same:  python nnue/speed.py --threads 8 @runs/q64.nnue careful_slopes"""
import argparse
import ctypes as C
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import arena

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("players", nargs="+")
ap.add_argument("--threads", type=int, default=1)
ap.add_argument("--seconds", type=float, default=3)
ap.add_argument("--rounds", type=int, default=3, help="the players take turns; the best round counts")
o = ap.parse_args()
lib, names = arena.load()
lib.a_speed.argtypes, lib.a_speed.restype = [C.c_int, C.c_uint64, C.c_int], C.c_int64
best = {}
for r in range(o.rounds):
    for name in o.players:
        h, start = arena.parse(name, names).heuristic, time.time()

        def run(k):
            n = turns = 0
            while time.time() - start < o.seconds:
                turns += lib.a_speed(h, 1000 * r + k, 72)
                n += 72
            return n, turns, time.time() - start
        with ThreadPoolExecutor(o.threads) as pool:
            x = list(pool.map(run, range(o.threads)))
        speed = sum(n / t for n, _, t in x)
        best[name] = max(best.get(name, (0, 0)), (speed, sum(t for _, t, _ in x) / sum(n for n, _, _ in x)))
for name, (speed, turns) in best.items():
    print(f"{name:32} {speed:8,.0f} games/s on {o.threads} threads, {turns:.0f} turns each", flush=True)
