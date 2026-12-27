// YOUR HEURISTICS. This is the only file to edit.
//
// A heuristic looks at the position reached by one legal play and returns a
// score. The play with the highest score is chosen (at random between equals).
// To add one: write a function like those below, add it to the list at the end.
// Then run:   .venv/bin/python sim/arena.py mine careful
//
// What a heuristic can ask (v is the View, "I" am the player who chooses):
//
//   v.won()               this play wins the game
//   v.shots()             shots I have just earned
//   v.gf_square()         my godfather's square, or BASE
//   v.gf_progress()       0 in base, 1 on my base square ... 28 one step before winning
//   v.gf_company()        my soldiers on his square (0-2)
//   v.gf_captive()        he is a hostage
//   v.gf_can_win()        chance (0-1) that my next two dice let him win
//   v.soldiers()          my soldiers alive;       v.soldiers(p) for player p
//   v.in_base()           my soldiers in the base; v.in_base(p)
//   v.hostages()          hostages I hold
//   v.captive()           my soldiers held as hostages
//   v.gf_hostages()       godfathers I hold
//   v.risk(sq)            chance (0-1) that an enemy can reach sq before I play again
//   v.gf_risk()           the same for my godfather's square, 0 in base
//   v.gf_on_home_safe()   he is on the safe square from which one die can win (6 before home)
//   v.gf_on_home_danger() he is on the danger square from which one die can win (3 before home)
//   v.gf_holds()          he holds a hostage
//   v.gf_shot_risk()      would a hit on his square kill him? 1 yes, 0 no; 1/3 on an ordinary
//                         square if he holds a hostage (only the owner's shot kills him)
//   v.gf_die_chance()     if he holds a hostage or is one: chance (0-1) that the hostage's
//                         owner, or his captor's side, lands there and kills him; otherwise 0
//   v.gf_catch_chance()   in the same cases: chance that one of my men reaches him next throw
//   v.reach(p, sq)        chance that player p brings a man to sq with one throw
//   v.exposed()           sum of the risks of my soldiers who are alone on a square
//   v.exposed_shots()     my soldiers exposed to shots: per ordinary square 1, or 1/3 if I hold
//                         a hostage there; safe squares 0; danger squares every soldier
//   v.enemy_gf_progress() the most advanced enemy godfather, counted like gf_progress
//   v.gf_progress(p)      the same as gf_progress for player p
//   v.killed_gf(p)        this play killed p's godfather
//   v.killed_soldiers(p)  soldiers of p killed by this play (0 if his godfather died)
//   v.gf_exposed(p)       one of my shots would kill p's godfather if it hit his square
//   v.gf_takeable(p)      if I land on p's godfather, I take him (or kill him)
//   v.expected_shots()    average number of shots (0-2) my next two dice can earn
//                         (approximate: ignores moves made possible by the first man)
//   v.shot_value(gf, soldier, freed)  average value of one shot over the 14 wheel positions;
//                         gf(p) and soldier(p) give the value of each kill (see careful5)
//   v.gf_join_chance()    he is on the track without company: chance that one of my men reaches
//                         him with my next throw (gf_catch_chance is only for hostage cases)
//   v.suicides()          my men who died in this play by landing on 2 or more enemies (9: godfather)
//   Ranking().then(value, max).then(...).score   ranks by the first value, then the next ...
//   v.gf_stuck(p)         chance (0-1) that neither of two dice lets p's godfather land safely:
//                         walls of 2 or 3 men of any other player, and squares he can't enter
//   v.before.win_chances(c)  fills c[0..3] with each player's chance of winning (fitted on games)
//   v.before              position before the play (same questions: v.before.soldiers() ...)
//
// Raw position: v.s.owner[sq], v.s.men[sq], v.s.host[sq] (see struct State in engine.cpp).
// type(sq) gives DANGER, NEUTRAL, SHOOT, BASESQ or SAFE.

double random_play(const View&) { return 0; }

// Win if possible, keep the godfather accompanied, take hostages, advance.
double careful(const View& v) {
    if (v.won()) return 1e9;
    double x = 0;
    x += 6 * v.gf_progress();
    if (v.gf_square() != BASE && v.gf_company() == 0) x -= 60;   // he can't move alone
    if (v.gf_captive()) x -= 150;
    x -= 120 * v.gf_risk() * (v.gf_company() == 0);              // alone: may be taken
    x += 120 * v.gf_can_win();
    x += 20 * v.soldiers();
    x += 10 * v.hostages() + 60 * v.gf_hostages();
    x += 8 * v.shots();
    x -= 10 * v.exposed();
    return x;
}

// The same as careful, with exposed_shots() instead of exposed().
double careful_shots(const View& v) {
    if (v.won()) return 1e9;
    double x = 0;
    x += 6 * v.gf_progress();
    if (v.gf_square() != BASE && v.gf_company() == 0) x -= 60;   // he can't move alone
    if (v.gf_captive()) x -= 150;
    x -= 120 * v.gf_risk() * (v.gf_company() == 0);              // alone: may be taken
    x += 120 * v.gf_can_win();
    x += 20 * v.soldiers();
    x += 10 * v.hostages() + 60 * v.gf_hostages();
    x += 8 * v.shots();
    x -= 10 * v.exposed_shots();
    return x;
}

// The same as careful, with the godfather's risk split: shots, dice, and rescue.
double careful_gf(const View& v) {
    if (v.won()) return 1e9;
    double x = 0;
    x += 6 * v.gf_progress();
    if (v.gf_square() != BASE && v.gf_company() == 0) x -= 60;   // he can't move alone
    if (v.gf_captive()) x -= 150;
    // Alone without a hostage: he may be taken.
    if (v.gf_square() != BASE && v.gf_company() == 0 && !v.gf_holds()) x -= 120 * v.gf_risk();
    x -= 15 * v.gf_shot_risk();
    x -= 250 * v.gf_die_chance();
    x += 60 * v.gf_catch_chance();
    x += 120 * v.gf_can_win();
    x += 20 * v.soldiers();
    x += 10 * v.hostages() + 60 * v.gf_hostages();
    x += 8 * v.shots();
    x -= 10 * v.exposed();
    return x;
}

// careful, with the finer risks. The godfather's company is worth COMPANY; when he is
// alone, being catchable gives back only a fraction CATCH < 1 of it, so that joining him
// is always worth more than staying within reach.
double careful2(const View& v) {
    const double COMPANY = 90, CATCH = 0.6;
    if (v.won()) return 1e9;
    double x = 0;
    x += 6 * v.gf_progress();
    if (v.gf_square() != BASE && v.gf_company() == 0) {
        x -= COMPANY * (1 - CATCH * v.gf_catch_chance());
        x -= 120 * v.gf_risk();                                  // may be taken
    }
    if (v.gf_captive()) x -= 150;
    x -= 5 * v.gf_shot_risk();
    x -= 80 * v.gf_die_chance();
    x += 120 * v.gf_can_win();
    x += 20 * v.soldiers();
    x += 10 * v.hostages() + 60 * v.gf_hostages();
    x += 8 * v.shots();
    x -= 8 * v.exposed() + 3 * v.exposed_shots();
    return x;
}

