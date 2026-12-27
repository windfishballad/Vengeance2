"""One test per rule of vengeance-start.md, section 1.

Players 0-3 have their base squares on 3, 10, 17, 24. Square types modulo 7:
0 danger, 1 neutral, 2 shoot, 3 base, 4 safe, 5 shoot, 6 neutral.
"""
import pytest
from veng import *


def pos(men=(), hosts=(), dead=(0, 0, 0, 0), player=0, order=(0, 1, 2, 3)):
    """men: (square, player, soldiers, godfather). hosts: (square, player, godfather).
    Everybody else is in the base."""
    s = new_game(order)
    s.player = player
    for p in range(4):
        s.dead[p] = dead[p]
        s.base[p] -= dead[p]
    for sq, p, n, g in men:
        s.owner[sq], s.men[sq] = p, n + GF * g
        s.base[p] -= n
        if g:
            s.gf[p] = sq
    for sq, p, g in hosts:
        s.host[sq], s.host_gf[sq] = p, g
        if g:
            s.gf[p] = sq
        else:
            s.base[p] -= 1
    assert check(s) == 0
    return s


def all_plays(s, *d):
    return {p.moves for p in legal_plays(dice(s, *d))}


def firsts(s, d1, d2):
    """Moves with one die that appear anywhere in a play."""
    return {m for p in all_plays(s, d1, d2) for m in p}


def go(s, *moves, d=(1, 2)):
    t, ev = play(dice(s, *d), moves)
    assert check(t) == 0
    return t, ev


def at(s, sq):
    return s.owner[sq], s.men[sq] & 3, s.men[sq] >> 2, s.host[sq], s.host_gf[sq]


EMPTY = (NONE, 0, 0, NONE, 0)

# ---- Start, winning ---------------------------------------------------------


def test_start_and_order_of_play():
    s = new_game((2, 0, 3, 1))
    assert list(s.base) == [8] * 4 and list(s.gf) == [BASE] * 4 and list(s.dead) == [0] * 4
    seen = []
    for _ in range(5):
        seen.append(s.player)
        s, _ = go(s, (BASE, 1, 0), d=(1, 2))
    assert seen == [2, 0, 3, 1, 2]


@pytest.mark.parametrize("men,hosts", [
    ([], []), ([(3, 1, 3, 0)], []), ([(3, 0, 3, 0)], []), ([(3, 1, 1, 0)], [(3, 2, 0)])])
def test_win_whatever_is_on_the_square(men, hosts):
    s = pos([(1, 0, 1, 1)] + men, hosts)
    assert ((1, 2, 1),) in all_plays(s, 2, 5)
    t, ev = play(dice(s, 2, 5), [(1, 2, 1)])
    assert t.phase == OVER and t.winner == 0 and "win" in ev.names()


def test_win_with_second_die_after_a_soldier_joins():
    s = pos([(1, 0, 0, 1), (27, 0, 1, 0)])
    wins = [p.moves for p in legal_plays(dice(s, 2, 2)) if p.result.winner == 0]
    assert wins == [((27, 2, 0), (1, 2, 1))]


def test_win_with_extra_die():
    s = dice(pos([(1, 0, 1, 1)]), 6, 6)
    s, _ = play(s, [(BASE, 12, 0)])   # to square 14: danger, no shot
    assert s.phase == THROW1 and s.player == 0
    assert any(p.result.winner == 0 for p in legal_plays(dice(s, 2)))


def test_no_win_with_the_total_or_straight_from_base():
    s = pos([(1, 0, 1, 1)])
    assert not any(p.result.winner == 0 for p in legal_plays(dice(s, 1, 1)))
    t, _ = go(new_game(), (BASE, 1, 1))
    assert t.winner == 255 and at(t, 3) == (0, 0, 1, NONE, 0)


def test_lone_godfather_cannot_win_and_can_pass_his_base():
    assert not any(p.result.winner == 0 for p in legal_plays(dice(pos([(1, 0, 0, 1)]), 2, 5)))
    s = pos([(1, 0, 1, 1)])
    t, _ = go(s, (1, 5, 1), d=(5, 4))
    assert t.winner == 255 and at(t, 6) == (0, 0, 1, NONE, 0)

# ---- Turn -------------------------------------------------------------------


def test_double_gives_one_extra_die_only():
    s, _ = go(new_game(), (BASE, 1, 0), (BASE, 1, 0), d=(1, 1))
    assert (s.phase, s.player) == (THROW1, 0)
    s, _ = play(dice(s, 1), [(BASE, 1, 0)])
    assert (s.phase, s.player) == (THROW2, 1)


