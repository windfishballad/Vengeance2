// Man-by-man moves for people, the hand-made players, and thinking about one position for as long
// as wanted: a search tree (solo_), Monte Carlo (mc_), and games played by the network (flock_). The rules stay in
// sim/engine.cpp: nothing is written twice here, everything goes through legal() and move_man().
#include "../ai/search.cpp"
#include <mutex>

namespace {

struct Step { uint8_t origin, steps, gf, to, extend; };

bool same(Move a, Move b) { return a.origin == b.origin && a.steps == b.steps && a.gf == b.gf; }

// Position after the first k moves of a throw, the turn not being over. Outcome of the last one.
Outcome partial(State& s, const Move* m, int k, Events* ev) {
    Outcome o = SURVIVES;
    const int p = s.player;
    for (int i = 0; i < k; i++) o = move_man(s, p, m[i], ev);
    return o;
}

// The moves which can follow the first one, as in list_plays.
int second_moves(const State& s, Move m, Step* out) {
    const int p = s.player;
    State t = s;
    const Outcome o = move_man(t, p, m, nullptr);
    if (o == WINS || o == GF_DIES || !s.d2 || m.steps == s.d1 + s.d2) return 0;
    const int b = m.steps == s.d1 ? s.d2 : s.d1, at = target(p, m.origin, m.steps);
    const bool stuck = !m.gf && o == SURVIVES && (t.men[at] & 3) == 1;
    int n = 0;
    each_move(t, p, b, !m.gf, [&](Move x) {
        if (stuck && !x.gf && x.origin == at) return;
        out[n++] = {x.origin, x.steps, x.gf, uint8_t(target(p, x.origin, x.steps)), 0};
    });
    return n;
}

}  // namespace

