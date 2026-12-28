"""The inputs, the network and the targets of the training (ai/)."""
import ctypes as C
import random
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).parents[1] / "ai"))
import veng
from games import HEURISTICS, NET, OBS, PLAYS, Games, lib
from match import match
from net import Net, relations
from train import absolute, seen_by, targets

torch.set_num_threads(4)


def obs(s):
    o = np.zeros(OBS, np.uint8)
    lib.g_encode(C.addressof(s), o.ctypes.data)
    return o


def positions(n, seed=1):
    """Positions from random games, at all phases, with their plays"""
    r, s, out = random.Random(seed), veng.new_game((2, 0, 3, 1)), []
    while len(out) < n:
        if s.phase == veng.OVER: s = veng.new_game(r.sample(range(4), 4))
        elif s.phase == veng.SHOT: out.append((s, [])); s = veng.shoot(s, r.randrange(14))[0]
        elif s.phase == veng.PLAY:
            p = veng.legal_plays(s); out.append((s, p)); s = r.choice(p).result.copy()
        else:
            out.append((s, [])); a, b = sorted((r.randint(1, 6), r.randint(1, 6)))
            s = veng.dice(s, b, a if s.phase == veng.THROW2 else 0)
    return out


def test_turning_the_board_changes_nothing():
    for s, plays in positions(6000):
        for q in (1, 2, 3):
            t = veng.rotate(s, q)
            assert (obs(s) == obs(t)).all()
            if plays:
                a, b = coded(s, plays), coded(t, veng.legal_plays(t))
                assert len(set(a)) == len(plays)           # two plays never look the same
                # When the godfather kills himself, all his men go: any first move will do
                ok = lambda s, plays, x: sorted(c for c, p in zip(x, plays) if not (
                    p.n == 2 and p.m[1].gf and p.result.gf[s.player] == 28))
                assert ok(s, plays, a) == ok(t, veng.legal_plays(t), b)


def coded(s, plays):
    b, c = np.zeros((len(plays), 6), np.uint8), (veng.Play * len(plays))(*plays)
    lib.g_encode_plays(C.addressof(s), C.addressof(c), len(plays), b.ctypes.data)
    return [tuple(x) for x in b.tolist()]


def test_aggregates_agree_with_the_squares():
    seen = set()
    for s, _ in positions(4000, 2):
        o = obs(s); sq, pl, tu = o[:140].reshape(28, 5), o[140:160].reshape(4, 5), o[160:]
        for r in range(4):
            on = sq[sq[:, 0] == r + 1, 1].sum() + ((sq[:, 3] == r + 1) & (sq[:, 4] == 0)).sum()
            assert pl[r, 0] + pl[r, 1] + on == 8
            gf = np.flatnonzero(((sq[:, 0] == r + 1) & (sq[:, 2] == 1)) | ((sq[:, 3] == r + 1) & (sq[:, 4] == 1)))
            assert len(gf) == (pl[r, 2] > 0)
            if len(gf): assert (gf[0] - 7 * r - 3) % 28 == pl[r, 2] - 1; assert pl[r, 3] == (sq[gf[0], 3] == r + 1)
        assert sorted(pl[:, 4]) == [0, 1, 2, 3] and pl[0, 4] == 0
        assert tu[0] == max(s.d1, s.d2) and tu[1] == min(s.d1, s.d2) and tu[2] == s.shots <= 2 and tu[4] == s.phase
        seen.add((s.phase, s.shots, s.extra))
    assert {p for p, _, _ in seen} == {0, 1, 2, 3}


def test_plays_point_at_the_right_men():
    for s, plays in positions(800, 3):
        for p in plays:
            b = np.zeros(6, np.uint8); lib.g_encode_play(C.addressof(s), C.addressof(p), b.ctypes.data)
            for j in range(2):
                if j >= p.n: assert (b[3 * j:] == 255).all(); break
                m = p.m[j]
                a = 28 if m.origin == 28 else (m.origin - 7 * s.player) % 28
                assert b[3 * j] == a and b[3 * j + 2] == m.gf
                assert b[3 * j + 1] == ((3 + m.steps - 1) if a == 28 else a + m.steps) % 28


def test_table_of_relations():
    r = relations()
    assert r.unique().tolist() == list(range(90))
    assert r[5, 9] == 4 and r[9, 5] == 24
    assert r[29, 10] == 28 and r[29, 12] == 30     # player 1 has his base on 10
    assert r[12, 29] == 58 and r[30, 31] == 85 and r[32, 3] == 88 and r[3, 32] == 89


@pytest.fixture(scope="module")
def net():
    torch.manual_seed(0)
    return Net().eval()


def batch(n=64, steps=30):
    g = Games(n, 5, threads=1); r = np.random.default_rng(1)
    for _ in range(steps): g.step((r.random(n) * g.n).astype(np.int32))
    return [torch.as_tensor(x) for x in (g.obs, g.plays, g.n)]


def test_untrained_network_is_neutral(net):
    o, p, n = batch()
    u = net.trunk(o); v, _ = net.value(u); q = net.policy(u, p, n)
    assert sum(x.numel() for x in net.parameters()) == 911681
    assert torch.allclose(v.exp(), torch.full_like(v, 0.25))
    for i in range(len(n)):
        assert torch.allclose(q[i, :n[i]].exp(), 1 / n[i].float()) and (q[i, n[i]:] == -torch.inf).all()