def test_shots_come_before_the_extra_die():
    s, _ = go(new_game(), (BASE, 3, 0), (BASE, 3, 0), d=(3, 3))  # square 5: shoot
    assert (s.phase, s.shots) == (SHOT, 2)
    s, _ = shoot(s, 0)
    assert (s.phase, s.shots) == (SHOT, 1)
    s, _ = shoot(s, 0)
    assert (s.phase, s.player) == (THROW1, 0)


def test_immobile_player_is_skipped():
    s = pos([(20, 1, 0, 1)], dead=(0, 8, 0, 0))
    t, ev = go(s, (BASE, 1, 0))
    assert t.player == 2 and "skipped" in ev.names()


def test_draw_when_nobody_can_move():
    s = pos([(12, 1, 0, 1), (19, 2, 0, 1), (26, 3, 0, 1)], dead=(8,) * 4)
    ps = legal_plays(dice(s, 1, 2))
    assert {p.moves for p in ps} == {((BASE, 1, 1),), ((BASE, 2, 1),)}
    t, ev = go(s, (BASE, 1, 1))
    assert t.phase == OVER and t.winner == NONE and "draw" in ev.names()

# ---- Moves ------------------------------------------------------------------


def test_from_base_and_total():
    ps = all_plays(new_game(), 1, 2)
    assert ((BASE, 3, 0),) in ps                      # a soldier jumps by the total
    assert not any(m[2] and m[1] == 3 for p in ps for m in p)  # never the godfather
    t, _ = go(new_game(), (BASE, 1, 0), (BASE, 2, 0))
    assert at(t, 3)[1] == 1 and at(t, 4)[1] == 1


def test_jump_has_no_effect_in_between():
    s = pos([(0, 0, 1, 0), (1, 1, 1, 0), (2, 2, 1, 0)])
    t, _ = go(s, (0, 6, 0), d=(1, 5))
    assert at(t, 1) == (1, 1, 0, NONE, 0) and at(t, 2) == (2, 1, 0, NONE, 0) and t.shots == 0


def test_jump_forced_when_only_the_same_soldier_could_go_on():
    # One soldier; the godfather is alone, so he can't move. Nobody in the base.
    s = pos([(6, 0, 1, 0), (20, 0, 0, 1)], dead=(7, 0, 0, 0))
    assert all_plays(s, 2, 5) == {((6, 7, 0),)}


def test_may_stop_when_the_jump_is_blocked():
    s = pos([(6, 0, 1, 0), (20, 0, 0, 1), (13, 1, 1, 0)], [(13, 2, 0)], dead=(7, 0, 0, 0))
    assert all_plays(s, 2, 5) == {((6, 2, 0),), ((6, 5, 0),)}


def test_may_stop_when_the_soldier_died():
    s = pos([(6, 0, 1, 0), (20, 0, 0, 1), (8, 1, 2, 0)], dead=(7, 0, 0, 0))
    assert all_plays(s, 2, 5) == {((6, 2, 0),), ((6, 7, 0),)}


def test_second_die_compulsory_if_another_man_can_use_it():
    s = pos([(6, 0, 1, 0), (13, 0, 1, 0), (20, 0, 0, 1)], dead=(6, 0, 0, 0))
    ps = all_plays(s, 1, 2)
    assert all(len(p) == 2 or p[0][1] == 3 for p in ps)


def test_another_soldier_may_leave_the_square_just_reached():
    # 6 -> 8, then the soldier who was already on 8 goes on.
    s = pos([(6, 0, 1, 0), (8, 0, 1, 0), (20, 0, 0, 1)], dead=(6, 0, 0, 0))
    a, _ = go(s, (6, 2, 0), (8, 5, 0), d=(2, 5))
    assert at(a, 8)[1] == 1 and at(a, 13)[1] == 1
    assert any(p.result.men[8] == 1 and p.result.men[13] == 1 for p in legal_plays(dice(s, 2, 5)))


def test_soldier_joining_lone_godfather_cannot_go_on_but_godfather_can():
    # The known bug of legalMoveList: here the square (5) is also a shoot square.
    s = pos([(1, 0, 1, 0), (5, 0, 0, 1)], dead=(7, 0, 0, 0))
    ps = all_plays(s, 4, 2)
    assert ((1, 4, 0), (5, 2, 1)) in ps
    assert ((1, 4, 0), (5, 2, 0)) not in ps


