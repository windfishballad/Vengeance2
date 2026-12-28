"""The table (game/): man-by-man moves lead exactly to the plays of the engine."""
import random
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "game"))
import table as T
import veng


CAREFUL = dict(kind="heuristic", heuristic="careful_slopes")


def positions(n, seed):
    r, s, out = random.Random(seed), veng.new_game(), []
    while len(out) < n:
        if s.phase == veng.OVER: s = veng.new_game(r.sample(range(4), 4))
        elif s.phase == veng.SHOT: s = veng.shoot(s, r.randrange(14))[0]
        elif s.phase == veng.PLAY:
            if r.random() < 0.1: out.append(s.copy())
            s = r.choice(veng.legal_plays(s)).result.copy()
        else:
            a, b = r.randint(1, 6), r.randint(1, 6)
            s = veng.dice(s, max(a, b), min(a, b) if s.phase == veng.THROW2 else 0)
    return out


def results(s):
    """All the positions a person can reach, following next_moves and stopping where allowed"""
    out = set()

    def go(done):
        if done:
            _, o, _ = T.partial(s, done)
            if o in (2, 3): out.add(bytes(veng.play(s, done)[0])); return
        if T.complete(s, done) == 1: out.add(bytes(veng.play(s, done)[0]))
        for m in T.next_moves(s, done):
            if m["extend"]: go([(done[0][0], done[0][1] + m["steps"], 0)])
            else: go(done + [(m["origin"], m["steps"], m["gf"])])
    go([])
    return out


@pytest.mark.parametrize("seed", range(4))
def test_same_plays_as_the_engine(seed):
    for s in positions(1500, seed):
        assert results(s) == {bytes(p.result) for p in veng.legal_plays(s)}


def test_whole_games_by_hand():
    """Moves made one by one, sensible or at random, with undo: always a sound position, and games end"""
    from players import Players
    p, r = Players(), random.Random(5)
    for game in range(12):
        t = T.Table([dict(kind="human")] * 4, None, seed=game)
        v, plan = t.view(), []
        for _ in range(20000):
            assert veng.check(t.s) == 0
            if v["phase"] == "over": break
            if v["phase"] == "throw": v = t.throw()
            elif v["phase"] == "shoot": v = t.shoot(backward=r.random() < 0.5)
            elif v["undo"] and r.random() < 0.2:
                before = v["state"], v["undo"]; v = t.undo(); plan = []
                assert v["undo"] == before[1] - 1 and v["state"] != before[0]
            elif v["complete"] == 1: v = t.validate()
            else:
                with pytest.raises(T.Refused): t.validate()
                if not v["undo"]: plan = list(p.choose(CAREFUL, t.s)) if r.random() < 0.8 else []
                m = r.choice(v["moves"])
                if plan:
                    o, k, g = plan.pop(0)
                    m = next(x for x in v["moves"] if (x["origin"], x["steps"], x["gf"]) == (o, k, g))
                v = t.move(m["origin"], m["to"], m["gf"])
                assert v["steps"][0]["events"][0]["type"] == "move"
        assert v["phase"] == "over"


def test_ai_plays_a_game_and_refusals():
    from players import Players
    p = Players()
    t = T.Table([CAREFUL, dict(kind="heuristic", heuristic="naive2"), dict(kind="heuristic", heuristic="random"), dict(kind="human")], p.choose, order=[0, 1, 2, 3], seed=1)
    with pytest.raises(T.Refused): t.throw()
    with pytest.raises(T.Refused): t.move(28, 3, 0)
    for _ in range(12):
        if t.s.player == 3: break
        assert t.ai()["steps"]
    assert t.s.player == 3
    with pytest.raises(T.Refused): t.ai()
    t.seats[3] = CAREFUL
    for _ in range(5000):
        if t.s.phase == veng.OVER: break
        v = t.ai()
    assert v["phase"] == "over"


def fake(obs, plays, n, turns=None):
    """A network which knows nothing, but not the same everywhere"""
    import numpy as np
    r = np.random.default_rng(int(obs.sum()))
    if turns is not None: turns[:] = 40
    p = r.random((len(n), max(1, n.max()))).astype(np.float32) * (np.arange(max(1, n.max())) < n[:, None])
    return r.dirichlet([4] * 4, len(n)).astype(np.float32), (p / np.maximum(p.sum(-1, keepdims=True), 1e-9)).astype(np.float32)


