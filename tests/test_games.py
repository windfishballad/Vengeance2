"""Random games: invariants, symmetry, reproducibility, batch, wheel."""
import random
from collections import Counter
import ctypes as C
import pytest
from veng import *


def random_positions(seed, n):
    """Yields (position before a throw or a shot) from random games."""
    r = random.Random(seed)
    s = new_game(r.sample(range(4), 4))
    for _ in range(n):
        yield s
        if s.phase == OVER:
            s = new_game(r.sample(range(4), 4))
        elif s.phase == SHOT:
            s, _ = shoot(s, r.randrange(14))
        else:
            s = r.choice(legal_plays(dice(s, r.randint(1, 6), r.randint(1, 6)))).result.copy()


def test_invariants_every_play_of_many_games():
    n = 300
    out = (C.c_int32 * n)(), (C.c_int32 * n)(), (C.c_int64 * 257)()
    assert lib.v_random_games(1, n, 5000, 1, *out) > 0


def test_listed_result_is_what_playing_gives():
    r = random.Random(5)
    for s in random_positions(2, 4000):
        assert check(s) == 0
        if s.phase in (THROW2, THROW1):
            t = dice(s, r.randint(1, 6), r.randint(1, 6))
            ps = legal_plays(t)
            assert len({bytes(p.result) for p in ps}) == len(ps)
            for p in ps:
                u, ev = play(t, p.moves)
                assert bytes(u) == bytes(p.result) and ev.n < 64


@pytest.mark.parametrize("q", [1, 2, 3])
def test_rotation(q):
    r = random.Random(q)
    for s in random_positions(10 + q, 4000):
        t = rotate(s, q)
        assert check(t) == 0
        if s.phase == SHOT:
            w = r.randrange(14)
            assert bytes(rotate(shoot(s, w)[0], q)) == bytes(shoot(t, (w + 7 * q) % 14)[0])
        elif s.phase != OVER:
            d = r.randint(1, 6), r.randint(1, 6)
            a = {bytes(rotate(p.result, q)) for p in legal_plays(dice(s, *d))}
            assert a == {bytes(p.result) for p in legal_plays(dice(t, *d))}


def test_order_of_the_dice_is_irrelevant():
    r = random.Random(3)
    for s in random_positions(4, 3000):
        if s.phase == THROW2:
            a, b = r.randint(1, 6), r.randint(1, 6)
            assert ({bytes(p.result) for p in legal_plays(dice(s, a, b))}
                    == {bytes(p.result) for p in legal_plays(dice(s, b, a))})


def test_batch_is_reproducible_and_stops_long_games():
    def run():
        r, b, log = random.Random(0), Batch(16, seed=7, max_throws=100), []
        for _ in range(400):
            b.step([r.randrange(e.n_plays) for e in b.env])
            for e in b.env:
                assert check(e.s) == 0 and e.n_plays >= 1
                if e.done:
                    log.append((e.winner, e.length, e.truncated, bytes(e.last)))
                    assert e.truncated == (e.winner == -1) and e.length <= 100
        return log
    a = run()
    assert a == run() and any(x[2] for x in a)


def test_batch_refuses_impossible_plays():
    b = Batch(2, seed=1)
    with pytest.raises(ValueError):
        b.step([0, 999])


def test_unfair_wheel():
    # Only position 4 (safe) can come: nobody is ever shot, so soldiers die only by landing.
    wheel = [0] * 14
    wheel[4] = 1
    b = Batch(1, seed=3, wheel=wheel)
    c = cumulative(wheel)
    assert c[3] == 0 and c[4] == 1
    b.step([0])
    with pytest.raises(AssertionError):
        cumulative([1] * 13)
