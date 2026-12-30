"""Which way of choosing among the candidates of a search loses least, on difficult positions? Each stage writes a file, by parts,
and goes on where it stopped.

  python nnue/hard.py search --part 0 --parts 4     difficult positions: searches of 0.5 s, 2 s and a very long one
  python nnue/hard.py quick                         games of the small network, whole or short, after each candidate
  python nnue/hard.py raw                           truth 1: many whole games of the deep network alone
  python nnue/hard.py strong                        truth 2: whole games between four players who search
"""
import argparse, ctypes as C, os, pickle, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / p) for p in ("game", "sim", "ai", "nnue")]
NET, SMALL = ROOT / "runs" / "net-small-clean-8h.pt", ROOT / "results" / "nnue" / "r-64x16.nnue"
OUT = Path("/mnt/wsl/ssd2/vengeance-nnue/judge")
SHORT, HALF, LONG = 100_000, 400_000, 2_000_000        # simulations: 0.5 s, 2 s, very long
STOPS = (0, 5, 10, 20, 40)


def save(path, x):
    t = f"{path}.{os.getpid()}"
    pickle.dump(x, open(t, "wb")); os.replace(t, path)


def read(path): return pickle.load(open(path, "rb")) if Path(path).exists() else []


def chances(x, s, plays):
    """each play at the root: visits, winning chance of the player to move"""
    import players as P
    v, n, w = (C.c_double * 4)(), np.zeros(len(plays), int), np.full(len(plays), np.nan)
    for k in range(len(plays)):
        n[k] = P.lib.solo_play(x, k, v)
        if n[k]: w[k] = v[s.player]
    return n, w