@pytest.fixture
def players(monkeypatch):
    import players as P
    sys.path.insert(0, str(Path(__file__).parents[1] / "ai"))
    monkeypatch.setattr(P, "NETWORKS", lambda name: fake)
    return P


def test_the_tree_is_sound(players):
    import time
    q = dict(kind="mcts", net="x", limit=dict(type="sims", value=3000), threads=3, memory=64)
    decisions = 0
    for s in positions(40, 3)[:14] + [veng.new_game(), veng.dice(veng.new_game(), 5, 3)]:
        for playing in (True, False):
            t = players.Mcts(q, s, playing)
            while t.simulations < 3000 and not t.finished: t.step()
            assert not playing or t.simulations < 3000 + 4 * 126
            t.settle()
            assert T.lib.solo_check(t.x) == 0
            assert abs(sum(t.chances) - 1) < 1e-4
            assert (t.play is None) == (s.phase != veng.PLAY)
            plays = veng.legal_plays(s) if s.phase == veng.PLAY else []
            if len(plays) > 1 and not any(p.result.winner == s.player for p in plays):   # the chances are those after the best play
                import ctypes as C
                seen = []
                for k in range(len(plays)):
                    v = (C.c_double * 4)(); seen.append((T.lib.solo_play(t.x, k, v), list(v)))
                assert seen[t.play][0] == max(n for n, _ in seen) and seen[t.play][1] == t.chances
                decisions += 1
            t.close()
    assert decisions > 5


def test_the_recorded_network_gives_the_same_answers():
    """All sizes, batches on their way together, and more plays than a recording has room for"""
    import ctypes as C
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available(): pytest.skip("needs a graphics card")
    sys.path.insert(0, str(Path(__file__).parents[1] / "ai"))
    from net import Net
    from recorded import Recorded
    from search import network
    import players as P
    torch.manual_seed(1)
    net = Net().cuda().eval()
    with torch.no_grad():
        for w in (net.v2.weight, net.p_out.weight): w.normal_(std=0.5)
    r = Recorded(net, 256)
    pairs = [(r.batch(), P.Batch(network(net), 256)) for _ in range(2)]
    many = sorted(positions(1500, 9), key=lambda s: -len(veng.legal_plays(s)))
    many = [s for s in many if len(veng.legal_plays(s)) <= 128]
    for k, crowded in ((1, 0), (16, 0), (17, 0), (200, 0), (256, 0), (10, 1), (256, 1), (3, 0)):
        for i, pair in enumerate(pairs):
            chosen = (many[i:i + 8] * k)[:k] if crowded else random.Random(k + i).sample(many, k)
            chosen[-1] = veng.new_game()            # a position without any play
            for b in pair:
                n = 0
                for j, s in enumerate(chosen):
                    x = T.lib.solo_new(s, 1e5, 1.5); T.lib.solo_down(x, 0, 1); c = C.c_int32()
                    at = b.row[n:]; T.lib.solo_encode(x, 0, 0, 1, b.obs[j:].ctypes.data, C.byref(c), b.plays[n:].ctypes.data, at.ctypes.data)
                    at[:c.value] = j; b.n[j] = c.value; n += c.value; T.lib.solo_free(x)
                if crowded and k == 256: assert n > 16 * 256
                b.start(k, n)
        for a, b in pairs:
            for x, y in zip(a.wait(), b.wait()): assert x.shape == y.shape and np.allclose(x, y, atol=0.02, rtol=0.02)


def test_the_memory_limit_stops_the_search(players):
    q = dict(kind="mcts", net="x", limit=dict(type="time", value=60), threads=2, memory=16)
    t = players.Mcts(q, veng.dice(veng.new_game(), 5, 3), False)
    for _ in range(3000):
        if t.finished: break
        t.step()
    assert t.stopped == "memory" and 15.9 * 2**20 <= t.memory <= 17 * 2**20 and T.lib.solo_check(t.x) == 0
    t.close()


