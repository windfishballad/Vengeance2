"""Which chances predict the results best: those of the search, or those of the games played after it (players.Deep)?

  python game/check_deep.py net-8h --positions 100 --games 600

Positions come from games between four players who search. After the play chosen by Deep, many games are played between such
players: their results are the truth. Compared with it: the search of 100,000 simulations, the same search going on for as long
as Deep takes in all, and the games. The error left by the finite number of games of the truth is taken off."""
import argparse
import ctypes as C
import json
import sys
import time

import numpy as np

import players as P
from table import ROOT, veng
sys.path.insert(0, str(ROOT / "ai"))
from games import GAME, NET, Games
from search import Search, step


def state(g, i): return veng.State.from_buffer_copy(C.string_at(int(g.ptr + GAME * i), C.sizeof(veng.State)))


def positions(evaluate, count, simulations, seed, threads):
    """One decision of each of `count` games, at a random moment"""
    r, g, out = np.random.default_rng(seed), Games(2 * count, seed, games=1, limit=3000, threads=threads), []
    s = Search(2 * count, evaluate, simulations, threads=threads)
    stop, k = r.integers(0, 160, 2 * count), 0
    while len(out) < count and (live := np.flatnonzero(g.n)).size:
        for i in live[stop[live] == k]:
            u = state(g, i)
            if all(p.result.phase != veng.OVER for p in veng.legal_plays(u)): out.append(u)
        step(g, live, s.run(g, live)[0].argmax(-1)); k += 1
    return out[:count]


def truth(evaluate, start, games, simulations, seed, threads):
    """How often each player wins from these positions, between two plays: (positions, 4)"""
    n = len(start) * games
    g, s, wins = Games(n, seed, games=1, limit=3000, threads=threads), Search(4096, evaluate, simulations, threads=threads), np.zeros((len(start), 4))
    for i in range(n): C.memmove(int(g.ptr + GAME * i), C.addressof(start[i // games]), C.sizeof(veng.State))
    def count(which):
        for i in which[g.over[which] > 0]: wins[i // games] += 0.25 if g.winner[i] == 4 else np.arange(4) == g.winner[i]
    g.step(np.full(n, -1)); count(np.arange(n))
    while (live := np.flatnonzero(g.n)).size:
        for i in range(0, len(live), 4096):
            some = live[i:i + 4096]; step(g, some, s.run(g, some)[0].argmax(-1)); count(some)
    assert (wins.sum(1) == games).all()
    return wins / games


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("net"); ap.add_argument("--positions", type=int, default=100); ap.add_argument("--games", type=int, default=600)
    ap.add_argument("--simulations", type=int, default=50, help="for the players of the truth"); ap.add_argument("--playouts", type=int, default=20_000)
    ap.add_argument("--threads", type=int, default=6); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--save", default=None)
    o = ap.parse_args()
    evaluate, clock = P.NETWORKS(o.net), time.time()
    P.Deep.CLOSE = -1                               # only the search's play
    starts, tree, longer, games, after, spent = positions(evaluate, o.positions, o.simulations, o.seed, o.threads), [], [], [], [], 0
    print(f"{len(starts)} positions, {time.time() - clock:.0f} s", flush=True)
    for s in starts:
        t, begun = P.Deep(dict(net=o.net, threads=o.threads), s, False), time.time()
        while not t.finished and t.games < o.playouts: t.step()
        took = time.time() - begun; spent += took
        x = np.zeros((1, 7)); P.lib.flock_result(t.flock, t.m.ctypes.data, x.ctypes.data)
        after.append(veng.legal_plays(s)[t.play].result.copy()); tree.append(t.m[0, :4]); games.append(x[0, :4]); t.close()
        # The search goes on for as long, from the position after the play
        m, begun = P.Mcts(dict(net=o.net, threads=o.threads, memory=4096, limit=dict(type="time", value=1)), after[-1], False), time.time()
        while time.time() - begun < took and not m.finished: m.step()
        longer.append(m.chances); m.close()
    print(f"{spent / len(starts):.1f} s for each position, {time.time() - clock:.0f} s", flush=True)
    real = truth(evaluate, after, o.games, o.simulations, o.seed + 1, o.threads)
    tree, longer, games = map(np.array, (tree, longer, games))
    noise = (real * (1 - real) / max(1, o.games - 1)).mean(1)
    error = {k: ((x - real) ** 2).mean(1) - noise for k, x in (("search", tree), ("longer search", longer), ("games", games))}
    for k, e in error.items(): print(f"{k:14} typical error {100 * max(0, e.mean())**0.5:.2f} points")
    for a in ("search", "longer search"):
        d = error[a] - error["games"]; print(f"games against {a}: squared error lower by {1e4 * d.mean():.2f} ± {1.96e4 * d.std() / len(d)**0.5:.2f} points²")
    # With n games, their error is b² + v / n; the best weight K n-independent when b = 0 is v / a²
    v, a, b = (games * (1 - games)).mean(), error["search"].mean(), error["games"].mean()
    print(f"best K about {v / max(1e-9, a - max(0, b)):.0f}   ({time.time() - clock:.0f} s in all)")
    if o.save: json.dump(dict(real=real.tolist(), search=tree.tolist(), longer=longer.tolist(), games=games.tolist(), args=vars(o)), open(o.save, "w"))