def search(o):
    import players as P, veng
    P.networks = lambda: [NET.stem]
    path, rec = OUT / f"search-{o.part}.pkl", np.load("/mnt/wsl/ssd2/vengeance-nnue/games/s1-010.rec.npy", mmap_mode="r")
    done = read(path)
    r, at = np.random.default_rng(100 + o.part).permutation(len(rec)), done[-1]["number"] + 1 if done else 0
    start = time.time()
    while len([d for d in done if d["hard"]]) < o.count // o.parts:
        s = veng.State.from_buffer_copy(rec["s"][r[at]].tobytes()); at += 1
        plays = veng.legal_plays(s)
        m = P.Mcts(dict(net=NET.stem, threads=2, memory=3000, limit=dict(type="sims", value=SHORT)), s, True)
        looks = {}
        for sims in (SHORT, HALF, LONG):
            m.q["limit"]["value"] = sims
            while not m.finished and m.simulations < sims: m.step()
            m.settle(); m.look()
            looks[sims] = (m.play, *chances(m.x, s, plays))
            if sims == SHORT:
                best, n, v = looks[sims]
                near = [k for k in np.argsort(-np.nan_to_num(v)) if k != best and n[k] >= SHORT // 100 and v[k] > v[best] - 0.015][:2]
                hard = bool(near) and v[near[0]] > v[best] - 0.01 and 0.03 < v[best] < 0.97
                if not hard: break
        m.close()
        d = dict(number=at - 1, s=bytes(s), hard=hard)
        if hard: d.update(looks=looks, plays=list(dict.fromkeys([best, *map(int, near), looks[HALF][0], looks[LONG][0]])))
        done.append(d)
        if hard and len(done) % 5 == 0 or not hard and len(done) % 50 == 0:
            save(path, done); print(f"{sum(d['hard'] for d in done)} difficult of {len(done)}, {time.time() - start:.0f} s", flush=True)
    save(path, done)


def positions():
    return [d for f in sorted(OUT.glob("search-*.pkl")) for d in read(f) if d["hard"]]


def quick(o):
    import torch, players as P, veng
    from match import load
    from fast import Fast, Values
    assert P.lib.a_nnue(0, str(SMALL).encode(), 0)
    V, path = Values(Fast(load(NET), torch.bfloat16)), OUT / "quick.pkl"
    done, start = read(path) or {}, time.time()
    with ThreadPoolExecutor(o.threads) as ex:
        for d in positions():
            if d["s"] in done: continue
            s = veng.State.from_buffer_copy(d["s"]); pl = veng.legal_plays(s); k = len(d["plays"])
            st, out = (veng.State * k)(*[pl[i].result for i in d["plays"]]), {}
            for stop in STOPS:
                n, lots = 648, (60 if stop == 0 else 96)          # 648 = 18 decks of 36: 39,000 whole games, 62,000 short ones for each play
                w, who = np.empty((lots, k, n), np.uint8), np.empty((lots, k, n), np.uint8)
                obs = np.empty((lots, k, n, 165), np.uint8) if stop else None
                list(ex.map(lambda i: P.lib.quick_run(st, k, 0, 77, i * n, n, stop, w[i].ctypes.data, obs[i].ctypes.data if stop else None, who[i].ctypes.data), range(lots)))
                x = np.where(w == 4, 0.25, (w == s.player) * 1.0).astype(np.float32)
                if stop:
                    m = w == 255; v = V(obs[m]); x[m] = v[np.arange(len(v)), (s.player - who[m].astype(int)) % 4]
                x = x.transpose(1, 0, 2).reshape(k, -1)
                out[stop] = dict(parts=x.reshape(k, lots, n).mean(2), deviation=(x - x[:1]).std(1))
            done[d["s"]] = out
            if len(done) % 20 == 0: save(path, done); print(f"{len(done)} positions, {time.time() - start:.0f} s", flush=True)
    save(path, done)


def raw(o):
    """The games of players.Deep, all kept, no play dropped"""
    import torch, players as P, veng
    from match import load
    from fast import Fast
    from recorded import Recorded
    rec, path = Recorded(Fast(load(NET), torch.bfloat16), 8192, sizes=()), OUT / "raw.pkl"
    P.batch, P.NETWORKS, P.Deep.MOST = (lambda *a: rec.batch()), (lambda n: None), 8192
    done, start = read(path) or {}, time.time()
    for d in positions():
        if d["s"] in done: continue
        s = veng.State.from_buffer_copy(d["s"]); pl = veng.legal_plays(s)
        won = []
        for i in range(0, len(d["plays"]), 3):               # three positions at most together
            some = d["plays"][i:i + 3]
            x = P.Deep(dict(net="", threads=o.threads), s, False)
            x.tree.close(); x.tree = P.Thinker(); x.m = np.array([[0.25] * 4 + [60.0]] * len(some)); x.active = list(range(len(some)))
            st, before = (veng.State * len(some))(*[pl[k].result for k in some]), np.zeros(len(some), np.int32)
            x.flock = P.lib.flock_new(st, before.ctypes.data, len(some), 5, o.games, 2 * x.MOST)
            x.share(2 * x.MOST, lambda a, b: P.lib.flock_begin(x.flock, a, b))
            x.batches, x.index, x.number = [rec.batch() for _ in range(2)], np.zeros((2, x.MOST), np.int32), some
            for which in (0, 1): x.send(which)
            while x.sent: x.receive()
            out = np.zeros((len(some), 7)); P.lib.flock_result(x.flock, x.m.ctypes.data, out.ctypes.data)
            assert (out[:, 6] == o.games).all()
            won += out[:, s.player].tolist(); x.close()
        done[d["s"]] = np.array(won)
        if len(done) % 20 == 0: save(path, done); print(f"{len(done)} positions, {time.time() - start:.0f} s", flush=True)
    save(path, done)


def strong(o):
    """o.games games for each play in lots, so that every position is known a little, then better"""
    import torch, veng
    from games import GAME, PLAYS, Games
    from match import load
    from fast import Fast
    from recorded import PER_POSITION, Recorded
    from search import Search, step
    MOST = 8192
    rec = Recorded(Fast(load(NET), torch.bfloat16), MOST, sizes=(2048,)); b = rec.batch()

    def evaluate(obs, plays, n):
        k, total = len(n), int(n.sum())
        there = np.arange(int(n.max(initial=0))) < n[:, None]
        b.obs[:k], b.plays[:total], b.row[:total] = obs, plays[:, :there.shape[1]][there], np.repeat(np.arange(k), n)
        b.start(k, total)
        v, p, _ = b.wait()
        if not total: return v, None
        out = np.zeros(there.shape, np.float32); out[there] = p
        return v, out
    todo = [(d["s"], k) for d in positions() for k in range(len(d["plays"]))]
    of = {d["s"]: d for d in positions()}
    path = OUT / "strong.pkl"
    done, start = read(path) or {}, time.time()         # lot -> wins of each (position, play)
    S = Search(MOST, evaluate, o.simulations, threads=o.threads)
    LOT = 40
    for lot in range(o.games // LOT):
        if lot in done: continue
        n, wins, who = len(todo) * LOT, np.zeros(len(todo)), []
        g = Games(n, 1000 + lot, games=1, limit=3000, threads=o.threads)
        for j, (s, k) in enumerate(todo):
            q = veng.State.from_buffer_copy(s); t = veng.legal_plays(q)[of[s]["plays"][k]].result; who.append(q.player)
            for i in range(j * LOT, (j + 1) * LOT): C.memmove(int(g.ptr + GAME * i), C.addressof(t), C.sizeof(veng.State))
        who = np.array(who)
        def count(which):
            i = which[g.over[which] > 0]
            np.add.at(wins, i // LOT, np.where(g.winner[i] == 4, 0.25, g.winner[i] == who[i // LOT]))
        g.step(np.full(n, -1)); count(np.arange(n))
        while (live := np.flatnonzero(g.n)).size:
            some = live[:MOST]                          # the first ones until they end: full batches almost to the end
            step(g, some, S.run(g, some)[0].argmax(-1)); count(some)
        done[lot] = wins / LOT; save(path, done)
        print(f"lot {lot}: {n} games, {time.time() - start:.0f} s", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=("search", "quick", "raw", "strong"))
    ap.add_argument("--part", type=int, default=0); ap.add_argument("--parts", type=int, default=4); ap.add_argument("--count", type=int, default=600)
    ap.add_argument("--threads", type=int, default=20); ap.add_argument("--games", type=int, default=10_000); ap.add_argument("--simulations", type=int, default=50)
    o = ap.parse_args()
    dict(search=search, quick=quick, raw=raw, strong=strong)[o.stage](o)
