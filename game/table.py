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
    src = [HERE / "game.cpp", ROOT / "ai" / "search.cpp", ROOT / "ai" / "games.cpp"] + [ROOT / "sim" / f for f in ("engine.cpp", "arena.cpp", "heuristics.hpp", "win_chance.hpp", "luck.hpp", "nnue.hpp")]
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
    l.flock_new.restype, l.flock_new.argtypes = p, [S, p, i, C.c_uint64, C.c_int64, i]
    l.flock_free.argtypes, l.flock_begin.argtypes, l.flock_drop.argtypes = [p], [p, i, i], [p, i]
    l.flock_list.argtypes, l.flock_encode.argtypes = [p, i, i, i, p, p], [p, i, p, i, i, p, p, p, p]
    l.flock_up.argtypes, l.flock_result.argtypes = [p, i, p, i, i, p, p, p], [p, p, p]
    l.flock_pairs.restype, l.flock_pairs.argtypes = C.c_int64, [p, i, i, i, p]
    l.a_nnue.argtypes = [i, C.c_char_p, i]
    l.quick_run.argtypes = [S, i, i, C.c_uint64, C.c_int64, i, i, p, p, p]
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


def skipped(s, ev):
    """Turns lost by players who can't move. In a draw nobody can, and the game is over"""
    return 0 if s.phase == veng.OVER else sum(e["type"] == "skipped" for e in events(ev))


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
        self.turns = 0                          # started so far, one player at a time; a skipped player's turn counts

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
                    dice=self.dice, used=used, moves=moves, complete=state, undo=len(self.done), done=len(self.done))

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
        self.turns += skipped(self.s, ev)
        self.done = []
        self.position += 1
        return self.view(steps + [dict(kind="end", events=events(ev)[len(shown):], state=as_dict(self.s))])

    def shoot(self, human=True, backward=False, wheel=None):
        self.check(veng.SHOT, human=human)
        who, before, self.wheel = self.s.player, self.s, self.random.randrange(14) if wheel is None else wheel
        self.s, ev = veng.shoot(self.s, self.wheel)
        self.turns += skipped(self.s, ev)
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


# ---------------------------------------------------------------- a game played on a real board
def leave(s, sq):
    """The last man has left the square: the hostage he held is free"""
    s.owner[sq], s.men[sq] = s.host[sq], 0 if s.host[sq] == veng.NONE else veng.GF if s.host_gf[sq] else 1
    s.host[sq], s.host_gf[sq] = veng.NONE, 0


def bury(s, p):
    """A godfather is dead: his family starts again with him and three soldiers"""
    for sq in range(28):
        if s.host[sq] == p: s.host[sq], s.host_gf[sq] = veng.NONE, 0
        if s.owner[sq] == p: leave(s, sq)
    s.gf[p], s.base[p], s.dead[p] = veng.BASE, 3, 5


def put(s, p, gf, origin, to):
    """Takes a man from a place and puts him on another: "base", "dead", "sq:12", "host:12" (hostage). No
    dice and no turns, but a square keeps to what the rules allow. Returns the position and his place"""
    t, one = s.copy(), veng.GF if gf else 1
    if origin == to: return t, to
    (a, _, i), (b, _, j) = origin.partition(":"), to.partition(":")
    i, j = int(i or 0), int(j or 0)
    if a not in ("base", "dead", "sq", "host", "win") or b not in ("base", "dead", "sq", "host") or not (0 <= p < 4 and 0 <= i < 28 and 0 <= j < 28): raise Refused("unknown place")
    if t.phase == veng.OVER:
        if t.winner < 4 and a != "win": raise Refused("the game is over: undo, or move the winner first")
        t.phase, t.winner = veng.THROW2, 255
    there = {"base": t.gf[p] == veng.BASE if gf else t.base[p] > 0, "dead": not gf and t.dead[p] > 0, "win": gf and s.winner == p,
             "sq": t.owner[i] == p and (t.men[i] & veng.GF if gf else t.men[i] & 3), "host": t.host[i] == p and t.host_gf[i] == gf}[a]
    if not there: raise Refused("this man is not there")
    if a == "sq":
        t.men[i] -= one
        if not t.men[i]: leave(t, i)
    elif a == "host": t.host[i], t.host_gf[i] = veng.NONE, 0
    elif not gf: getattr(t, a)[p] -= 1

    if b == "base":
        if gf: t.gf[p] = veng.BASE
        else: t.base[p] += 1
    elif b == "dead":
        if gf: bury(t, p); return t, "base"
        t.dead[p] += 1
    else:
        o, men = t.owner[j], (t.men[j] & 3) + (t.men[j] >> 2)
        if b == "host" and o not in (p, veng.NONE):
            if men > 1: raise Refused("only a man alone can hold a hostage")
            if t.host[j] != veng.NONE: raise Refused("there is already a hostage on this square")
            t.host[j], t.host_gf[j] = p, gf
        else:           # as if he landed there
            b = "sq"
            if o == p:
                if men > 2: raise Refused("there are already three men on this square")
                h, father = t.host[j], t.host_gf[j]
                t.host[j], t.host_gf[j] = veng.NONE, 0
                if h != veng.NONE:
                    if father: bury(t, h)
                    else: t.dead[h] += 1
            elif o != veng.NONE:
                if t.host[j] == p:
                    father = t.men[j] == veng.GF
                    if father: bury(t, o)
                    else: t.dead[o] += 1; leave(t, j)
                elif t.host[j] != veng.NONE: raise Refused("this square has a hostage who isn’t his")
                elif men > 1: raise Refused("he would die there: put him beside the board")
                else: t.host[j], t.host_gf[j], t.men[j] = o, int(t.men[j] == veng.GF), 0
            t.owner[j] = p; t.men[j] += one
        if gf: t.gf[p] = j
    if veng.check(t): raise Refused("this position is not possible")
    return t, b if b in ("base", "dead") else f"{b}:{j}"


