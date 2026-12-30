"""The player of about 2 seconds a move, and the other ways of using the two networks (the six of the tournament).

A way is a dictionary:  search: simulations of the deep network's search (0: none, 1: the deep network alone)
  games: None, "small" (whole games by the small network), "short" (`turns` turns by the small one, then the deep one judges),
         "deep" (whole games by the deep network)
  most: games in all, for all the candidates together
  weight: the search's chances count as so many games
Work is fixed, not time, so that several games can share the computer without changing the players.
"""
import ctypes as C
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("game", "sim", "ai", "nnue")]
import players as P
import veng

NET, SMALL = ROOT / "nets" / "net-small-clean-8h.pt", ROOT / "results" / "nnue" / "r-64x16.nnue"
CLOSE, BLOCK = 0.015, 648        # candidates: at most so far behind the favourite of the search; 648 = 18 decks of 36


class Engine:
    """The two networks on the card and the threads. deep_games: also what "deep" needs"""

    def __init__(self, threads=20, compiled=True, deep_games=True, short=True):
        import torch
        from fast import Fast, Values
        from match import load
        from recorded import Recorded
        from search import network
        torch.set_num_threads(1)
        assert P.lib.a_nnue(0, str(SMALL).encode(), 0)
        net = load(NET)
        fast = Fast(net, torch.bfloat16, compiled)
        self.evaluate = network(net)
        self.evaluate.recorded = Recorded(net, P.Mcts.MOST)              # the search doesn't wait for the card: no need to compile
        if deep_games: self.evaluate.large = Recorded(fast, P.Deep.MOST, sizes=())
        if short: self.values = Values(fast, 8192)
        P.NETWORKS.loaded["two"] = self.evaluate
        P.networks = lambda: ["two"]
        self.threads, self.pool = threads, ThreadPoolExecutor(threads)
        self.card = ThreadPoolExecutor(1)

    def choose(self, way, s, seed, playing=False):
        """Number of the play (None: no decision) and the chances of the four players. playing: only the play is wanted, so
        that everything which can't change it any more is left out"""
        plays = veng.legal_plays(s) if s.phase == veng.PLAY else []
        for k, p in enumerate(plays):
            if p.result.winner == s.player: return k, [float(q == s.player) for q in range(4)]
        if way["search"]: number, m = self.search(way, s, plays, playing)
        else: number, m = self.favourites(s, plays)
        if not way["games"]: return number[0], m[0].tolist()
        if len(number) == 1 and playing: return number[0], m[0].tolist()
        most = way["most"] // 3 if len(number) == 1 else way["most"]
        starts = [plays[k].result for k in number] if plays else [s]
        x = self.deep(starts, m, s.player, most, way["weight"], seed) if way["games"] == "deep" else self.small(starts, m, s.player, most, way, seed)
        best, chances = x
        return number[best], chances.tolist()

    def search(self, way, s, plays, playing=False):
        if way["search"] == 1:
            t = P.Alone(dict(net="two"), s, True); t.step()
            return [t.play], np.array([t.chances])
        t = P.Mcts(dict(net="two", threads=2, memory=600, limit=dict(type="sims", value=way["search"])), s, True)
        try:
            while not t.finished and t.simulations < way["search"]:
                t.step()
                if playing and not way["games"] and t.simulations > way["search"] // 10:       # nobody can catch up with the first play
                    n = sorted(P.lib.solo_play(t.x, k, (C.c_double * 4)()) for k in range(len(plays)))
                    if n[-1] - n[-2] > way["search"] - t.simulations: break
            t.settle(); t.look()
            if t.play is None or not way["games"]: return [t.play], np.array([t.chances])
            v, found = (C.c_double * 4)(), []
            for k in range(len(plays)):
                n = P.lib.solo_play(t.x, k, v)
                if k != t.play and n >= way["search"] // 100 and v[s.player] > t.chances[s.player] - CLOSE: found.append((-v[s.player], k, list(v)))
            found = sorted(found)[:2]
            return [t.play] + [k for _, k, _ in found], np.array([t.chances] + [x for _, _, x in found])
        finally: t.close()

    def favourites(self, s, plays):
        """The three plays the small network likes best"""
        if not plays: return [None], np.full((1, 4), 0.25)
        out, score = (C.c_int32 * 5)(), []
        for p in plays: P.lib.a_nnue_outputs(0, C.byref(p.result), s.player, out); score.append(out[0])
        k = np.argsort(-np.array(score), kind="stable")[:3]
        return k.tolist(), np.full((len(k), 4), 0.25)

    def small(self, starts, m, me, most, way, seed):
        stop, k, w = way["turns"] if way["games"] == "short" else 0, len(starts), way["weight"]
        # Blocks of games go through the threads, then the deep network; after each round, plays clearly behind are dropped
        active, n = list(range(k)), np.zeros(k)
        total, blocks, played, block = np.zeros((k, 4)), [[] for _ in range(k)], 0, 0
        while played < most:
            a, L = len(active), max(8, min(self.threads * 2, (most - played) // (len(active) * BLOCK)))
            st = (veng.State * a)(*[starts[c] for c in active])

            def run(i):
                z, who = np.empty((a, BLOCK), np.uint8), np.empty((a, BLOCK), np.uint8)
                obs = np.empty((a, BLOCK, 165), np.uint8) if stop else None
                P.lib.quick_run(st, a, 0, seed, i * BLOCK, BLOCK, stop, z.ctypes.data, obs.ctypes.data if stop else None, who.ctypes.data)
                x = np.zeros((a, 5), np.float32)
                for q in range(5): x[:, q] = (z == q).sum(1)
                x = x[:, :4] + x[:, 4:] / 4
                return (x, None) if not stop else (x, self.card.submit(self.judge, obs, who, z == 255))
            for x, later in self.pool.map(run, range(block, block + L)):
                if later: x = x + later.result()
                for j, c in enumerate(active): total[c] += x[j]; blocks[c].append(x[j, me] / BLOCK)
            block += L; n[active] += L * BLOCK; played += L * a * BLOCK
            value = (w * m + total) / (w + n)[:, None]
            best = max(active, key=lambda c: value[c, me])
            keep = [best]
            for c in active:
                if c == best: continue
                d = np.array(blocks[best]) - np.array(blocks[c])
                error = d.std(ddof=1) / len(d) ** 0.5 * n[c] / (w + n[c])
                if value[best, me] - value[c, me] < 3 * max(error, 1e-9): keep.append(c)
            if len(keep) == 1 and k > 1: break
            active = sorted(keep)
        return best, value[best]

    def judge(self, obs, who, going):
        """Sum of the chances the deep network gives, by real seat, for each start"""
        x = np.zeros((*who.shape, 4), np.float32)
        x[going] = self.values(obs[going])
        out = np.zeros((len(who), 4), np.float32)
        for q in range(4): out[:, q] = np.take_along_axis(x, ((q - who.astype(int)) % 4)[..., None], 2)[..., 0].sum(1)
        return out

    def deep(self, starts, m, me, most, weight, seed):
        """players.Deep without its search"""
        k = len(starts)
        x = P.Deep.__new__(P.Deep)
        x.q, x.seed, x.K, x.EQUAL = dict(net="two", threads=min(6, self.threads)), seed, weight, 10**9
        x.pool, x.sent, x.tree = ThreadPoolExecutor(x.q["threads"]), [], P.Thinker()
        x.s, x.number, x.m, x.active, x.best = type("S", (), dict(player=me)), list(range(k)), np.concatenate([m, np.zeros((k, 1))], 1), list(range(k)), 0
        before = np.zeros(k, np.int32)
        x.flock = P.lib.flock_new((veng.State * k)(*starts), before.ctypes.data, k, seed, most, 2 * x.MOST)
        x.share(2 * x.MOST, lambda a, b: P.lib.flock_begin(x.flock, a, b))
        x.batches, x.index = [P.batch(self.evaluate, x.MOST, "large") for _ in range(2)], np.zeros((2, x.MOST), np.int32)
        try:
            for which in (0, 1): x.send(which)
            rounds = 0
            while x.sent:
                x.receive(); rounds += 1
                if rounds % 20 == 0:
                    x.look()
                    out = np.zeros((k, 7)); P.lib.flock_result(x.flock, x.m.ctypes.data, out.ctypes.data)
                    if out[:, 6].sum() >= most or k > 1 and len(x.active) == 1: break
            x.look()
            return x.best, np.array(x.chances)
        finally: x.close()


# About 2 s on the whole computer. The numbers of steps 1 and 3 go here
WAYS = {
    "deep": dict(search=1, games=None),
    "search": dict(search=500_000, games=None),
    "small games": dict(search=0, games="small", most=160_000, weight=0),
    "search, small games": dict(search=100_000, games="small", most=120_000, weight=20_000),
    "search, deep games": dict(search=100_000, games="deep", most=15_000, weight=5_000),
    "search, short games": dict(search=100_000, games="short", turns=10, most=500_000, weight=20_000),
}

if __name__ == "__main__":
    import time
    rec = np.load("/mnt/wsl/ssd2/vengeance-nnue/games/s1-009.rec.npy", mmap_mode="r")
    E, r = Engine(int(sys.argv[1]) if len(sys.argv) > 1 else 20), np.random.default_rng(5)
    S = [veng.State.from_buffer_copy(rec["s"][i].tobytes()) for i in r.integers(0, len(rec), 12)]
    for name, way in WAYS.items():
        t, out = [], []
        for s in S:
            a = time.time(); out.append(E.choose(way, s, 7)); t.append(time.time() - a)
        print(f"{name:22} {np.mean(t):.2f} s a move, longest {max(t):.2f}; plays {[a for a, _ in out]}, chances of the first {np.round(out[0][1], 3)}", flush=True)
