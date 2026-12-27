"""One game at the table: the four seats, the dice, the wheel. The rules are those of sim/engine.cpp."""
import ctypes as C
import os
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "sim"))
import arena
import veng
from veng import Events, Move, State


class Step(C.Structure):
    _fields_ = [(k, C.c_uint8) for k in ("origin", "steps", "gf", "to", "extend")]


def load():
    so = HERE / "libgame.so"
    src = [HERE / "game.cpp", ROOT / "ai" / "search.cpp", ROOT / "ai" / "games.cpp"] + [ROOT / "sim" / f for f in ("engine.cpp", "arena.cpp", "heuristics.hpp", "win_chance.hpp", "luck.hpp")]
    if not so.exists() or so.stat().st_mtime < max(f.stat().st_mtime for f in src):
        new = HERE / f"libgame.{os.getpid()}.so"
        subprocess.run([sys.executable, "-m", "ziglang", "c++", "-std=c++17", "-O3", "-march=native", "-fno-sanitize=undefined",
                        "-shared", "-fPIC", str(src[0]), "-o", str(new)], check=True)
        new.replace(so)     # a server still running keeps its own version
    l, S, M = C.CDLL(str(so)), C.POINTER(State), C.POINTER(Move)
    l.p_moves.argtypes = [S, M, C.c_int, C.POINTER(Step)]
    l.p_complete.argtypes = [S, M, C.c_int]
    l.p_partial.argtypes = [S, M, C.c_int, S, C.POINTER(Events)]
    l.p_choose.argtypes = [S, arena.Player, C.c_uint64]
    p, i, d = C.c_void_p, C.c_int, C.c_double
    l.mc_candidates.argtypes = [S, i, i, C.c_uint64, S, p]
    l.mc_run.argtypes = [S, i, i, C.c_uint64, C.c_int64, i, p, p]
    l.solo_new.restype, l.solo_new.argtypes = p, [S, d, C.c_float]
    l.solo_free.argtypes, l.solo_check.argtypes = [p], [p]
    l.solo_down.argtypes, l.solo_encode.argtypes, l.solo_up.argtypes = [p, i, i], [p, i, i, i, p, p, p, p], [p, i, p, p, p]
    l.solo_plays.argtypes = [p, i]
    l.solo_left.restype, l.solo_left.argtypes = d, [p]
    l.solo_result.argtypes, l.solo_play.argtypes = [p, p, p, p], [p, i, p]
    l.a_name.restype = C.c_char_p
    names = []
    while (n := l.a_name(len(names))): names.append(n.decode())
    return l, names


lib, HEURISTICS = load()


def array(moves):
    return (Move * 2)(*[Move(*m) for m in moves])


def next_moves(s, done):
    out = (Step * 256)()
    n = lib.p_moves(s, array(done), len(done), out)
    return [{k: getattr(x, k) for k, _ in Step._fields_} for x in out[:n]]


def complete(s, done):
    return lib.p_complete(s, array(done), len(done))


def partial(s, done):
    """Position after these moves, the last one's outcome and events"""
    t, ev, before = State(), Events(), Events()
    lib.p_partial(s, array(done[:-1]), max(0, len(done) - 1), t, before)
    o = lib.p_partial(s, array(done), len(done), t, ev)
    return t, o, events(ev)[before.n:]


def shown(s, moves):
    """The moves of a play one by one, for the page to animate"""
    steps = []
    for k, (origin, _, gf) in enumerate(moves, 1):
        t, _, ev = partial(s, moves[:k])
        steps.append(dict(kind="move", player=s.player, origin=origin, to=ev[0]["to"], gf=gf, events=ev, state=as_dict(t)))
    return steps


def events(ev):
    return [dict(type=veng.EVENTS[e.type], player=e.player, square=e.square, gf=e.gf, to=e.to) for e in ev.e[:ev.n]]


def as_dict(s):
    return {k: (list(v) if hasattr(v := getattr(s, k), "__len__") else v) for k, _ in State._fields_}


class Refused(Exception):
    """The message is shown to the player"""


