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

double dynamic(const View& v, const double* w) {
    double e[N_ALL], chance[4];
    v.before.win_chances(chance);  // of all four players: each enemy counts by his own
    double lambda = std::max(-1.0, 1 - 4 * chance[v.me]);
    for (int i = 0; i < N_ALL; i++) e[i] = w[i] + lambda * w[N_ALL + i];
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

// How a person might think: no weights, only a ranking. Each line breaks the ties of the
// lines above; what is still equal is chosen at random.
double naive_ranking(const View& v, int alone) {
    bool company = v.gf_company() > 0;
    // Progress stops counting once one die can win; there, safe is best and danger is worst.
    int progress = 2 * std::min(v.gf_progress(), 23) + v.gf_on_home_safe() - v.gf_on_home_danger();
    int gfs = 0, men = 0;
    for (int p = 0; p < 4; p++) { gfs += v.killed_gf(p); men += v.killed_soldiers(p); }
    return Ranking()
        .then(v.won(), 1)
        .then(company, 1)                  // on the track with a soldier: above everything else
        .then(company ? 0 : alone, 10000)  // without company: see naive and naive_safe
        .then(progress, 47)
        .then(gfs, 2)
        .then(9 - v.suicides(), 9)
        .then(men, 8)
        .then(v.shots(), 2)
        .score;
}

// Without company, he should be where my men are most likely to join him (0 in base).
double naive(const View& v) { return naive_ranking(v, int(std::lround(10000 * v.gf_join_chance()))); }

// Without company, he should be where enemies are least likely to reach him (safest in base;
// worst when captive).
double naive_safe(const View& v) {
    return naive_ranking(v, v.gf_captive() ? 0 : int(std::lround(10000 * (1 - v.gf_risk()))));
}

// naive, with two changes: before the win zone, a danger square counts as 2.5 squares less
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

// naive2 for somebody in a hurry: as long as the godfather has company, or my men can reach him
// with at least half of the throws, he goes for progress; company only breaks ties.
double naive_bold(const View& v) {
    bool company = v.gf_company() > 0;
    int g = v.gf_square(), progress = 2 * v.gf_progress();
    if (v.gf_progress() >= 23) progress = 60 + v.gf_on_home_safe() - v.gf_on_home_danger();
    else if (g != BASE) progress += type(g) == DANGER ? -5 : type(g) == SAFE ? 3 : 0;
    int join = int(std::lround(36 * v.gf_join_chance()));
    bool supported = !v.gf_captive() && (g == BASE || company || join >= 18);
    int gfs = 0, men = 0;
    for (int p = 0; p < 4; p++) { gfs += v.killed_gf(p); men += v.killed_soldiers(p); }
    return Ranking().then(v.won(), 1).then(supported, 1)
        .then(supported ? progress : join, 61).then(supported ? company : 0, 1)
        .then(supported ? join : progress, 61)
        .then(gfs, 2).then(9 - v.suicides(), 9).then(men, 8).then(v.shots(), 2)
        .then(100 - int(10 * v.exposed()), 100).score;
}

const Heuristic HEURISTICS[] = {
    {"random", random_play},
    {"naive", naive},
    {"naive_safe", naive_safe},
    {"naive2", naive2},
    {"naive_bold", naive_bold},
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
    {"runner", runner},
};
