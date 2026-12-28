"""The AIs: hand-made players, Monte Carlo, the networks alone or with search; and the analyst, who
thinks about the position on the table all the time.

An AI is described by a dictionary, as the page sends it:
  {"kind": "human"}      {"kind": "analysis"}: the play the analyst prefers
  {"kind": "heuristic", "heuristic": "naive2"}
  {"kind": "net", "net": "net-6h"}
  {"kind": "mcts", "net": "net-6h", "limit": {"type": "time", "value": 2}, "threads": 2, "memory": 1024}
  {"kind": "deep", "net": "net-6h", "threads": 2}: a search picks the play, then the network plays whole games after it. Analysis only
  {"kind": "mc", "heuristic": "careful_slopes", "limit": {"type": "sims", "value": 3000}, "threads": 4}
limit: seconds or simulations for one decision. memory: in MB, for the search tree.
"""
import ctypes as C
import os
import random
import sys
import threading
import time
import traceback
import zlib
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from table import HEURISTICS, ROOT, Refused, as_dict, complete, lib, shown
import arena
import veng

CPUS = os.cpu_count() or 4
CANDIDATES = 3       # plays compared by Monte Carlo


def memory_mb():
    return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 2**20


def networks():
    """runs/net-*.pt, the newest first"""
    return [f.stem for f in sorted((ROOT / "runs").glob("net-*.pt"), key=lambda f: -f.stat().st_mtime)]


# What the menus of the page offer; the others can still be played by their names
SHOWN_NETWORKS = ["net-8h"]
SHOWN_HEURISTICS = ["brother_tour2", "brother_tour", "brother_v4", "brother_v3", "brother_v2", "brother_v1", "careful_tree", "human_tree_aggressive", "human_tree_vanilla", "human_tree_very_aggressive"]