def test_monte_carlo_agrees_with_plain_games(players):
    """The same win rates whatever the number of threads; a play which wins at once is found"""
    q = dict(kind="mc", heuristic="naive2", limit=dict(type="sims", value=4000), threads=1)
    s, rates = veng.new_game(), []
    for threads in (1, 4):
        t = players.MonteCarlo(dict(q, threads=threads), s, False)
        while t.simulations < 4000: t.step()
        rates.append(t.chances); t.close()
        assert abs(sum(t.chances) - 1) < 1e-9
    assert max(abs(a - b) for a, b in zip(*rates)) < 0.05
    wins = [(s, k) for s in positions(6000, 8) for k, p in enumerate(veng.legal_plays(s)) if p.result.winner == s.player]
    assert wins
    for s, _ in wins[:5]:
        for t in (players.MonteCarlo(q, s, True), players.Mcts(dict(q, kind="mcts", net="x", memory=16), s, True), players.Alone(dict(net="x"), s, True)):
            t.step(); assert veng.legal_plays(s)[t.play].result.winner == s.player and t.chances[s.player] == 1; t.close()


def one_stuck():
    """Family 1 has only its godfather, alone on the track: it always loses its turn. Family 0 has one soldier and its godfather"""
    s = veng.new_game([0, 1, 2, 3])
    for p, soldiers, sq in ((0, 1, 12), (1, 0, 20)): s.base[p], s.dead[p], s.gf[p], s.owner[sq], s.men[sq] = 0, 8 - soldiers, sq, p, veng.GF + soldiers
    assert veng.check(s) == 0 and not veng.lib.v_movable(s, 1) and veng.lib.v_movable(s, 0)
    return s


def lost(s, who):
    """Turns skipped after the one of `who`, by the definition"""
    k, p = 0, s.next[who]
    while s.phase == veng.THROW2 and p != s.player: k, p = k + 1, s.next[p]
    return k


def test_skipped_turns_count():
    table, r, skips = T.Table([dict(kind="human")] * 4, None, seed=3), random.Random(4), 0
    table.s = one_stuck()
    for _ in range(3000):
        s, before = table.s, table.turns
        if s.phase == veng.OVER: break
        if s.phase == veng.SHOT: table.shoot()
        elif s.phase == veng.PLAY: table.done = list(map(tuple, ((m.origin, m.steps, m.gf) for m in (lambda p: p.m[:p.n])(r.choice(veng.legal_plays(s)))))); table.finish([])
        else: table.throw(); assert table.turns == before + (s.phase == veng.THROW2); continue
        assert table.turns == before + lost(table.s, s.player); skips += table.turns - before
    assert skips > 5