// careful2, with progress capped once a single die can win, a bonus on the safe square
// from which he can win (smaller if he is alone but catchable), and a penalty on the
// danger square from which he can win.
double careful3(const View& v) {
    const double COMPANY = 90, CATCH = 0.6;
    const double HOME_SAFE = 100, ALONE = 0.8, HOME_DANGER = 10;
    if (v.won()) return 1e9;
    double x = 0;
    x += 6 * std::min(v.gf_progress(), 23);                    // 23: one die can win
    if (v.gf_on_home_safe() && !v.gf_captive())
        x += HOME_SAFE * (v.gf_company() ? 1 : ALONE * v.gf_catch_chance());
    if (v.gf_on_home_danger()) x -= HOME_DANGER;
    if (v.gf_square() != BASE && v.gf_company() == 0) {
        x -= COMPANY * (1 - CATCH * v.gf_catch_chance());
        x -= 120 * v.gf_risk();                                  // may be taken
    }
    if (v.gf_captive()) x -= 150;
    x -= 5 * v.gf_shot_risk();
    x -= 80 * v.gf_die_chance();
    x += 120 * v.gf_can_win();
    x += 20 * v.soldiers();
    x += 10 * v.hostages() + 60 * v.gf_hostages();
    x += 8 * v.shots();
    x -= 8 * v.exposed() + 3 * v.exposed_shots();
    return x;
}

// careful3, more aggressive: bonuses for killing godfathers and soldiers, and for shots
// earned while an enemy godfather is exposed, all larger when he is close to winning.
double careful4(const View& v) {
    const double COMPANY = 90, CATCH = 0.6;
    const double HOME_SAFE = 100, ALONE = 0.8, HOME_DANGER = 10;
    const double KILL_GF = 0, KILL_GF_HOME = 250, KILL_SOLDIER = 140, SHOT_GF = 0;  // SHOT_GF > 0 played worse
    if (v.won()) return 1e9;
    double x = 0;
    x += 6 * std::min(v.gf_progress(), 23);                    // 23: one die can win
    if (v.gf_on_home_safe() && !v.gf_captive())
        x += HOME_SAFE * (v.gf_company() ? 1 : ALONE * v.gf_catch_chance());
    if (v.gf_on_home_danger()) x -= HOME_DANGER;
    if (v.gf_square() != BASE && v.gf_company() == 0) {
        x -= COMPANY * (1 - CATCH * v.gf_catch_chance());
        x -= 120 * v.gf_risk();                                  // may be taken
    }
    if (v.gf_captive()) x -= 150;
    x -= 5 * v.gf_shot_risk();
    x -= 80 * v.gf_die_chance();
    x += 120 * v.gf_can_win();
    x += 20 * v.soldiers();
    x += 10 * v.hostages() + 60 * v.gf_hostages();
    x += 8 * v.shots();
    x -= 8 * v.exposed() + 3 * v.exposed_shots();
    for (int p = 0; p < 4; p++) {
        if (p == v.me) continue;
        double home = v.before.gf_progress(p) / 28.0;            // 0 in base, 1 one step from winning
        if (v.killed_gf(p)) x += KILL_GF + KILL_GF_HOME * home;
        // Few men left and a godfather close to home: up to KILL_SOLDIER each.
        x += KILL_SOLDIER * v.killed_soldiers(p) * (9 - v.before.soldiers(p)) / 8.0 * (0.2 + 0.8 * home);
        if (v.gf_exposed(p)) x += SHOT_GF * v.shots() * v.gf_progress(p) / 28.0;
    }
    return x;
}

// careful4, also setting up shots: a small bonus for the shots it can expect to earn with
// its next throw, times what a shot would hit.
double careful5(const View& v) {
    const double COMPANY = 90, CATCH = 0.6;
    const double HOME_SAFE = 100, ALONE = 0.8, HOME_DANGER = 10;
    const double KILL_GF = 250, KILL_SOLDIER = 140;
    const double SETUP = 0.3;
    if (v.won()) return 1e9;
    double x = 0;
    x += 6 * std::min(v.gf_progress(), 23);                    // 23: one die can win
    if (v.gf_on_home_safe() && !v.gf_captive())
        x += HOME_SAFE * (v.gf_company() ? 1 : ALONE * v.gf_catch_chance());
    if (v.gf_on_home_danger()) x -= HOME_DANGER;
    if (v.gf_square() != BASE && v.gf_company() == 0) {
        x -= COMPANY * (1 - CATCH * v.gf_catch_chance());
        x -= 120 * v.gf_risk();                                  // may be taken
    }
    if (v.gf_captive()) x -= 150;
    x -= 5 * v.gf_shot_risk();
    x -= 80 * v.gf_die_chance();
    x += 120 * v.gf_can_win();
    x += 20 * v.soldiers();
    x += 10 * v.hostages() + 60 * v.gf_hostages();
    x -= 8 * v.exposed() + 3 * v.exposed_shots();
    // What a kill is worth, in position w: more if p's godfather is close to home, and for
    // a soldier also if p has few men left.
    auto home = [](const Position& w, int p) { return w.gf_progress(p) / 28.0; };
    auto gf = [&](const Position& w, int p) { return KILL_GF * home(w, p); };
    auto soldier = [&](const Position& w, int p) {
        return KILL_SOLDIER * (9 - w.soldiers(p)) / 8.0 * (0.2 + 0.8 * home(w, p));
    };
    for (int p = 0; p < 4; p++) {
        if (p == v.me) continue;
        if (v.killed_gf(p)) x += gf(v.before, p);
        x += v.killed_soldiers(p) * soldier(v.before, p);
    }
    // Valued before the play, so that killing somebody doesn't make shots look worse.
    double shot = v.before.shot_value([&](int p) { return gf(v.before, p); },
                                       [&](int p) { return soldier(v.before, p); }, 0);
    x += 8 * v.shots();
    x += SETUP * v.expected_shots() * shot;
    return x;
}

// careful5 with all weights in a table, so that sim/spsa.py can tune them, and with the
// credit for being catchable also when he is alone without any hostage.
enum Weight { W_SAFE, W_SAFE_ALONE, W_DANGER, W_COMPANY, W_CATCH, W_RISK, W_CAPTIVE, W_SHOT_RISK,
              W_DIE, W_CAN_WIN, W_SOLDIER, W_HOSTAGE, W_GF_HOSTAGE, W_SHOT, W_EXPOSED,
              W_EXPOSED_SHOTS, W_KILL_GF, W_KILL_SOLDIER, W_SETUP, N_WEIGHTS };

