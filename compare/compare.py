"""Compares the engine with the old rules, on positions from random games.
python compare/compare.py [old_fixed|old_raw] [positions per process] [dumb|fast|shots]"""
import importlib, random, sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
root = Path(__file__).parents[1]
sys.path[:0] = [str(root / "sim"), str(root / "compare/build")]
from veng import *

def board(s):
    a = np.zeros((29, 4), np.int32)
    for p in range(4):
        a[0, p] = 2 * s.base[p] + (s.gf[p] == BASE)
    for i in range(28):
        if s.owner[i] < 4: a[i + 1, s.owner[i]] = 2 * (s.men[i] & 3) + (s.men[i] >> 2)
        if s.host[i] < 4: a[i + 1, s.host[i]] = 8 if s.host_gf[i] else 16
    return a

def key(s):
    if s.winner < 4: return b"WIN"
    return bytes(board(s).astype(np.uint8)) + bytes(8 - d for d in s.dead) + bytes([s.shots])

def crowded(r):
    """A random sound position with many men on the track, for rare cases."""
    s = new_game()
    s.player = r.randrange(4)
    sqs = r.sample(range(28), 28)
    spot = r.choice([2, 10, 28])                 # men concentrated on few squares, or not
    for p in range(4):
        s.dead[p] = r.randint(0, 8); s.base[p] = 8 - s.dead[p]
        men = [0] * r.randint(0, s.base[p]) + [1] * (r.random() < .8)
        r.shuffle(men)
        for g in men:
            q = (7 * p + 3 - r.randint(0, 6)) % 28 if g and r.random() < .5 else r.choice(sqs[:spot] if r.random() < .5 else sqs)
            n = (s.men[q] & 3) + (s.men[q] >> 2)
            if s.owner[q] == NONE or (s.owner[q] == p and n < 3 and s.host[q] == NONE):
                s.owner[q] = p; s.men[q] += GF if g else 1
            elif s.owner[q] != p and n == 1 and s.host[q] == NONE:
                s.host[q] = p; s.host_gf[q] = g
            else: continue
            if g: s.gf[p] = q
            else: s.base[p] -= 1
    assert check(s) == 0
    return s

def okey(k): return k if k == b"WIN" else k[:-1]          # without the player to play

def job(a):
    mod, seed, n, dumb = a
    old = importlib.import_module(mod)
    r, c, ex = random.Random(seed), Counter(), {}
    s = new_game(r.sample(range(4), 4))
    def note(kind, *info):
        c[kind] += 1
        ex.setdefault(kind, info)
    for _ in range(n):
        if s.phase == OVER: s = new_game(r.sample(range(4), 4))
        kept = s
        if r.random() < .6: s = crowded(r)
        b, p = board(s), s.player
        # Every wheel position, whether or not a shot is due.
        for w in range(14):
            t = s.copy(); t.phase, t.shots, t.extra = SHOT, 1, 0
            u, _ = shoot(t, w); u.shots = 0
            k, sound = old.shot(b, p, w)
            c["shots compared"] += 1
            if okey(k) != key(u): note("SHOT: different position", b.tolist(), p, w)
            elif not sound: note("SHOT: old position inconsistent", b.tolist(), p, w)
        s_, s = s, kept
        if s is s_ and s.phase == SHOT:
            s, _ = shoot(s, r.randrange(14)); continue
        for two in () if dumb is None else (True, False):
            q = s_.copy(); q.phase, q.shots, q.extra = (THROW2 if two else THROW1), 0, 0
            d = (r.randint(1, 6), r.randint(1, 6)) if two else (r.randint(1, 6), 0)
            q = dice(q, *d)
            new = {key(x.result): x.moves for x in legal_plays(q)}
            o = {okey(k): m for k, m in old.plays(b, p, *d, dumb).items()} or {key(q): "none"}
            c["throws compared"] += 1; c["plays compared"] += len(new)
            for k in new.keys() - o.keys(): 
                blocked = k == b"WIN" and not lib_can_land(q, p)
                note("PLAY only in new: win on a blocked base square" if blocked else "PLAY only in new: other", b.tolist(), p, d, new[k])
            for k in o.keys() - new.keys():
                note("PLAY only in old", b.tolist(), p, d, o[k])
        if s.phase == SHOT: s, _ = shoot(s, r.randrange(14))
        else: s = r.choice(legal_plays(dice(s, r.randint(1, 6), r.randint(1, 6)))).result.copy()
    return c, ex

def lib_can_land(s, p):
    q = 7 * p + 3
    if s.owner[q] == p: return (s.men[q] & 3) + (s.men[q] >> 2) < 3
    return s.host[q] in (NONE, p)

if __name__ == "__main__":
    mod = sys.argv[1] if len(sys.argv) > 1 else "old_fixed"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
    dumb = {"dumb": True, "fast": False, "shots": None}[sys.argv[3] if len(sys.argv) > 3 else "dumb"]
    tot, ex = Counter(), {}
    with ProcessPoolExecutor(12) as pool:
        for c, e in pool.map(job, [(mod, i, n, dumb) for i in range(12)]):
            tot += c
            for k, v in e.items(): ex.setdefault(k, []).append(v)
    for k, v in sorted(tot.items()): print(f"{v:>10,}  {k}")
    for k, v in ex.items():
        for b, *rest in v[:3]:
            print("\n" + k, rest); print({i - 1: x for i, x in enumerate(b) if any(x)})