extern "C" {

// The next moves allowed after the k moves done, from the position s of the throw. extend = 1:
// the soldier who has just moved goes on with the other die, which replaces his move by the
// single jump of the total. Returns their number.
int p_moves(const State* s, const Move* done, int k, Step* out) {
    if (s->phase != PLAY || k > 1) return 0;
    const int p = s->player;
    const bool two = s->d2 != 0;
    if (k == 1) {
        int n = second_moves(*s, done[0], out);
        Move m = done[0], jump{m.origin, uint8_t(s->d1 + s->d2), 0};
        State t = *s;
        if (two && !m.gf && m.steps != jump.steps && move_man(t, p, m, nullptr) == SURVIVES && legal(*s, p, jump)) {
            const uint8_t at = uint8_t(target(p, m.origin, m.steps)), to = uint8_t(target(p, jump.origin, jump.steps));
            for (int i = 0; i < n; i++)
                if (out[i].origin == at && !out[i].gf) return n;   // another soldier there can use the die
            out[n++] = {at, uint8_t(jump.steps - m.steps), 0, to, 1};
        }
        return n;
    }
    int n = 0;
    auto add = [&](Move m) { out[n++] = {m.origin, m.steps, m.gf, uint8_t(target(p, m.origin, m.steps)), 0}; };
    if (two) each_move(*s, p, s->d1 + s->d2, false, add);
    for (int c = 0; c < (two && s->d1 != s->d2 ? 2 : 1); c++)
        each_move(*s, p, c ? s->d2 : s->d1, true, add);
    return n;
}

// May the play stop here? 1 yes; 0 another man has to move; 2 the same soldier has to jump on.
int p_complete(const State* s, const Move* done, int k) {
    if (s->phase != PLAY) return 0;
    Step x[256];
    if (k == 0) return p_moves(s, done, 0, x) == 0;
    if (k == 2) return 1;
    if (second_moves(*s, done[0], x)) return 0;
    const Move m = done[0], jump{m.origin, uint8_t(s->d1 + s->d2), 0};
    if (!s->d2 || m.gf || m.steps == jump.steps) return 1;
    State t = *s;
    if (move_man(t, s->player, m, nullptr) == SURVIVES && legal(*s, s->player, jump)) return 2;
    return 1;
}

// The position to show after k moves; returns the outcome of the last one (2: his own godfather
// died, 3: he wins; both end the play).
int p_partial(const State* s, const Move* done, int k, State* out, Events* ev) {
    *out = *s;
    return partial(*out, done, k, ev);
}

// The play chosen by a hand-made player, in the order of list_plays.
int p_choose(const State* s, Player p, uint64_t seed) {
    static thread_local Play pl[MAX_PLAYS];
    const int n = list_plays(*s, pl);
    if (n < 2) return 0;
    Rng r{seed};
    r.next();
    return p.rollouts ? best_by_rollouts(*s, pl, n, p, 3000, r) : best_by_score(*s, pl, n, p.heuristic, r);
}

// ---------------------------------------------------------------- Monte Carlo

// The plays the heuristic likes best, at most `top`: their positions, and their numbers in the
// order of list_plays. A play which wins at once is returned alone.
int mc_candidates(const State* s, int h, int top, uint64_t seed, State* out, int32_t* number) {
    static thread_local Play pl[MAX_PLAYS];
    const int n = list_plays(*s, pl);
    double score[MAX_PLAYS];
    int order[MAX_PLAYS];
    for (int i = 0; i < n; i++) {
        if (pl[i].result.winner == s->player) { out[0] = pl[i].result; number[0] = i; return 1; }
        score[i] = HEURISTICS[h].score(View{{pl[i].result, s->player}, {*s, s->player}, &pl[i]});
        order[i] = i;
    }
    Rng r{seed};
    for (int i = n - 1; i > 0; i--) std::swap(order[i], order[r.below(i + 1)]);
    std::stable_sort(order, order + n, [&](int a, int b) { return score[a] > score[b]; });
    const int k = n < top ? n : top;
    for (int i = 0; i < k; i++) { out[i] = pl[order[i]].result; number[i] = order[i]; }
    return k;
}

// Games from..from+n-1 from each of k positions, h playing the four seats, with the same luck for
// all of them. wins: 4 per position; a draw counts 1/4 for each. turns: turns started after
// each position, all games together.
void mc_run(const State* starts, int k, int h, uint64_t seed, int64_t from, int n, double* wins, int64_t* turns) {
    for (int c = 0; c < k; c++)
        for (int64_t i = from; i < from + n; i++) {
            const int winner = simulate(starts[c], Luck{seed, uint64_t(i)}, h, 3000, turns + c);
            for (int p = 0; p < 4; p++) wins[4 * c + p] += worth(winner, p);
        }
}

// ---------------------------------------------------------------- one tree, many positions at once

// The formulas are those of ai/search.cpp. While a position waits for the network, its path counts
// as visited in the exploration term only (N + O), so that the next descents look elsewhere, and
// no invented result ever enters the values.
struct Solo {
    Tree t;
    std::vector<int32_t> flying;     // O, for each edge
    std::vector<uint8_t> waiting;    // for each node
    // Positions sent to the network together. Two of these at most: one is computed while the other is prepared
    struct Together {
        std::vector<std::vector<std::pair<int, int>>> paths;
        std::vector<int> leaves, first;     // first: number of the first play of each position in the list of all plays
        int plays = 0;
    } sent[2];
    Params q;
    size_t budget;
    int64_t done = 0;

    size_t bytes() const { return t.nodes.size() * (sizeof(Node) + 1) + t.edges.size() * (sizeof(Edge) + 4); }
    void grow() { flying.resize(t.edges.size(), 0); waiting.resize(t.nodes.size(), 0); }

    int pick(const Node& x) const {
        const Edge* e = &t.edges[x.first];
        const int32_t* o = &flying[x.first];
        int total = 0, best = 0;
        for (int k = 0; k < x.count; k++) total += e[k].n + o[k];
        float top = -INFINITY;
        if (x.kind == DECISION) {
            const int me = x.s.player;
            const float u = q.c * std::sqrt(float(std::max(1, total)));
            for (int k = 0; k < x.count; k++) {
                float a = (e[k].n ? t.nodes[e[k].child].v[me] : x.v[me]) + u * e[k].p / float(1 + e[k].n + o[k]);
                if (a > top) { top = a; best = k; }
            }
        } else {
            for (int k = 0; k < x.count; k++) {
                float a = e[k].p * float(total + 1) - float(e[k].n + o[k]);
                if (a > top + 1e-6f) { top = a; best = k; }
            }
        }
        return best;
    }

    // One descent. 1: a position for the network; 0: the end of a game, counted at once;
    // -1: a position already waiting; -2: the root itself is decided
    int descend(Together& b) {
        t.path.clear();
        int id = 0;
        for (;;) {
            if (!t.nodes[id].evaluated) {
                if (waiting[id]) return -1;
                waiting[id] = 1;
                for (auto& [n, e] : t.path) flying[e]++;
                b.paths.push_back(t.path);
                b.leaves.push_back(id);
                b.first.push_back(b.plays);
                if (t.nodes[id].kind == DECISION) b.plays += t.nodes[id].count;
                return 1;
            }
            if (t.nodes[id].kind == END) {
                if (t.path.empty()) return -2;
                go_up(t, q);
                done++;
                return 0;
            }
            if (t.nodes[id].kind == CHANCE && t.nodes[id].first < 0) { open_chance(t, id); grow(); }
            const int e = t.nodes[id].first + pick(t.nodes[id]);
            t.path.push_back({id, e});
            const size_t before = t.nodes.size();
            id = child(t, id, e - t.nodes[id].first);
            if (t.nodes.size() != before) grow();
        }
    }
};

// memory: in bytes. It is only reserved: the computer gives it as the tree grows.
Solo* solo_new(const State* s, double memory, float c) {
    Solo* x = new Solo;
    x->budget = size_t(memory);
    x->q = {c, 2};
    x->t.nodes.reserve(x->budget / (sizeof(Node) + 1) + 4096); x->waiting.reserve(x->t.nodes.capacity());
    x->t.edges.reserve(x->budget / (sizeof(Edge) + 4) + 65536); x->flying.reserve(x->t.edges.capacity());
    add_node(x->t, *s);
    x->grow();
    return x;
}
void solo_free(Solo* x) { delete x; }

// Up to `most` positions for the network. -1: nothing more to find; -2: the memory is used up.
// which: 0 or 1, the batch, whose previous results must have come back (solo_up)
int solo_down(Solo* x, int which, int most) {
    auto& b = x->sent[which];
    b.paths.clear(); b.leaves.clear(); b.first.clear(); b.plays = 0;
    if (x->bytes() >= x->budget) return -2;
    for (int k = 0; k < 4 * most && int(b.leaves.size()) < most; k++) {
        const int r = x->descend(b);
        if (r == -2) return -1;
        if (r == -1) break;
        if (x->bytes() >= x->budget) break;
    }
    return int(b.leaves.size());
}
int solo_plays(const Solo* x, int which) { return x->sent[which].plays; }
// Positions lo..hi-1 of the batch. n: their numbers of plays. plays, row: all the plays in one list, and their positions
void solo_encode(const Solo* x, int which, int lo, int hi, uint8_t* obs, int32_t* n, uint8_t* plays, int32_t* row) {
    const auto& b = x->sent[which];
    thread_local Play pl[MAX_PLAYS];
    for (int i = lo; i < hi; i++) {
        const Node& y = x->t.nodes[b.leaves[i]];
        encode(y.s, obs + OBS * i);
        n[i] = y.kind == DECISION ? y.count : 0;
        if (n[i]) { list_plays(y.s, pl); encode_plays(y.s, pl, n[i], plays + PLAY_BYTES * b.first[i]); }
        for (int k = 0; k < n[i]; k++) row[b.first[i] + k] = i;
    }
}
// policy: one number for each play of the list. turns: the network's estimate of the turns left, for each position
void solo_up(Solo* x, int which, const float* value, const float* policy, const float* turns) {
    auto& b = x->sent[which];
    for (size_t i = 0; i < b.leaves.size(); i++) {
        Node& y = x->t.nodes[b.leaves[i]];
        for (int r = 0; r < 4; r++) { int p = (y.s.player + r) % 4; y.v0[p] = y.v[p] = value[4 * i + r]; }
        y.v0[4] = y.v[4] = y.start + turns[i];
        y.evaluated = true;
        x->waiting[b.leaves[i]] = 0;
        if (y.kind == DECISION) {
            y.first = int(x->t.edges.size());
            for (int k = 0; k < y.count; k++) x->t.edges.push_back({policy[b.first[i] + k], -1, 0});
            x->flying.resize(x->t.edges.size(), 0);
        }
        x->t.path = b.paths[i];
        for (auto& [n, e] : x->t.path) x->flying[e]--;
        go_up(x->t, x->q);
        x->done++;
    }
    b.paths.clear(); b.leaves.clear();
}
// Returns the number of the most visited play, or -1. value: the four win chances, in real seats: after that play, because the
// average at the root also counts the weaker plays the search has tried. Without a decision, those of the position.
int solo_result(const Solo* x, double* value, int64_t* simulations, double* bytes) {
    const Node& r = x->t.nodes[0];
    for (int p = 0; p < 4; p++) value[p] = r.evaluated ? r.v[p] : 0.25;
    *simulations = x->done; *bytes = double(x->bytes());
    if (r.win >= 0) return r.win;
    if (r.kind != DECISION || r.first < 0) return -1;
    int best = 0;
    const Edge* e = &x->t.edges[r.first];
    for (int k = 1; k < r.count; k++)
        if (e[k].n > e[best].n || (e[k].n == e[best].n && e[k].p > e[best].p)) best = k;
    if (e[best].n) for (int p = 0; p < 4; p++) value[p] = x->t.nodes[e[best].child].v[p];
    return best;
}
// Turns left before the end of the game, averaged over the search: after the most visited play, like the chances
double solo_left(const Solo* x) {
    double v[4], b; int64_t n;
    const Node& r = x->t.nodes[0];
    const int k = solo_result(x, v, &n, &b);
    if (k < 0 || r.win >= 0 || !x->t.edges[r.first + k].n) return r.v[4];
    return x->t.nodes[x->t.edges[r.first + k].child].v[4];
}
// Play k at the root: its visits, and the chances after it (untouched without any visit). For the tests.
int solo_play(const Solo* x, int k, double* value) {
    const Edge& e = x->t.edges[x->t.nodes[0].first + k];
    if (e.n) for (int p = 0; p < 4; p++) value[p] = x->t.nodes[e.child].v[p];
    return e.n;
}
int solo_check(const Solo* x) {
    int n, d;
    for (int32_t f : x->flying) if (f) return 9;
    return s_check(&x->t, &n, &d);
}

// ---------------------------------------------------------------- games played to the end by the network alone

}  // extern "C"