class Table:
    """seats: who plays for each family, {"kind": "human"} or an AI (players.py). choose(seat, state) -> moves"""

    def __init__(self, seats, choose, order=None, seed=None):
        self.random = random.Random(seed) if seed is not None else random.SystemRandom()
        self.seats, self.choose = list(seats), choose
        self.order = list(order) if order else self.random.sample(range(4), 4)
        self.s, self.done, self.number, self.position = veng.new_game(self.order), [], 0, 1
        self.dice, self.wheel = [], None        # last throw and last shot, to show them
        self.turns = 0                          # started so far, one player at a time

    # What the page needs
    def view(self, steps=()):
        self.number += 1
        s, shown = self.s, self.s
        moves, state = [], 0
        if s.phase == veng.PLAY:
            if self.done: shown = partial(s, self.done)[0]
            moves, state = next_moves(s, self.done), complete(s, self.done)
        used = []
        for _, k, _ in self.done:
            if len(self.dice) == 2 and k == sum(self.dice): used = [0, 1]
            else: used.append(next(i for i, d in enumerate(self.dice) if d == k and i not in used))
        return dict(number=self.number, position=self.position, turns=self.turns, state=as_dict(shown), steps=list(steps), seats=self.seats, order=self.order,
                    human=s.phase != veng.OVER and self.seats[s.player]["kind"] == "human", phase=veng_phase(s),
                    dice=self.dice, used=used, moves=moves, complete=state, undo=len(self.done))

    def check(self, *phases, human=True):
        if self.s.phase not in phases: raise Refused("not now")
        if (self.seats[self.s.player]["kind"] == "human") != human: raise Refused("another player is playing")

    def throw(self, human=True):
        self.check(veng.THROW2, veng.THROW1, human=human)
        two, who = self.s.phase == veng.THROW2, self.s.player
        self.turns += two
        self.dice = [self.random.randint(1, 6) for _ in range(1 + two)]
        # The engine lists the plays with the higher die first: the network has learnt that order
        self.s, self.done = veng.dice(self.s, max(self.dice), min(self.dice) if two else 0), []
        self.position += 1
        return self.view([dict(kind="throw", player=who, dice=self.dice)])

    def move(self, origin, to, gf):
        self.check(veng.PLAY)
        for m in next_moves(self.s, self.done):
            if (m["origin"], m["to"], m["gf"]) == (origin, to, int(gf)): break
        else: raise Refused("this man can't go there")
        if m["extend"]: self.done = [(self.done[0][0], self.done[0][1] + m["steps"], 0)]
        else: self.done.append((origin, m["steps"], m["gf"]))
        t, o, ev = partial(self.s, self.done)
        step = dict(kind="move", player=self.s.player, origin=origin, to=to, gf=int(gf), events=ev, state=as_dict(t), jump=bool(m["extend"]))   # jump: replaces the move before
        if o in (2, 3): return self.finish([step])   # his godfather is dead, or he has won: the play is over
        return self.view([step])

    def undo(self):
        self.check(veng.PLAY)
        if not self.done: raise Refused("nothing to take back")
        self.done.pop()
        return self.view([dict(kind="undo")])

    def validate(self):
        self.check(veng.PLAY)
        c = complete(self.s, self.done)
        if c == 2: raise Refused("only this soldier can use the other die: he has to go on")
        if c == 0: raise Refused("another man can still move")
        return self.finish([])

    def finish(self, steps):
        n = len(self.done)
        shown = [e for k in range(1, n + 1) for e in partial(self.s, self.done[:k])[2]]
        self.s, ev = veng.play(self.s, self.done)
        self.done = []
        self.position += 1
        return self.view(steps + [dict(kind="end", events=events(ev)[len(shown):], state=as_dict(self.s))])

    def shoot(self, human=True, backward=False):
        self.check(veng.SHOT, human=human)
        who, before, self.wheel = self.s.player, self.s, self.random.randrange(14)
        self.s, ev = veng.shoot(self.s, self.wheel)
        self.position += 1
        # The arm has two ends: which one stops where is only for show
        return self.view([dict(kind="shot", player=who, wheel=self.wheel, half=self.random.randrange(2), backward=bool(backward),
                               within=self.random.random(), events=events(ev), state=as_dict(self.s), shots=before.shots - 1)])

    def ai(self):
        """One action of the AI who has to play: throw, play or shoot"""
        s = self.s
        if s.phase in (veng.THROW2, veng.THROW1): return self.throw(human=False)
        if s.phase == veng.SHOT: return self.shoot(human=False, backward=self.random.random() < 0.3)
        self.check(veng.PLAY, human=False)
        self.done = [tuple(m) for m in self.choose(self.seats[s.player], s, self.position)]
        return self.finish(shown(s, self.done))


def veng_phase(s):
    return ["throw", "throw", "play", "shoot", "over"][s.phase]
