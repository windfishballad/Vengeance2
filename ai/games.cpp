// Many games at once for the network: positions as inputs, legal plays, dice and wheel.
// Uses the rules (sim/engine.cpp) and the heuristics (sim/arena.cpp) unchanged.
#include "../sim/arena.cpp"

namespace {

// A position seen by the player to move: he is player 0 and his base is on square 3.
// 28 squares x (owner 0 none, 1-4; soldiers; godfather; owner of the hostage; hostage is a godfather)
// 4 players x (in base; dead; godfather 0 in base, 1 + squares past his base; captive; turns until he plays)
// turn: higher die, lower die, shots, extra die due, phase
constexpr int OBS = 28 * 5 + 4 * 5 + 5, PLAY_BYTES = 6, MAX_LISTED = 128;
constexpr uint8_t NET = 255;

void encode(const State& s, uint8_t* o) {
    const int me = s.player;
    auto who = [&](int p) { return uint8_t(p == NONE ? 0 : 1 + (p - me + 4) % 4); };
    for (int j = 0; j < N; j++, o += 5) {
        int i = (j + 7 * me) % N;
        o[0] = who(s.owner[i]); o[1] = s.men[i] & 3; o[2] = s.men[i] >> 2;
        o[3] = who(s.host[i]); o[4] = s.host_gf[i];
    }
    uint8_t wait[4];
    for (int k = 0, p = me; k < 4; k++, p = s.next[p]) wait[p] = uint8_t(k);
    for (int r = 0; r < 4; r++, o += 5) {
        int p = (me + r) % 4, g = s.gf[p];
        o[0] = s.base[p]; o[1] = s.dead[p];
        o[2] = uint8_t(g == BASE ? 0 : 1 + fwd(base_sq(p), g));
        o[3] = g != BASE && s.host[g] == p && s.host_gf[g];
        o[4] = wait[p];
    }
    o[0] = std::max(s.d1, s.d2); o[1] = std::min(s.d1, s.d2);
    o[2] = s.shots; o[3] = s.extra; o[4] = s.phase;
}

// Each move: token of the origin (28 = the player's own token, for the base), token of the
// square reached, godfather. 255 = no second move.
void encode_play(const State& s, const Play& pl, uint8_t* o) {
    const int me = s.player;
    for (int j = 0; j < 2; j++, o += 3) {
        if (j >= pl.n) { o[0] = o[1] = o[2] = 255; continue; }
        Move m = pl.m[j];
        o[0] = uint8_t(m.origin == BASE ? 28 : (m.origin - 7 * me + N) % N);
        o[1] = uint8_t((target(me, m.origin, m.steps) - 7 * me + N) % N);
        o[2] = m.gf;
    }
}

// All the plays of a throw. With a double, two moves whose order doesn't matter are listed once,
// in an order which depends on the numbers of the squares, so on the seat: here always in the
// order of the player's own numbering, unless both orders are listed because they differ.
void encode_plays(const State& s, const Play* pl, int n, uint8_t* o) {
    for (int k = 0; k < n; k++) encode_play(s, pl[k], o + PLAY_BYTES * k);
    if (s.d1 != s.d2) return;
    bool both[MAX_PLAYS] = {};
    for (int k = 0; k < n; k++)
        for (int i = 0; i < k; i++)
            if (!std::memcmp(o + 6 * k, o + 6 * i + 3, 3) && !std::memcmp(o + 6 * k + 3, o + 6 * i, 3)) both[k] = both[i] = true;
    for (int k = 0; k < n; k++) {
        uint8_t* a = o + 6 * k;
        if (pl[k].n == 2 && !both[k] && std::memcmp(a, a + 3, 3) > 0) std::swap_ranges(a, a + 3, a + 3);
    }
}

struct Game {
    State s;
    int32_t n, throws, played;
    uint8_t seat[4];  // number of the heuristic, or NET
    Rng rng;
    Play plays[MAX_PLAYS];
};

void deal(Game& g) {
    uint8_t o[4] = {0, 1, 2, 3};
    for (int i = 3; i > 0; i--) std::swap(o[i], o[g.rng.below(i + 1)]);
    init(g.s, o);
    g.throws = 0;
}

// Plays dice, wheel, compulsory plays and the heuristics' plays until the network has a real
// choice (true), or until the game ends or reaches the limit (false). turns: turns started,
// those of the skipped players included.
bool advance(Game& g, int limit, int& turns) {
    for (;;) {
        State& s = g.s;
        if (s.phase == OVER) return false;
        const int who = s.player;
        if (s.phase == SHOT) { shoot(s, g.rng.below(14), nullptr); turns += skipped(s, who); continue; }
        if (limit > 0 && g.throws >= limit) return false;
        turns += s.phase == THROW2;
        int a = 1 + g.rng.below(6), b = 1 + g.rng.below(6);
        // Higher die first: the same throw always lists the same plays in the same order.
        if (s.phase == THROW2) throw_dice(s, std::max(a, b), std::min(a, b)); else throw_dice(s, a, 0);
        g.throws++;
        g.n = list_plays(s, g.plays);
        int c = 0;
        if (g.n > 1) {
            if (g.seat[s.player] == NET) return true;
            c = best_by_score(s, g.plays, g.n, g.seat[s.player], g.rng);
        }
        s = g.plays[c].result;
        turns += skipped(s, who);
    }
}

}  // namespace