def test_games_played_by_the_network(players, monkeypatch):
    """Results against the definition: with a network which mostly moves the godfathers, so that games are short"""
    def even(obs, plays, n, turns):
        turns.fill(30); w = max(1, n.max())
        p = np.where((plays[:, :w, [2, 5]] == 1).any(-1), 30, 1) * (np.arange(w) < n[:, None]).astype(np.float32)
        return np.full((len(n), 4), 0.25, np.float32), p / np.maximum(p.sum(-1, keepdims=True), 1)
    draw = lambda u: (lambda ps: r.choices(ps, [30 if any(m.gf for m in p.m[:p.n]) else 1 for p in ps])[0].result.copy())(list(veng.legal_plays(u)))
    monkeypatch.setattr(players, "NETWORKS", lambda name: even)
    monkeypatch.setattr(players.Deep, "MOST", 512); monkeypatch.setattr(players.Deep, "GAMES", 700); monkeypatch.setattr(players.Deep, "SEARCH", 300)
    r = random.Random(3)
    ends = [s for s in positions(4000, 9) if min(8 - d for d in s.dead) <= 3]
    choice = next(s for s in ends[20:] if len(veng.legal_plays(s)) > 2 and all(p.result.phase != veng.OVER for p in veng.legal_plays(s)))
    shot = next(p.result.copy() for s in ends[40:] for p in veng.legal_plays(s) if p.result.phase == veng.SHOT)
    for s in (choice, shot, one_stuck()):
        t = players.Deep(dict(net="x", threads=2), s, False); t.seed = 5
        while not t.flock: t.step()
        assert np.allclose(t.chances, t.m[t.best, :4], atol=0.02)       # nothing jumps when the games start
        while not t.finished: t.step()
        assert t.games == t.GAMES and abs(sum(t.chances) - 1) < 1e-6
        after = s if t.play is None else veng.legal_plays(s)[t.play].result
        wins, lengths, n = np.zeros(4), [], 400; both = 1 / n + 1 / t.games
        for g in range(n):
            u, turns = after.copy(), 0 if t.play is None else 1 + lost(after, s.player)
            while u.phase != veng.OVER:
                who = u.player
                if u.phase == veng.SHOT: u = veng.shoot(u, r.randrange(14))[0]; turns += lost(u, who)
                elif u.phase == veng.PLAY: u = draw(u); turns += lost(u, who)
                else: turns += u.phase == veng.THROW2; u = veng.dice(u, *sorted((r.randint(1, 6), r.randint(1, 6)), reverse=True)) if u.phase == veng.THROW2 else veng.dice(u, r.randint(1, 6), 0)
            wins += 0.25 if u.winner == 4 else np.arange(4) == u.winner; lengths.append(turns)
        mine = (np.array(t.chances) * (t.K + t.games) - t.K * t.m[t.best, :4]) / t.games
        length = (t.left * (t.K + t.games) - t.K * t.m[t.best, 4]) / t.games
        assert np.abs(mine - wins / n).max() < 4 * (0.25 * both)**0.5, (mine, wins / n)
        assert abs(length - np.mean(lengths)) < 4 * np.std(lengths) * both**0.5, (length, np.mean(lengths))
        t.close()


def test_turns_left(players):
    """Monte Carlo counts the turns like the table does, and each network gives its own estimate"""
    from arena import Player
    q = dict(kind="mc", heuristic="naive2", limit=dict(type="sims", value=4000), threads=2)
    between = next(p.result.copy() for s in positions(300, 4)[250:] for p in veng.legal_plays(s) if p.result.phase == veng.THROW2)   # simulations start between two turns
    for start in (veng.new_game(), between, one_stuck()):
        t = players.MonteCarlo(q, start, False); t.k, t.active, t.decision = 1, [0], False; t.starts[0] = start
        while t.simulations < 4000: t.step()
        t.close(); r, lengths = random.Random(1), []
        for g in range(400):
            table = T.Table([dict(kind="heuristic")] * 4, lambda seat, s, position: veng.legal_plays(s)[T.lib.p_choose(s, Player(players.HEURISTICS.index("naive2")), r.getrandbits(60))].moves, seed=g)
            table.s = start.copy()
            while table.s.phase != veng.OVER: table.ai()
            lengths.append(table.turns)
        assert abs(np.mean(lengths) - t.left) < 4 * np.std(lengths) / 20
    q = dict(net="x", limit=dict(type="sims", value=2000), threads=1, memory=64)
    t = players.Alone(q, veng.new_game(), False); t.step(); assert t.left == 40
    # The network says 40 everywhere: the search adds the turns ended on the way. The same average made here
    # by the definition, on a small tree: a throw, whose outcomes each have one estimate
    throws = [p.result.copy() for s in positions(200, 6) for p in list(veng.legal_plays(s))[:1] if p.result.phase == veng.THROW2]
    skips, alone = 0, one_stuck()                           # family 0 with only its godfather in base: a double leaves one play
    leave = alone.gf[0]; alone.owner[leave], alone.men[leave], alone.gf[0], alone.dead[0] = veng.NONE, 0, veng.BASE, 8
    assert veng.check(alone) == 0
    for s in throws[::15] + [alone]:
        out = [veng.dice(s, max(a, b), min(a, b)) for a in range(1, 7) for b in range(1, 7)]; want = 0
        for u in out:
            plays = list(veng.legal_plays(u)); w = any(p.result.winner == s.player for p in plays)
            if w: want += 1
            elif len(plays) == 1: v = plays[0].result; want += 1 if v.phase == veng.OVER else 40 + (v.phase == veng.THROW2) + lost(v, s.player); skips += lost(v, s.player)
            else: want += 40
        x = T.lib.solo_new(s, 1e7, 1.5)
        def answer(k):
            b, d = players.Batch(fake, k), lambda a: a.ctypes.data
            T.lib.solo_encode(x, 0, 0, k, d(b.obs), d(b.n), d(b.plays), d(b.row)); b.start(k, T.lib.solo_plays(x, 0))
            T.lib.solo_up(x, 0, *map(d, b.wait()))
        answer(T.lib.solo_down(x, 0, 1)); answer(T.lib.solo_down(x, 0, 21))        # one visit to every outcome
        assert abs(T.lib.solo_left(x) - want / 36) < 1e-3 and T.lib.solo_check(x) == 0; T.lib.solo_free(x)
    assert len(throws) > 60 and skips > 0