def test_godfather_needs_a_soldier_except_in_base():
    assert not any(m[2] for m in firsts(pos([(6, 0, 0, 1)]), 1, 2))
    assert (6, 1, 1) in firsts(pos([(6, 0, 1, 1)]), 1, 2)
    assert (BASE, 1, 1) in firsts(pos([], dead=(8, 0, 0, 0)), 1, 2)


def test_godfather_moves_once_per_throw():
    s = pos([(6, 0, 1, 1), (8, 0, 1, 0)])
    assert all(sum(m[2] for m in p) <= 1 for p in all_plays(s, 2, 5))


@pytest.mark.parametrize("men,hosts", [
    ([(8, 0, 3, 0)], []), ([(8, 0, 2, 1)], []), ([(8, 1, 1, 0)], [(8, 2, 0)])])
def test_cannot_land_on_three_own_men_or_foreign_hostage(men, hosts):
    s = pos([(6, 0, 1, 0)] + men, hosts)
    s.phase = THROW1                     # a single die, so that plays are single moves
    assert ((6, 2, 0),) not in all_plays(s, 2)
    assert ((6, 5, 0),) in all_plays(s, 5)


def test_captive_cannot_move():
    s = pos([(6, 1, 1, 0)], [(6, 0, 0)])
    assert not any(m[0] == 6 for m in firsts(s, 1, 2))


def test_pass_when_nothing_is_legal():
    # A soldier whose three destinations hold foreign hostages.
    s = pos([(6, 0, 1, 0), (20, 0, 0, 1), (7, 1, 1, 0), (8, 1, 1, 0), (9, 1, 1, 0)],
            [(7, 2, 0), (8, 2, 0), (9, 2, 0)], dead=(7, 0, 0, 0))
    assert all_plays(s, 1, 2) == {()}

# ---- Leaving, coming around -------------------------------------------------


def test_leaving_frees_the_hostage():
    t, ev = go(pos([(6, 0, 1, 0)], [(6, 1, 0)]), (6, 1, 0))
    assert at(t, 6) == (1, 1, 0, NONE, 0) and "freed" in ev.names()
    t, _ = go(pos([(6, 0, 1, 0)], [(6, 1, 1)]), (6, 1, 0))
    assert at(t, 6) == (1, 0, 1, NONE, 0) and t.gf[1] == 6


@pytest.mark.parametrize("steps,back", [(1, 0), (2, 1), (3, 1)])
def test_coming_around(steps, back):
    s = pos([(1, 0, 1, 0)], dead=(4, 0, 0, 0))
    t, _ = go(s, (1, steps, 0), d=(steps, 6))
    assert (t.dead[0], t.base[0]) == (4 - back, 3 + back)


def test_leaving_own_base_square_is_not_coming_around():
    t, _ = go(pos([(3, 0, 1, 0)], dead=(4, 0, 0, 0)), (3, 2, 0))
    assert t.dead[0] == 4
    t, _ = go(pos([], dead=(4, 0, 0, 0)), (BASE, 1, 0))
    assert t.dead[0] == 4


def test_only_one_comes_back_and_plays_with_the_other_die():
    s = pos([(1, 0, 1, 0), (20, 0, 0, 1)], dead=(7, 0, 0, 0))
    assert ((1, 3, 0), (BASE, 1, 0)) in all_plays(s, 3, 1)


def test_comes_back_even_if_the_man_then_dies():
    s = pos([(1, 0, 1, 0), (4, 1, 2, 0)], dead=(4, 0, 0, 0))
    t, ev = go(s, (1, 3, 0), d=(3, 6))
    assert (t.dead[0], t.base[0]) == (4, 4)
    assert ev.names() == ["move", "back", "killed"]


def test_nobody_to_bring_back():
    s = pos([(1, 0, 1, 0), (4, 1, 2, 0)])
    t, _ = go(s, (1, 3, 0), d=(3, 6))
    assert (t.dead[0], t.base[0]) == (1, 7)

# ---- Landing table ----------------------------------------------------------


@pytest.mark.parametrize("gf", [0, 1])
def test_landing_joins(gf):
    s = pos([(6, 0, 1 + gf, gf), (8, 0, 1, 0)])
    t, _ = go(s, (6, 1, gf))
    assert at(t, 7) == (0, 1 - gf, gf, NONE, 0)
    t, _ = go(s, (6, 2, gf))
    assert at(t, 8) == (0, 2 - gf, gf, NONE, 0)


