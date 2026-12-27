"""The heuristics arena: fairness, repeatability, and the chance computed by risk()."""
import ctypes as C
import arena
import pytest
from veng import *
from test_games import random_positions

LIB, NAMES = arena.load()


def test_a_heuristic_against_itself_wins_a_quarter():
    a = arena.parse("careful", NAMES)
    r = arena.match(LIB, a, a, games=8000)
    # Exactly: the four games of a group have the same dice, so the same seat wins them all.
    assert r["games"] == 8000 and r["win"] == .25


def test_same_seed_same_result():
    a, b = arena.parse("mc3:runner", NAMES), arena.parse("careful", NAMES)
    x, y = (arena.match(LIB, a, b, games=40)["win"] for _ in range(2))
    assert x == y


def test_random_loses():
    r = arena.match(LIB, arena.parse("random", NAMES), arena.parse("careful", NAMES), games=400)
    assert r["win"] < .1


def test_risk_against_a_direct_count():
    for k, s in enumerate(random_positions(77, 400)):
        me, sq = k % 4, (k * 5) % 28
        safe = 1
        for p in range(4):
            if p == me:
                continue
            def can(d, die):
                q = (sq - d) % 28
                if s.owner[q] == p and s.men[q] & 3:
                    return True
                return (7 * p + 3 + d - 1) % 28 == sq and (s.base[p] > 0 or (die and s.gf[p] == BASE))
            hits = sum(can(a, 1) or can(b, 1) or can(a + b, 0) for a in range(1, 7) for b in range(1, 7))
            safe *= 1 - hits / 36
        assert abs(LIB.a_risk(C.byref(s), me, sq) - (1 - safe)) < 1e-12


def test_two_against_two():
    a, b = arena.parse("careful", NAMES), arena.parse("runner", NAMES)
    assert arena.match(LIB, a, a, games=600, side=2)["win"] == .5
    x, y = arena.match(LIB, a, b, games=6000, side=2), arena.match(LIB, b, a, games=6000, side=2)
    assert abs(x["win"] + y["win"] - 1) < 1e-9


def test_exposed_shots():
    from test_rules import pos
    def x(men, hosts=()):
        return LIB.a_exposed_shots(C.byref(pos(men, hosts)), 0)
    assert x([]) == 0
    assert x([(1, 0, 1, 0)]) == x([(1, 0, 3, 0)]) == x([(3, 0, 1, 1)]) == 1   # ordinary
    assert x([(1, 0, 0, 1)]) == 0                                             # godfather alone
    assert abs(x([(2, 0, 1, 0)], [(2, 1, 0)]) - 1 / 3) < 1e-12                # holds a hostage
    assert x([(4, 0, 3, 0)]) == 0                                             # safe
    assert x([(7, 0, 3, 0)]) == 3 and x([(7, 0, 2, 1)]) == 2                  # danger
    assert x([(7, 0, 1, 0)], [(7, 1, 0)]) == 1
    assert x([(1, 1, 3, 0)]) == 0 and x([(1, 1, 1, 0)], [(1, 0, 0)]) == 0     # not my men


def test_godfather_risks():
    from test_rules import pos
    def x(men, hosts=(), dead=(8, 0, 0, 0)):
        out = (C.c_double * 3)()
        LIB.a_gf(C.byref(pos(men, hosts, dead)), 0, out)
        return tuple(round(v * 36, 6) for v in out)
    two = (6, 0, 0, 0)
    assert x([]) == (0, 0, 0)                                              # in base
    assert x([(20, 0, 0, 1)]) == (36, 0, 0)                                # alone
    assert x([(20, 0, 1, 1)], dead=two) == (0, 0, 0)                       # accompanied
    assert x([(21, 0, 1, 1)], dead=two) == (36, 0, 0)                      # danger: all die
    assert x([(25 - 7, 0, 0, 1)]) == (0, 0, 0)                             # safe
    d = (8, 6, 0, 0)
    # He holds a hostage of player 1, who has one soldier 1 square behind: 11 throws of 36.
    # Player 1's base is too far behind.
    assert x([(27, 0, 0, 1), (26, 1, 1, 0)], [(27, 1, 0)], d) == (12, 11, 0)
    # Player 2's man 1 square behind is no threat there; my own man 2 squares behind: 12 throws.
    assert x([(27, 0, 0, 1), (26, 2, 1, 0), (25, 0, 1, 0)], [(27, 1, 0)], (7, 7, 0, 0)) == (12, 0, 12)
    # He is a hostage of player 1.
    assert x([(27, 1, 1, 0), (26, 1, 1, 0), (25, 0, 1, 0)], [(27, 0, 1)], (7, 6, 0, 0)) == (36, 11, 12)


def test_home_squares():
    from test_rules import pos
    for p, base in enumerate((3, 10, 17, 24)):
        for sq in range(28):
            before = (base - sq) % 28
            got = LIB.a_home(C.byref(pos([(sq, p, 1, 1)])), p)
            assert got == {6: 1, 3: 2}.get(before, 0)
            assert before != 6 or sq % 7 == 4        # safe
            assert before != 3 or sq % 7 == 0        # danger


