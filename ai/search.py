"""MCTS with the network (search.cpp), and matches of the player who searches.

  python ai/search.py RUN/last.pt careful_slopes --simulations 100 --games 1000
  python ai/search.py RUN/last.pt net --simulations 100       against three copies of the network alone
"""
import argparse
import ctypes as C
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from games import HEURISTICS, NET, OBS, PLAYS, Games
from match import load


def library():
    so, sim = HERE / "libsearch.so", HERE.parent / "sim"
    src = [HERE / "search.cpp", HERE / "games.cpp"] + [sim / f for f in ("engine.cpp", "arena.cpp", "heuristics.hpp", "win_chance.hpp", "luck.hpp", "nnue.hpp")]
    if not so.exists() or so.stat().st_mtime < max(f.stat().st_mtime for f in src):
        subprocess.run([sys.executable, "-m", "ziglang", "c++", "-std=c++17", "-O3", "-march=native",
                        "-fno-sanitize=undefined", "-shared", "-fPIC", str(src[0]), "-o", f"{so}.{os.getpid()}"], check=True)
        Path(f"{so}.{os.getpid()}").replace(so)     # a program still running keeps its own version
    l, p, i, f = C.CDLL(str(so)), C.c_void_p, C.c_int, C.c_float
    l.s_step.argtypes = [p, p, i, p, i, i] + [p] * 10
    l.s_new.restype = p
    l.s_new.argtypes = [i]
    l.s_free.argtypes = [p]
    l.s_begin.argtypes = [p, p, p, i, i, i]
    l.s_begin_at.argtypes = [p, p, i]
    l.s_down.argtypes = [p, i, i, f, i, p, p, p]
    l.s_up.argtypes = [p, i, i, f, i, p, p, p]
    l.s_result.argtypes = [p, i, i, p, p]
    l.s_check.argtypes = [p, p, p]
    return l


lib = library()


def network(net, temperature=1.0):
    """obs, plays, n -> win chances from the player to move, probabilities of the plays.
    temperature > 1: softer probabilities, p^(1/temperature), so that the search looks beyond the favourite"""
    device = next(net.parameters()).device

    def evaluate(obs, plays, n, turns=None):
        """turns, if given, receives the expected turns left before the end, one player at a time"""
        decide = np.flatnonzero(n > 0)
        with torch.inference_mode(), torch.autocast(device.type, torch.bfloat16):
            u = net.trunk(torch.as_tensor(obs).to(device))
            v, g = net.value(u)
            v = v.exp()
            if turns is not None: turns[:] = net.turns(g).cpu().numpy()
            if not len(decide): return v.cpu().numpy(), None
            w = int(n.max())
            m = torch.as_tensor(n[decide]).to(device)
            p = net.policy(u[torch.as_tensor(decide).to(device)], torch.as_tensor(plays[decide, :w]).to(device), m)
            p = (p / temperature).softmax(-1)
        out = np.zeros((len(n), w), np.float32)
        out[decide] = p.float().cpu().numpy()
        return v.cpu().numpy(), out
    return evaluate