def test_the_analyst_follows_the_table(players):
    import time
    p = players.Players()
    p.analyst.configure(dict(kind="mc", heuristic="naive2", limit=dict(type="sims", value=500), threads=2, memory=16))
    t = T.Table([dict(kind="analysis")] * 4, p.choose, seed=2)
    p.analyst.look(t.s, t.position)
    for _ in range(12):
        v = t.ai(); p.analyst.look(t.s, t.position)
        assert v["position"] == t.position
    before = None
    for _ in range(100):
        a = p.analyst.answer
        if a and before and a["simulations"] > before: break
        before = before or (a and a["simulations"]); time.sleep(0.03)
    assert a["position"] == t.position and a["simulations"] > before      # it goes on by itself
    p.analyst.configure(dict(kind="off"))
    if t.s.phase in (veng.THROW2, veng.THROW1): t.throw(human=False)
    if t.s.phase == veng.PLAY and len(veng.legal_plays(t.s)) > 1:
        with pytest.raises(T.Refused): t.ai()


def test_the_analyst_pauses_and_the_game_ends(players):
    """It stops working when no page asks, goes on after, and rests when the game is ended"""
    import time
    import server
    g = server.Game(); a = g.players.analyst; a.AWAY = 0.4
    n = lambda: a.answer["simulations"] if a.answer else 0
    def works(ask):
        """More simulations in the next seconds?"""
        x, end = n(), time.time() + 5
        while time.time() < end and n() <= x: ask(); time.sleep(0.02)
        return n() > x
    with pytest.raises(T.Refused): g.call("end", {})
    seats, ask = [dict(kind="human")] * 4, lambda: g.call("estimate", {})
    g.call("analysis", dict(player=dict(kind="mc", heuristic="naive2", threads=2)))
    first = g.call("new", dict(seats=seats))
    assert works(ask)
    time.sleep(1); x = n(); time.sleep(0.5)
    assert n() == x > 0                                    # nobody looks
    assert works(ask)                                      # the same thinking goes on
    assert n() > x
    with pytest.raises(T.Refused): g.call("end", dict(game=first["game"] + 1))
    assert g.call("end", dict(game=first["game"])) == dict(ended=True)
    time.sleep(0.3)
    assert a.answer is None and not g.call("players", {})["playing"]
    with pytest.raises(T.Refused): g.call("state", {})
    second = g.call("new", dict(seats=seats))
    assert second["position"] > first["position"] and second["game"] > first["game"] and works(ask)
    g.call("end", dict(game=second["game"]))