// From up to 3 positions, one after each play to compare. Many games side by side; game i of each position has the
// same luck. All four players draw their plays from the network's probabilities.
//
// Short games end first, so the games which are over can't be averaged alone. A game still going on counts for
// m + v - v0: m the search's chances, v0 the network's average first estimate, v its last estimate in this game.
// So nothing jumps when games start, and the result replaces it at the end.
struct Flock {
    static constexpr int MOST = 3;
    struct Slot { State s; Luck luck{0, 0}; int which = -1, n = 0, throws = 0; int64_t game = 0, turns = 0; bool seen = false; float v[5]; };
    struct Result { uint8_t winner = 255; int32_t turns = 0; };      // 255: not over
    int k; State start[MOST]; int32_t turns0[MOST]; uint64_t seed; int64_t most;
    std::vector<Slot> slots;
    std::vector<Result> results[MOST];
    int64_t begun[MOST] = {}; bool active[MOST];
    double first[MOST][5] = {}; int64_t firsts[MOST] = {};            // the first estimates
    std::vector<int> row0[2];                                         // number of the first play of each position in the list
    std::mutex lock;

    static constexpr int LIMIT = 3000;                                // throws; then a draw, as in mc_run
    // Dice, wheel and compulsory plays up to a choice (true) or the end of the game
    static bool on(Slot& g, Play* pl) {
        for (State& s = g.s;;) {
            if (s.phase == OVER) return false;
            const int who = s.player;
            if (s.phase == SHOT) { shoot(s, g.luck.wheel(), nullptr); g.turns += skipped(s, who); continue; }
            if (g.throws++ >= LIMIT) return false;
            if (s.phase == THROW2) {
                const int d = g.luck.two_dice(), a = 1 + d / 6, b = 1 + d % 6;
                g.turns++;
                throw_dice(s, std::max(a, b), std::min(a, b));        // the network has learnt this order
            } else throw_dice(s, 1 + g.luck.one_die(), 0);
            g.n = list_plays(s, pl);
            if (g.n > 1) return true;
            s = pl[0].result;
            g.turns += skipped(s, who);
        }
    }
    // The next game goes to the position which has the fewest. false: all have been played
    bool begin(Slot& g) {
        std::lock_guard<std::mutex> hold(lock);
        int c = -1;
        for (int i = 0; i < k; i++) if (active[i] && begun[i] < most && (c < 0 || begun[i] < begun[c])) c = i;
        g.which = c; g.n = 0;
        if (c < 0) return false;
        g.game = begun[c]++;
        g.s = start[c]; g.luck = Luck{seed, uint64_t(g.game)}; g.throws = 0; g.turns = turns0[c]; g.seen = false;
        return true;
    }
    void end(const Slot& g) { results[g.which][g.game] = {uint8_t(g.s.phase == OVER ? g.s.winner : NONE), int32_t(g.turns)}; }
    void go(Slot& g, Play* pl) {
        while (!on(g, pl)) { end(g); if (!begin(g)) return; }
    }
};

