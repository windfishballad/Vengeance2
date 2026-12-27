"""The search (ai/search.py), with invented evaluations instead of a network."""
import ctypes as C
import random
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).parents[1] / "ai"))
import veng
from search import Search, lib

torch.set_num_threads(4)


def even(value):
    """The same win chances everywhere for each seat counted from the player to move; even policy"""
    def f(obs, plays, n):
        p = np.zeros((len(n), max(1, n.max())), np.float32)
        for i, k in enumerate(n): p[i, :k] = 1 / max(1, k)
        return np.tile(np.float32(value), (len(n), 1)), p
    return f


def noisy(seed=0):
    r = np.random.default_rng(seed)
    def f(obs, plays, n):
        p = r.random((len(n), max(1, n.max()))) * (np.arange(max(1, n.max())) < n[:, None])
        return r.dirichlet([1] * 4, len(n)).astype(np.float32), (p / np.maximum(p.sum(-1, keepdims=True), 1e-9)).astype(np.float32)
    return f


def search(s, evaluate, simulations, **k):
    x = Search(1, evaluate, threads=1, **k)
    lib.s_begin_at(x.trees, C.addressof(s), simulations)
    v, q = x.loop(1)
    return v[0].copy(), q[0].copy(), x


def decisions(n, seed=1):
    r, s, out = random.Random(seed), veng.new_game(), []
    while len(out) < n:
        if s.phase == veng.OVER: s = veng.new_game(r.sample(range(4), 4))
        elif s.phase == veng.SHOT: s = veng.shoot(s, r.randrange(14))[0]
        elif s.phase == veng.PLAY:
            p = veng.legal_plays(s)
            if len(p) > 1 and r.random() < 0.05: out.append(s.copy())
            s = r.choice(p).result.copy()
        else:
            a, b = sorted((r.randint(1, 6), r.randint(1, 6)))
            s = veng.dice(s, b, a if s.phase == veng.THROW2 else 0)
    return out


@pytest.mark.parametrize("formula", (1, 2))
def test_trees_are_sound(formula):
    for i, s in enumerate(decisions(40)):
        v, q, x = search(s, noisy(i), 200, formula=formula)
        nodes, depth = C.c_int(), C.c_int()
        assert lib.s_check(x.trees, C.byref(nodes), C.byref(depth)) == 0
        wins = [k for k, p in enumerate(veng.legal_plays(s)) if p.result.winner == s.player]
        if wins: assert v.argmax() == wins[0] and q[0] == 1
        else: assert v.sum() == 200 and abs(q.sum() - 1) < 1e-3 and depth.value >= 2 and x.evaluations <= 201


def test_a_win_at_once_is_played():
    s = veng.new_game()                                     # player 0, godfather 4 squares before his base
    s.base[0] = 7; s.owner[27] = 0; s.men[27] = 5; s.gf[0] = 27
    assert veng.check(s) == 0
    s = veng.dice(s, 4, 2)
    v, q, _ = search(s, even([.25] * 4), 50)
    assert veng.legal_plays(s)[v.argmax()].result.winner == 0 and q[0] == 1


def test_luck_does_not_move_the_value():
    """Formula 2, evaluations which only depend on whose turn it is, and never on luck: an outcome
    seen for the first time brings nothing new, so the value after a play stays the estimate"""
    s = veng.dice(veng.new_game(), 5, 2)
    seen = {}
    def f(obs, plays, n):                                   # the value depends on the dice shown
        v = np.full((len(n), 4), 0.25, np.float32)
        lucky = obs[:, 160].astype(np.float32) - 3.5        # higher die: a lucky throw looks better
        v[:, 0] += np.where(n > 0, 0.03 * lucky, 0); v[:, 1] -= np.where(n > 0, 0.03 * lucky, 0)
        return v, even([.25] * 4)(obs, plays, n)[1]
    # So few simulations that no outcome is visited twice below a play
    k = len(veng.legal_plays(s))
    _, q2, _ = search(s, f, 3 * k, formula=2, c=1000)
    _, q1, _ = search(s, f, 3 * k, formula=1, c=1000)
    root = np.array([0.25 + 0.03 * 1.5, 0.25 - 0.03 * 1.5, .25, .25])
    expected = (root + 3 * k * np.array([.25] * 4)) / (3 * k + 1)
    assert np.allclose(q2, expected, atol=2e-3) and not np.allclose(q1, expected, atol=2e-3)


def test_turning_the_board_changes_nothing():
    def f(obs, plays, n):                                   # any function of what the network sees
        h = (obs.astype(np.int64) * np.arange(1, 166) ** 2).sum(-1)
        v = np.stack([1 + (h * p % 17) / 17 for p in (3, 5, 7, 11)], -1); v /= v.sum(-1, keepdims=True)
        return v.astype(np.float32), even([.25] * 4)(obs, plays, n)[1]
    for s in decisions(15, 4):
        q = search(s, f, 60)[1]
        assert np.allclose(q[0], search(veng.rotate(s, 1), f, 60)[1][0], atol=0.03)


def test_root_temperature():
    """It spreads the visits at the root over more plays"""
    def sharp(obs, plays, n):
        p = np.zeros((len(n), max(1, n.max())), np.float32)
        for i, k in enumerate(n):
            if k: p[i, :k] = 0.001 / k; p[i, 0] += 0.999
        return np.full((len(n), 4), 0.25, np.float32), p
    for s in decisions(20):
        k = len(veng.legal_plays(s))
        plain, one, soft = (search(s, sharp, 100, **o)[0] for o in ({}, {"soften_root": 1}, {"soften_root": 10}))
        assert (plain == one).all()
        assert soft.sum() == plain.sum() and soft[k:].sum() == 0
        assert soft[0] < plain[0] and (soft > 0).sum() > (plain > 0).sum()
        # The favourite still gets the first visit
        assert (search(s, sharp, 1, soften_root=10)[0] == search(s, sharp, 1)[0]).all()