double weighted(const View& v, const double* w) {
    if (v.won()) return 1e9;
    double x = 6 * std::min(v.gf_progress(), 23);  // fixed: it sets the scale of the others
    double join = v.gf_join_chance();
    if (v.gf_on_home_safe() && !v.gf_captive()) x += w[W_SAFE] * (v.gf_company() ? 1 : w[W_SAFE_ALONE] * join);
    if (v.gf_on_home_danger()) x -= w[W_DANGER];
    if (v.gf_square() != BASE && v.gf_company() == 0)
        x -= w[W_COMPANY] * (1 - w[W_CATCH] * join) + w[W_RISK] * v.gf_risk();
    if (v.gf_captive()) x -= w[W_CAPTIVE];
    x -= w[W_SHOT_RISK] * v.gf_shot_risk() + w[W_DIE] * v.gf_die_chance();
    x += w[W_CAN_WIN] * v.gf_can_win();
    x += w[W_SOLDIER] * v.soldiers();
    x += w[W_HOSTAGE] * v.hostages() + w[W_GF_HOSTAGE] * v.gf_hostages();
    x -= w[W_EXPOSED] * v.exposed() + w[W_EXPOSED_SHOTS] * v.exposed_shots();
    auto gf = [&](int p) { return w[W_KILL_GF] * v.before.gf_progress(p) / 28.0; };
    auto soldier = [&](int p) {
        return w[W_KILL_SOLDIER] * (9 - v.before.soldiers(p)) / 8.0 * (0.2 + 0.8 * v.before.gf_progress(p) / 28.0);
    };
    for (int p = 0; p < 4; p++) {
        if (p == v.me) continue;
        if (v.killed_gf(p)) x += gf(p);
        x += v.killed_soldiers(p) * soldier(p);
    }
    x += w[W_SHOT] * v.shots();
    x += w[W_SETUP] * v.expected_shots() * v.once([&] { return v.before.shot_value(gf, soldier, 0); });
    return x;
}

const double CAREFUL6[N_WEIGHTS] = {100, 0.8, 10, 90, 0.9, 120, 150, 5, 80, 120, 20, 10, 60, 8, 8, 3, 250, 140, 0.3};
double careful6(const View& v) { return weighted(v, CAREFUL6); }

// The same with the weights found by sim/spsa.py (runs/spsa-20261225-121310).
const double CAREFUL_TUNED[N_WEIGHTS] = {
    /* safe           */ 261.198,
    /* safe_alone     */ 0.74,
    /* danger         */ 19.916,
    /* company        */ 44.178,
    /* catch          */ 0.961,
    /* risk           */ 4.168,
    /* captive        */ 238.082,
    /* shot_risk      */ 19.767,
    /* die            */ 133.19,
    /* can_win        */ 217.294,
    /* soldier        */ 26.691,
    /* hostage        */ 0.438,
    /* gf_hostage     */ 0.015,
    /* shot           */ 9.543,
    /* exposed        */ 7.209,
    /* exposed_shots  */ 3.487,
    /* kill_gf        */ 48.821,
    /* kill_soldier   */ 76.813,
    /* setup          */ 0.73
};
double careful_tuned(const View& v) { return weighted(v, CAREFUL_TUNED); }

// careful_tuned whose weights change with the situation: w + lambda * slope, where lambda goes
// from -1 (my chance of winning is 50% or more) to 0 (25%) and 1 (none). Four new terms: walls in the way of enemy
// godfathers and of mine, shots at the last companion of a godfather, and men ready to take
// a godfather who is alone. Weights first, then their slopes in the same order.
enum MoreWeights { W_WALL = N_WEIGHTS, W_MY_PATH, W_ISOLATE, W_AMBUSH, N_ALL };

// e: the weights in this situation; chance: of winning, for the four players before the play
double situated(const View& v, double* e, const double* chance) {
    e[W_CATCH] = std::clamp(e[W_CATCH], 0.0, 0.99);
    e[W_SAFE_ALONE] = std::clamp(e[W_SAFE_ALONE], 0.0, 0.99);
    double x = weighted(v, e);
    if (v.won()) return x;
    x -= e[W_MY_PATH] * v.gf_stuck(v.me);
    double isolate = 0;
    for (int p = 0; p < 4; p++) {
        int g = v.s.gf[p];
        if (p == v.me || g == BASE || v.gf_captive(p)) continue;
        x += e[W_WALL] * v.gf_stuck(p) * chance[p];
        if ((v.s.men[g] & 3) == 1 && type(g) != SAFE && type(g) != DANGER) isolate += chance[p];
        if (v.gf_takeable(p)) x += e[W_AMBUSH] * v.reach(v.me, g) * chance[p];
    }
    if (isolate > 0) x += e[W_ISOLATE] * (v.shots() + 0.5 * v.expected_shots()) * isolate;
    return x;
}

// n weights then their n slopes
void situation(const View& v, const double* w, int n, double* e, double* chance) {
    v.before.win_chances(chance);  // of all four players: each enemy counts by his own
    const double lambda = std::max(-1.0, 1 - 4 * chance[v.me]);
    for (int i = 0; i < n; i++) e[i] = w[i] + lambda * w[n + i];
}

double dynamic(const View& v, const double* w) {
    double e[N_ALL], chance[4];
    situation(v, w, N_ALL, e, chance);
    return situated(v, e, chance);
}

// dynamic with the weights found by sim/spsa.py, in the order of the two lists of names (enum) above.
// careful_slopes: careful_tuned plus slopes, without the four new terms (runs/spsa-20261225-133610).
const double CAREFUL_SLOPES[2 * N_ALL] = {
    261.2, 0.74, 19.92, 44.18, 0.961, 4.168, 238.1, 19.77, 133.2, 217.3, 26.69, 0.438,
    0.015, 9.543, 7.209, 3.487, 48.82, 76.81, 0.73, 0, 0, 0, 0,
    // slopes
    31.31, 0.02273, -0.4049, -19.86, -0.04018, -1.698, 7.141, -20.79, -103.3, -72.12, 9.847, -1.018,
    8.373, 4.683, 2.717, -2.007, -10.33, 14.72, -0.08067, 0, 0, 0, 0
};
double careful_slopes(const View& v) { return dynamic(v, CAREFUL_SLOPES); }

// careful_dynamic: everything tuned, with the four new terms (runs/spsa-20261225-135833).
const double CAREFUL_DYNAMIC[2 * N_ALL] = {
    230.8, 0.8452, 16.65, 48.65, 0.9322, 0.2631, 228.6, 14.2, 80.45, 529.4, 35.57, 0.2905,
    0.2933, 13.63, 7.716, 6.174, 41.64, 100.6, 0.452, 16.42, -25.41, 11.29, 15.65,
    // slopes
    50.09, -0.1245, -1.432, -9.002, -0.09258, -4.443, -68.32, -21.16, -17.43, 37.84, 12.58, -2.712,
    9.631, 9.814, 0.7454, 0.145, 33.63, -19.19, -0.07783, 67.47, -14.02, -3.142, -23.46
};
double careful_dynamic(const View& v) { return dynamic(v, CAREFUL_DYNAMIC); }

// Only runs home with the godfather and one soldier.
double runner(const View& v) {
    if (v.won()) return 1e9;
    double x = 10 * v.gf_progress() + 100 * v.gf_can_win();
    if (v.gf_square() != BASE && v.gf_company() == 0) x -= 45;
    return x;
}

// The reference for the new family below: the best of the first ones, which ranked without company
// by the chance that one of my men joins him, then progress. No weights, only a ranking: each line
// breaks the ties of the lines above; what is still equal is chosen at random. Before the win zone, a danger square counts as 2.5 squares less
// progress and a safe one as 1.5 more; and the last ties go to the fewest exposed soldiers.
double naive2(const View& v) {
    bool company = v.gf_company() > 0;
    int g = v.gf_square(), progress = 2 * v.gf_progress();  // in half squares
    if (v.gf_progress() >= 23) progress = 60 + v.gf_on_home_safe() - v.gf_on_home_danger();
    else if (g != BASE) progress += type(g) == DANGER ? -5 : type(g) == SAFE ? 3 : 0;
    int gfs = 0, men = 0;
    for (int p = 0; p < 4; p++) { gfs += v.killed_gf(p); men += v.killed_soldiers(p); }
    return Ranking()
        .then(v.won(), 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(10000 * v.gf_join_chance())), 10000)
        .then(progress, 61)
        .then(gfs, 2)
        .then(9 - v.suicides(), 9)
        .then(men, 8)
        .then(v.shots(), 2)
        .then(100 - int(10 * v.exposed()), 100)
        .score;
}