extern "C" {

// turns0: turns counted before each position, that of the player who is still playing included.
// most: games for each position. slots: games side by side, for the two batches together
Flock* flock_new(const State* starts, const int32_t* turns0, int k, uint64_t seed, int64_t most, int slots) {
    Flock* x = new Flock;
    x->k = k; x->seed = seed; x->most = most;
    for (int i = 0; i < k; i++) { x->start[i] = starts[i]; x->turns0[i] = turns0[i]; x->active[i] = true; x->results[i].resize(most); }
    x->slots.resize(slots);
    return x;
}
void flock_free(Flock* x) { delete x; }
void flock_begin(Flock* x, int lo, int hi) {
    thread_local Play pl[MAX_PLAYS];
    for (int i = lo; i < hi; i++) if (x->begin(x->slots[i])) x->go(x->slots[i], pl);
}
void flock_drop(Flock* x, int c) { x->active[c] = false; }

// The positions of slots from..from+count-1 which wait for the network: their numbers in `index`. Returns how many; *plays: all their plays
int flock_list(Flock* x, int which, int from, int count, int32_t* index, int* plays) {
    int m = 0; *plays = 0;
    x->row0[which].clear();
    for (int i = from; i < from + count; i++)
        if (x->slots[i].which >= 0) { index[m++] = i; x->row0[which].push_back(*plays); *plays += x->slots[i].n; }
    return m;
}
void flock_encode(const Flock* x, int which, const int32_t* index, int lo, int hi, uint8_t* obs, int32_t* n, uint8_t* plays, int32_t* row) {
    thread_local Play pl[MAX_PLAYS];
    for (int i = lo; i < hi; i++) {
        const auto& g = x->slots[index[i]];
        const int at = x->row0[which][i];
        encode(g.s, obs + OBS * i);
        n[i] = g.n;
        list_plays(g.s, pl); encode_plays(g.s, pl, g.n, plays + PLAY_BYTES * at);
        for (int k = 0; k < g.n; k++) row[at + k] = i;
    }
}
// As in solo_up. Each game plays on up to its next choice, and a new one takes the place of a game which is over
void flock_up(Flock* x, int which, const int32_t* index, int lo, int hi, const float* value, const float* policy, const float* turns) {
    thread_local Play pl[MAX_PLAYS];
    double first[Flock::MOST][5] = {}; int64_t firsts[Flock::MOST] = {};
    for (int i = lo; i < hi; i++) {
        auto& g = x->slots[index[i]];
        for (int r = 0; r < 4; r++) g.v[(g.s.player + r) % 4] = value[4 * i + r];
        g.v[4] = float(g.turns - 1) + turns[i];      // the turn going on is counted in both
        if (!g.seen) { g.seen = true; firsts[g.which]++; for (int p = 0; p < 5; p++) first[g.which][p] += g.v[p]; }
        list_plays(g.s, pl);
        const float* p = policy + x->row0[which][i];
        double total = 0; for (int k = 0; k < g.n; k++) total += p[k];
        double u = g.luck.ties.unit() * total;
        int k = 0; while (k < g.n - 1 && (u -= p[k]) >= 0) k++;
        const int who = g.s.player;
        g.s = pl[k].result;
        g.turns += skipped(g.s, who);
        if (!x->active[g.which] && !x->begin(g)) continue;
        x->go(g, pl);
    }
    std::lock_guard<std::mutex> hold(x->lock);
    for (int c = 0; c < x->k; c++) { x->firsts[c] += firsts[c]; for (int p = 0; p < 5; p++) x->first[c][p] += first[c][p]; }
}
// For each position: m, 5 numbers each, the search's chances and turns left. out, 7 each: average over the games
// begun (four chances, turns), games begun, games over. Not while games are being played
void flock_result(const Flock* x, const double* m, double* out) {
    for (int c = 0; c < x->k; c++, m += 5, out += 7) {
        double sum[5] = {}; int64_t over = 0;
        for (int64_t i = 0; i < x->begun[c]; i++) {
            const auto& r = x->results[c][i];
            if (r.winner == 255) continue;
            over++; sum[4] += r.turns;
            for (int p = 0; p < 4; p++) sum[p] += worth(r.winner, p);
        }
        for (const auto& g : x->slots) {
            if (g.which != c) continue;
            for (int p = 0; p < 5; p++) sum[p] += m[p] + (g.seen ? g.v[p] - x->first[c][p] / double(x->firsts[c]) : 0);
        }
        for (int p = 0; p < 5; p++) out[p] = x->begun[c] ? sum[p] / double(x->begun[c]) : m[p];
        out[5] = double(x->begun[c]); out[6] = double(over);
    }
}
// Games over in both a and b: how many, and the sum of the squares of the difference of `player`'s results
int64_t flock_pairs(const Flock* x, int a, int b, int player, double* squares) {
    int64_t n = 0; *squares = 0;
    for (int64_t i = 0; i < std::min(x->begun[a], x->begun[b]); i++) {
        const int u = x->results[a][i].winner, v = x->results[b][i].winner;
        if (u == 255 || v == 255) continue;
        const double d = worth(u, player) - worth(v, player);
        n++; *squares += d * d;
    }
    return n;
}

}  // extern "C"