class RealTable(Table):
    """A game played on a real board, followed here for its analysis: the men can be put anywhere, the turn, the
    dice and the wheel are given, and everything can be taken back"""

    def __init__(self, s=None, order=(0, 1, 2, 3), position=1):
        super().__init__([dict(kind="human")] * 4, None, order)
        if s is not None: self.s = s.copy()
        self.position, self.past = position, []

    def view(self, steps=()): return dict(super().view(steps), real=True, undo=len(self.past), turns=0)

    def keep(self, action):
        """Does something which can be taken back"""
        s, before = bytes(self.s), (self.s.copy(), list(self.dice), list(self.done), list(self.order))
        action()
        if bytes(self.s) == s and before[1:] == (self.dice, self.done, self.order): return False
        self.past = self.past[-499:] + [before]
        return True

    def after(self, action):
        out = {}
        self.keep(lambda: out.update(action()))
        return dict(out, undo=len(self.past))

    def move(self, *a): return self.after(lambda: Table.move(self, *a))
    def validate(self): return self.after(lambda: Table.validate(self))
    def throw(self, human=True): raise Refused("choose the dice")

    def shoot(self, human=True, backward=False, wheel=None):
        if wheel is None or not 0 <= wheel < 28: raise Refused("choose the square hit")
        return self.after(lambda: Table.shoot(self, wheel=wheel % 14))

    def undo(self):
        if not self.past: raise Refused("nothing to take back")
        s, (self.s, self.dice, self.done, self.order) = bytes(self.s), self.past.pop()
        self.position += bytes(self.s) != s
        return self.view([dict(kind="undo")])

    def change(self, s, dice, order, steps):
        def do(): self.position += bytes(s) != bytes(self.s); self.s, self.dice, self.order, self.done = s, dice, order, []
        self.keep(do)
        return self.view(steps)

    def whole(self):
        if self.done: raise Refused("validate this move or undo it first")

    def put(self, p, gf, origin, to):
        self.whole()
        s, at = put(self.s, p, gf, origin, to)
        return self.change(s, self.dice, self.order, [dict(kind="put", player=p, gf=gf, to=at, state=as_dict(s))])

    def turn(self, player, phase, dice=(), one=False, shots=1, extra=False, order=None):
        """Whose turn it is and what comes next. phase: throw, play (with the dice thrown) or shoot"""
        self.whole()
        if self.s.phase == veng.OVER: raise Refused("the game is over: undo, or move the winner first")
        order, dice, s = list(order or self.order), [int(d) for d in dice], self.s.copy()
        if sorted(order) != [0, 1, 2, 3] or player not in order: raise Refused("bad order of play")
        for k in range(4): s.next[order[k]] = order[(k + 1) % 4]
        s.player, s.d1, s.d2, s.shots, s.extra = player, 0, 0, 0, 0
        s.phase = veng.THROW1 if one else veng.THROW2
        if phase == "play":
            if len(dice) != 2 - bool(one) or not all(1 <= d <= 6 for d in dice): raise Refused("bad dice")
            s = veng.dice(s, max(dice), 0 if one else min(dice))
        elif phase == "shoot":
            if shots not in (1, 2): raise Refused("one or two shots")
            s.phase, s.shots, s.extra = veng.SHOT, shots, int(bool(extra))
        elif phase != "throw": raise Refused("unknown phase")
        return self.change(s, dice if phase == "play" else [], order, [])

    def reset(self):
        self.whole()
        s = veng.new_game(self.order)
        return self.change(s, [], self.order, [dict(kind="reset", state=as_dict(s))])

    def follow(self, moves):
        """Plays these moves, instead of those already made"""
        self.check(veng.PLAY)
        def do(): self.done = [tuple(m) for m in moves]; return self.finish(shown(self.s, self.done))
        return self.after(do)
