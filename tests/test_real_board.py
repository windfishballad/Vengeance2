"""Following a game played on a real board: men put anywhere, turn, dice and wheel given, everything taken back."""
import random
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "game"))
import table as T
import veng
from test_game import positions

HUMANS = [dict(kind="human")] * 4


def put_all(*men):
    """From the start: (player, gf, place) one after the other"""
    t = T.RealTable()
    for p, gf, to in men: t.put(p, gf, "base", to)
    return t


def test_a_man_goes_anywhere():
    t = put_all((0, 0, "sq:5"), (0, 1, "sq:5"), (1, 0, "dead"))
    s = t.s
    assert (s.owner[5], s.men[5], s.base[0], s.gf[0]) == (0, 5, 7, 5) and (s.dead[1], s.base[1]) == (1, 7)
    t.put(0, 1, "sq:5", "base"); t.put(1, 0, "dead", "sq:27"); t.put(0, 0, "sq:5", "sq:2")
    s = t.s
    assert s.gf[0] == veng.BASE and s.owner[5] == veng.NONE and (s.owner[2], s.men[2]) == (0, 1) and (s.dead[1], s.owner[27]) == (0, 1)
    assert veng.check(s) == 0


def test_landing_as_in_the_rules():
    t = put_all((1, 1, "sq:5"), (0, 0, "sq:5"))                         # a lone enemy, even a godfather: hostage
    assert (t.s.owner[5], t.s.host[5], t.s.host_gf[5], t.s.gf[1]) == (0, 1, 1, 5)
    t.put(0, 0, "sq:5", "sq:6")                                         # his captor leaves
    assert (t.s.owner[5], t.s.men[5], t.s.host[5]) == (1, veng.GF, veng.NONE)
    t = put_all((1, 0, "sq:5"), (0, 0, "sq:5"), (1, 0, "sq:5"))         # freed: the captor dies
    assert (t.s.owner[5], t.s.men[5], t.s.dead[0]) == (1, 2, 1)
    t = put_all((1, 0, "sq:5"), (0, 0, "sq:5"), (0, 0, "sq:5"))         # a second man of the captor: the hostage dies
    assert (t.s.owner[5], t.s.men[5], t.s.host[5], t.s.dead[1]) == (0, 2, veng.NONE, 1)
    t = put_all((1, 0, "sq:5"), (0, 0, "host:5"))                       # straight into the jail
    assert (t.s.owner[5], t.s.host[5]) == (1, 0)
    t = put_all((1, 0, "host:5"))                                       # nobody there to hold him
    assert (t.s.owner[5], t.s.host[5]) == (1, veng.NONE)


def test_a_godfather_dies():
    t = put_all((0, 1, "sq:8"), (0, 0, "sq:8"), (1, 0, "sq:9"), (0, 0, "sq:9"))
    v = t.put(0, 1, "sq:8", "dead")
    assert (t.s.gf[0], t.s.base[0], t.s.dead[0]) == (veng.BASE, 3, 5) and v["steps"][0]["to"] == "base"
    assert (t.s.owner[9], t.s.host[9]) == (1, veng.NONE)                # his hostage is free


@pytest.mark.parametrize("men,p,to", [
    ([(1, 0, "sq:5"), (1, 0, "sq:5")], 0, "sq:5"), ([(1, 0, "sq:5"), (1, 0, "sq:5")], 0, "host:5"),
    ([(0, 0, "sq:5"), (0, 0, "sq:5"), (0, 0, "sq:5")], 0, "sq:5"), ([(1, 0, "sq:5"), (2, 0, "sq:5")], 0, "sq:5"), ([], 0, "sq:28"), ([], 0, "moon")])
def test_refused(men, p, to):
    t = put_all(*men)
    before = bytes(t.s)
    with pytest.raises(T.Refused): t.put(p, 0, "base", to)
    assert bytes(t.s) == before and len(t.past) == len(men)


def test_any_sequence_is_sound_and_can_be_taken_back():
    r, start, done, refused = random.Random(1), positions(40, 7), 0, 0
    places = ["base", "dead"] + [f"{k}:{i}" for k in ("sq", "host") for i in range(28)]
    for s in start:
        t = T.RealTable(s)
        seen = [bytes(t.s)]
        for _ in range(60):
            here = [(p, g, w) for p in range(4) for g in (0, 1) for w in places if man_there(t.s, p, g, w)]
            p, g, w = r.choice(here)
            try: t.put(p, g, w, r.choice(places))
            except T.Refused: refused += 1; continue
            assert veng.check(t.s) == 0
            if len(t.past) == len(seen): seen.append(bytes(t.s)); done += 1
        while t.past: assert bytes(t.s) == seen.pop(); t.undo()
        assert bytes(t.s) == bytes(s)
    assert done > 1000 and refused > 100