// The naive_v family: how the author plays, built one rule at a time. Each version is compared with
// the one before it, two against two (results in runs/naive-v.txt).
bool gf_in_win_zone(const View& v) { return v.gf_progress() >= 23; }   // one die can win

// 1: company, then the win zone, then before it raw progress (0 in base).
double naive_v1(const View& v) {
    const bool zone = gf_in_win_zone(v);
    return Ranking()
        .then(v.won(), 1)
        .then(v.gf_company() > 0, 1)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .score;
}

// Over the 36 throws, the sum of the squares my godfather can gain and still have company: he moves
// by one die to a square where a soldier of mine already is, or can come with the other die. 0 for
// a throw which allows none. What the others play in between is ignored.
// cap: squares gained inside the win zone are not counted, only those needed to enter it.
int gf_expected_progress(const View& v, bool cap = false) {
    const State& s = v.s;
    const int me = v.me, g = s.gf[me];
    if (g != BASE && !v.gf_company()) return 0;       // in base he can always leave
    auto mine = [&](int q) { return s.owner[q] == me && (s.men[q] & 3); };
    bool lands[7], there[7];
    for (int a = 1; a <= 6; a++) { const int t = target(me, g, a); lands[a] = can_land(s, me, t); there[a] = mine(t); }
    auto joins = [&](int a, int b) {          // he goes a squares; a soldier comes with b
        const int t = target(me, g, a);
        return there[a] || mine((t - b + N) % N) || (s.base[me] && target(me, BASE, b) == t);
    };
    const int most = cap ? std::max(0, 23 - v.gf_progress()) : 6;
    int sum = 0;
    for (int a = 1; a <= 6; a++)
        for (int b = 1; b <= 6; b++) {
            const int hi = std::max(a, b), lo = std::min(a, b);
            sum += std::min(most, lands[hi] && joins(hi, lo) ? hi : lands[lo] && joins(lo, hi) ? lo : 0);
        }
    return sum;
}

// 2: v1, whose ties are broken: with company before the win zone, by expected progress; without
// company, by the chance that a man behind him (or in the base) reaches him, by one die or the total.
double naive_v2(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_company() > 0;
    return Ranking()
        .then(v.won(), 1)
        .then(company, 1)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .then(company && !zone ? gf_expected_progress(v) : 0, 216)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .score;
}

// 3: v2, where being in base counts as having company, with progress 0: one square less than his
// base square. So he comes out only with company, unless every play sends him out.
double naive_v3(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    return Ranking()
        .then(v.won(), 1)
        .then(company, 1)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .then(company && !zone ? gf_expected_progress(v) : 0, 216)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .score;
}

// 4: v3, where expected progress also stops counting once he is in the win zone.
double naive_v4(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    return Ranking()
        .then(v.won(), 1)
        .then(company, 1)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .then(company && !zone ? gf_expected_progress(v, true) : 0, 216)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .score;
}

// 5: v4, where in the win zone with company the safe square is best and the danger square worst.
double naive_v5(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    return Ranking()
        .then(v.won(), 1)
        .then(company, 1)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .then(zone && company ? 1 + v.gf_on_home_safe() - v.gf_on_home_danger() : 0, 2)
        .then(company && !zone ? gf_expected_progress(v, true) : 0, 216)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .score;
}