def test_policy_does_not_depend_on_the_batch_and_order_of_moves_counts():
    torch.manual_seed(1); net = Net(); torch.nn.init.normal_(net.p_out.weight)
    o, p, n = batch(); u = net.trunk(o); q = net.policy(u, p, n)
    for i in (0, 7, 33):
        one = net.policy(net.trunk(o[i:i + 1]), p[i:i + 1], n[i:i + 1])
        assert torch.allclose(one[0], q[i, :n[i]], atol=1e-4)
    junk = p.clone()
    for i in range(len(n)): junk[i, n[i]:] = 9             # beyond the legal plays: ignored
    assert torch.equal(net.policy(u, junk, n), q)


def test_no_choice_no_policy_gradient():
    net = Net(); torch.nn.init.normal_(net.p_out.weight)
    o, p, n = batch(16); one = torch.ones_like(n)
    net.policy(net.trunk(o), p, one).sum().backward()
    assert all(x.grad is None or x.grad.abs().max() < 1e-6 for x in net.parameters())


def test_two_hot_keeps_the_average(net):
    x = torch.tensor([0.0, 0.5, 1.39, 23.0, 777.0, 9000.0, 1e6])
    w = net.two_hot(x)
    assert torch.allclose(w.sum(-1), torch.ones(7)) and (w >= 0).all()
    assert torch.allclose(w @ net.centres, x.clamp(max=float(net.centres[-1])), rtol=1e-4)


def test_seats():
    x, who = torch.rand(9, 4), torch.arange(9) % 4
    y = seen_by(x, who)
    assert torch.equal(y[:, 0], x[torch.arange(9), who]) and torch.equal(absolute(y, who), x)


def test_targets_by_hand():
    v = torch.tensor([[.1, .2, .3, .4], [.25] * 4, [.4, .3, .2, .1], [.7, .1, .1, .1]])[:, None]
    m = torch.tensor([9.0, 8.0, 7.0, 6.0])[:, None]
    over, win = torch.tensor([[0], [1], [0]]), torch.tensor([[0], [2], [0]])
    G, L = targets(v, m, over, win, torch.tensor([[1.0], [2.0], [0.0]]), 0.9)
    assert torch.allclose(G[2, 0], v[3, 0]) and torch.isclose(L[2, 0], m[3, 0])             # end of the recording: the estimate
    assert torch.equal(G[1, 0], torch.tensor([0., 0, 1, 0])) and L[1, 0] == 2
    assert torch.allclose(G[0, 0], 0.1 * v[1, 0] + 0.9 * G[1, 0]) and torch.allclose(L[0, 0], torch.tensor(1 + 0.8 + 1.8))
    draw = targets(v, m, over, torch.full((3, 1), 4), torch.zeros(3, 1), 1.0)[0]
    assert torch.allclose(draw[0, 0], torch.full((4,), 0.25))


def test_games_report_turns_and_results():
    """Turns counted along whole games: every player gets one in four, and the last one is the winner's"""
    n = 128
    g = Games(n, 9, np.full((n, 4), NET), games=1, threads=1, limit=0); r = np.random.default_rng(2)
    starts, ended, total = [None] * n, 0, np.zeros(n)
    for _ in range(3000):
        live = g.n > 0
        a = np.where(live, (r.random(n) * np.maximum(g.n, 1)).astype(np.int32), -1); who = g.who.copy()
        waits = g.obs[:, 140:160].reshape(n, 4, 5)[:, :, 4].copy()   # by seat from the player: when he plays
        g.step(a)
        total[live] += g.turns[live].sum(-1)
        assert (g.turns[live] >= 0).all()
        nxt = live & (g.n > 0) & (g.over == 0)
        for i in np.flatnonzero(nxt):                      # the turns say who plays, even when players are skipped
            assert g.turns[i].sum() % 4 == waits[i, (int(g.who[i]) - int(who[i])) % 4]
        same = nxt & (g.turns.sum(-1) == 0)
        assert (g.who[same] == who[same]).all()            # no turn ended: the same player decides
        for i in np.flatnonzero(live & (g.over > 0)):
            ended += 1; assert g.winner[i] <= 4 and g.n[i] == 0
    assert ended > 10


def test_matches():
    net = Net()
    w, e, _, _ = match(net, "random", games=400, limit=300, sample=True, threads=2)
    assert abs(w - 0.25) < 0.08                            # an untrained network is a random player
    w, _, _, _ = match(net, "careful_slopes", games=200, limit=1500, sample=True, threads=2)
    assert w < 0.05


def test_play_scores_far_from_zero():
    """The heads are exact inside autocast: adding 300 to all the scores must not change the chances of the plays"""
    from net import Net
    torch.manual_seed(1); net = Net(32, 1, 2).eval(); torch.nn.init.normal_(net.p_out.weight, std=0.3)
    g = Games(256, 1, threads=1)
    for _ in range(12): g.step(np.zeros(256, np.int32))
    n, plays, u = torch.as_tensor(g.n), torch.as_tensor(g.plays), torch.randn(256, 33, 32)
    n = n.clamp(min=1)
    a = net.policy(u, plays, n)
    class Far(torch.nn.Module):
        def __init__(self, out): super().__init__(); self.out = out
        def forward(self, x): return self.out(x) - 300
    net.p_out = Far(net.p_out)
    with torch.autocast("cpu", torch.bfloat16): b = net.policy(u, plays, n)
    assert a.exp().std() > 0 and (a.exp() - b.exp()).abs().max() < 1e-3
