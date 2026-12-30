// Rules of "Vengeance a Chicago". The reference is vengeance-start.md, section 1.
// C interface, so that Python can load it with ctypes (see sim/veng.py).
#include <cstdint>
#include <cstring>
#ifdef __AVX512BW__
#include <immintrin.h>
#endif

namespace {

constexpr int N = 28, BASE = 28, NONE = 4, GF = 4;  // GF: godfather bit in men[]
constexpr int MAX_PLAYS = 256, MAX_EVENTS = 64;

enum Phase : uint8_t { THROW2, THROW1, PLAY, SHOT, OVER };
enum SquareType { DANGER, NEUTRAL, SHOOT, BASESQ, SAFE };
constexpr int TYPE[7] = {DANGER, NEUTRAL, SHOOT, BASESQ, SAFE, SHOOT, NEUTRAL};
enum EventType : uint8_t {
    E_MOVE, E_HOSTAGE, E_FREED, E_KILLED, E_BACK, E_WHEEL, E_GF_KILLED, E_WIN, E_DRAW, E_SKIPPED
};

inline int type(int sq) { return TYPE[sq % 7]; }
inline int base_sq(int p) { return 7 * p + 3; }
inline int fwd(int from, int to) { return (to - from + N) % N; }

}  // namespace

extern "C" {

struct State {              // only bytes: no padding, so memcmp compares positions
    uint8_t owner[N];       // player on the square, or NONE
    uint8_t men[N];         // his soldiers (0-3), + GF if his godfather is there
    uint8_t host[N];        // owner of the hostage, or NONE
    uint8_t host_gf[N];     // 1 if the hostage is a godfather
    uint8_t base[4];        // soldiers in base
    uint8_t dead[4];
    uint8_t gf[4];          // godfather's square, or BASE
    uint8_t next[4];        // next[p] plays after p
    uint8_t player, phase;
    uint8_t d1, d2;         // dice to play (phase PLAY); d2 = 0 for the extra die
    uint8_t shots, extra;   // shots left; 1 if the extra die of a double is due
    uint8_t winner;         // 0-3; 4 for a draw; 255 while the game goes on
};

struct Move { uint8_t origin, steps, gf; };          // origin BASE = from the base
struct Play { uint8_t n; Move m[2]; State result; }; // n = 0: nothing can be played
struct Event { uint8_t type, player, square, gf, to; };
struct Events { int32_t n; Event e[MAX_EVENTS]; };

}  // extern "C"