def test_attack_questions():
    from test_rules import pos, go
    def ask(before, after, p):
        out = (C.c_int * 3)()
        LIB.a_attack(C.byref(before), C.byref(after), 0, p, out)
        return list(out)
    def exposed(men, hosts=()):
        s = pos(men, hosts)
        return ask(s, s, 1)[2]
    assert exposed([]) == 0 and exposed([(6, 1, 0, 1)]) == 1                       # base, alone
    assert exposed([(6, 1, 1, 1)]) == 0 and exposed([(7, 1, 1, 1)]) == 1           # company, danger
    assert exposed([(4, 1, 0, 1)]) == 0                                            # safe
    assert exposed([(6, 1, 0, 1)], [(6, 0, 0)]) == 1                               # holds my man
    assert exposed([(6, 1, 0, 1)], [(6, 2, 0)]) == 0                               # holds another's
    assert exposed([(6, 2, 1, 0)], [(6, 1, 1)]) == 1                               # captive
    # My soldier joins a captor: the hostage dies.
    s = pos([(6, 0, 1, 0), (8, 0, 1, 0)], [(8, 1, 0)])
    assert ask(s, go(s, (6, 2, 0))[0], 1) == [0, 1, 0]
    s = pos([(6, 0, 1, 0), (8, 0, 1, 0), (20, 1, 1, 0)], [(8, 1, 1)])
    assert ask(s, go(s, (6, 2, 0))[0], 1) == [1, 0, 0]
    assert ask(s, go(s, (6, 1, 0))[0], 1) == [0, 0, 1]                             # nobody died


def setup_questions(s, me):
    out = (C.c_double * 6)()
    LIB.a_setup(C.byref(s), me, out)
    return [round(v, 6) for v in out]


def test_shot_value_is_what_the_wheel_really_does():
    """Against the engine: fire all 14 shots and count the dead and the freed."""
    seen = 0
    for k, s in enumerate(random_positions(5, 3000)):
        me = s.player
        if s.phase == OVER:
            continue
        total, overlap = 0, False
        for w in range(14):
            t = s.copy()
            t.phase, t.shots, t.extra = SHOT, 1, 0
            u, ev = shoot(t, w)
            gfs = [e.player for e in ev.e[:ev.n] if e.type == 6]
            freed = sum(e.type == 2 and e.player == me and e.square in (w, w + 14) for e in ev.e[:ev.n])
            dead = [e.player for e in ev.e[:ev.n] if e.type == 3]
            total += 100 * len(gfs) + 10 * sum(p not in gfs for p in dead) + freed
            # A soldier on one square and his godfather on the other: counted twice by shot_value.
            overlap |= any(p in gfs for p in dead) or freed > 0 and bool(gfs)
        if not overlap:
            seen += 1
            assert setup_questions(s, me)[0] == total
    assert seen > 1000


def test_expected_shots_against_the_legal_plays():
    """Within 2 of 36 in about 94% of positions. In the others the first man makes a move of the
    second possible (he joins the lone godfather, say), which expected_shots ignores."""
    same = n = 0
    for s in random_positions(6, 700):
        if s.phase != THROW2:
            continue
        best = 0
        for a in range(1, 7):
            for b in range(1, 7):
                if a <= b:
                    m = 0
                    for p in legal_plays(dice(s, a, b)):
                        got = p.result.shots if p.result.phase == SHOT else 0
                        m = max(m, got)
                    best += m * (1 if a == b else 2)
        n += 1
        same += abs(setup_questions(s, s.player)[1] - best) <= 2
    assert same / n > .9


def test_takeable():
    from test_rules import pos
    t = lambda men, hosts=(): setup_questions(pos(men, hosts), 0)[3]
    assert t([]) == 0 and t([(6, 1, 0, 1)]) == 1 and t([(6, 1, 1, 1)]) == 0
    assert t([(6, 1, 0, 1)], [(6, 0, 0)]) == 1 and t([(6, 1, 0, 1)], [(6, 2, 0)]) == 0
    assert t([(6, 0, 1, 0)], [(6, 1, 1)]) == 1 and t([(6, 2, 1, 0)], [(6, 1, 1)]) == 0


def measures(t, me, base_is_company=False, cap=6):
    """Expected progress (sum over the 36 throws) and catchability, by the engine's legal plays"""
    t = t.copy(); g = t.gf[me]
    home = g == BASE
    if home and not base_is_company: return 0, 0
    captive = not home and t.host_gf[g] == 1 and t.host[g] == me
    zone = not home and 1 + (g - 7 * me - 3) % 28 >= 23
    company, gain, catch = home or (not captive and t.men[g] & 3 > 0), 0, 0
    if company and zone: return 0, 0
    for a in range(1, 7):
        for b in range(1, 7):
            if company:
                best = 0
                for x, y in ((a, b), (b, a)):
                    q = (7 * me + 3 + x - 1) % 28 if home else (g + x) % 28
                    men = t.owner[q] == me and t.men[q] & 3 > 0
                    o = (q - y) % 28
                    comes = (t.owner[o] == me and t.men[o] & 3 > 0) or (t.base[me] > 0 and (7 * me + 3 + y - 1) % 28 == q)
                    u = t.copy(); u.player, u.phase, u.shots, u.extra = me, THROW2, 0, 0
                    may = any(p.moves and tuple(p.moves[0]) == (g, x, 1) for p in legal_plays(dice(u, x, y)))
                    if may and (men or comes): best = max(best, x)
                gain += min(best, cap)
            else:
                def can(d): return (t.owner[(g - d) % 28] == me and t.men[(g - d) % 28] & 3 > 0) or (t.base[me] > 0 and (7 * me + 3 + d - 1) % 28 == g)
                catch += can(a) or can(b) or can(a + b)
    return gain, catch


