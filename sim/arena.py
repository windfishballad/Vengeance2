"""Tests the heuristics of heuristics.hpp. The code is recompiled when it has changed.

  python sim/arena.py careful runner            careful against three runners
  python sim/arena.py mc20:careful careful      Monte Carlo: 20 simulated games for each of the
                                                5 plays careful likes best, all played by careful, against three careful
  python sim/arena.py all                       every heuristic against every other
  python sim/arena.py careful runner --two      two careful against two runners
  python sim/arena.py mc1000x2:careful careful  the same with 1000 games for each of the best 2 plays
  python sim/arena.py mc1000b10,1,15,0:careful careful
      at most 1000 games for each of the best 2 plays, n points apart: takes the second as soon
      as it has won 10 + 1 n games more, keeps the first as soon as it has won 15 - 0 n more
  python sim/arena.py mc1000x3b10,1,15,0:careful careful
      the same, then the winner of the two against the third
  python sim/arena.py mc100:@runs/a.nnue careful
      @file: a small network (nnue/README.md) instead of a heuristic; %file: the same, ranked by its winning chance
Options: --games 4000  --seed 1  --limit 5000 (throws per game)  --seconds 50
"""
import argparse
import ctypes as C
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent


class Player(C.Structure):
    _fields_ = [("heuristic", C.c_int32), ("rollouts", C.c_int32), ("candidates", C.c_int32),
                ("barriers", C.c_int32), ("a0", C.c_double), ("a1", C.c_double), ("b0", C.c_double), ("b1", C.c_double)]


LIB, NETS = None, []


def load():
    global LIB
    so = HERE / "libarena.so"
    src = [HERE / f for f in ("engine.cpp", "arena.cpp", "heuristics.hpp", "win_chance.hpp", "luck.hpp", "nnue.hpp")]
    if not so.exists() or so.stat().st_mtime < max(f.stat().st_mtime for f in src):
        r = subprocess.run([sys.executable, "-m", "ziglang", "c++", "-std=c++17", "-O3", "-march=native",
                            "-fno-sanitize=undefined", "-shared", "-fPIC", str(HERE / "arena.cpp"), "-o", f"{so}.{os.getpid()}"])
        if r.returncode:
            sys.exit("heuristics.hpp does not compile: see the first error above")
        Path(f"{so}.{os.getpid()}").replace(so)     # a program still running keeps its own version
    lib = LIB = C.CDLL(str(so))
    lib.a_name.restype = C.c_char_p
    lib.a_match.argtypes = [Player, Player, C.c_int, C.c_uint64, C.c_int, C.c_int,
                            C.POINTER(C.c_double), C.POINTER(C.c_int64)]
    lib.a_risk.restype = lib.a_exposed_shots.restype = lib.a_score.restype = lib.a_stuck.restype = C.c_double
    names = []
    while (n := lib.a_name(len(names))):
        names.append(n.decode())
    return lib, names


def parse(text, names):
    x = r"(\d+(?:\.\d+)?)"
    if net := re.fullmatch(r"((?:mc[^:@%]*:)?)([@%].+)", text):
        if net[2] not in NETS:
            NETS.append(net[2])
            if len(NETS) > 8 or not LIB.a_nnue(len(NETS) - 1, net[2][1:].encode(), net[2][0] == "%"):
                sys.exit(f"cannot load the network {net[2][1:]}")
        text = f"{net[1]}nnue{NETS.index(net[2])}"
    m = re.fullmatch(rf"(?:mc([1-9]\d*)(?:x([1-9]\d*))?(?:b{x},{x},{x},{x})?:)?(\w+)", text)
    if not m or m[7] not in names:
        sys.exit(f"unknown player '{text}'. Heuristics: {', '.join(names)}; or mc20:<heuristic>, "
                 "mc20x2:<heuristic>, mc1000b10,1,15,0:<heuristic>, mc1000x3b10,1,15,0:<heuristic>")
    return Player(names.index(m[7]), int(m[1] or 0), int(m[2] or (2 if m[3] else 5)), m[3] is not None,
                  *(float(m[k] or 0) for k in (3, 4, 5, 6)))


def match(lib, a, b, games=4000, seed=1, limit=5000, seconds=50, threads=None, side=1):
    """Share of games won by `side` players a against 4 - side players b, 95% margin, details."""
    threads = threads or max(1, (os.cpu_count() or 2) // 2)
    size = 6 if side == 2 else 4
    groups = max(2, games // size)
    start = time.time()
    lib.a_spent(spent := (C.c_int64 * 4)())     # from zero

    def one(g):
        if time.time() - start > seconds and g >= threads:
            return None
        won, thr = C.c_double(), C.c_int64()
        stopped = lib.a_match(a, b, side, seed * 1_000_003 + g, limit, 1000, C.byref(won), C.byref(thr))
        return won.value / size, stopped, thr.value

    with ThreadPoolExecutor(threads) as ex:
        rs = [r for r in ex.map(one, range(groups)) if r]
    lib.a_spent(spent)
    n = len(rs)
    x = [r[0] for r in rs]
    m = sum(x) / n
    # The games of a group share their seed: the group is the independent unit.
    se = (sum((v - m) ** 2 for v in x) / (n - 1) / n) ** 0.5
    return dict(win=m, margin=1.96 * se, games=size * n, even=side / 4, side=side, stopped=sum(r[1] for r in rs),
                throws=sum(r[2] for r in rs) / (size * n), seconds=time.time() - start,
                ms=[spent[i] / 1e6 / spent[2 + i] if spent[2 + i] else 0 for i in (0, 1)])     # Monte Carlo, per choice


def report(a, b, r):
    verdict = ("stronger" if r["win"] - r["margin"] > r["even"] else
               "weaker" if r["win"] + r["margin"] < r["even"] else "no clear difference")
    print(f"{r['side']} {a:>16} against {4-r['side']} {b:<16} {100*r['win']:5.1f}% ± {100*r['margin']:.1f}  {verdict:<20}"
          f" {r['games']} games, {r['throws']:.0f} throws each, {r['stopped']} stopped, {r['seconds']:.0f} s"
          + (f", {r['ms'][0]:.2f} and {r['ms'][1]:.2f} ms a choice" if any(r["ms"]) else ""), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("players", nargs="+")
    ap.add_argument("--games", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--limit", type=int, default=5000)
    ap.add_argument("--seconds", type=float, default=50)
    ap.add_argument("--threads", type=int, default=None)
    ap.add_argument("--two", action="store_true", help="two against two")
    o = ap.parse_args()
    side = 2 if o.two else 1
    lib, names = load()
    if o.players == ["all"]:
        pairs = [(a, b) for a in names for b in names if a != b and "nnue" not in a + b]
    elif len(o.players) == 2:
        pairs = [tuple(o.players)]
    else:
        ap.error("give two players, or 'all'")
    print(f"Equal strength is {25 * side}%.")
    for a, b in pairs:
        report(a, b, match(lib, parse(a, names), parse(b, names), o.games, o.seed, o.limit, o.seconds / len(pairs), side=side, threads=o.threads))