def man_there(s, p, g, w):
    k, _, i = w.partition(":")
    if k == "base": return s.gf[p] == veng.BASE if g else s.base[p] > 0
    if k == "dead": return not g and s.dead[p] > 0
    i = int(i)
    return s.host[i] == p and s.host_gf[i] == g if k == "host" else s.owner[i] == p and bool(s.men[i] & (veng.GF if g else 3))


def test_the_turn():
    t = T.RealTable()
    t.turn(2, "play", [2, 5]); assert (t.s.player, t.s.phase, t.s.d1, t.s.d2, t.s.extra) == (2, veng.PLAY, 5, 2, 0) and t.dice == [2, 5]
    t.turn(2, "play", [4, 4]); assert t.s.extra == 1
    t.turn(2, "play", [3], one=True); assert (t.s.d1, t.s.d2, t.s.extra) == (3, 0, 0)
    t.turn(1, "throw", one=True); assert t.s.phase == veng.THROW1
    t.turn(1, "shoot", shots=2, extra=True); assert (t.s.phase, t.s.shots, t.s.extra) == (veng.SHOT, 2, 1)
    t.shoot(wheel=20); assert t.wheel == 6 and t.s.shots == 1
    t.shoot(wheel=3); assert t.s.phase == veng.THROW1 and t.s.player == 1
    t.turn(0, "throw", order=[0, 2, 1, 3]); assert list(t.s.next) == [2, 3, 1, 0]
    for bad in (dict(phase="play", dice=[1]), dict(phase="play", dice=[1, 7]), dict(phase="dance"), dict(phase="throw", order=[0, 0, 1, 2]), dict(phase="shoot", shots=3)):
        with pytest.raises(T.Refused): t.turn(0, **bad)


def test_by_the_rules_the_same_as_the_engine():
    """Whole games with the dice and the wheel given: the same positions as the engine; and back to the start"""
    r = random.Random(3)
    for _ in range(5):
        t, e = T.RealTable(), veng.new_game()
        for _ in range(150):
            assert bytes(t.s) == bytes(e)
            if e.phase == veng.OVER: break
            if e.phase == veng.SHOT: w = r.randrange(14); t.shoot(wheel=w + 14 * r.randrange(2)); e = veng.shoot(e, w)[0]
            elif e.phase == veng.PLAY: m = r.choice(veng.legal_plays(e)).moves; t.follow(m); e = veng.play(e, m)[0]
            else:
                one = e.phase == veng.THROW1; d = [r.randint(1, 6) for _ in range(2 - one)]
                t.turn(e.player, "play", d, one=one); e = veng.dice(e, max(d), 0 if one else min(d))
        t.past = t.past[-499:]
        while t.past: t.undo()
        assert bytes(t.s) == bytes(veng.new_game())


def test_the_server():
    """From a game against AIs to a real board and back; the best move is known before anything is played"""
    from server import Game
    g = Game()
    mc = dict(kind="mc", heuristic="careful_tree", threads=2)
    g.call("analysis", dict(player=mc))
    v = g.call("new", dict(seats=HUMANS, order=[0, 1, 2, 3], seed=1))
    v = g.call("throw", dict(game=v["game"]))
    kept, k = v["state"], v["game"]
    v = g.call("real", {}); i = v["game"]
    assert v["real"] and v["left"] and v["state"] == kept and v["dice"]
    with pytest.raises(T.Refused): g.call("throw", dict(game=k))
    v = g.call("put", {"game": i, "player": 1, "gf": 0, "from": "base", "to": "sq:20"})
    v = g.call("turn", dict(game=i, player=1, phase="play", dice=[6, 1], order=[0, 1, 2, 3]))
    assert v["undo"] == 2 and v["human"]
    end = time.time() + 20
    while time.time() < end:
        b = g.call("estimate", {})["best"]
        if b and b["position"] == v["position"]: break
        time.sleep(0.05)
    assert b["position"] == v["position"] and b["moves"]
    shown = g.call("best", dict(game=i))["best"]
    assert shown["before"] == v["state"] and shown["dice"] == [6, 1]
    with pytest.raises(T.Refused): g.call("follow", dict(game=i, position=v["position"] - 1))
    w = g.call("follow", dict(game=i, position=v["position"]))
    assert w["position"] > v["position"] and w["phase"] != "play"
    u = g.call("undo", dict(game=i))
    assert u["state"] == v["state"] and u["dice"] == [6, 1] and u["position"] > w["position"]
    b = g.call("return", dict(game=i))
    assert "real" not in b and b["state"] == kept and b["position"] > u["position"]
    g.call("end", dict(game=b["game"]))
    assert g.call("real", {})["state"] == T.as_dict(veng.new_game())
