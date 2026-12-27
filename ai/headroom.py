"""How much can the choices of a network still be improved? Monte Carlo with the network itself.

  python ai/headroom.py runs/net-1h.pt --minutes 30

In decisions taken from its own games, plays `--rollouts` games after each of its favourite plays,
the network playing the four seats, chooses the play which wins most, and measures its gain on as
many other games. Results decide, never the network's own win chances. The same test as
sim/top_moves.py, where careful_slopes gives 0.44 points of win rate per decision with 3 plays.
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
from games import GAME, Games
from match import load


def library():
    so, sim = HERE / "libheadroom.so", HERE.parent / "sim"
    src = [HERE / "headroom.cpp", HERE / "games.cpp"] + [sim / f for f in ("engine.cpp", "arena.cpp", "heuristics.hpp", "win_chance.hpp", "luck.hpp")]
    if not so.exists() or so.stat().st_mtime < max(f.stat().st_mtime for f in src):
        subprocess.run([sys.executable, "-m", "ziglang", "c++", "-std=c++17", "-O3", "-march=native",
                        "-fno-sanitize=undefined", "-shared", "-fPIC", str(src[0]), "-o", f"{so}.{os.getpid()}"], check=True)
        Path(f"{so}.{os.getpid()}").replace(so)     # a program still running keeps its own version
    l, p, i = C.CDLL(str(so)), C.c_void_p, C.c_int
    l.h_start.argtypes = [p] * 6 + [i] * 3 + [p] * 11
    return l


def evaluate(net, g, on):
    """log-probabilities of the plays, and the win chance of the player who decides"""
    device = next(net.parameters()).device
    n, w = g.n[on], int(g.n[on].max())
    t = lambda x: torch.as_tensor(x).to(device)
    with torch.inference_mode(), torch.autocast(device.type, torch.bfloat16):
        u = net.trunk(t(g.obs[on]))
        return net.policy(u, t(g.plays[on, :w]), t(n)), net.value(u)[0][:, 0].exp()


def decisions(net, count, seed, every=40, threads=4):
    """One decision out of `every` in games of the network against itself, as in sim/top_moves.py"""
    g, r = Games(count, seed, limit=3000, threads=threads), np.random.default_rng(seed)
    store = np.zeros(count * GAME + 64, np.uint8)
    at = -store.ctypes.data % 64
    store = store[at:at + count * GAME]
    source = np.ctypeslib.as_array(C.cast(g.ptr, C.POINTER(C.c_uint8)), (count * GAME,))
    who, n, value = np.zeros(count, np.uint8), np.zeros(count, np.int32), np.zeros(count)
    top, prob = np.zeros((count, 3), np.int32), np.zeros((count, 3))
    todo = np.ones(count, bool)
    while todo.any():
        p, v = evaluate(net, g, np.arange(count))
        action = p.argmax(-1).cpu().numpy()
        take = np.flatnonzero(todo & (r.random(count) < 1 / every))
        if len(take):
            q = torch.nn.functional.pad(p.exp(), (0, 3)).float().topk(3)
            top[take], prob[take] = q.indices.cpu().numpy()[take], q.values.cpu().numpy()[take]
            who[take], n[take], value[take] = g.who[take], g.n[take], v.float().cpu().numpy()[take]
            for i in take: store[i * GAME:(i + 1) * GAME] = source[i * GAME:(i + 1) * GAME]
            todo[take] = False
        g.step(action)
    return store, who, n, value, top, prob


def simulate(net, store, who, n, top, rollouts, seconds, seed=1, slots=32768, threads=4, limit=3000):
    """wins[d, play, half]: games won by the player who decides, in 2 x rollouts games per play.
    Stops starting new decisions after `seconds`; returns those which are complete"""
    lib, end = library(), time.time() + seconds
    g = Games(slots, seed, limit=limit, games=1, threads=threads)
    none, job = np.full(slots, -1, np.int32), np.full(slots, -1, np.int64)
    out = [x.ctypes.data for x in (g.after, g.after_who, g.turns, g.over, g.winner, g.length, g.obs, g.who, g.n, g.plays)]
    pool = ThreadPoolExecutor(threads)
    count, each = len(who), 6 * rollouts
    wins, base = np.zeros((count, 3, 2)), np.random.default_rng(seed).integers(0, 2**63, count, dtype=np.uint64)
    free, following, last, stopped = np.arange(slots), 0, count * each, 0

    def start(k):
        nonlocal following
        jobs = np.arange(following, min(last, following + 2 * k + each))
        jobs = jobs[jobs // (2 * rollouts) % 3 < n[jobs // each]][:k]     # fewer than 3 legal plays
        following = int(jobs[-1]) + 1 if len(jobs) == k else last
        return jobs

    while True:
        # Games which start may end at once: they are replaced too
        while len(free):
            if following and last == count * each and time.time() > end: last = -(-following // each) * each
            jobs = start(len(free))
            idle, free = free[len(jobs):], free[:len(jobs)]
            job[idle], g.n[idle] = -1, 0
            if not len(jobs): break
            d, c, k = jobs // each, jobs // (2 * rollouts) % 3, jobs % (2 * rollouts)
            slot, frm, play = free.astype(np.int32), d.astype(np.int32), top[d, c].astype(np.int32)
            luck = base[d] + k.astype(np.uint64) * np.uint64(0xA0761D6478BD642F)   # the same for the 3 plays
            job[free] = jobs
            cut = [len(jobs) * i // threads for i in range(threads + 1)]
            list(pool.map(lambda i: lib.h_start(g.ptr, slot.ctypes.data, store.ctypes.data, frm.ctypes.data, play.ctypes.data,
                 luck.ctypes.data, cut[i], cut[i + 1], g.limit, none.ctypes.data, *out), range(threads)))
            free = score(g, job, free[g.over[free] > 0], who, wins, rollouts)
        on = np.flatnonzero(job >= 0)
        if not len(on): break
        action = none.copy()
        action[on] = evaluate(net, g, on)[0].argmax(-1).cpu().numpy()
        g.step(action)
        done = on[g.over[on] > 0]
        stopped += (g.over[done] == 2).sum()
        free = score(g, job, done, who, wins, rollouts)
        # Slots without a job stay idle: nothing is left to start
    return wins[:last // each], stopped


def score(g, job, done, who, wins, rollouts):
    j = job[done]
    d = j // (6 * rollouts)
    won = np.where(g.winner[done] == 4, 0.25, g.winner[done] == who[d])
    np.add.at(wins, (d, j // (2 * rollouts) % 3, j % (2 * rollouts) // rollouts), won)
    return done


def report(n, value, prob, wins, rollouts):
    w = 100 * wins / rollouts
    w[np.arange(3) >= n[:, None]] = -np.inf
    rows, sq = np.arange(len(n)), lambda x: f"{x.mean():7.3f} ± {1.96 * x.std() / len(x) ** 0.5:.3f}"
    def gain(m):   # each half chooses for the other
        return sum(w[rows, w[:, :m, h].argmax(1), 1 - h] - w[:, 0, 1 - h] for h in (0, 1)) / 2
    print(f"{len(n)} decisions, {n.mean():.1f} plays on average. Gain per decision, in points of win rate:")
    print(f"  best of 2 plays  {sq(gain(2))}\n  best of 3 plays  {sq(gain(3))}")
    for name, k in (("over 99%", prob[:, 0] > 0.99), ("90 to 99%", (prob[:, 0] > 0.9) & (prob[:, 0] <= 0.99)), ("under 90%", prob[:, 0] <= 0.9)):
        if k.sum() > 1: print(f"  favourite {name:9}  {sq(gain(3)[k])}   ({100 * k.mean():.0f}% of decisions)")
    real = w[:, 0].mean(1) / 100
    luck = real * (1 - real) / (2 * rollouts)
    e = value - real
    print(f"Win chance given by the network - real: {100 * e.mean():.2f} points on average, "
          f"typical error {100 * max(0, (e ** 2 - luck).mean()) ** 0.5:.1f} points", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("net")
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--decisions", type=int, default=8000, help="at most")
    ap.add_argument("--rollouts", type=int, default=1000)
    ap.add_argument("--slots", type=int, default=32768)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--seed", type=int, default=1)
    o = ap.parse_args()
    torch.set_num_threads(2)
    net, t = load(o.net), time.time()
    store, who, n, value, top, prob = decisions(net, o.decisions, o.seed, threads=o.threads)
    print(f"{len(n)} decisions collected in {time.time() - t:.0f} s", flush=True)
    t = time.time()
    wins, stopped = simulate(net, store, who, n, top, o.rollouts, 60 * o.minutes, o.seed, o.slots, o.threads)
    k = len(wins)
    print(f"{np.minimum(n[:k], 3).sum() * 2 * o.rollouts:,} games in {time.time() - t:.0f} s, {stopped} stopped at the limit")
    f = HERE.parent / "runs" / time.strftime("headroom-%Y%m%d-%H%M%S.npz")
    np.savez(f, n=n[:k], value=value[:k], prob=prob[:k], top=top[:k], who=who[:k], wins=wins, rollouts=o.rollouts)
    print("saved", f)
    report(n[:k], value[:k], prob[:k], wins, o.rollouts)