def near_the_end(n, h, r):
    """Positions before a throw with the godfather 1 to 6 squares before the win zone, or in it, from games of heuristic h"""
    s, out = new_game(), []
    while len(out) < n:
        if s.phase == OVER: s = new_game(r.sample(range(4), 4))
        elif s.phase == SHOT: s = shoot(s, r.randrange(14))[0]
        elif s.phase == PLAY:
            ps = list(legal_plays(s)); x = [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
            s = ps[r.choice([k for k in range(len(ps)) if x[k] == max(x)])].result.copy()
        else:
            g = s.gf[s.player]
            if s.phase == THROW2 and g != BASE and 1 + (g - 7 * s.player - 3) % 28 >= 17: out.append(s.copy())
            a, b = r.randint(1, 6), r.randint(1, 6)
            s = dice(s, max(a, b), min(a, b) if s.phase == THROW2 else 0)
    return out


def killable(t, me, simple=False):
    """Chance that one enemy kills this lone godfather by moving, by all the legal plays of the engine.
    simple: as the heuristics count it, without the men who only return to the base or are freed during the play"""
    def there(p, m): return m[2] or (t.base[p] > 0 if m[0] == BASE else t.owner[m[0]] == p and t.men[m[0]] & 3 > 0)
    safe = 1
    for p in range(4):
        if p == me: continue
        n = 0
        for a in range(1, 7):
            for b in range(1, a + 1):
                u = t.copy(); u.player, u.phase, u.shots, u.extra = p, THROW2, 0, 0
                u = dice(u, a, b)
                def kills(moves):
                    ev = play(u, moves)[1]
                    return any(e.type == 6 and e.player == me for e in ev.e[:ev.n])
                def seen(x):                # up to the kill, only men who were there at the start
                    k = next(k for k in range(1, len(x.moves) + 1) if kills(x.moves[:k]))
                    return all(there(p, tuple(m)) for m in x.moves[:k])
                n += (1 + (a != b)) * any(x.result.gf[me] == BASE and kills(x.moves) and (not simple or seen(x)) for x in legal_plays(u))
        safe *= 1 - n / 36
    return round(1000 * (1 - safe))


def adjusted(me, sq):
    """Squares gone, + 0.5 on a safe square (one after each base square), - 3.5 on a danger one (3 before each)"""
    if sq == BASE: return 0
    p = 1 + (sq - 7 * me - 3) % 28
    return 23 if p >= 23 else p + {4: 0.5, 0: -3.5}.get(sq % 7, 0)


def expected_adjusted(t, me):
    g, total = t.gf[me], 0
    step = lambda x: (7 * me + 3 + x - 1) % 28 if g == BASE else (g + x) % 28
    mine = lambda q: t.owner[q] == me and t.men[q] & 3 > 0
    def worth(a, b):
        q = step(a)
        full = t.owner[q] == me and (t.men[q] & 3) + (t.men[q] >> 2) >= 3
        if full or (t.owner[q] != me and t.host[q] not in (NONE, me)): return 0
        comes = mine(q) or mine((q - b) % 28) or (t.base[me] > 0 and (7 * me + 3 + b - 1) % 28 == q)
        return max(0, adjusted(me, q) - adjusted(me, g)) if comes else 0
    return sum(max(worth(a, b), worth(b, a)) for a in range(1, 7) for b in range(1, 7))


def dangerous(s, p):
    """The godfather of p is in his own win zone, and a soldier of p can reach him with one throw"""
    g = s.gf[p]
    if g == BASE or 1 + (g - 7 * p - 3) % 28 < 23: return False
    behind = any(s.owner[(g - d) % 28] == p and s.men[(g - d) % 28] & 3 for d in range(1, 13))
    return behind or (s.base[p] > 0 and 1 + (g - 7 * p - 3) % 28 <= 12)


def dangerous_kills(n, h, r):
    """Positions with a play which kills a dangerous godfather, from games of heuristic h"""
    s, out = new_game(), []
    while len(out) < n:
        if s.phase == OVER: s = new_game(r.sample(range(4), 4))
        elif s.phase == SHOT: s = shoot(s, r.randrange(14))[0]
        elif s.phase == PLAY:
            ps = list(legal_plays(s))
            foes = [p for p in range(4) if p != s.player and dangerous(s, p)]
            if any(p.result.gf[f] == BASE for f in foes for p in ps): out.append(s.copy())
            x = [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
            s = ps[r.choice([k for k in range(len(ps)) if x[k] == max(x)])].result.copy()
        else:
            a, b = r.randint(1, 6), r.randint(1, 6)
            s = dice(s, max(a, b), min(a, b) if s.phase == THROW2 else 0)
    return out


def hostage_score(t, me, godfathers=False):
    """Throws (of 36) to kill the soldiers I hold less those to free them, less the same for my soldiers held"""
    total = 0
    for q in range(28):
        held, captor = t.host[q], t.owner[q]
        if held == NONE or t.host_gf[q] != godfathers: continue
        if captor != me if godfathers else (t.men[q] >> 2 or me not in (held, captor)): continue
        def reaches(p, d):
            o = (q - d) % 28
            return (t.owner[o] == p and t.men[o] & 3 > 0) or (t.base[p] > 0 and (7 * p + 3 + d - 1) % 28 == q)
        leaves = lambda p, d: t.gf[p] == BASE and (7 * p + 3 + d - 1) % 28 == q      # his godfather, by one die
        n = [sum(any(reaches(p, d) for d in (a, b, a + b)) or leaves(p, a) or leaves(p, b) for a in range(1, 7) for b in range(1, 7)) for p in (captor, held)]
        total += (n[0] - n[1]) * (1 if captor == me else -1)
    return total


@pytest.mark.parametrize("name", ["human_tree_vanilla", "human_tree_aggressive", "human_tree_very_aggressive"])
def test_human_tree(name):
    """The plays with the best score are the best by the ranks and lists of the tree, written again here"""
    def key(s, p):
        me, r = s.player, p.result; g = r.gf[me]
        captive = g != BASE and r.host_gf[g] == 1 and r.host[g] == me
        progress = 0 if g == BASE else 1 + (g - 7 * me - 3) % 28
        company = g == BASE or (not captive and r.men[g] & 3 > 0)
        order = 0
        if company and progress >= 23:
            order = {23: 9, 26: -1}.get(progress, int(r.men[g] & 3 == 2))
            seen["two"] += order == 1
        gain, catch = measures(r, me, True, max(0, 23 - progress))
        _, ev = play(s, p.moves)
        dies = any(e.type == 6 and e.player == me for e in ev.e[:ev.n])
        seen["dies"] += dies
        if progress < 23:
            progress = adjusted(me, g)
            if company: gain = expected_adjusted(r, me)
        recovery = pair = 0
        if company and g != BASE and progress < 23 and g % 7 not in (0, 4):
            t = r.copy(); t.men[g] &= 4                     # as if he were alone there
            recovery = measures(t, me, True)[1]
            seen["recovery"] += recovery > 0
            if r.men[g] & 3 == 2: pair, recovery = 1, 0
            seen["pair"] += pair
        open_soldiers = sum({0: r.men[x] & 3, 4: 0}.get(x % 7, min(1, r.men[x] & 3)) for x in range(28) if r.owner[x] == me)
        follower = 0
        if g != BASE:
            back = [d for d in range(1, 28) if r.owner[(g - d) % 28] == me and r.men[(g - d) % 28] & 3] + [progress] * (r.base[me] > 0)
            follower = -max(12, min(back, default=28))
            seen["far"] += follower < -12
        kill = killable(r, me, True) if not company else 0
        seen["kill"] += kill > 0
        dead = {e.player for e in ev.e[:ev.n] if e.type == 6} - {me}         # godfathers, by the events of the play
        gf_kills, kills = len(dead), sum(e.type == 3 and e.player != me and e.player not in dead for e in ev.e[:ev.n])
        seen["gf_kills"] += gf_kills; seen["kills"] += kills
        if not company and progress >= 23: order = {23: 3, 26: 1}.get(progress, 2)
        danger = any(dangerous(s, p) for p in dead)
        zone = company and g != BASE and 1 + (g - 7 * me - 3) % 28 >= 23
        level = 4 if zone else 2 + company if danger else int(company)
        seen["danger"] += danger; seen["danger, zone"] += danger and zone; seen["danger, alone"] += danger and not company
        if not company and not danger and progress >= 23 and catch and not kill:
            def ready(p):
                x = r.gf[p]
                own = x != BASE and not (r.host_gf[x] and r.host[x] == p) and r.men[x] & 3 > 0
                return dangerous(r, p) or (own and 1 + (x - 7 * p - 3) % 28 >= 23)
            race = any(ready(p) for p in range(4) if p != me)
            if progress == 23 or race: level = 1.5
            seen["safe"] += progress == 23; seen["race"] += race and progress > 23; seen["no race"] += progress > 23 and not race
        gfs, men = max(-36, min(36, hostage_score(r, me, True))), max(-72, min(72, hostage_score(r, me)))
        seen["gfs"] += gfs != 0; seen["men"] += men != 0
        way = company and progress < 23
        lead = 0
        prize = 2 * kills if name == "human_tree_aggressive" else 0      # squares of progress for the soldiers killed
        if name != "human_tree_vanilla" and (way or level < 1.5):         # on the way, or alone
            good = {"human_tree_aggressive": g % 7 == 4 and catch > 18 and kill < 99.5,
                    "human_tree_very_aggressive": catch > 7.2 and catch / 36 > kill / 1000 + .0005}[name]
            if company: lead, progress = 4 * (progress + prize) + 1, 0      # quarters of a square: a tie goes to company
            if prize and company: seen["prize"] += 1
            elif good and progress < 23: level, lead, progress = 1, 4 * (progress + prize - 4), 0; seen["bold"] += 1
        first = kills if name == "human_tree_aggressive" and not company and level != 1 else 0      # alone, but for the good spot
        if first: seen["alone, kills"] += 1
        return (not dies, level, lead, danger, 0 if company else gf_kills, first, catch, 0 if company else follower, -kill, min(progress, 23), order, gf_kills, gain, catch,
                pair, 8 - r.dead[me], kills, r.shots if r.phase == SHOT else 0,
                0 if way else gfs, 0 if way else men, -open_soldiers, gfs, men, recovery, follower)
    h, r, home = NAMES.index(name), __import__("random").Random(10), 0
    seen = dict(dies=0, two=0, kill=0, recovery=0, pair=0, far=0, kills=0, gf_kills=0, danger=0, **{"danger, zone": 0, "danger, alone": 0, "safe": 0, "race": 0, "no race": 0, "gfs": 0, "men": 0}, **({} if name == "human_tree_vanilla" else {"bold": 0}), **({"prize": 0, "alone, kills": 0} if name == "human_tree_aggressive" else {}))
    states = [dice(new_game(), a, b) for a in range(1, 7) for b in range(1, a + 1)]
    states += [dice(s, r.randint(1, 6), r.randint(1, 6)) for s in random_positions(11, 3000) if s.phase == THROW2]
    states += [dice(s, r.randint(1, 6), r.randint(1, 6)) for s in near_the_end(800, h, r)]
    states += dangerous_kills(300, h, r)
    for s in states:
        ps = list(legal_plays(s))
        if ps[0].n == 0 or any(p.result.winner == s.player for p in ps): continue
        ks = [key(s, p) for p in ps]
        xs = [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
        assert [k == max(ks) for k in ks] == [x == max(xs) for x in xs]
        home += s.gf[s.player] == BASE
    few = dict(gf_kills=20, two=20, dies=20, danger=10, kill=50, recovery=100, kills=100, **{"danger, zone": 10, "danger, alone": 10})
    assert home > 50 and all(n > few.get(k, 50) for k, n in seen.items()), seen


def test_brother_v1():
    """The plan written again here, on lists of men: the same best plays"""
    def places(s, me, low):
        kinds = []
        for d in range(low, low + 7):
            q = (7 * me + 3 + d) % 28
            if s.owner[q] == me and s.men[q] % 4 and q % 7 != 0: kinds.append({4: 3, 2: 2, 5: 2}.get(q % 7, 1))
        kinds = sorted(kinds)[-3:]
        return len(kinds), sum(kinds)
    def key(s, p):
        me, r = s.player, p.result
        where = lambda x: -1 if x.gf[me] == BASE else (x.gf[me] - 7 * me - 3) % 28
        _, ev = play(s, p.moves); was, far = where(s), where(r)
        alive = not any(e.type == 6 and e.player == me for e in ev.e[:ev.n])
        b2, b1, a2, a1 = places(s, me, 7), places(s, me, 0), places(r, me, 7), places(r, me, 0)
        soldiers = 8 - s.dead[me]; shoot = (r.shots if r.phase == SHOT else 0) if soldiers < (6 if was < 0 else 3) else 0
        seen["rampage"] += soldiers < (6 if was < 0 else 3)
        his = ()
        if was >= 0 or b2[0] == b1[0] == 3:
            g = r.gf[me]; men = 0 if far < 0 or r.owner[g] != me or not r.men[g] & 4 else r.men[g] % 4
            if far == 22: his = (4, men > 0)
            elif 16 <= far < 22: his = (3, min(men, 2), {16: 3, 20: 2, 18: 0}.get(far, 1))
            elif far > 22: his = (2, men > 0)
            else: his = (1, (far != was) + (men > 0), far != was, far >= 0 and g % 7 == 4, far)
            seen["stage %d" % his[0]] += 1
        else: seen["men first"] += 1
        return alive, shoot, his, (*a2, *a1) if b2[0] < 3 else (a2[0], *a1, a2[1])
    h, seen = NAMES.index("brother_v1"), __import__("collections").Counter()
    r = __import__("random").Random(4)
    states = [dice(s, r.randint(1, 6), r.randint(1, 6)) for s in random_positions(21, 3000) if s.phase == THROW2]
    s = new_game()                                                # and his own games
    for _ in range(4000):
        if s.phase == OVER: s = new_game(r.sample(range(4), 4))
        elif s.phase == SHOT: s = shoot(s, r.randrange(14))[0]
        elif s.phase in (THROW2, THROW1):
            a, b = r.randint(1, 6), r.randint(1, 6); s = dice(s, max(a, b), min(a, b) if s.phase == THROW2 else 0)
        else:
            states.append(s); ps = list(legal_plays(s)); xs = [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
            s = ps[xs.index(max(xs))].result.copy()
    for s in states:
        ps = list(legal_plays(s))
        if ps[0].n == 0 or any(p.result.winner == s.player for p in ps): continue
        ks, xs = [key(s, p) for p in ps], [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
        assert [k == max(ks) for k in ks] == [x == max(xs) for x in xs]
    assert all(seen[k] > 50 for k in ("rampage", "men first", "stage 1", "stage 2", "stage 3", "stage 4")), seen


@pytest.mark.parametrize("name", ["brother_v2", "brother_v2_apart"])
def test_brother_v2(name):
    """The second plan written again here, on lists of men: the same best plays"""
    def soldiers(s, me):
        """How far each soldier free to move is from his base square, one entry a man"""
        return [d for d in range(28) if s.owner[(7 * me + 3 + d) % 28] == me for _ in range(s.men[(7 * me + 3 + d) % 28] % 4)]
    kind = lambda d: {0: "danger", 2: "shoot", 5: "shoot", 4: "safe"}.get((d + 3) % 7, "other")
    def places(men, low):
        here = [d for d in men if low <= d < low + 7 and kind(d) != "danger"]
        if name.endswith("apart"): here = sorted(set(here))
        two = sorted([{"safe": 5, "shoot": 2}.get(kind(d), 1) for d in here])[-2:]
        return sum(two), len(two)
    where = lambda x, me: -1 if x.gf[me] == BASE else (x.gf[me] - 7 * me - 3) % 28
    free = lambda x, me: x.gf[me] != BASE and x.owner[x.gf[me]] == me and x.men[x.gf[me]] >= 4
    def gather(s, me):
        men, f = soldiers(s, me), where(s, me)
        if 17 <= f <= 20 and free(s, me): return f
        return max((d for d in range(17, 21) if d in men), key=lambda d: (men.count(d), -d), default=16)
    def key(s, p):
        me, r = s.player, p.result
        _, ev = play(s, p.moves); was, far = where(s, me), where(r, me); before, after = soldiers(s, me), soldiers(r, me)
        alive = not any(e.type == 6 and e.player == me for e in ev.e[:ev.n])
        left = 8 - s.dead[me]; mode = "plan" if left > 3 else "walk" if left == 3 else "shoot"; seen[mode] += 1
        goal = gather(s, me)
        if goal == 16 or not (goal in after or (far == goal and free(r, me))): goal = gather(r, me)
        seen["other goal"] += goal != 16
        front = [d for d in after if d > far and (d >= 14 or (mode == "shoot" and far >= 0)) and not (mode == "plan" and d in (goal, 22))]
        men = after.count(far) if far >= 0 and free(r, me) else 0
        b2, b1, a2, a1 = places(before, 7), places(before, 0), places(after, 7), places(after, 0)
        moved, trip = far != was, (far != was) + (men > 0)
        if mode == "plan":
            if was < 0 and (b2[1] < 2 or b1[1] < 2): his = (0,)
            elif far == 22: his = (4, men > 0)
            elif 16 <= far < 22: his = (3, min(men, 2), 9 if far == goal else {"shoot": 3, "danger": 0}.get(kind(far), 2))
            elif far > 22: his = (2, men > 0)
            else: his = (1, trip, moved, far >= 0 and kind(far) == "safe", far)
        else:
            ok = far > was and kind(far) != "danger" and (men > 0 or (s.d1 == s.d2))
            his = (0,) if moved and not ok else (2, men > 0) if far == 22 else (1, trip, moved, far >= 0 and kind(far) == "safe", far)
            seen["refused"] += moved and not ok
        seen["his %d" % his[0]] += 1; seen["front"] += len(front) > 0
        return (alive, -len(front), (r.shots if r.phase == SHOT else 0) if mode == "shoot" else 0, his,
                (a2, a1) if b2[1] < 2 else (a2[1], a1, a2[0]), -sum(28 - d for d in front))
    h, seen = NAMES.index(name), __import__("collections").Counter()
    r = __import__("random").Random(4)
    states = [dice(s, r.randint(1, 6), r.randint(1, 6)) for s in random_positions(21, 3000) if s.phase == THROW2]
    s = new_game()
    for _ in range(8000):
        if s.phase == OVER: s = new_game(r.sample(range(4), 4))
        elif s.phase == SHOT: s = shoot(s, r.randrange(14))[0]
        elif s.phase in (THROW2, THROW1):
            a, b = r.randint(1, 6), r.randint(1, 6); s = dice(s, max(a, b), min(a, b) if s.phase == THROW2 else 0)
        else:
            states.append(s); ps = list(legal_plays(s)); xs = [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
            s = ps[xs.index(max(xs))].result.copy()
    for s in states:
        ps = list(legal_plays(s))
        if ps[0].n == 0 or any(p.result.winner == s.player for p in ps): continue
        ks, xs = [key(s, p) for p in ps], [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
        assert [k == max(ks) for k in ks] == [x == max(xs) for x in xs]
    assert all(seen[k] > 50 for k in ("plan", "walk", "shoot", "other goal", "refused", "front", "his 0", "his 1", "his 2", "his 3", "his 4")), seen


@pytest.mark.parametrize("name", ["brother_v3", "brother_v3_late", "brother_v4"])
def test_brother_v3(name):
    """The third plan written again here, on lists of men: the same best plays"""
    def soldiers(s, me): return [d for d in range(28) if s.owner[(7 * me + 3 + d) % 28] == me for _ in range(s.men[(7 * me + 3 + d) % 28] % 4)]
    kind = lambda d: {0: "danger", 2: "shoot", 5: "shoot", 4: "safe"}.get((d + 3) % 7, "other")
    where = lambda x, me: -1 if x.gf[me] == BASE else (x.gf[me] - 7 * me - 3) % 28
    def places(men, low):
        two = sorted({"safe": 5, "shoot": 2}.get(kind(d), 1) for d in men if low <= d < low + 7 and kind(d) != "danger")[-2:]
        return sum(two), len(two)
    def beside(s, me):
        g = s.gf[me]
        return s.men[g] % 4 if g != BASE and s.owner[g] == me and s.men[g] >= 4 else 0
    def catchers(s, me):                                          # throws of 36 which bring a man to him
        f, men = where(s, me), soldiers(s, me); gaps = {(f - d) % 28 for d in men} | ({f + 1} if s.base[me] else set())
        return sum(bool({a, b, a + b} & gaps) for a in range(1, 7) for b in range(1, 7))
    def key(s, p):
        me, r = s.player, p.result
        _, ev = play(s, p.moves); was, far = where(s, me), where(r, me); before, after = soldiers(s, me), soldiers(r, me)
        if any(e.type == 6 and e.player == me for e in ev.e[:ev.n]): alive = False
        else: alive = True
        left, men, moved = 8 - s.dead[me], beside(r, me), far != was
        alone = was >= 0 and not beside(s, me); seen["alone"] += alone
        catch = (37 if men else catchers(r, me)) if alone and far >= 0 else 0
        left_alone = left >= 3 and far >= 0 and far != 22 and not men and (moved or not alone); seen["left alone"] += left_alone
        b2, b1, a2, a1 = places(before, 7), places(before, 0), places(after, 7), places(after, 0); ready = b2[1] == b1[1] == 2
        twice = s.d1 == s.d2 and was < 22 and far <= 22 and moved and men > 0 and kind(far) != "danger" and (was >= 0 or left < 4 or ready or name == "brother_v3")
        seen["double"] += twice
        front = [d for d in after if d > far and (d >= 14 or (left < 3 and far >= 0)) and not (left > 3 and d in (16, 17, 22))]
        travel = (1, moved + (men > 0), moved, far >= 0 and kind(far) == "safe", far)
        if left > 3 and was < 0 and not ready: his = (0,)
        elif left <= 3 and moved and (far < was or kind(far) == "danger" or not men): his = (0,)
        elif far == 22: his = (4, men > 0)
        elif far > 22: his = (2, men > 0) if was > 22 else (0,)
        elif far >= 16: his = (3, {16: 2, 17: 1}.get(far, 0), min(men, 2))
        else: his = travel
        seen["his %d" % his[0]] += 1; seen["few"] += left < 3; seen["three"] += left == 3
        early = name == "brother_v4" and left > 3 and was < 0 and not ready and far >= 0; seen["early"] += early
        return (alive, not early, catch, not left_alone, twice, -len(front), (r.shots if r.phase == SHOT else 0) if left < 3 else 0, his, (a2, a1) if b2[1] < 2 else (a2[1], a1, a2[0]), -sum(28 - d for d in front))
    h, seen = NAMES.index(name), __import__("collections").Counter()
    r = __import__("random").Random(4)
    states = [dice(s, r.randint(1, 6), r.randint(1, 6)) for s in random_positions(21, 3000) if s.phase == THROW2]
    s = new_game()
    for _ in range(8000):
        if s.phase == OVER: s = new_game(r.sample(range(4), 4))
        elif s.phase == SHOT: s = shoot(s, r.randrange(14))[0]
        elif s.phase in (THROW2, THROW1):
            a, b = r.randint(1, 6), r.randint(1, 6); s = dice(s, max(a, b), min(a, b) if s.phase == THROW2 else 0)
        else:
            states.append(s); ps = list(legal_plays(s)); xs = [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
            s = ps[xs.index(max(xs))].result.copy()
    for s in states:
        ps = list(legal_plays(s))
        if ps[0].n == 0 or any(p.result.winner == s.player for p in ps): continue
        ks, xs = [key(s, p) for p in ps], [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
        assert [k == max(ks) for k in ks] == [x == max(xs) for x in xs], (where(s, s.player), s.d1, s.d2)
    assert all(seen[k] > 50 for k in ("alone", "left alone", "double", "few", "three", "his 0", "his 1", "his 2", "his 3", "his 4")), seen
    assert name != "brother_v4" or seen["early"] > 50


@pytest.mark.parametrize("name, dead", [("brother_tour", 3), ("brother_tour2", 2)])
def test_brother_tour(name, dead):
    """One man alone round the board until the others have 3 (or 2) dead men each, then human_tree_vanilla: written again here"""
    h, vanilla, seen = NAMES.index(name), NAMES.index("human_tree_vanilla"), __import__("collections").Counter()
    r = __import__("random").Random(8)
    def squares(s, me): return [q for q in range(28) if s.owner[q] == me for _ in range(s.men[q] % 4)]
    def key(s, p):
        me, x = s.player, p.result
        _, ev = play(s, p.moves); died = sum(e.type == 3 and e.player == me for e in ev.e[:ev.n])
        out = squares(x, me)
        held = sum(x.owner[q] == me and x.host[q] != 4 for q in range(28))
        return (x.gf[me] == BASE and not any(e.type == 6 and e.player == me for e in ev.e[:ev.n]), -died, -max(0, len(out) - 1), len(out) > 0,
                x.shots if x.phase == SHOT else 0, held, -sum(q % 7 == 0 for q in out), sum(q % 7 == 4 for q in out))
    states = [dice(s, r.randint(1, 6), r.randint(1, 6)) for s in random_positions(22, 3000) if s.phase == THROW2]
    s = new_game()
    for _ in range(6000):
        if s.phase == OVER: s = new_game(r.sample(range(4), 4))
        elif s.phase == SHOT: s = shoot(s, r.randrange(14))[0]
        elif s.phase in (THROW2, THROW1):
            a, b = r.randint(1, 6), r.randint(1, 6); s = dice(s, max(a, b), min(a, b) if s.phase == THROW2 else 0)
        else:
            states.append(s); ps = list(legal_plays(s)); xs = [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
            s = ps[xs.index(max(xs))].result.copy()
    for s in states:
        ps, me = list(legal_plays(s)), s.player
        if ps[0].n == 0 or any(p.result.winner == me for p in ps): continue
        xs = [LIB.a_score(h, C.byref(s), C.byref(p)) for p in ps]
        tour = s.gf[me] == BASE and min(s.dead[p] for p in range(4) if p != me) < dead
        ks = [key(s, p) if tour else LIB.a_score(vanilla, C.byref(s), C.byref(p)) for p in ps]
        seen["tour" if tour else "vanilla"] += 1; seen["choice"] += tour and min(ks) != max(ks)
        assert [k == max(ks) for k in ks] == [x == max(xs) for x in xs], (tour, s.d1, s.d2)
    assert all(seen[k] > 300 for k in ("tour", "vanilla", "choice")), seen


def test_barriers():
    """Never crossing or never starting gives the plain heuristic; a tiny +a changes plays."""
    p = lambda t: arena.parse(t, NAMES)
    q = p("careful")
    win = lambda a, n=40: arena.match(LIB, p(a), q, games=n, seed=3, threads=6)
    never = win("mc5b99,0,99,0:careful")["win"]           # no barrier can be reached
    assert never == win("mc5b1,0,0,0:careful")["win"]      # -b at 0: doesn't even start
    assert never != win("mc5b1,0,9,0:careful")["win"]
    r = win("mc5b1,0,0,0:careful", 20000)                 # the heuristic, but for random ties
    assert abs(r["win"] - .25) < 1.5 * r["margin"] + 1e-9
    a = p("mc30b10,1,15,0.5:careful")
    assert (a.rollouts, a.barriers, a.a0, a.a1, a.b0, a.b1) == (30, 1, 10, 1, 15, .5)
    assert (p("mc7x2:careful").candidates, p("mc7:careful").candidates, p("careful").rollouts) == (2, 5, 0)


def test_stuck():
    from test_rules import pos
    x = lambda men, hosts=(), p=0: round(36 * LIB.a_stuck(C.byref(pos(men, hosts)), p), 6)
    assert x([]) == 0 and x([(11, 0, 1, 1)]) == 0
    assert x([(11, 0, 1, 1), (12, 1, 2, 0)]) == 1                               # one wall
    assert x([(11, 0, 1, 1), (12, 1, 2, 0), (13, 2, 3, 0), (14, 3, 1, 1)]) == 9  # of anybody
    assert x([(11, 0, 1, 1), (12, 1, 1, 0), (13, 0, 2, 0)]) == 0                # no wall
    assert x([(11, 0, 1, 1), (12, 0, 3, 0)]) == 1                               # full
    assert x([(11, 0, 1, 1), (12, 1, 1, 0)], [(12, 2, 0)]) == 1                 # foreign hostage
    assert x([(11, 0, 1, 1), (12, 1, 1, 0)], [(12, 0, 0)]) == 0                 # his own man
    assert x([(1, 0, 1, 1), (3, 1, 2, 0), (4, 1, 2, 0)]) == 1                   # 3 is his base: he wins


def test_win_chances():
    from test_rules import pos
    def c(s):
        out = (C.c_double * 4)()
        LIB.a_chances(C.byref(s), out)
        assert abs(sum(out) - 1) < 1e-9 and min(out) > 0
        return list(out)
    x = c(new_game())
    assert max(x) - min(x) < .05 and x[0] == max(x)              # equal, but for who starts
    near = c(pos([(24 + 1, 0, 1, 1)]))                           # 6 squares from home with company
    assert near[0] > .7
    s = pos([(25, 0, 1, 1), (4, 1, 1, 1), (11, 2, 1, 1)])        # three of them ready to win
    assert all(v > .2 for v in c(s)[:3]) and c(s)[3] < .05
    for s in random_positions(3, 300):
        if s.phase != OVER:
            a, b = c(s), c(rotate(s, 1))
            assert all(abs(a[p] - b[(p + 1) % 4]) < 1e-12 for p in range(4))


def test_balanced_luck():
    """Each group of 36 games has every throw once; the first four are balanced together, and reshuffled after 36^4 games"""
    from itertools import combinations
    import ctypes as C, numpy as np
    LIB.a_luck.argtypes = [C.c_uint64, C.c_int64, C.c_int, C.c_int, C.c_int, C.c_void_p]

    def deal(seed, start, n, what, events):
        out = np.zeros((n, events), np.uint8)
        LIB.a_luck(seed, start, n, what, events, out.ctypes.data)
        return out.astype(int)

    def once(x, cards=36): return len(np.unique(x @ cards ** np.arange(x.shape[1]))) == len(x)
    n = 36**4
    x = deal(5, 0, n, 0, 4)
    assert once(x)
    assert all(once(x[k * 36**3:(k + 1) * 36**3][:, list(c)]) for k in range(36) for c in combinations(range(4), 3))
    assert all(once(x[k * 36**2:(k + 1) * 36**2][:, list(c)]) for k in range(0, 36**2, 7) for c in combinations(range(4), 2))
    y = deal(5, n - 72, 144, 0, 20)         # across the end of the round
    assert (y[:72, :4] == x[-72:]).all() and (y[72:, :4] != x[:72]).any()
    for what, cards, first in ((0, 36, 0), (1, 6, 8), (2, 14, 0)):
        z = deal(8, 0, 10 * cards, what, 20)
        assert all(once(z[g * cards:(g + 1) * cards, k:k + 1]) for g in range(10) for k in range(first, 20))
    # The first eight extra dice: all eight together once in 36^4 games, any two evenly in 36^2, each evenly in 36
    e = deal(5, 0, n, 1, 8)
    assert once(e, 6)
    for k in range(0, 36**2, 11):
        g = e[k * 36**2:(k + 1) * 36**2]
        assert all((np.bincount(6 * g[:, a] + g[:, b], minlength=36) == 36).all() for a, b in combinations(range(8), 2))
        assert all((np.bincount(g[:36, a], minlength=6) == 6).all() for a in range(8))
    # and they are not tied to the throws of two dice: every pair of values comes, about equally often
    for a in range(4):
        for b in range(8):
            count = np.bincount(6 * x[:, a] + e[:, b], minlength=216)
            assert count.min() > 0.9 * n / 216 and count.max() < 1.1 * n / 216
    # In one game over many shuffles, as random as real dice
    for game in (0, 77, n + 3):
        z = np.array([np.concatenate([deal(s, game, 1, 0, 6)[0] // 6, deal(s, game, 1, 1, 10)[0]]) for s in range(20000)])
        for a, b in ((0, 1), (2, 3), (3, 4), (4, 5), (0, 6), (1, 8), (6, 7), (7, 8), (13, 14)):
            count = np.bincount(z[:, a] * 6 + z[:, b], minlength=36)
            assert ((count - 20000 / 36)**2 / (20000 / 36)).sum() < 80      # chi square, 35 degrees of freedom