extern "C" {

int g_sizes(int i) { const int z[] = {sizeof(Game), OBS, MAX_LISTED, sizeof(State)}; return z[i]; }
void g_encode(const State* s, uint8_t* o) { encode(*s, o); }
void g_encode_play(const State* s, const Play* p, uint8_t* o) { encode_play(*s, *p, o); }
void g_encode_plays(const State* s, const Play* p, int n, uint8_t* o) { encode_plays(*s, p, n, o); }

// seats: 4 bytes per game.
void g_init(Game* g, int n, uint64_t seed, const uint8_t* seats) {
    for (int i = 0; i < n; i++) {
        g[i].rng.x = seed * 0xD1342543DE82EF95ull + uint64_t(i) * 0xA0761D6478BD642Full;
        g[i].rng.next();
        std::memcpy(g[i].seat, seats + 4 * i, 4);
        g[i].played = 0;
        deal(g[i]);
    }
}

// Games lo..hi-1. action: the play chosen (-1 at the very start, or for a game which has
// stopped). Writes what happened since, then the next decision:
//   after, after_who   the position just after the play, before any dice or wheel; who 255: none
//   turns              turns ended from the decision to `after`, then from `after` to the next one;
//                      a player who can't move loses his turn, which counts
//   over, winner       a game has ended: 1, or 2 at the limit; 0-3, 4 draw
//   obs, who, n, plays next decision. n = 0: this game has played `games` games and stops
void g_step(Game* g, const int32_t* action, int lo, int hi, int limit, int games,
            uint8_t* after, uint8_t* after_who, int32_t* turns, uint8_t* over, uint8_t* winner,
            int32_t* length, uint8_t* obs, uint8_t* who, int32_t* n, uint8_t* plays) {
    for (int i = lo; i < hi; i++) {
        Game& e = g[i];
        after_who[i] = 255; over[i] = 0; turns[2 * i] = turns[2 * i + 1] = 0;
        const bool stopped = games > 0 && e.played >= games;
        int ended = 0;
        if (action[i] >= 0) {
            const int from = e.s.player;
            e.s = e.plays[action[i]].result;
            if (e.s.phase != OVER) {
                encode(e.s, after + OBS * i);
                after_who[i] = e.s.player;
            }
            ended = e.s.phase == THROW2 || e.s.phase == OVER;
            turns[2 * i] = ended + skipped(e.s, from);
        }
        n[i] = 0;
        if (stopped) continue;
        int t = 0;
        bool choice = advance(e, limit, t);
        turns[2 * i + 1] = t + (e.s.phase == OVER) - ended;
        if (!choice) {
            over[i] = e.s.phase == OVER ? 1 : 2;
            winner[i] = e.s.phase == OVER ? e.s.winner : 4;
            length[i] = e.throws;
            deal(e);
            if (++e.played == games) continue;
            // From the base, soldier or godfather: the first throw always leaves a choice.
            if (!advance(e, limit, t)) __builtin_trap();
        }
        encode(e.s, obs + OBS * i);
        who[i] = e.s.player;
        n[i] = e.n;
        if (e.n > MAX_LISTED) __builtin_trap();
        encode_plays(e.s, e.plays, e.n, plays + PLAY_BYTES * MAX_LISTED * i);
    }
}

}  // extern "C"