@pytest.mark.parametrize("gf", [0, 1])
@pytest.mark.parametrize("victim_gf", [0, 1])
@pytest.mark.parametrize("sq", [8, 11])          # neutral, safe
def test_landing_on_one_enemy_takes_him(gf, victim_gf, sq):
    s = pos([(6, 0, 1 + gf, gf), (sq, 1, 1 - victim_gf, victim_gf)])
    t, ev = go(s, (6, sq - 6, gf), d=(sq - 6, 6))
    assert at(t, sq) == (0, 1 - gf, gf, 1, victim_gf) and "hostage taken" in ev.names()


@pytest.mark.parametrize("n,g", [(2, 0), (3, 0), (1, 1), (2, 1)])
def test_soldier_dies_on_two_or_three_enemies(n, g):
    s = pos([(6, 0, 1, 0), (8, 1, n, g)])
    t, _ = go(s, (6, 2, 0))
    assert at(t, 8) == (1, n, g, NONE, 0) and t.dead[0] == 1


@pytest.mark.parametrize("gf", [0, 1])
def test_joining_a_captor_kills_the_hostage(gf):
    s = pos([(6, 0, 1 + gf, gf), (8, 0, 1, 0)], [(8, 1, 0)])
    t, _ = go(s, (6, 2, gf))
    assert at(t, 8) == (0, 2 - gf, gf, NONE, 0) and t.dead[1] == 1


def test_joining_a_captor_kills_a_captive_godfather():
    s = pos([(6, 0, 1, 0), (8, 0, 1, 0), (20, 1, 2, 0)], [(8, 1, 1)])
    t, _ = go(s, (6, 2, 0))
    assert at(t, 8) == (0, 2, 0, NONE, 0) and at(t, 20) == EMPTY
    assert (t.gf[1], t.base[1], t.dead[1]) == (BASE, 3, 5)


@pytest.mark.parametrize("gf", [0, 1])
def test_rescue(gf):
    s = pos([(6, 0, 1 + gf, gf), (8, 1, 1, 0)], [(8, 0, 0)])
    t, _ = go(s, (6, 2, gf))
    assert at(t, 8) == (0, 2 - gf, gf, NONE, 0) and t.dead[1] == 1


def test_rescue_of_the_godfather_who_can_then_move():
    s = pos([(6, 0, 1, 0), (8, 1, 1, 0)], [(8, 0, 1)])
    t, _ = go(s, (6, 2, 0))
    assert at(t, 8) == (0, 1, 1, NONE, 0)
    assert ((6, 2, 0), (8, 1, 1)) in all_plays(s, 1, 2)


def test_rescue_from_a_godfather_kills_him():
    s = pos([(6, 0, 1, 0), (8, 1, 0, 1), (20, 1, 1, 0)], [(8, 0, 0), (20, 2, 0)])
    t, _ = go(s, (6, 2, 0))
    assert at(t, 8) == (0, 2, 0, NONE, 0)
    assert at(t, 20) == (2, 1, 0, NONE, 0)          # freed by the death of the captor
    assert (t.gf[1], t.base[1], t.dead[1]) == (BASE, 3, 5)


@pytest.mark.parametrize("men,shots", [([], 1), ([(9, 1, 1, 0)], 1), ([(9, 1, 2, 0)], 0)])
def test_shot_earned_only_by_survivors(men, shots):
    t, _ = go(pos([(8, 0, 1, 0)] + men), (8, 1, 0))
    assert t.shots == shots


def test_only_shoot_squares_earn():
    for sq in range(28):
        t, _ = go(pos([(sq, 0, 1, 0)]), (sq, 1, 0))
        assert t.shots == ((sq + 1) % 7 in (2, 5))

# ---- Death of a godfather ---------------------------------------------------


def test_own_godfather_dies_and_the_turn_ends():
    s = pos([(1, 0, 1, 1), (12, 0, 1, 0), (8, 0, 1, 0), (4, 1, 2, 0)], [(12, 2, 0)])
    # A shot is earned first (8 -> 11 is safe, 8 -> 9 is shoot), and a double.
    t, ev = play(dice(s, 3, 3), [(BASE, 3, 0), (1, 3, 1)])
    assert check(t) == 0
    assert (t.phase, t.player, t.shots, t.extra) == (THROW2, 1, 0, 0)
    assert (t.gf[0], t.base[0], t.dead[0]) == (BASE, 3, 5)
    assert at(t, 12) == (2, 1, 0, NONE, 0) and at(t, 1) == EMPTY and at(t, 4) == (1, 2, 0, NONE, 0)
    # As a first move, it is a complete play: the other die is lost.
    assert ((1, 3, 1),) in all_plays(s, 3, 2)