class Search:
    def __init__(self, size, evaluate, simulations=100, c=1.5, formula=2, threads=4, soften_root=1.0):
        """soften_root: the policy at the root only becomes p^(1/soften_root), on top of the temperature of evaluate"""
        self.soften_root = soften_root
        self.size, self.evaluate, self.simulations, self.c, self.formula = size, evaluate, simulations, c, formula
        self.trees = lib.s_new(size)
        self.obs, self.plays = np.zeros((size, OBS), np.uint8), np.zeros((size, PLAYS, 6), np.uint8)
        self.n, self.visits = np.zeros(size, np.int32), np.zeros((size, PLAYS), np.int32)
        self.value, self.policy = np.zeros((size, 4), np.float32), np.zeros((size, PLAYS), np.float32)
        self.threads, self.pool, self.evaluations = threads, ThreadPoolExecutor(threads), 0

    def __del__(self):
        if getattr(self, "trees", None): lib.s_free(self.trees)

    def share(self, k, f):
        t = min(self.threads, max(1, k // 32))
        list(self.pool.map(lambda i: f(k * i // t, k * (i + 1) // t), range(t)))

    def run(self, games, slots):
        """Searches the positions of these games. Returns the visits (slots, plays) and root values"""
        k, slots = len(slots), np.ascontiguousarray(slots, np.int32)
        self.share(k, lambda a, b: lib.s_begin(self.trees, games.ptr, slots.ctypes.data, a, b, self.simulations))
        return self.loop(k)

    def loop(self, k):
        d, root = lambda x: x.ctypes.data, True  # the first evaluation is that of the root
        while True:
            self.share(k, lambda a, b: lib.s_down(self.trees, a, b, self.c, self.formula, d(self.obs), d(self.n), d(self.plays)))
            on = np.flatnonzero(self.n[:k] >= 0)
            if not len(on): break
            self.evaluations += len(on)
            v, p = self.evaluate(self.obs[on], self.plays[on], self.n[on])
            self.value[on] = v
            if root and p is not None and self.soften_root != 1:
                p = p ** (1 / self.soften_root)
                p /= np.maximum(p.sum(-1, keepdims=True), 1e-9)
            root = False
            if p is not None: self.policy[on, :p.shape[1]] = p
            self.share(k, lambda a, b: lib.s_up(self.trees, a, b, self.c, self.formula, d(self.n), d(self.value), d(self.policy)))
        self.share(k, lambda a, b: lib.s_result(self.trees, a, b, d(self.visits), d(self.value)))
        return self.visits[:k], self.value[:k]


def step(g, which, action):
    """Plays in these games only"""
    which, a = np.ascontiguousarray(which, np.int32), np.full(g.count, -1, np.int32)
    a[which] = action
    out = [x.ctypes.data for x in (g.after, g.after_who, g.turns, g.over, g.winner, g.length, g.obs, g.who, g.n, g.plays)]
    lib.s_step(g.ptr, which.ctypes.data, len(which), a.ctypes.data, g.limit, g.games, *out)


def play_match(net, opponent, games, seed=1, limit=3000, threads=4, temperature=1.0, root_temperature=None, **options):
    """One player who searches against three heuristics, or three copies of the network alone"""
    direct = opponent == "net"
    seats = np.full((games, 4), NET if direct else HEURISTICS.index(opponent), np.uint8)
    me = np.arange(games) % 4
    seats[np.arange(games), me] = NET
    g, evaluate = Games(games, seed, seats, limit=limit, games=1, threads=threads), network(net, temperature)
    s = Search(games, evaluate, threads=threads, soften_root=(root_temperature or temperature) / temperature, **options)
    score, length, searched, changed = np.zeros(games), np.zeros(games), 0, 0
    while (live := np.flatnonzero(g.n)).size:
        mine = g.who[live] == me[live]
        # The others play until every game waits for the player who searches: larger batches
        which = live if mine.all() else live[~mine]
        action = evaluate(g.obs[which], g.plays[which], g.n[which])[1].argmax(-1)
        if mine.all():
            best = s.run(g, which)[0].argmax(-1)
            changed += (best != action).sum(); searched += len(which)
            action = best
        step(g, which, action)
        for i in which[g.over[which] > 0]:
            score[i] = 0.25 if g.winner[i] == 4 else g.winner[i] == me[i]
            length[i] = g.length[i]
    return score.mean(), 1.96 * score.std() / games ** 0.5, length.mean(), changed / max(1, searched), s.evaluations


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("net")
    ap.add_argument("opponents", nargs="+")
    ap.add_argument("--games", type=int, default=1000)
    ap.add_argument("--simulations", type=int, default=100)
    ap.add_argument("--c", type=float, default=1.5)
    ap.add_argument("--temperature", type=float, default=1.0, help="softens the policy inside the search")
    ap.add_argument("--root-temperature", type=float, help="the same at the root only (default: --temperature)")
    ap.add_argument("--formula", type=int, default=2, choices=(1, 2))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--threads", type=int, default=4)
    o = ap.parse_args()
    torch.set_num_threads(2)
    net = load(o.net)
    for h in o.opponents:
        t = time.time()
        w, e, l, ch, ev = play_match(net, h, o.games, o.seed, simulations=o.simulations, c=o.c, formula=o.formula, temperature=o.temperature, root_temperature=o.root_temperature, threads=o.threads)
        print(f"1 search ({o.simulations}, c {o.c}, temperature {o.temperature}, at the root {o.root_temperature or o.temperature}, formula {o.formula}) against 3 {h}: {100 * w:.1f}% ± {100 * e:.1f}   "
              f"{l:.0f} throws each, {100 * ch:.0f}% of plays changed, {ev / (time.time() - t):,.0f} evaluations/s, {time.time() - t:.0f} s", flush=True)