def catalogue():
    nets = networks()
    return dict(networks=[n for n in SHOWN_NETWORKS if n in nets] or nets, heuristics=[h for h in SHOWN_HEURISTICS if h in HEURISTICS], threads=CPUS, memory=memory_mb() // 2)


def described(q, analysis=False):
    """Checks what the page sends and fills what is missing"""
    kind = q.get("kind")
    if kind not in (("off", "net", "mcts", "deep", "mc") if analysis else ("human", "analysis", "heuristic", "net", "mcts", "mc")): raise Refused("unknown player")
    out = dict(kind=kind)
    if kind in ("net", "mcts", "deep"):
        if q.get("net") not in networks(): raise Refused("this network is not in the runs folder")
        out["net"] = q["net"]
    if kind == "deep": out["threads"] = min(CPUS, max(1, int(q.get("threads", 4))))
    if kind in ("heuristic", "mc"):
        if q.get("heuristic") not in HEURISTICS: raise Refused("unknown hand-made player")
        out["heuristic"] = q["heuristic"]
    if kind in ("mcts", "mc"):
        l = q.get("limit") or dict(type="time", value=2)
        if l.get("type") not in ("time", "sims"): raise Refused("unknown limit")
        low, high = (0.1, 3600) if l["type"] == "time" else (1, 10**9)
        out["limit"] = dict(type=l["type"], value=min(high, max(low, float(l["value"]))))
        out["threads"] = min(CPUS, max(1, int(q.get("threads", 2))))
        out["memory"] = min(memory_mb() // 2, max(16, int(q.get("memory", 1024))))
    return out


class Networks:
    def __init__(self): self.loaded, self.lock = {}, threading.Lock()

    def __call__(self, name):
        """evaluate(obs, plays, n) -> win chances from the player to move, probabilities of the plays"""
        with self.lock:
            if name not in self.loaded:
                if name not in networks(): raise Refused("this network is not in the runs folder")
                if str(ROOT / "ai") not in sys.path: sys.path.insert(0, str(ROOT / "ai"))
                import torch
                from match import load
                from search import network
                torch.set_num_threads(2)
                net = load(ROOT / "runs" / f"{name}.pt", "cuda" if torch.cuda.is_available() else "cpu")
                self.loaded[name] = network(net)
                if torch.cuda.is_available():
                    from recorded import Recorded
                    self.loaded[name].recorded = Recorded(net, Mcts.MOST)
                    self.loaded[name].large = Recorded(net, Deep.MOST, sizes=())
            return self.loaded[name]


NETWORKS = Networks()


class Batch:
    """Positions for the network, computed at once by evaluate: without a graphics card, and for the tests"""

    def __init__(self, evaluate, most):
        from games import OBS, PLAYS
        self.evaluate, self.shape = evaluate, (PLAYS, 6)
        self.obs, self.n = np.zeros((most, OBS), np.uint8), np.zeros(most, np.int32)
        self.plays, self.row = np.zeros((most * PLAYS, 6), np.uint8), np.zeros(most * PLAYS, np.int32)

    def start(self, k, plays):
        n, row = self.n[:k], self.row[:plays]
        col = np.arange(plays) - (np.cumsum(n) - n)[row]
        table = np.zeros((k, *self.shape), np.uint8); table[row, col] = self.plays[:plays]
        turns = np.zeros(k, np.float32)
        v, p = self.evaluate(self.obs[:k], table, n, turns)
        self.answer = np.ascontiguousarray(v, np.float32), np.ascontiguousarray(p[row, col] if plays else [], np.float32), turns

    def wait(self): return self.answer


def batch(evaluate, most, which="recorded"):
    recorded = getattr(evaluate, which, None)
    return recorded.batch() if recorded else Batch(evaluate, most)


# A thinker works on one position: step() for a few hundredths of a second, until `finished`.
# left: expected turns before the end of the game, one player at a time; None if unknown.
# chances: of the four players; play: number of the play it prefers, None if there is no decision.
class Thinker:
    simulations, games, memory, margin, finished, stopped = 0, 0, 0, None, False, None
    chances, play, left = [0.25] * 4, None, None

    def close(self): pass


class Alone(Thinker):
    """The network, without any search"""

    def __init__(self, q, s, playing): self.q, self.s = q, s.copy()

    def step(self):
        b, d = Batch(NETWORKS(self.q["net"]), 1), lambda a: a.ctypes.data
        x = lib.solo_new(self.s, 1e6, 1.5)
        try:
            if lib.solo_down(x, 0, 1) == 1:
                lib.solo_encode(x, 0, 0, 1, d(b.obs), d(b.n), d(b.plays), d(b.row))
                b.start(1, lib.solo_plays(x, 0))
                v, p, turns = b.wait()
                self.left = float(turns[0])
                self.chances = [float(v[0][(k - self.s.player) % 4]) for k in range(4)]
                if len(p): self.play = int(p.argmax())
            else: self.chances, _, _, self.play = tree_result(x)     # a play wins at once
        finally: lib.solo_free(x)
        self.finished = True


def tree_result(x):
    v, n, m = (C.c_double * 4)(), C.c_int64(), C.c_double()
    k = lib.solo_result(x, v, C.byref(n), C.byref(m))
    return list(v), n.value, m.value, None if k < 0 else k


class Mcts(Thinker):
    MOST = 1024     # positions sent to the network together

    def __init__(self, q, s, playing):
        # The policy at the root is p^(1/10): the search looks at more plays there. This doesn't spoil the
        # chances shown, which are those after the best play and not the average over all of them
        self.q, self.soften, self.first, self.playing = q, 10, True, playing
        self.x = lib.solo_new(s, q["memory"] * 2.0**20, 1.5)
        self.pool = ThreadPoolExecutor(q["threads"])
        self.batches, self.free, self.sent, self.over = None, [0, 1], [], False    # sent: the oldest first

    def send(self):
        """Prepares a batch and gives it to the network, without waiting for the answer. False: nothing to send"""
        about = self.simulations + sum(k for _, k in self.sent)
        # Small batches at first, a large one would spread over plays not worth it. Both batches together: 1/12 of the tree
        most = min(self.MOST, 1 + about // 24)
        if self.q["limit"]["type"] == "sims" and self.playing: most = min(most, int(np.ceil(self.q["limit"]["value"])) - about)
        if self.over or most < 1: return False
        which, d = self.free[-1], lambda a: a.ctypes.data
        k = lib.solo_down(self.x, which, most)
        if k < 0: self.over, self.stopped = True, "memory" if k == -2 else None
        if k <= 0: return False
        b, t = self.batches[which], min(self.q["threads"], 1 + k // 16)
        list(self.pool.map(lambda i: lib.solo_encode(self.x, which, k * i // t, k * (i + 1) // t, d(b.obs), d(b.n), d(b.plays), d(b.row)), range(t)))
        b.start(k, lib.solo_plays(self.x, which))
        self.sent.append((self.free.pop(), k))
        return True

    def receive(self):
        """Waits for the oldest batch and puts it in the tree"""
        which, k = self.sent.pop(0)
        v, p, turns = self.batches[which].wait()
        if self.first and self.soften != 1 and len(p):
            p = p ** (1 / self.soften); p /= p.sum()        # the root is alone in the first batch
        self.first, d = False, lambda a: a.ctypes.data
        lib.solo_up(self.x, which, d(v), d(p), d(turns))
        self.free.append(which)
        self.look()

    def look(self):
        self.chances, self.simulations, self.memory, self.play = tree_result(self.x)
        self.left = lib.solo_left(self.x)

    def step(self):
        if self.batches is None: self.batches = [batch(NETWORKS(self.q["net"]), self.MOST) for _ in range(2)]
        end = time.time() + 0.04
        while time.time() < end and not self.finished:
            while self.free and self.send(): pass
            if self.sent: self.receive()
            else:
                self.look(); self.finished = self.over
                if not self.over and self.q["limit"]["type"] == "sims" and self.playing and self.simulations >= self.q["limit"]["value"]: break

    def settle(self):
        """Waits for all the answers: the tree then has no position in suspense"""
        while self.sent: self.receive()

    def close(self):
        for which, _ in self.sent: self.batches[which].wait()
        self.sent = []
        self.pool.shutdown()
        if self.x: lib.solo_free(self.x); self.x = None


class Deep(Thinker):
    """A search of SEARCH simulations picks the play. Then the network plays whole games from the position after it, the
    four seats drawing their plays from its probabilities, and the chances shown go from the search's to the results:
        (K x the search's chances + sum over the games) / (K + games)
    When other plays are nearly as good, they are played too, with the same luck. The search's play is only given up for one
    clearly better; those clearly behind are dropped, and after EQUAL games the others count as equal"""
    SEARCH, MOST, K, GAMES, CLOSE, EQUAL = 100_000, 4096, 500, 200_000, 0.01, 20_000

    def __init__(self, q, s, playing):
        self.q, self.s, self.seed = q, s.copy(), random.getrandbits(63)
        self.tree = Mcts(dict(q, limit=dict(type="sims", value=self.SEARCH), memory=256), s, True)
        self.pool, self.flock, self.sent = ThreadPoolExecutor(q["threads"]), None, []

    def step(self):
        end = time.time() + 0.04
        if not self.flock:
            t = self.tree
            t.step()
            self.chances, self.left, self.simulations, self.memory, self.play = t.chances, t.left, t.simulations, t.memory, t.play
            if t.finished and t.stopped is None: self.finished = True       # a win at once
            elif t.finished or t.simulations >= self.SEARCH: t.settle(); self.begin()
            return
        while True:
            self.receive()
            if time.time() > end or not self.sent: break
        self.look()

    def begin(self):
        """The plays to compare, and their games"""
        t, v = self.tree, (C.c_double * 4)()
        t.look()
        after, self.number, m = [self.s], [None], [[*t.chances, t.left]]
        if t.play is not None:
            plays, mine, found = veng.legal_plays(self.s), t.chances[self.s.player], []
            for k in range(len(plays)):
                n = lib.solo_play(t.x, k, v)
                if k != t.play and n >= self.SEARCH // 100 and v[self.s.player] > mine - self.CLOSE: found.append((-v[self.s.player], k, [*v, t.left]))
            found = sorted(found)[:2]
            self.number = [t.play] + [k for _, k, _ in found]; m += [x for _, _, x in found]
            after = [plays[k].result for k in self.number]
        self.m, self.active, self.best = np.array(m), list(range(len(after))), 0
        # The search counts the turns from the position on the table, the one going on included
        turns = lambda s: int(s.phase in (veng.SHOT, veng.THROW1)) if t.play is None else 1 + lost(s, self.s.player)
        before = np.array([turns(s) for s in after], np.int32)
        self.flock = lib.flock_new((veng.State * len(after))(*after), before.ctypes.data, len(after), self.seed, self.GAMES, 2 * self.MOST)
        self.share(2 * self.MOST, lambda a, b: lib.flock_begin(self.flock, a, b))
        self.batches = [batch(NETWORKS(self.q["net"]), self.MOST, "large") for _ in range(2)]
        self.index = np.zeros((2, self.MOST), np.int32)
        for which in (0, 1): self.send(which)
        self.look()

    def share(self, k, f):
        t = min(self.q["threads"], 1 + k // 64)
        list(self.pool.map(lambda i: f(k * i // t, k * (i + 1) // t), range(t)))

    def send(self, which):
        b, index, plays, d = self.batches[which], self.index[which], C.c_int(), lambda a: a.ctypes.data
        k = lib.flock_list(self.flock, which, which * self.MOST, self.MOST, d(index), C.addressof(plays))
        if not k: return
        self.share(k, lambda lo, hi: lib.flock_encode(self.flock, which, d(index), lo, hi, d(b.obs), d(b.n), d(b.plays), d(b.row)))
        b.start(k, plays.value)
        self.sent.append((which, k))

    def receive(self):
        if not self.sent: return
        which, k = self.sent.pop(0)
        answer = [x.ctypes.data for x in self.batches[which].wait()]
        self.share(k, lambda lo, hi: lib.flock_up(self.flock, which, self.index[which].ctypes.data, lo, hi, *answer))
        self.send(which)

    def look(self):
        out = np.zeros((len(self.m), 7))
        lib.flock_result(self.flock, self.m.ctypes.data, out.ctypes.data)
        n = out[:, 5:6]
        x = (self.K * self.m + n * out[:, :5]) / (self.K + n)
        if len(self.active) > 1:
            me, c = self.s.player, self.active
            gap, sure = np.zeros(len(self.m)), np.zeros(len(self.m), bool)
            for i in c:                         # how far each one is before the favourite, in standard errors
                if i == self.best: continue
                squares = C.c_double(); pairs = lib.flock_pairs(self.flock, i, self.best, me, C.addressof(squares))
                gap[i] = (x[i, me] - x[self.best, me]) / max(1e-9, max(1.0, squares.value)**0.5 / max(1, pairs))
                sure[i] = pairs >= 500
            ahead = max((i for i in c if sure[i]), key=lambda i: gap[i], default=None)
            if ahead is not None and gap[ahead] > 2.5: drop, self.best = [self.best], ahead
            else: drop = [i for i in c if i != self.best and sure[i] and (gap[i] < -2.5 or out[i, 6] >= self.EQUAL)]
            for i in drop: lib.flock_drop(self.flock, i); self.active.remove(i)
        b = self.best
        self.play, self.chances, self.left, self.games = self.number[b], x[b, :4].tolist(), float(x[b, 4]), int(out[b, 6])
        self.margin = float(1.96 * np.sqrt(max(x[b, :4] * (1 - x[b, :4])) / (self.K + self.games))) if self.games >= 30 else None
        self.finished = not self.sent

    def close(self):
        for which, _ in self.sent: self.batches[which].wait()
        self.sent = []
        self.pool.shutdown()
        if self.flock: lib.flock_free(self.flock); self.flock = None
        self.tree.close()


def lost(s, who):
    """Turns skipped just after the one of `who`"""
    k, p = 0, s.next[who]
    while s.phase == veng.THROW2 and p != s.player: k, p = k + 1, s.next[p]
    return k


class MonteCarlo(Thinker):
    """Games played to the end by a heuristic in the four seats. At a decision, compares its three
    favourite plays, drops those clearly behind, and gives the chances after the best one"""

    def __init__(self, q, s, playing):
        self.q, self.h, self.player = q, HEURISTICS.index(q["heuristic"]), s.player
        self.seed, self.starts, self.number = random.getrandbits(63), (veng.State * CANDIDATES)(), (C.c_int32 * CANDIDATES)()
        if s.phase == veng.PLAY: self.k = lib.mc_candidates(s, self.h, CANDIDATES, random.getrandbits(63), self.starts, self.number)
        else: self.k, self.starts[0] = 1, s
        self.decision = s.phase == veng.PLAY
        self.wins, self.games, self.active = np.zeros((CANDIDATES, 4)), np.zeros(CANDIDATES, np.int64), list(range(self.k))
        self.turns = np.zeros(CANDIDATES, np.int64)
        self.pool, self.chunk = ThreadPoolExecutor(q["threads"]), 4
        if self.decision: self.play = self.number[0]

    def step(self):
        a, t, start = self.active, self.q["threads"], time.time()
        starts, before = (veng.State * len(a))(*[self.starts[c] for c in a]), int(self.games[a[0]])
        chunk = self.chunk
        if self.q["limit"]["type"] == "sims": chunk = min(chunk, max(1, -(-int(self.q["limit"]["value"]) // (t * len(a)))))

        def run(i):
            w, l = np.zeros((len(a), 4)), np.zeros(len(a), np.int64)
            lib.mc_run(starts, len(a), self.h, self.seed, before + i * chunk, chunk, w.ctypes.data, l.ctypes.data)
            return w, l
        for w, l in self.pool.map(run, range(t)): self.wins[a] += w; self.turns[a] += l
        self.games[a] += t * chunk
        self.simulations = int(self.games.sum())
        self.chunk = max(1, min(5000, int(self.chunk * min(4, 0.06 / max(1e-4, time.time() - start)))))
        rate = self.wins[a] / self.games[a][:, None]
        mine = rate[:, self.player]
        best, n = int(mine.argmax()), int(self.games[a[0]])
        if self.decision: self.play = self.number[a[best]]
        self.chances, self.left = rate[best].tolist(), float(self.turns[a[best]] / n)
        self.margin = float(1.96 * np.sqrt(max(rate[best] * (1 - rate[best])) / n))
        if n >= 200:
            spread = np.sqrt((mine * (1 - mine) + mine[best] * (1 - mine[best])) / n)
            self.active = [c for c, m, e in zip(a, mine, spread) if mine[best] - m <= 3.5 * e]

    def close(self): self.pool.shutdown()


class HandMade(Thinker):
    def __init__(self, q, s, playing): self.q, self.s = q, s

    def step(self):
        self.play, self.finished = lib.p_choose(self.s, arena.Player(HEURISTICS.index(self.q["heuristic"])), random.getrandbits(63)), True


KINDS = dict(net=Alone, mcts=Mcts, deep=Deep, mc=MonteCarlo, heuristic=HandMade)


def enough(q, thinker, start):
    l = q.get("limit")
    if q["kind"] == "deep": return thinker.finished or thinker.flock is not None and len(thinker.active) == 1
    if thinker.finished or l is None: return thinker.finished
    return (time.time() - start if l["type"] == "time" else thinker.simulations) >= l["value"]


class Analyst:
    """Thinks about the position on the table, in its own thread, until the position changes. Pauses
    when no page has asked for its estimate for a while, and goes on when one does"""
    AWAY = 90       # seconds: a browser lets a page in a hidden tab ask only once a minute

    def __init__(self):
        self.lock, self.changed = threading.Condition(), 0
        self.q, self.s, self.position, self.answer, self.watched = dict(kind="off"), None, 0, None, time.time()
        threading.Thread(target=self.run, daemon=True).start()

    def configure(self, q):
        with self.lock:
            if q != self.q: self.q, self.changed, self.answer = q, self.changed + 1, None; self.lock.notify_all()

    def away(self): return time.time() - self.watched > self.AWAY

    def watch(self):
        """Somebody wants its opinion"""
        with self.lock:
            back, self.watched = self.away(), time.time()
            if back: self.lock.notify_all()

    def rest(self):
        """No game any more"""
        with self.lock: self.s, self.changed, self.answer = None, self.changed + 1, None; self.lock.notify_all()

    def look(self, s, position):
        self.watch()
        with self.lock:
            if position != self.position: self.s, self.position, self.changed, self.answer = s.copy(), position, self.changed + 1, None; self.lock.notify_all()

    def run(self):
        seen = 0
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self.changed != seen)
                seen, q, s, position = self.changed, self.q, self.s, self.position
            if q["kind"] == "off" or s is None or s.phase == veng.OVER: continue
            thinker, start = None, time.time()
            try:
                thinker = KINDS[q["kind"]](q, s, False)
                while seen == self.changed and not thinker.finished:
                    if self.away():
                        with self.lock: self.lock.wait_for(lambda: seen != self.changed or not self.away())
                        continue
                    thinker.step()
                    a = dict(position=position, chances=thinker.chances, simulations=thinker.simulations, games=thinker.games, margin=thinker.margin, memory=round(thinker.memory / 2**20, 1),
                             seconds=time.time() - start, running=not thinker.finished, q=q, stopped=thinker.stopped, play=thinker.play, left=thinker.left, enough=enough(q, thinker, start))
                    with self.lock:
                        if seen == self.changed: self.answer = a; self.lock.notify_all()
            except Exception as e:
                traceback.print_exc()
                with self.lock:
                    if seen == self.changed: self.answer = dict(position=position, error=str(e) or repr(e)); self.lock.notify_all()
            finally:
                if thinker: thinker.close()

    def choose(self, position, cancel):
        """Its preferred play in this position, once it has thought as long as its limit says"""
        while not cancel.is_set():
            self.watch()
            with self.lock:
                if self.q["kind"] == "off": raise Refused("choose an analysis AI first: this player uses it")
                a = self.answer
                if a and a["position"] == position:
                    if "error" in a: raise Refused("the analysis AI has stopped: " + a["error"])
                    if a["enough"]: return a["play"]
                self.lock.wait(0.1)
        raise Refused("stopped")


class Judge:
    """What a play costs: thinks about the position after it and about the one after the analyst's
    play, with the same AI and the same effort. Works in its own thread, up to the AI's limit"""
    DEEP = 10       # seconds for each of the two positions, when the AI has no limit of its own

    def __init__(self):
        self.lock, self.job, self.answer = threading.Condition(), None, None
        threading.Thread(target=self.run, daemon=True).start()

    def ask(self, position, q, player, best, played):
        """best, played: positions after the plays. Returns the answer so far, or None"""
        key = (position, repr(q), bytes(best), bytes(played))
        with self.lock:
            if self.job is None or self.job[0] != key: self.job, self.answer = (key, q, player, best.copy(), played.copy()), None; self.lock.notify_all()
            return self.answer

    def run(self):
        about, thinkers, spent, seed, seen = None, {}, {}, 0, None
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self.job is not seen)
                seen = self.job
            key, q, player, *states = seen
            try:
                if about != key[:2]:        # otherwise what is known about these plays is kept
                    for t in thinkers.values(): t.close()
                    about, thinkers, spent, seed = key[:2], {}, {}, random.getrandbits(63)
                if "memory" in q: q = dict(q, memory=max(16, q["memory"] // 16))
                for k, s in zip(key[2:], states):
                    if k not in thinkers:
                        thinkers[k], spent[k] = KINDS[q["kind"]](q, s, False), 0
                        if q["kind"] in ("mc", "deep"): thinkers[k].seed = seed       # the same luck for both
                pair, l = [thinkers[k] for k in key[2:]], q.get("limit")
                effort = lambda k: spent[k] if not l or l["type"] == "time" else thinkers[k].simulations
                most = self.DEEP if q["kind"] == "deep" else 0 if not l else l["value"] / 2 if l["type"] == "time" else l["value"]
                while self.job is seen:
                    left = [k for k in key[2:] if not thinkers[k].finished and (not spent[k] or effort(k) < most)]
                    if left:
                        k, start = min(left, key=lambda k: spent[k]), time.time()
                        thinkers[k].step(); spent[k] += time.time() - start
                    if not left or all(thinkers[k].finished or spent[k] > 0.3 for k in key[2:]):
                        margin = sum(t.margin**2 for t in pair)**0.5 if all(t.margin is not None for t in pair) else None
                        with self.lock:
                            if self.job is seen: self.answer = dict(cost=pair[0].chances[player] - pair[1].chances[player], margin=margin, before=pair[0].chances[player])
                    if not left: break
            except Exception as e:
                traceback.print_exc()
                with self.lock:
                    if self.job is seen: self.answer = dict(error=str(e) or repr(e))


class Review:
    """Compares the last play of a person with the one the analyst prefers. While the play can still
    be taken back, with what the analyst thinks now; afterwards, with what it thought at the end"""

    def __init__(self, analyst): self.analyst, self.judge, self.last = analyst, Judge(), None

    def follow(self, t):
        """After each action at the table, before the analyst looks at the new position"""
        l = self.last
        if t.s.phase == veng.PLAY and t.seats[t.s.player]["kind"] == "human":
            played = bytes(veng.play(t.s, t.done)[0]) if t.done and complete(t.s, t.done) == 1 else None
            self.last = dict(position=t.position, s=t.s.copy(), dice=list(t.dice), played=played, answer=None)
        elif l and l["answer"] is None:         # the play is over, or an AI has taken this seat
            a = self.analyst.answer
            over = t.position != l["position"] and a and a["position"] == l["position"]
            self.last = dict(l, played=bytes(t.s), answer=a) if over else None

    def compare(self):
        """What was played, the analyst's opinion, all the plays; None if there is nothing to say"""
        l = self.last
        if not l or not l["played"]: return None
        a = l["answer"] or self.analyst.answer
        if not a or a["position"] != l["position"] or a.get("play") is None: return None
        plays = veng.legal_plays(l["s"])
        return l, a, plays

    # Two ways of moving which lead to the same position are the same play
    def verdict(self):
        """kind: only (no other play), best, judging, error, or other with its cost in winning chances"""
        c = self.compare()
        if not c: return None
        l, a, plays = c
        best = plays[a["play"]].result
        if len(plays) < 2: return dict(kind="only")
        if bytes(best) == l["played"]: return dict(kind="best")
        j = self.judge.ask(l["position"], a["q"], l["s"].player, best, veng.State.from_buffer_copy(l["played"]))
        return dict(kind="judging") if j is None else dict(kind="error") if "error" in j else dict(j, kind="other", move=zlib.crc32(l["played"], l["position"]))

    def best(self):
        """The analyst's play as steps to show, or None if the person has played the same"""
        c = self.compare()
        if not c: return None
        l, a, plays = c
        if len(plays) < 2 or bytes(plays[a["play"]].result) == l["played"]: return None
        return dict(before=as_dict(l["s"]), dice=l["dice"], simulations=a["simulations"], moves=shown(l["s"], [tuple(m) for m in plays[a["play"]].moves]))


class Players:
    def __init__(self): self.analyst, self.cancel = Analyst(), threading.Event()

    def choose(self, q, s, position=None):
        plays = veng.legal_plays(s)
        if len(plays) == 1: return plays[0].moves
        if q["kind"] == "analysis": return plays[self.analyst.choose(position, self.cancel)].moves
        thinker, start = KINDS[q["kind"]](q, s, True), time.time()
        try:
            while not enough(q, thinker, start):
                if self.cancel.is_set(): raise Refused("stopped")
                thinker.step()
            return plays[thinker.play].moves
        finally: thinker.close()