def test_captives_of_the_dead_godfathers_player_also_go():
    s = pos([(6, 0, 1, 0), (8, 0, 1, 0), (20, 2, 1, 0)], [(8, 1, 1), (20, 1, 0)])
    t, _ = go(s, (6, 2, 0))
    assert at(t, 20) == (2, 1, 0, NONE, 0)

# ---- Shots ------------------------------------------------------------------


def shot(men, hosts=(), wheel=1, **k):
    s = pos(men, hosts, **k)
    s.phase, s.shots = SHOT, 1
    t, ev = shoot(s, wheel)
    assert check(t) == 0
    return t


def test_safe_squares():
    t = shot([(4, 1, 1, 0), (18, 1, 0, 1)], [(4, 2, 0)], wheel=4)
    assert at(t, 4) == (1, 1, 0, 2, 0) and at(t, 18) == (1, 0, 1, NONE, 0)


def test_danger_kills_all_enemies():
    t = shot([(0, 1, 3, 0), (14, 2, 1, 0)], [(14, 3, 0)], wheel=0)
    assert at(t, 0) == EMPTY and at(t, 14) == EMPTY and list(t.dead) == [0, 3, 1, 1]


def test_danger_frees_the_shooters_man_and_spares_his_men():
    t = shot([(0, 1, 1, 0), (14, 0, 1, 0)], [(0, 0, 0), (14, 2, 0)], wheel=0)
    assert at(t, 0) == (0, 1, 0, NONE, 0) and at(t, 14) == (0, 1, 0, NONE, 0)
    assert list(t.dead) == [0, 1, 1, 0]


def test_danger_kills_godfathers():
    t = shot([(0, 1, 2, 1), (14, 2, 0, 1)], [(14, 3, 1)], wheel=0)
    assert at(t, 0) == EMPTY and at(t, 14) == EMPTY
    assert list(t.dead) == [0, 5, 5, 5] and list(t.gf) == [BASE] * 4


@pytest.mark.parametrize("wheel", [1, 2, 3, 5, 6])
def test_ordinary_one_dies_on_each_square_soldier_first(wheel):
    t = shot([(wheel, 1, 2, 1), (wheel + 14, 2, 3, 0)], wheel=wheel)
    assert at(t, wheel) == (1, 1, 1, NONE, 0) and at(t, wheel + 14) == (2, 2, 0, NONE, 0)


@pytest.mark.parametrize("sq", [1, 15])
def test_ordinary_lone_godfather_dies_on_either_square(sq):
    t = shot([(sq, 1, 0, 1), (20, 1, 1, 0)])
    assert at(t, sq) == EMPTY and at(t, 20) == EMPTY and t.dead[1] == 5


@pytest.mark.parametrize("sq", [1, 15])
@pytest.mark.parametrize("captor", [0, 1])
@pytest.mark.parametrize("g", [0, 1])
def test_ordinary_enemy_hostage_only_he_dies(sq, captor, g):
    t = shot([(sq, captor, 1, 0)], [(sq, 2, g)])
    assert at(t, sq) == (captor, 1, 0, NONE, 0) and t.dead[2] == (5 if g else 1)


@pytest.mark.parametrize("sq", [1, 15])
@pytest.mark.parametrize("g", [0, 1])
def test_ordinary_captor_of_the_shooters_man_dies(sq, g):
    t = shot([(sq, 1, 1 - g, g)], [(sq, 0, 0)])
    assert at(t, sq) == (0, 1, 0, NONE, 0) and t.dead[1] == (5 if g else 1)


def test_ordinary_shooter_loses_nobody():
    t = shot([(1, 0, 2, 0), (15, 0, 0, 1)])
    assert at(t, 1) == (0, 2, 0, NONE, 0) and at(t, 15) == (0, 0, 1, NONE, 0)


@pytest.mark.parametrize("a,b", [(1, 15), (15, 1)])
def test_simultaneous_example_of_the_document(a, b):
    # Player 1's lone godfather on one square; on the other his soldier holds a
    # hostage of player 2: the hostage dies, then the soldier with his godfather.
    t = shot([(a, 1, 0, 1), (b, 1, 1, 0)], [(b, 2, 0)])
    assert at(t, a) == EMPTY and at(t, b) == EMPTY
    assert t.dead[2] == 1 and (t.base[1], t.dead[1]) == (3, 5)
