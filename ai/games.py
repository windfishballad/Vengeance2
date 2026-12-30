"""Python access to games.cpp: thousands of games side by side. Recompiled when a source changes."""
import ctypes as C
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
NET = 255


def load():
    so, sim = HERE / "libai.so", HERE.parent / "sim"
    src = [HERE / "games.cpp"] + [sim / f for f in ("engine.cpp", "arena.cpp", "heuristics.hpp", "win_chance.hpp", "luck.hpp", "nnue.hpp")]
    if not so.exists() or so.stat().st_mtime < max(f.stat().st_mtime for f in src):
        subprocess.run([sys.executable, "-m", "ziglang", "c++", "-std=c++17", "-O3", "-march=native",
                        "-fno-sanitize=undefined", "-shared", "-fPIC", str(src[0]), "-o", f"{so}.{os.getpid()}"], check=True)
        Path(f"{so}.{os.getpid()}").replace(so)     # a program still running keeps its own version
    lib = C.CDLL(str(so))
    lib.a_name.restype = C.c_char_p
    p = C.c_void_p
    lib.g_encode.argtypes = [p, p]
    lib.g_encode_play.argtypes = [p, p, p]
    lib.g_encode_plays.argtypes = [p, p, C.c_int, p]
    lib.g_init.argtypes = [p, C.c_int, C.c_uint64, p]
    lib.g_step.argtypes = [p, p] + [C.c_int] * 4 + [p] * 10
    names = []
    while (n := lib.a_name(len(names))):
        names.append(n.decode())
    return lib, names


lib, HEURISTICS = load()
GAME, OBS, PLAYS = (lib.g_sizes(i) for i in range(3))


class Games:
    """seats: who plays each seat of each game, NET or the number of a heuristic. games: how many
    each slot plays before it stops (0: forever). After step(), see the attributes below."""

    def __init__(self, n, seed, seats=None, limit=0, games=0, threads=4):
        self.count, self.limit, self.games = n, limit, games
        self.buf = np.zeros(n * GAME + 64, np.uint8)
        self.ptr = self.buf.ctypes.data + (-self.buf.ctypes.data) % 64
        seats = np.full((n, 4), NET, np.uint8) if seats is None else np.ascontiguousarray(seats, np.uint8)
        self.after, self.obs = np.zeros((2, n, OBS), np.uint8)
        self.after_who, self.over, self.winner, self.who = np.zeros((4, n), np.uint8)
        self.turns = np.zeros((n, 2), np.int32)
        self.length, self.n = np.zeros((2, n), np.int32)
        self.plays = np.full((n, PLAYS, 6), 255, np.uint8)
        k = max(1, min(threads, n // 64))
        self.cuts = [(n * i // k, n * (i + 1) // k) for i in range(k)]
        self.pool = ThreadPoolExecutor(k) if k > 1 else None
        lib.g_init(self.ptr, n, seed, seats.ctypes.data)
        self.step(np.full(n, -1))

    def step(self, action):
        a = np.ascontiguousarray(action, np.int32)
        assert (a < np.maximum(self.n, 1)).all()
        out = [x.ctypes.data for x in (self.after, self.after_who, self.turns, self.over, self.winner,
                                       self.length, self.obs, self.who, self.n, self.plays)]
        run = lambda c: lib.g_step(self.ptr, a.ctypes.data, *c, self.limit, self.games, *out)
        list((self.pool.map if self.pool else map)(run, self.cuts))