def test_the_best_move_is_shown_only_when_another_was_played(players):
    """While the play can be taken back, then after it, until the next decision of a person"""
    p = players.Players()
    r, a, rnd = players.Review(p.analyst), p.analyst, random.Random(4)
    t, same, other = T.Table([dict(kind="human")] * 3 + [CAREFUL], p.choose, seed=6), 0, 0
    r.follow(t)
    for _ in range(4000):
        if t.s.phase == veng.OVER: break
        if t.seats[t.s.player]["kind"] != "human": t.ai()
        elif t.s.phase in (veng.THROW2, veng.THROW1): t.throw()
        elif t.s.phase == veng.SHOT: t.shoot()
        else:
            s, position, plays = t.s.copy(), t.position, veng.legal_plays(t.s)
            assert r.best() is None
            best, mine = rnd.randrange(len(plays)), rnd.choice(plays)
            if rnd.random() < 0.4: mine = plays[best]
            a.answer = dict(position=position, play=best, simulations=7)
            for o, k, g in mine.moves:
                x = next(x for x in T.next_moves(t.s, t.done) if (x["origin"], x["steps"], x["gf"]) == (o, k, g))
                t.move(x["origin"], x["to"], x["gf"]); r.follow(t)
                if t.position != position: break
            differs = bytes(mine.result) != bytes(plays[best].result)
            def right():
                b = r.best()
                assert (b is not None) == differs
                if b:
                    assert b["before"] == T.as_dict(s) and len(b["moves"]) == len(plays[best].moves)
                    end = veng.play(s, plays[best].moves)[0]
                    assert all(b["moves"][-1]["state"][k] == T.as_dict(end)[k] for k in ("owner", "men", "gf", "base", "dead", "host"))
            if t.position == position:
                right()
                if rnd.random() < 0.2:                      # taken back: nothing to show
                    t.undo(); r.follow(t); assert r.best() is None or t.done
                    while t.done: t.undo(); r.follow(t)
                    for o, k, g in mine.moves:
                        x = next(x for x in T.next_moves(t.s, t.done) if (x["origin"], x["steps"], x["gf"]) == (o, k, g))
                        t.move(x["origin"], x["to"], x["gf"]); r.follow(t)
                    right()
                t.validate(); r.follow(t)
            a.answer = dict(position=t.position, play=None, simulations=1)     # it thinks about what follows
            right(); same += not differs; other += differs
            continue
        r.follow(t)
    assert same > 20 and other > 20


@pytest.mark.parametrize("kind", ["net", "mcts", "mc"])
def test_the_cost_of_a_move(players, kind):
    """Best against a play: a win at once against anything else costs what is missing to 100%; swapped, the opposite"""
    import time
    q = dict(kind=kind, net="x", heuristic="naive2", limit=dict(type="sims", value=3000), threads=2, memory=256)
    j, n, most = players.Judge(), 0, 0

    def ask(*a):
        for _ in range(1000):
            x = j.ask(*a)
            if x: assert "error" not in x; return x
            time.sleep(0.01)
        assert False, "no answer"
    for k, s in enumerate(positions(6000, 8)):
        plays = veng.legal_plays(s)
        win = [p.result for p in plays if p.result.winner == s.player]
        rest = [p.result for p in plays if p.result.winner != s.player]
        if not win or not rest: continue
        a, b = ask(2 * k, q, s.player, win[0], rest[0]), ask(2 * k, q, s.player, rest[0], win[0])
        # One of these positions is won 99.98% of the time anyway: all the Monte Carlo games may be won, and the cost is 0
        assert 0 <= a["cost"] <= 1 and b["cost"] <= 0 and (kind == "mc" or a["cost"] > 0 > b["cost"])
        if kind == "mc": most = max(most, a["cost"])
        assert (a["margin"] is not None) == (kind == "mc")
        if kind == "net": assert abs(a["cost"] + b["cost"]) < 1e-6
        n += 1
        if n == 4: break
    assert n == 4 and (kind != "mc" or most > 0.1)


def test_the_verdict(players):
    p = players.Players(); r = players.Review(p.analyst)
    s = next(s for s in positions(300, 2) if len(veng.legal_plays(s)) > 3)
    plays, q = veng.legal_plays(s), dict(kind="net", net="x")
    r.last = dict(position=1, s=s, dice=[1, 2], played=bytes(plays[0].result), answer=dict(position=1, play=0, simulations=0, q=q))
    assert r.verdict() == dict(kind="best") and r.best() is None
    r.last["answer"]["play"] = 1
    v = r.verdict()
    for _ in range(300):
        if v["kind"] != "judging": break
        import time; time.sleep(0.01); v = r.verdict()
    assert v["kind"] == "other" and -1 <= v["cost"] <= 1 and 0 <= v["before"] <= 1 and r.best()
    a = r.verdict()["move"]; r.last["played"] = bytes(plays[2].result)      # the page laughs once at each move
    while (v := r.verdict())["kind"] == "judging": time.sleep(0.01)
    assert v["move"] != a