// ---------------------------------------------------------------- games played by the small network (nnue/two.py)

extern "C" {

// Games from..from+n-1 after each of the k positions, the same luck for all, played by the network of `slot` in the four seats.
// stop 0: to the end; otherwise until so many turns have started, and obs, who receive the positions reached for the deep network
// (who 255: the game is over). winner: k x n: 0-3, 4 draw or stopped by the limit, 255 not over
void quick_run(const State* starts, int k, int slot, uint64_t seed, int64_t from, int n, int stop, uint8_t* winner, uint8_t* obs, uint8_t* who) {
    const auto& net = *nnue::NETS[slot];
    for (int i = 0; i < n; i++)                      // game by game: the decks of the luck are shared by neighbours
        for (int c = 0; c < k; c++) {
            Luck luck{seed, uint64_t(from + i)};
            int64_t turns = 0;
            const State t = net.play_out(starts[c], &luck, 1000, &turns, stop ? stop : INT64_MAX);
            const size_t at = size_t(c) * n + i;
            winner[at] = t.phase == OVER ? t.winner : stop && t.phase == THROW2 && turns >= stop ? 255 : NONE;
            if (!stop) continue;
            who[at] = winner[at] == 255 ? t.player : 255;
            if (winner[at] == 255) encode(t, obs + OBS * at);
        }
}

}  // extern "C"
