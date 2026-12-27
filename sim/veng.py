"""Python access to the rules engine (engine.cpp). Build it first: python sim/build.py"""
import ctypes as C
from pathlib import Path

BASE, NONE, GF = 28, 4, 4
THROW2, THROW1, PLAY, SHOT, OVER = range(5)
EVENTS = ["move", "hostage taken", "freed", "killed", "back", "wheel",
          "godfather killed", "win", "draw", "skipped"]
U8 = C.c_uint8


class State(C.Structure):
    _fields_ = [("owner", U8 * 28), ("men", U8 * 28), ("host", U8 * 28), ("host_gf", U8 * 28),
                ("base", U8 * 4), ("dead", U8 * 4), ("gf", U8 * 4), ("next", U8 * 4),
                ("player", U8), ("phase", U8), ("d1", U8), ("d2", U8),
                ("shots", U8), ("extra", U8), ("winner", U8)]

    def copy(self):
        return State.from_buffer_copy(self)


class Move(C.Structure):
    _fields_ = [("origin", U8), ("steps", U8), ("gf", U8)]


class Play(C.Structure):
    _fields_ = [("n", U8), ("m", Move * 2), ("result", State)]

    @property
    def moves(self):
        return tuple((m.origin, m.steps, m.gf) for m in self.m[:self.n])


class Event(C.Structure):
    _fields_ = [("type", U8), ("player", U8), ("square", U8), ("gf", U8), ("to", U8)]


class Events(C.Structure):
    _fields_ = [("n", C.c_int32), ("e", Event * 64)]

    def names(self):
        return [EVENTS[e.type] for e in self.e[:self.n]]


class Env(C.Structure):
    _fields_ = [("s", State), ("n_plays", C.c_int32), ("throws", C.c_int32), ("done", C.c_int32),
                ("winner", C.c_int32), ("length", C.c_int32), ("truncated", C.c_int32),
                ("rng", C.c_uint64), ("last", State), ("plays", Play * 256)]


lib = C.CDLL(str(Path(__file__).with_name("libveng.so")))
P = C.POINTER
D = P(C.c_double)
lib.v_init.argtypes = [P(State), P(U8)]
lib.v_dice.argtypes = [P(State), C.c_int, C.c_int]
lib.v_plays.argtypes = [P(State), P(Play)]
lib.v_play.argtypes = [P(State), P(Move), C.c_int, P(Events)]
lib.v_shoot.argtypes = [P(State), C.c_int, P(Events)]
lib.v_movable.argtypes = [P(State), C.c_int]
lib.v_rotate.argtypes = [P(State), P(State), C.c_int]
lib.v_check.argtypes = [P(State)]
lib.v_batch_init.argtypes = [P(Env), C.c_int, C.c_uint64, D, C.c_int]
lib.v_batch_step.argtypes = [P(Env), P(C.c_int32), C.c_int, C.c_int, D, C.c_int]
lib.v_random_games.argtypes = [C.c_uint64, C.c_int, C.c_int, C.c_int,
                               P(C.c_int32), P(C.c_int32), P(C.c_int64)]
lib.v_random_games.restype = C.c_int64
assert [lib.v_sizes(i) for i in range(5)] == [C.sizeof(State), C.sizeof(Play), C.sizeof(Events),
                                              C.sizeof(Env), 256], "rebuild the engine"


def new_game(order=(0, 1, 2, 3)):
    s = State()
    lib.v_init(s, (U8 * 4)(*order))
    return s


def dice(s, d1, d2=0):
    """The position after a throw. After a double, the extra die is d1 alone."""
    t = s.copy()
    lib.v_dice(t, d1, d2)
    return t


def legal_plays(s):
    out = (Play * 256)()
    return out[:lib.v_plays(s, out)]


def play(s, moves):
    """Plays (origin, steps, is_godfather) moves, assumed legal. Returns (position, events)."""
    t, ev = s.copy(), Events()
    lib.v_play(t, (Move * 2)(*[Move(*m) for m in moves]), len(moves), ev)
    return t, ev


def shoot(s, wheel):
    t, ev = s.copy(), Events()
    lib.v_shoot(t, wheel, ev)
    return t, ev


def rotate(s, quarters):
    t = State()
    lib.v_rotate(s, t, quarters)
    return t


def check(s):
    return lib.v_check(s)


def cumulative(wheel):
    """14 wheel probabilities (or None for a fair wheel), as the engine wants them."""
    if wheel is None:
        return None
    assert len(wheel) == 14 and min(wheel) >= 0 and sum(wheel) > 0
    total, c = 0.0, []
    for w in wheel:
        total += w
        c.append(total)
    return (C.c_double * 14)(*c)


class Batch:
    """Many games at once. env[i].plays[:env[i].n_plays] are the choices of game i."""

    def __init__(self, n, seed, wheel=None, max_throws=0):
        self.n, self.cumul, self.max_throws = n, cumulative(wheel), max_throws
        self.env = (Env * n)()
        lib.v_batch_init(self.env, n, seed, self.cumul, max_throws)

    def step(self, actions):
        a = (C.c_int32 * self.n)(*actions)
        for i in range(self.n):
            if not 0 <= a[i] < self.env[i].n_plays:
                raise ValueError(f"game {i}: no play number {a[i]}")
        lib.v_batch_step(self.env, a, 0, self.n, self.cumul, self.max_throws)