namespace {

void emit(Events* ev, int t, int p, int sq = 255, int gf = 0, int to = 255) {
    if (ev && ev->n < MAX_EVENTS)
        ev->e[ev->n++] = {uint8_t(t), uint8_t(p), uint8_t(sq), uint8_t(gf), uint8_t(to)};
}

// The square has just lost its last occupant: a hostage becomes an ordinary man.
void vacate(State& s, int sq, Events* ev) {
    s.men[sq] = 0;
    s.owner[sq] = NONE;
    if (s.host[sq] != NONE) {
        s.owner[sq] = s.host[sq];
        s.men[sq] = s.host_gf[sq] ? GF : 1;
        emit(ev, E_FREED, s.host[sq], sq, s.host_gf[sq]);
        s.host[sq] = NONE;
        s.host_gf[sq] = 0;
    }
}

void clear_host(State& s, int sq) { s.host[sq] = NONE; s.host_gf[sq] = 0; }

void kill_godfather(State& s, int p, Events* ev) {
    emit(ev, E_GF_KILLED, p, s.gf[p], 1);
    for (int sq = 0; sq < N; sq++) {
        if (s.host[sq] == p) clear_host(s, sq);
        if (s.owner[sq] == p) vacate(s, sq, ev);
    }
    s.gf[p] = BASE;
    s.base[p] = 3;
    s.dead[p] = 5;
}

void kill_soldier(State& s, int sq, Events* ev) {
    int p = s.owner[sq];
    emit(ev, E_KILLED, p, sq);
    s.dead[p]++;
    if (--s.men[sq] == 0) vacate(s, sq, ev);
}

void kill_host_soldier(State& s, int sq, Events* ev) {
    emit(ev, E_KILLED, s.host[sq], sq);
    s.dead[s.host[sq]]++;
    clear_host(s, sq);
}

bool can_land(const State& s, int p, int sq) {
    if (s.owner[sq] == p) return (s.men[sq] & 3) + (s.men[sq] >> 2) < 3;
    return s.host[sq] == NONE || s.host[sq] == p;
}

int target(int p, int origin, int steps) {
    return origin == BASE ? (base_sq(p) + steps - 1) % N : (origin + steps) % N;
}

bool wins(const State& s, int p, Move m) {
    return m.gf && m.origin != BASE && target(p, m.origin, m.steps) == base_sq(p);
}

// Is there such a man, free to move, and can he land there?
bool legal(const State& s, int p, Move m) {
    if (m.gf) {
        if (s.gf[p] != m.origin) return false;
        if (m.origin != BASE && (s.owner[m.origin] != p || !(s.men[m.origin] & 3))) return false;
        if (wins(s, p, m)) return true;
    } else if (m.origin == BASE) {
        if (!s.base[p]) return false;
    } else if (s.owner[m.origin] != p || !(s.men[m.origin] & 3)) {
        return false;
    }
    return can_land(s, p, target(p, m.origin, m.steps));
}

enum Outcome { SURVIVES, DIES, GF_DIES, WINS };

Outcome move_man(State& s, int p, Move m, Events* ev) {
    int sq = target(p, m.origin, m.steps);
    bool win = wins(s, p, m);
    emit(ev, E_MOVE, p, m.origin, m.gf, sq);

    if (m.origin == BASE) {
        if (!m.gf) s.base[p]--;
    } else {
        s.men[m.origin] -= m.gf ? GF : 1;
        if (!s.men[m.origin]) vacate(s, m.origin, ev);
    }
    if (win) {
        s.gf[p] = sq;
        s.winner = p;
        s.phase = OVER;
        s.shots = s.extra = 0;
        emit(ev, E_WIN, p, sq, 1);
        return WINS;
    }
    // Coming around: before the effects of landing.
    if (m.origin != BASE && s.dead[p]) {
        int d = fwd(m.origin, base_sq(p));
        if (d >= 1 && d <= m.steps) { s.dead[p]--; s.base[p]++; emit(ev, E_BACK, p); }
    }

    int o = s.owner[sq];
    if (o == p) {
        if (s.host[sq] != NONE) {  // own man holding a hostage: the hostage dies
            if (s.host_gf[sq]) kill_godfather(s, s.host[sq], ev);
            else kill_host_soldier(s, sq, ev);
        }
    } else if (o != NONE) {
        if (s.host[sq] == p) {     // the captor dies, the hostage is free
            if (s.men[sq] & GF) kill_godfather(s, o, ev);
            else kill_soldier(s, sq, ev);
        } else if (s.men[sq] == 1 || s.men[sq] == GF) {  // one enemy: hostage
            s.host[sq] = o;
            s.host_gf[sq] = s.men[sq] == GF;
            s.men[sq] = 0;
            emit(ev, E_HOSTAGE, o, sq, s.host_gf[sq]);
        } else {                   // two or three enemies: the man who lands dies
            if (m.gf) { kill_godfather(s, p, ev); return GF_DIES; }
            s.dead[p]++;
            emit(ev, E_KILLED, p, sq);
            return DIES;
        }
    }
    s.owner[sq] = p;
    s.men[sq] += m.gf ? GF : 1;
    if (m.gf) s.gf[p] = sq;
    if (type(sq) == SHOOT) s.shots++;
    return SURVIVES;
}

// Whatever the dice, does the player have a man able to move?
bool movable(const State& s, int p) {
    if (s.gf[p] == BASE || s.base[p]) return true;
    for (int sq = 0; sq < N; sq++)
        if (s.owner[sq] == p && (s.men[sq] & 3)) return true;
    return false;
}

void next_player(State& s, Events* ev) {
    s.shots = s.extra = 0;
    for (int i = 0; i < 4; i++) {
        s.player = s.next[s.player];
        if (movable(s, s.player)) { s.phase = THROW2; return; }
        emit(ev, E_SKIPPED, s.player);
    }
    s.phase = OVER;
    s.winner = NONE;  // nobody can ever move again: draw
    emit(ev, E_DRAW, NONE);
}

// After a play, or after a shot.
void proceed(State& s, Events* ev) {
    s.d1 = s.d2 = 0;
    if (s.phase == OVER) return;
    if (s.shots) s.phase = SHOT;
    else if (s.extra && movable(s, s.player)) { s.extra = 0; s.phase = THROW1; }
    else next_player(s, ev);
}

void apply_moves(State& s, const Move* m, int n, Events* ev) {
    int p = s.player;
    for (int i = 0; i < n; i++) {
        Outcome o = move_man(s, p, m[i], ev);
        if (o == WINS) break;
        if (o == GF_DIES) { next_player(s, ev); s.d1 = s.d2 = 0; return; }
    }
    proceed(s, ev);
}

// The same as !memcmp, much faster: this is what list_plays does most
#ifdef __AVX512BW__
inline bool same(const State& a, const State& b) {
    static_assert(sizeof(State) > 128 && sizeof(State) <= 192);
    auto x = reinterpret_cast<const char*>(&a), y = reinterpret_cast<const char*>(&b);
    auto diff = [&](size_t i) { return _mm512_xor_si512(_mm512_loadu_si512(x + i), _mm512_loadu_si512(y + i)); };
    const __m512i d = _mm512_or_si512(_mm512_or_si512(diff(0), diff(64)), diff(sizeof(State) - 64));
    return !_mm512_test_epi32_mask(d, d);
}
#else
inline bool same(const State& a, const State& b) { return !std::memcmp(&a, &b, sizeof a); }
#endif

struct List {
    Play* out;
    int n = 0;
    void add(State s, Move a, Move b, int k) {  // s: position after the k moves, not ended
        proceed(s, nullptr);
        put(s, a, b, k);
    }
    void put(const State& s, Move a, Move b, int k) {
        for (int i = 0; i < n; i++)
            if (same(out[i].result, s)) return;
        if (n == MAX_PLAYS) __builtin_trap();
        out[n].n = uint8_t(k);
        out[n].m[0] = a;
        out[n].m[1] = b;
        out[n].result = s;
        n++;
    }
};

// Calls f(move) for every man who can legally move by `steps`.
template <class F>
void each_move(const State& s, int p, int steps, bool with_gf, F f) {
    Move m{s.gf[p], uint8_t(steps), 1};
    if (with_gf && legal(s, p, m)) f(m);
#ifdef __AVX512BW__
    const __mmask32 k = (1u << N) - 1;       // squares with soldiers of p, then the base
    uint32_t from = _mm256_mask_cmpeq_epi8_mask(k, _mm256_maskz_loadu_epi8(k, s.owner), _mm256_set1_epi8(char(p)))
        & _mm256_test_epi8_mask(_mm256_maskz_loadu_epi8(k, s.men), _mm256_set1_epi8(3));
    if (s.base[p]) from |= 1u << BASE;
    for (; from; from &= from - 1) {
        const int o = __builtin_ctz(from);
#else
    for (int o = 0; o <= N; o++) {
#endif
        m = {uint8_t(o), uint8_t(steps), 0};
        if (legal(s, p, m)) f(m);
    }
}

int list_plays(const State& s, Play* out) {
    List l{out};
    const int p = s.player;
    const Move no{0, 0, 0};
    const bool two = s.d2 != 0;

    // Moves which end the turn or the game are complete plays on their own.
    auto first = [&](Move m, State& t) {
        Outcome o = move_man(t, p, m, nullptr);
        if (o == WINS) { t.d1 = t.d2 = 0; l.put(t, m, no, 1); }
        if (o == GF_DIES) { next_player(t, nullptr); t.d1 = t.d2 = 0; l.put(t, m, no, 1); }
        return o;
    };

    if (two)
        each_move(s, p, s.d1 + s.d2, false, [&](Move m) {
            State t = s;
            move_man(t, p, m, nullptr);
            l.add(t, m, no, 1);
        });

    for (int k = 0; k < (two && s.d1 != s.d2 ? 2 : 1); k++) {
        int a = k ? s.d2 : s.d1, b = k ? s.d1 : s.d2;
        each_move(s, p, a, true, [&](Move m) {
            State t = s;
            Outcome o = first(m, t);
            if (o == WINS || o == GF_DIES) return;
            if (!two) { l.add(t, m, no, 1); return; }
            // The soldier who has just moved can't move again: he may not leave
            // his new square unless another soldier is there.
            int at = target(p, m.origin, m.steps);
            bool stuck = !m.gf && o == SURVIVES && (t.men[at] & 3) == 1;
            bool any = false;
            each_move(t, p, b, !m.gf, [&](Move m2) {
                if (stuck && !m2.gf && m2.origin == at) return;
                any = true;
                State u = t;
                Outcome o2 = move_man(u, p, m2, nullptr);
                if (o2 == WINS) { u.d1 = u.d2 = 0; l.put(u, m, m2, 2); }
                else if (o2 == GF_DIES) { next_player(u, nullptr); u.d1 = u.d2 = 0; l.put(u, m, m2, 2); }
                else l.add(u, m, m2, 2);
            });
            if (any) return;
            // Only this soldier could use the other die: he has to jump instead.
            Move jump{m.origin, uint8_t(a + b), 0};
            if (!m.gf && o == SURVIVES && legal(s, p, jump)) return;
            l.add(t, m, no, 1);
        });
    }
    if (!l.n) l.add(s, no, no, 0);
    return l.n;
}

void shoot(State& s, int wheel, Events* ev) {
    const int p = s.player, t = type(wheel);
    const int sqs[2] = {wheel, wheel + 14};
    bool gf_dies[4] = {};
    emit(ev, E_WHEEL, p, wheel, 0, wheel + 14);
    s.shots--;
    // Godfathers are only marked here: both squares are hit simultaneously.
    if (t != SAFE)
        for (int sq : sqs) {
            bool hit_host = s.host[sq] != NONE && s.host[sq] != p;
            bool hit_men = s.owner[sq] != NONE && s.owner[sq] != p && (t == DANGER || !hit_host);
            if (hit_host) {
                if (s.host_gf[sq]) gf_dies[s.host[sq]] = true;
                else kill_host_soldier(s, sq, ev);
            }
            if (hit_men) {
                int o = s.owner[sq], soldiers = s.men[sq] & 3;
                if (s.men[sq] & GF && (t == DANGER || !soldiers)) gf_dies[o] = true;
                for (int i = 0; i < (t == DANGER ? soldiers : soldiers ? 1 : 0); i++)
                    kill_soldier(s, sq, ev);
            }
        }
    for (int q = 0; q < 4; q++)
        if (gf_dies[q]) kill_godfather(s, q, ev);
    proceed(s, ev);
}

void throw_dice(State& s, int d1, int d2) {
    if (s.phase == THROW2) s.extra = d1 == d2;
    else d2 = 0;
    s.d1 = uint8_t(d1);
    s.d2 = uint8_t(d2);
    s.phase = PLAY;
}

struct Rng {
    uint64_t x;
    uint64_t next() {  // splitmix64
        uint64_t z = (x += 0x9E3779B97F4A7C15ull);
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
        return z ^ (z >> 31);
    }
    int below(int n) { return int((unsigned __int128)next() * n >> 64); }
    double unit() { return double(next() >> 11) * 0x1.0p-53; }
};

int spin(Rng& r, const double* cumul) {
    if (!cumul) return r.below(14);
    double u = r.unit() * cumul[13];
    int i = 0;
    while (i < 13 && u >= cumul[i]) i++;
    return i;
}

void init(State& s, const uint8_t* order) {
    std::memset(&s, 0, sizeof s);
    std::memset(s.owner, NONE, N);
    std::memset(s.host, NONE, N);
    for (int i = 0; i < 4; i++) {
        s.base[i] = 8;
        s.gf[i] = BASE;
        s.next[order[i]] = order[(i + 1) % 4];
    }
    s.player = order[0];
    s.phase = THROW2;
    s.winner = 255;
}

}  // namespace

extern "C" {

// One game of a batch. Python reads these arrays directly.
struct Env {
    State s;
    int32_t n_plays, throws;
    int32_t done, winner, length;  // about the game which ended in the last step, if any
    int32_t truncated;
    Rng rng;
    State last;             // position in which that game ended
    Play plays[MAX_PLAYS];
};

int v_sizes(int i) {
    const int z[] = {sizeof(State), sizeof(Play), sizeof(Events), sizeof(Env), MAX_PLAYS};
    return z[i];
}
void v_init(State* s, const uint8_t* order) { init(*s, order); }
void v_dice(State* s, int d1, int d2) { throw_dice(*s, d1, d2); }
int v_plays(const State* s, Play* out) { return list_plays(*s, out); }
void v_play(State* s, const Move* m, int n, Events* ev) { apply_moves(*s, m, n, ev); }
void v_shoot(State* s, int wheel, Events* ev) { shoot(*s, wheel, ev); }
int v_movable(const State* s, int p) { return movable(*s, p); }

// The same position with board and players turned by q quarters.
void v_rotate(const State* a, State* b, int q) {
    *b = *a;
    auto who = [&](int p) { return p < 4 ? (p + q) % 4 : p; };
    for (int i = 0; i < N; i++) {
        int j = (i + 7 * q) % N;
        b->owner[j] = who(a->owner[i]);
        b->men[j] = a->men[i];
        b->host[j] = who(a->host[i]);
        b->host_gf[j] = a->host_gf[i];
    }
    for (int p = 0; p < 4; p++) {
        int r = who(p);
        b->base[r] = a->base[p];
        b->dead[r] = a->dead[p];
        b->gf[r] = a->gf[p] == BASE ? BASE : (a->gf[p] + 7 * q) % N;
        b->next[r] = who(a->next[p]);
    }
    b->player = who(a->player);
    b->winner = who(a->winner);
}

// 0 if the position is sound, otherwise the number of the broken invariant.
int v_check(const State* s) {
    int soldiers[4], gfs[4] = {};
    for (int p = 0; p < 4; p++) {
        soldiers[p] = s->base[p] + s->dead[p];
        if (s->gf[p] == BASE) gfs[p]++;
    }
    for (int i = 0; i < N; i++) {
        int n = (s->men[i] & 3) + (s->men[i] >> 2);
        if ((s->owner[i] == NONE) != (n == 0)) return 1;
        if (n > 3 || s->men[i] > 7) return 2;
        if (s->host[i] != NONE && (n != 1 || s->host[i] == s->owner[i])) return 3;
        if (s->host[i] == NONE && s->host_gf[i]) return 4;
        if (n) {
            soldiers[s->owner[i]] += s->men[i] & 3;
            if (s->men[i] & GF) { gfs[s->owner[i]]++; if (s->gf[s->owner[i]] != i) return 5; }
        }
        if (s->host[i] != NONE) {
            if (s->host_gf[i]) { gfs[s->host[i]]++; if (s->gf[s->host[i]] != i) return 6; }
            else soldiers[s->host[i]]++;
        }
    }
    // The winner's godfather is on his base square, maybe among enemies: only gf[] says so.
    if (s->winner < 4 && s->gf[s->winner] == base_sq(s->winner)) gfs[s->winner]++;
    for (int p = 0; p < 4; p++) {
        if (soldiers[p] != 8) return 7;
        if (gfs[p] != 1) return 8;
    }
    return 0;
}

// Batch: plays the chance events until somebody has to choose. A throw with no
// legal move is passed automatically. A finished game restarts at once, with a
// random order of play. max_throws <= 0: no limit.
static void env_advance(Env* e, const double* cumul, int max_throws) {
    for (;;) {
        State& s = e->s;
        bool cut = max_throws > 0 && e->throws >= max_throws && (s.phase == THROW2 || s.phase == THROW1);
        if (s.phase == OVER || cut) {
            e->done = 1;
            e->winner = s.phase == OVER ? s.winner : -1;
            e->truncated = s.phase != OVER;
            e->length = e->throws;
            e->last = s;
            uint8_t o[4] = {0, 1, 2, 3};
            for (int i = 3; i > 0; i--) { int j = e->rng.below(i + 1); uint8_t t = o[i]; o[i] = o[j]; o[j] = t; }
            init(s, o);
            e->throws = 0;
        } else if (s.phase == SHOT) {
            shoot(s, spin(e->rng, cumul), nullptr);
        } else {
            int a = 1 + e->rng.below(6), b = 1 + e->rng.below(6);
            throw_dice(s, a, b);
            e->throws++;
            e->n_plays = list_plays(s, e->plays);
            if (e->plays[0].n) return;
            s = e->plays[0].result;
        }
    }
}

void v_batch_init(Env* e, int n, uint64_t seed, const double* cumul, int max_throws) {
    for (int i = 0; i < n; i++) {
        e[i].rng.x = seed * 0xD1342543DE82EF95ull + uint64_t(i) * 0xA0761D6478BD642Full;
        e[i].rng.next();
        uint8_t o[4] = {0, 1, 2, 3};
        for (int k = 3; k > 0; k--) { int j = e[i].rng.below(k + 1); uint8_t t = o[k]; o[k] = o[j]; o[j] = t; }
        init(e[i].s, o);
        e[i].throws = 0;
        e[i].done = e[i].truncated = 0;
        env_advance(&e[i], cumul, max_throws);
    }
}

// Steps games lo..hi-1, so that several Python threads can share a batch.
void v_batch_step(Env* e, const int32_t* actions, int lo, int hi, const double* cumul, int max_throws) {
    for (int i = lo; i < hi; i++) {
        e[i].done = e[i].truncated = 0;
        e[i].s = e[i].plays[actions[i]].result;
        env_advance(&e[i], cumul, max_throws);
    }
}

// Random games, for measurements. Returns the number of decisions; -1 if a position is unsound.
// lengths/winners: one per game. plays_hist[k]: throws with k legal plays.
int64_t v_random_games(uint64_t seed, int games, int max_throws, int check,
                       int32_t* lengths, int32_t* winners, int64_t* plays_hist) {
    static thread_local Env e;
    int64_t decisions = 0;
    int g = 0;
    v_batch_init(&e, 1, seed, nullptr, max_throws);
    while (g < games) {
        if (check)
            for (int i = 0; i < e.n_plays; i++)
                if (v_check(&e.plays[i].result)) return -1;
        if (plays_hist) plays_hist[e.n_plays]++;
        int32_t a = e.rng.below(e.n_plays);
        v_batch_step(&e, &a, 0, 1, nullptr, max_throws);
        decisions++;
        if (e.done) { lengths[g] = e.length; winners[g] = e.winner; g++; }
    }
    return decisions;
}

}  // extern "C"