// 6: v5, where without company catchability comes before the win zone and progress.
double naive_v6(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    return Ranking()
        .then(v.won(), 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .then(zone && company ? 1 + v.gf_on_home_safe() - v.gf_on_home_danger() : 0, 2)
        .then(company && !zone ? gf_expected_progress(v, true) : 0, 216)
        .score;
}

// 7: v6, whose last ties go to the most shots earned.
double naive_v7(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    return Ranking()
        .then(v.won(), 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .then(zone && company ? 1 + v.gf_on_home_safe() - v.gf_on_home_danger() : 0, 2)
        .then(company && !zone ? gf_expected_progress(v, true) : 0, 216)
        .then(v.shots(), 2)
        .score;
}

// 8: v7, which never lets its own godfather die by landing on two or more enemies: back in base he
// would count as having company.
double naive_v8(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    return Ranking()
        .then(v.won(), 1)
        .then(v.suicides() < 9, 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .then(zone && company ? 1 + v.gf_on_home_safe() - v.gf_on_home_danger() : 0, 2)
        .then(company && !zone ? gf_expected_progress(v, true) : 0, 216)
        .then(v.shots(), 2)
        .score;
}

// 9: v8, which on the ordinary squares of the win zone prefers two soldiers with him to one.
double naive_v9(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    // In the zone with company: safe 3, ordinary with two soldiers 2, with one 1, danger 0
    const int square = !zone || !company || v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1;
    return Ranking()
        .then(v.won(), 1)
        .then(v.suicides() < 9, 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .then(square, 3)
        .then(company && !zone ? gf_expected_progress(v, true) : 0, 216)
        .then(v.shots(), 2)
        .score;
}

// Without company: chance that two men of one enemy are on my godfather's square before I play again.
// The first takes him hostage, the second kills him: one die each, from two different men (his
// godfather too, if he can move). If he is already a hostage, one more man of his captor is enough,
// by one die or the total; the same if he holds a hostage: one more man of that colour kills him.
// Ignored: the extra die of a double, shots, and a man who comes back to the base, or is freed, and moves at once.
double gf_killability(const View& v) {
    const State& s = v.s;
    const int me = v.me, g = s.gf[me];
    if (g == BASE || v.gf_company()) return 0;
    if (v.gf_captive()) return v.reach(s.owner[g], g);
    if (s.host[g] != NONE) return v.reach(s.host[g], g);
    double safe = 1;
    for (int p = 0; p < 4; p++) {
        if (p == me) continue;
        int men[7], n = 0;                       // men of p who come to g with a die d
        for (int d = 1; d <= 6; d++) {
            const int q = (g - d + N) % N, soldiers = s.owner[q] == p ? s.men[q] & 3 : 0;
            men[d] = soldiers + (soldiers && s.gf[p] == q);
            if (target(p, BASE, d) == g) men[d] += s.base[p] + (s.gf[p] == BASE);
        }
        for (int a = 1; a <= 6; a++)
            for (int b = 1; b <= 6; b++) n += a == b ? men[a] > 1 : men[a] && men[b];
        safe *= 1 - n / 36.0;
    }
    return 1 - safe;
}

// 10: v9, where without company the lowest killability comes just after catchability (before it: 49.8%).
double naive_v10(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    // In the zone with company: safe 3, ordinary with two soldiers 2, with one 1, danger 0
    const int square = !zone || !company || v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1;
    return Ranking()
        .then(v.won(), 1)
        .then(v.suicides() < 9, 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .then(company ? 0 : 1000 - int(std::lround(1000 * gf_killability(v))), 1000)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .then(square, 3)
        .then(company && !zone ? gf_expected_progress(v, true) : 0, 216)
        .then(v.shots(), 2)
        .score;
}

// 11: v10, where the number of my soldiers alive (hostages included) comes just before the shots.
double naive_v11(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    // In the zone with company: safe 3, ordinary with two soldiers 2, with one 1, danger 0
    const int square = !zone || !company || v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1;
    return Ranking()
        .then(v.won(), 1)
        .then(v.suicides() < 9, 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .then(company ? 0 : 1000 - int(std::lround(1000 * gf_killability(v))), 1000)
        .then(zone, 1)
        .then(zone ? 0 : v.gf_progress(), 22)
        .then(square, 3)
        .then(company && !zone ? gf_expected_progress(v, true) : 0, 216)
        .then(v.soldiers(), 8)
        .then(v.shots(), 2)
        .score;
}

// Progress in half squares with a bonus on the safe squares and a malus on the danger ones, before
// the win zone only: 0 in base, 46 anywhere in the zone.
int gf_adjusted(int me, int sq, int bonus, int malus) {
    if (sq == BASE) return 0;
    const int p = 1 + fwd(base_sq(me), sq);
    return p >= 23 ? 46 : 2 * p + (type(sq) == SAFE ? bonus : type(sq) == DANGER ? -malus : 0);
}
// gf_expected_progress with this progress: for each throw, the best gain among the squares where he
// can have company, or 0 if he had better stay. Sum over the 36 throws, in half squares.
int gf_expected_adjusted(const View& v, int bonus, int malus) {
    const State& s = v.s;
    const int me = v.me, g = s.gf[me], now = gf_adjusted(me, g, bonus, malus);
    if (g != BASE && !v.gf_company()) return 0;
    auto mine = [&](int q) { return s.owner[q] == me && (s.men[q] & 3); };
    int gain[7], sum = 0;
    bool there[7];
    for (int a = 1; a <= 6; a++) {
        const int t = target(me, g, a);
        gain[a] = can_land(s, me, t) ? std::max(0, gf_adjusted(me, t, bonus, malus) - now) : 0;
        there[a] = mine(t);
    }
    auto worth = [&](int a, int b) {          // he goes a squares; a soldier comes with b
        const int t = target(me, g, a);
        return there[a] || mine((t - b + N) % N) || (s.base[me] && target(me, BASE, b) == t) ? gain[a] : 0;
    };
    for (int a = 1; a <= 6; a++) for (int b = 1; b <= 6; b++) sum += std::max(worth(a, b), worth(b, a));
    return sum;
}

// 12: v11, where before the win zone a safe square counts as half a square more, a danger square as
// 3.5 less, in raw and in expected progress. Best of a grid: runs/naive-v.txt.
double naive_v12(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    // In the zone with company: safe 3, ordinary with two soldiers 2, with one 1, danger 0
    const int square = !zone || !company || v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1;
    return Ranking()
        .then(v.won(), 1)
        .then(v.suicides() < 9, 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .then(company ? 0 : 1000 - int(std::lround(1000 * gf_killability(v))), 1000)
        .then(zone, 1)
        .then(zone ? 0 : 20 + gf_adjusted(v.me, v.gf_square(), 1, 7), 90)
        .then(square, 3)
        .then(company && !zone ? gf_expected_adjusted(v, 1, 7) : 0, 4000)
        .then(v.soldiers(), 8)
        .then(v.shots(), 2)
        .score;
}

// 13: v12, whose last ties on the way, on a square neither safe nor danger, go to recovery: the chance
// that another man of mine reaches him, in case a shot kills his company.
double naive_v13(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    // In the zone with company: safe 3, ordinary with two soldiers 2, with one 1, danger 0
    const int square = !zone || !company || v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1;
    // On the way with company, neither on a safe nor on a danger square: who could join him if a shot took his company
    const int sq = v.gf_square();
    const bool exposed = company && !zone && sq != BASE && type(sq) != SAFE && type(sq) != DANGER;
    const int recovery = exposed ? int(std::lround(36 * v.reach(v.me, sq))) : 0;
    return Ranking()
        .then(v.won(), 1)
        .then(v.suicides() < 9, 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .then(company ? 0 : 1000 - int(std::lround(1000 * gf_killability(v))), 1000)
        .then(zone, 1)
        .then(zone ? 0 : 20 + gf_adjusted(v.me, v.gf_square(), 1, 7), 90)
        .then(square, 3)
        .then(company && !zone ? gf_expected_adjusted(v, 1, 7) : 0, 4000)
        .then(v.soldiers(), 8)
        .then(v.shots(), 2)
        .then(recovery, 36)
        .score;
}

// 14: v13, where on the same squares two soldiers with him are better than one, just after expected
// progress; recovery only counts when he has one.
double naive_v14(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    // In the zone with company: safe 3, ordinary with two soldiers 2, with one 1, danger 0
    const int square = !zone || !company || v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1;
    // On the way with company, neither on a safe nor on a danger square: two soldiers with him, or else who could join him if a shot took the only one
    const int sq = v.gf_square();
    const bool exposed = company && !zone && sq != BASE && type(sq) != SAFE && type(sq) != DANGER;
    const int two = exposed && v.gf_company() > 1;
    const int recovery = exposed && !two ? int(std::lround(36 * v.reach(v.me, sq))) : 0;
    return Ranking()
        .then(v.won(), 1)
        .then(v.suicides() < 9, 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .then(company ? 0 : 1000 - int(std::lround(1000 * gf_killability(v))), 1000)
        .then(zone, 1)
        .then(zone ? 0 : 20 + gf_adjusted(v.me, v.gf_square(), 1, 7), 90)
        .then(square, 3)
        .then(company && !zone ? gf_expected_adjusted(v, 1, 7) : 0, 4000)
        .then(two, 1)
        .then(v.soldiers(), 8)
        .then(v.shots(), 2)
        .then(recovery, 36)
        .score;
}

// My soldiers a shot could kill: none on a safe square or in base, one on an ordinary square whatever
// their number, all of them on a danger square.
int soldiers_in_the_open(const View& v) {
    int n = 0;
    for (int q = 0; q < N; q++)
        if (v.s.owner[q] == v.me && type(q) != SAFE) { const int k = v.s.men[q] & 3; n += type(q) == DANGER ? k : k > 0; }
    return n;
}

// 15: v14, where in all cases the fewest soldiers in the open come just after the shots.
double naive_v15(const View& v) {
    const bool zone = gf_in_win_zone(v), company = v.gf_square() == BASE || v.gf_company() > 0;
    // In the zone with company: safe 3, ordinary with two soldiers 2, with one 1, danger 0
    const int square = !zone || !company || v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1;
    // On the way with company, neither on a safe nor on a danger square: two soldiers with him, or else who could join him if a shot took the only one
    const int sq = v.gf_square();
    const bool exposed = company && !zone && sq != BASE && type(sq) != SAFE && type(sq) != DANGER;
    const int two = exposed && v.gf_company() > 1;
    const int recovery = exposed && !two ? int(std::lround(36 * v.reach(v.me, sq))) : 0;
    return Ranking()
        .then(v.won(), 1)
        .then(v.suicides() < 9, 1)
        .then(company, 1)
        .then(company ? 0 : int(std::lround(36 * v.gf_join_chance())), 36)
        .then(company ? 0 : 1000 - int(std::lround(1000 * gf_killability(v))), 1000)
        .then(zone, 1)
        .then(zone ? 0 : 20 + gf_adjusted(v.me, v.gf_square(), 1, 7), 90)
        .then(square, 3)
        .then(company && !zone ? gf_expected_adjusted(v, 1, 7) : 0, 4000)
        .then(two, 1)
        .then(v.soldiers(), 8)
        .then(v.shots(), 2)
        .then(8 - soldiers_in_the_open(v), 8)
        .then(recovery, 36)
        .score;
}

// How near my nearest soldier behind my godfather is, when none is within 12 squares of him: 1 (27
// squares behind) to 15 (13 behind); 16 when one is within 12, where catchability and recovery count;
// 0 if there is none. The base is one square before the base square; the men on his square don't count.
int gf_follower(const View& v) {
    const State& s = v.s;
    const int g = s.gf[v.me];
    if (g == BASE) return 0;
    int near = N;
    for (int d = 1; d < N && near == N; d++) { const int q = (g - d + N) % N; if (s.owner[q] == v.me && (s.men[q] & 3)) near = d; }
    if (s.base[v.me]) near = std::min(near, fwd(base_sq(v.me), g) + 1);
    return N - std::max(12, near);
}

// 16: v15, where the nearest follower counts when nobody is within 12 squares behind the godfather:
// just after catchability when he is alone, last with company.
// The rules as the decision tree draws them: first the rank of the situation, then its own list.
// Each list must stay under 1e15, so that the score is a whole number a double holds exactly.
double naive_v16(const View& v) {
    if (v.won()) return 8e15;
    const int sq = v.gf_square(), near = gf_follower(v), open = 8 - soldiers_in_the_open(v);
    const bool home = sq == BASE, zone = gf_in_win_zone(v), company = home || v.gf_company() > 0;
    const double alive = v.suicides() < 9 ? 4e15 : 0;
    const int progress = 20 + gf_adjusted(v.me, sq, 1, 7);
    Ranking r;
    if (!company) {
        r.then(int(std::lround(36 * v.gf_join_chance())), 36);
        r.then(near, 16);
        r.then(1000 - int(std::lround(1000 * gf_killability(v))), 1000).then(zone, 1).then(zone ? 0 : progress, 90);
        r.then(v.soldiers(), 8);
        r.then(v.shots(), 2);
        r.then(open, 8);
        return alive + r.score;
    }
    if (zone) {
        r.then(v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1, 3);
        r.then(v.soldiers(), 8);
        r.then(v.shots(), 2);
        r.then(open, 8);
        r.then(near, 16);
        return alive + 3e15 + r.score;
    }
    // On an ordinary square a shot kills one soldier: two with him, or else who could join him then
    const bool ordinary = !home && type(sq) != SAFE && type(sq) != DANGER, two = ordinary && v.gf_company() > 1;
    r.then(progress, 90).then(gf_expected_adjusted(v, 1, 7), 4000);
    r.then(two, 1);
    r.then(v.soldiers(), 8);
    r.then(v.shots(), 2);
    r.then(open, 8);
    r.then(ordinary && !two ? int(std::lround(36 * v.reach(v.me, sq))) : 0, 36);
    r.then(near, 16);
    return alive + 2e15 + r.score;
}

// 17: v16 and the enemies killed by this play. A godfather as high as it costs nothing: first when mine is alone, after progress
// on the way, after the kind of square in the win zone. Soldiers just after my own soldiers alive, everywhere.
// Alone in the win zone: safe, then ordinary, then danger square.
double naive_v17(const View& v) {
    if (v.won()) return 8e15;
    const int sq = v.gf_square(), near = gf_follower(v), open = 8 - soldiers_in_the_open(v);
    const bool home = sq == BASE, zone = gf_in_win_zone(v), company = home || v.gf_company() > 0;
    const double alive = v.suicides() < 9 ? 4e15 : 0;
    const int progress = 20 + gf_adjusted(v.me, sq, 1, 7);
    int gf_kills = 0, kills = 0;            // enemies killed by this play, the soldiers of a dead godfather not counted
    for (int p = 0; p < 4; p++) gf_kills += v.killed_gf(p), kills += v.killed_soldiers(p);
    Ranking r;
    if (!company) {
        r.then(gf_kills, 3);
        r.then(int(std::lround(36 * v.gf_join_chance())), 36);
        r.then(near, 16);
        r.then(1000 - int(std::lround(1000 * gf_killability(v))), 1000);
        r.then(!zone ? 0 : v.gf_on_home_safe() ? 3 : v.gf_on_home_danger() ? 1 : 2, 3).then(zone ? 0 : progress, 90);
        r.then(v.soldiers(), 8).then(kills, 24);
        r.then(v.shots(), 2);
        r.then(open, 8);
        return alive + r.score;
    }
    if (zone) {
        r.then(v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1, 3);
        r.then(gf_kills, 3);
        r.then(v.soldiers(), 8).then(kills, 24);
        r.then(v.shots(), 2);
        r.then(open, 8);
        r.then(near, 16);
        return alive + 3e15 + r.score;
    }
    // On an ordinary square a shot kills one soldier: two with him, or else who could join him then
    const bool ordinary = !home && type(sq) != SAFE && type(sq) != DANGER, two = ordinary && v.gf_company() > 1;
    r.then(progress, 90).then(gf_kills, 3).then(gf_expected_adjusted(v, 1, 7), 4000);
    r.then(two, 1);
    r.then(v.soldiers(), 8).then(kills, 24);
    r.then(v.shots(), 2);
    r.then(open, 8);
    r.then(ordinary && !two ? int(std::lround(36 * v.reach(v.me, sq))) : 0, 36);
    r.then(near, 16);
    return alive + 2e15 + r.score;
}

// 18: v17, but killing a godfather who is in his own win zone and whom his men could reach comes before everything except
// entering (or staying in) the win zone with company, even if mine ends up alone.
double naive_v18(const View& v) {
    if (v.won()) return 8e15;
    const int sq = v.gf_square(), near = gf_follower(v), open = 8 - soldiers_in_the_open(v);
    const bool home = sq == BASE, zone = gf_in_win_zone(v), company = home || v.gf_company() > 0;
    const double alive = v.suicides() < 9 ? 4e15 : 0;
    const int progress = 20 + gf_adjusted(v.me, sq, 1, 7);
    int gf_kills = 0, kills = 0;            // enemies killed by this play, the soldiers of a dead godfather not counted
    for (int p = 0; p < 4; p++) gf_kills += v.killed_gf(p), kills += v.killed_soldiers(p);
    bool danger = false;                    // killed in his own win zone, when his men could still reach him
    for (int p = 0; p < 4; p++) danger |= v.killed_gf(p) && v.before.gf_progress(p) >= 23 && v.before.reach(p, v.before.s.gf[p]) > 0;
    Ranking r;
    if (!company) {
        r.then(gf_kills, 3);
        r.then(int(std::lround(36 * v.gf_join_chance())), 36);
        r.then(near, 16);
        r.then(1000 - int(std::lround(1000 * gf_killability(v))), 1000);
        r.then(!zone ? 0 : v.gf_on_home_safe() ? 3 : v.gf_on_home_danger() ? 1 : 2, 3).then(zone ? 0 : progress, 90);
        r.then(v.soldiers(), 8).then(kills, 24);
        r.then(v.shots(), 2);
        r.then(open, 8);
        return alive + (danger ? 2.5e15 : 0) + r.score;
    }
    if (zone) {
        r.then(danger, 1);
        r.then(v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1, 3);
        r.then(gf_kills, 3);
        r.then(v.soldiers(), 8).then(kills, 24);
        r.then(v.shots(), 2);
        r.then(open, 8);
        r.then(near, 16);
        return alive + 3e15 + r.score;
    }
    // On an ordinary square a shot kills one soldier: two with him, or else who could join him then
    const bool ordinary = !home && type(sq) != SAFE && type(sq) != DANGER, two = ordinary && v.gf_company() > 1;
    r.then(progress, 90).then(gf_kills, 3).then(gf_expected_adjusted(v, 1, 7), 4000);
    r.then(two, 1);
    r.then(v.soldiers(), 8).then(kills, 24);
    r.then(v.shots(), 2);
    r.then(open, 8);
    r.then(ordinary && !two ? int(std::lround(36 * v.reach(v.me, sq))) : 0, 36);
    r.then(near, 16);
    return alive + (danger ? 2.7e15 : 2e15) + r.score;
}

// Another godfather is in his own win zone, with company or within reach of one of his men.
bool race(const View& v) {
    for (int p = 0; p < 4; p++) {
        const int g = v.s.gf[p];
        if (p == v.me || g == BASE || v.gf_progress(p) < 23) continue;
        if ((!v.gf_captive(p) && v.s.men[g] & 3) || v.reach(p, g) > 0) return true;
    }
    return false;
}

// 19: v18, but alone in the win zone, catchable and not killable, is better than with company outside it:
// on the safe square only, or on any square in a race.
double naive_v19(const View& v) {
    if (v.won()) return 8e15;
    const int sq = v.gf_square(), near = gf_follower(v), open = 8 - soldiers_in_the_open(v);
    const bool home = sq == BASE, zone = gf_in_win_zone(v), company = home || v.gf_company() > 0;
    const double alive = v.suicides() < 9 ? 4e15 : 0;
    const int progress = 20 + gf_adjusted(v.me, sq, 1, 7);
    int gf_kills = 0, kills = 0;            // enemies killed by this play, the soldiers of a dead godfather not counted
    for (int p = 0; p < 4; p++) gf_kills += v.killed_gf(p), kills += v.killed_soldiers(p);
    bool danger = false;                    // killed in his own win zone, when his men could still reach him
    for (int p = 0; p < 4; p++) danger |= v.killed_gf(p) && v.before.gf_progress(p) >= 23 && v.before.reach(p, v.before.s.gf[p]) > 0;
    Ranking r;
    if (!company) {
        const bool wait = zone && (v.gf_on_home_safe() || race(v)) && v.gf_join_chance() > 0 && gf_killability(v) == 0;
        r.then(gf_kills, 3);
        r.then(int(std::lround(36 * v.gf_join_chance())), 36);
        r.then(near, 16);
        r.then(1000 - int(std::lround(1000 * gf_killability(v))), 1000);
        r.then(!zone ? 0 : v.gf_on_home_safe() ? 3 : v.gf_on_home_danger() ? 1 : 2, 3).then(zone ? 0 : progress, 90);
        r.then(v.soldiers(), 8).then(kills, 24);
        r.then(v.shots(), 2);
        r.then(open, 8);
        return alive + (danger ? 2.5e15 : wait ? 2.3e15 : 0) + r.score;
    }
    if (zone) {
        r.then(danger, 1);
        r.then(v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1, 3);
        r.then(gf_kills, 3);
        r.then(v.soldiers(), 8).then(kills, 24);
        r.then(v.shots(), 2);
        r.then(open, 8);
        r.then(near, 16);
        return alive + 3e15 + r.score;
    }
    // On an ordinary square a shot kills one soldier: two with him, or else who could join him then
    const bool ordinary = !home && type(sq) != SAFE && type(sq) != DANGER, two = ordinary && v.gf_company() > 1;
    r.then(progress, 90).then(gf_kills, 3).then(gf_expected_adjusted(v, 1, 7), 4000);
    r.then(two, 1);
    r.then(v.soldiers(), 8).then(kills, 24);
    r.then(v.shots(), 2);
    r.then(open, 8);
    r.then(ordinary && !two ? int(std::lround(36 * v.reach(v.me, sq))) : 0, 36);
    r.then(near, 16);
    return alive + (danger ? 2.7e15 : 2e15) + r.score;
}

// Hostages, when neither the hostage nor the man who holds him is a godfather. For one hostage: the throws of 36 with which his
// captor can bring another man and kill him, less those with which his own side can come, kill the captor and free him.
// The man who comes may be a godfather: from the base by one die; on the track a soldier beside him reaches the same squares.
// Sum over the hostages I hold, less the sum over my men held by the others.
int hostage_score(const View& v) {
    const State& s = v.s;
    double sum = 0;
    for (int q = 0; q < N; q++) {
        const int captor = s.owner[q], held = s.host[q];
        if (held == NONE || s.host_gf[q] || s.men[q] & GF || (captor != v.me && held != v.me)) continue;
        const double x = v.reach(captor, q) - v.reach(held, q);
        sum += captor == v.me ? x : -x;
    }
    return int(std::lround(36 * sum));
}

// The same for the enemy godfathers I hold, whoever holds them.
int gf_hostage_score(const View& v) {
    const State& s = v.s;
    double sum = 0;
    for (int q = 0; q < N; q++)
        if (s.owner[q] == v.me && s.host[q] != NONE && s.host_gf[q]) sum += v.reach(v.me, q) - v.reach(s.host[q], q);
    return int(std::lround(36 * sum));
}

// 20: v19 and the hostages: the score of the godfathers I hold, then the one of the soldiers; just after the shots, but on the way
// after the exposed soldiers.
// To keep each list a whole number under 5e14, catchability (or recovery) and nearest follower are added into one number: a man
// within 12 squares gives 16 to the follower, and only then can the chance be above 0. The order stays the same.
double naive_v20(const View& v) {
    if (v.won()) return 8e15;
    const int sq = v.gf_square(), near = gf_follower(v), open = 8 - soldiers_in_the_open(v);
    const bool home = sq == BASE, zone = gf_in_win_zone(v), company = home || v.gf_company() > 0;
    const double alive = v.suicides() < 9 ? 4e15 : 0;
    const int progress = 20 + gf_adjusted(v.me, sq, 1, 7);
    int gf_kills = 0, kills = 0;            // enemies killed by this play, the soldiers of a dead godfather not counted
    for (int p = 0; p < 4; p++) gf_kills += v.killed_gf(p), kills += v.killed_soldiers(p);
    bool danger = false;                    // killed in his own win zone, when his men could still reach him
    for (int p = 0; p < 4; p++) danger |= v.killed_gf(p) && v.before.gf_progress(p) >= 23 && v.before.reach(p, v.before.s.gf[p]) > 0;
    const int men = 72 + std::clamp(hostage_score(v), -72, 72), gfs = 36 + std::clamp(gf_hostage_score(v), -36, 36);
    Ranking r;
    if (!company) {
        const bool wait = zone && (v.gf_on_home_safe() || race(v)) && v.gf_join_chance() > 0 && gf_killability(v) == 0;
        r.then(gf_kills, 3);
        r.then(int(std::lround(36 * v.gf_join_chance())) + near, 52);
        r.then(1000 - int(std::lround(1000 * gf_killability(v))), 1000);
        r.then(!zone ? 0 : v.gf_on_home_safe() ? 3 : v.gf_on_home_danger() ? 1 : 2, 3).then(zone ? 0 : progress, 65);
        r.then(v.soldiers(), 8).then(kills, 8);
        r.then(v.shots(), 2);
        r.then(gfs, 72).then(men, 144);
        r.then(open, 8);
        return alive + (danger ? 2e15 : wait ? 1.5e15 : 0) + r.score;
    }
    if (zone) {
        r.then(danger, 1);
        r.then(v.gf_on_home_danger() ? 0 : v.gf_on_home_safe() ? 3 : v.gf_company() > 1 ? 2 : 1, 3);
        r.then(gf_kills, 3);
        r.then(v.soldiers(), 8).then(kills, 8);
        r.then(v.shots(), 2);
        r.then(gfs, 72).then(men, 144);
        r.then(open, 8);
        r.then(near, 16);
        return alive + 3e15 + r.score;
    }
    // On an ordinary square a shot kills one soldier: two with him, or else who could join him then
    const bool ordinary = !home && type(sq) != SAFE && type(sq) != DANGER, two = ordinary && v.gf_company() > 1;
    r.then(progress, 65).then(gf_kills, 3).then(gf_expected_adjusted(v, 1, 7), 720);
    r.then(two, 1);
    r.then(v.soldiers(), 8).then(kills, 8);
    r.then(v.shots(), 2);
    r.then(open, 8);
    r.then(gfs, 72).then(men, 144);
    r.then(ordinary && !two ? int(std::lround(36 * v.reach(v.me, sq))) + near : near, 52);
    return alive + (danger ? 2.5e15 : 1e15) + r.score;
}

// dynamic with the indicators of the naive_v family as more terms, each with a weight and a slope (tuned by sim/spsa.py --mixed).
enum TreeWeights { W_EXPECTED = N_ALL, W_ZONE, W_WAIT, W_KILLABLE, W_FOLLOWER, W_TWO, W_RECOVERY, W_WAY_SAFE, W_WAY_DANGER,
                   W_MEN_HELD, W_GFS_HELD, W_DANGEROUS, W_OPEN, N_MIX };

double mixed(const View& v, const double* w) {
    double e[N_MIX], chance[4];
    situation(v, w, N_MIX, e, chance);
    double x = situated(v, e, chance);
    if (v.won()) return x;
    const int sq = v.gf_square();
    const bool home = sq == BASE, zone = gf_in_win_zone(v), company = home || v.gf_company() > 0;
    if (!company) {
        const double kill = gf_killability(v);
        x -= e[W_KILLABLE] * kill;
        if (zone && kill == 0 && v.gf_join_chance() > 0 && (v.gf_on_home_safe() || race(v))) x += e[W_WAIT];
    } else if (zone) x += e[W_ZONE];
    if (!zone) {
        if (company) x += e[W_EXPECTED] * gf_expected_adjusted(v, 1, 7) / 72.0;   // squares, on average over the throws
        if (!home && type(sq) == SAFE) x += e[W_WAY_SAFE];
        if (!home && type(sq) == DANGER) x -= e[W_WAY_DANGER];
        if (!home && company && type(sq) != SAFE && type(sq) != DANGER)
            x += v.gf_company() > 1 ? e[W_TWO] : e[W_RECOVERY] * v.reach(v.me, sq);
    }
    if (!home) x -= e[W_FOLLOWER] * (16 - gf_follower(v)) / 16.0;                 // 0 when somebody is within 12 squares
    x += (e[W_MEN_HELD] * hostage_score(v) + e[W_GFS_HELD] * gf_hostage_score(v)) / 36.0;
    x -= e[W_OPEN] * soldiers_in_the_open(v);
    for (int p = 0; p < 4; p++)
        if (v.killed_gf(p) && v.before.gf_progress(p) >= 23 && v.before.reach(p, v.before.s.gf[p]) > 0) x += e[W_DANGEROUS];
    return x;
}

// careful_tree: careful_slopes with the indicators of the naive_v family, all tuned together (runs/spsa-20261226-123812-all).
const double CAREFUL_TREE[2 * N_MIX] = {
    262.76, 0.71079, 17.005, 39.229, 0.986, 1.7929, 265.33, 22.761, 93.463, 281.49, 27.07, 0.3714,
    0.10584, 11.265, 6.2953, 3.4192, 40.434, 98.976, 0.64602, 0, 0, 0, 0, 6.5778,
    27.66, 57.238, 2.6873, 12.909, 6.578, 3.9404, 8.4714, -1.0925, 16.021, 15.515, 29.769, 4.3828,
    // slopes
    45.959, 0.13138, -2.8973, -11.437, -0.11433, -1.8155, 53.018, -23.795, -118.14, -58.977, 9.6183, 0.69687,
    8.5404, 4.4485, 2.5189, -0.55468, -7.4746, 19.589, 0.026165, 0, 0, 0, 0, 0.30069,
    -12.004, 5.2238, -30.133, -0.98816, -2.3491, -5.5578, 2.9564, 0.44703, -6.3287, 2.4235, -0.45578, 0.63422
};
double careful_tree(const View& v) { return mixed(v, CAREFUL_TREE); }

// tree_weighted: only what the naive_v family looks at, as a weighted score without slopes (runs/spsa-20261226-123812-tree).
const double TREE_WEIGHTED[2 * N_MIX] = {
    21.383, 0.5094, 13.375, 52.499, 0.74817, 0, 0, 0, 0, 0, 13.369, 0,
    0, 6.8547, 0, 0, 50.609, 59.242, 0, 0, 0, 0, 0, 7.146,
    118.03, 77.727, 82.438, 10.23, 9.4735, 9.5056, 13.113, 21.85, 12.859, 12.115, 107.32, 6.3164,
    // slopes
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0
};
double tree_weighted(const View& v) { return mixed(v, TREE_WEIGHTED); }

const Heuristic HEURISTICS[] = {
    {"random", random_play},
    {"naive2", naive2},
    {"naive_v1", naive_v1},
    {"naive_v2", naive_v2},
    {"naive_v3", naive_v3},
    {"naive_v4", naive_v4},
    {"naive_v5", naive_v5},
    {"naive_v6", naive_v6},
    {"naive_v7", naive_v7},
    {"naive_v8", naive_v8},
    {"naive_v9", naive_v9},
    {"naive_v10", naive_v10},
    {"naive_v11", naive_v11},
    {"naive_v12", naive_v12},
    {"naive_v13", naive_v13},
    {"naive_v14", naive_v14},
    {"naive_v15", naive_v15},
    {"naive_v16", naive_v16},
    {"naive_v17", naive_v17},
    {"naive_v18", naive_v18},
    {"naive_v19", naive_v19},
    {"naive_v20", naive_v20},
    {"careful", careful},
    {"careful_shots", careful_shots},
    {"careful_gf", careful_gf},
    {"careful2", careful2},
    {"careful3", careful3},
    {"careful4", careful4},
    {"careful5", careful5},
    {"careful6", careful6},
    {"careful_tuned", careful_tuned},
    {"careful_slopes", careful_slopes},
    {"careful_dynamic", careful_dynamic},
    {"careful_tree", careful_tree},
    {"tree_weighted", tree_weighted},
    {"runner", runner},
};
