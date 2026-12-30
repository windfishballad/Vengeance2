// Plays heuristics (heuristics.hpp) against each other, at full speed.
#include "engine.cpp"
#include <algorithm>
#include <array>
#include <atomic>
#include <ctime>
#include <cmath>
#include <vector>

// n[g][from]: throws, out of 36, where a die or the total is a distance d with bit d
// of `from` set, or where a die (not the total) is g. g = 0: none.
const struct Hits {
    uint8_t n[7][1 << 13] = {};
    Hits() {
        for (int g = 0; g < 7; g++)
            for (int f = 0; f < 1 << 13; f++)
                for (int a = 1; a <= 6; a++)
                    for (int b = 1; b <= 6; b++)
                        n[g][f] += ((f >> a | f >> b | f >> (a + b)) & 1) || a == g || b == g;
    }
} HITS;

#include "win_chance.hpp"

struct Position {
    const State& s;
    int me;

    int gf_square() const { return s.gf[me]; }
    bool gf_captive(int p) const { return s.gf[p] != BASE && s.host[s.gf[p]] == p && s.host_gf[s.gf[p]]; }
    bool gf_captive() const { return gf_captive(me); }
    int gf_progress(int p) const { return s.gf[p] == BASE ? 0 : 1 + fwd(base_sq(p), s.gf[p]); }
    int gf_progress() const { return gf_progress(me); }
    int gf_company() const { return s.gf[me] == BASE || gf_captive() ? 0 : s.men[s.gf[me]] & 3; }
    int soldiers(int p) const { return 8 - s.dead[p]; }
    int soldiers() const { return soldiers(me); }
    int in_base(int p) const { return s.base[p]; }
    int in_base() const { return in_base(me); }
    int shots() const { return s.player == me ? s.shots : 0; }
    int hostages() const { return count([&](int q) { return s.host[q] != NONE && s.owner[q] == me; }); }
    int gf_hostages() const { return count([&](int q) { return s.host_gf[q] && s.owner[q] == me; }); }
    int captive() const { return count([&](int q) { return s.host[q] == me && !s.host_gf[q]; }); }
    int enemy_gf_progress() const {
        int b = 0;
        for (int p = 0; p < 4; p++) if (p != me && gf_progress(p) > b) b = gf_progress(p);
        return b;
    }
    // Chance that one of the two dice shows the distance home, if he can move.
    double gf_can_win() const {
        if (s.gf[me] == BASE || !gf_company()) return 0;
        int d = fwd(s.gf[me], base_sq(me));
        return d >= 1 && d <= 6 ? 11 / 36.0 : 0;
    }
    // Chance that at least one enemy throws a die or a total that brings a man
    // to sq. Occupied or blocked squares and extra dice are ignored.
    double risk(int sq) const {
        double safe = 1;
        for (int p = 0; p < 4; p++) if (p != me) safe *= 1 - reach(p, sq);
        return 1 - safe;
    }
    // Chance that player p throws a die or a total which brings one of his men to sq.
    double reach(int p, int sq) const { return reach(p, sq, mirror(p)); }
    // Squares with soldiers of p; square q is bit (28 - q) % 28, so that turning the bits by
    // sq puts the man who is d squares behind sq on bit d.
    uint32_t mirror(int p) const {
        uint32_t m = 0;
        for (int q = 0; q < N; q++) if (s.owner[q] == p && (s.men[q] & 3)) m |= 1u << ((N - q) % N);
        return m;
    }
    double reach(int p, int sq, uint32_t m) const {
        uint32_t from = ((m << sq) | (m >> (N - sq))) & 0x1FFE;  // bits 1 to 12
        int d = fwd(base_sq(p), sq) + 1;  // from the base; the godfather by one die only
        if (d <= 12 && s.base[p]) from |= 1u << d;
        return HITS.n[d <= 6 && s.gf[p] == BASE ? d : 0][from] / 36.0;
    }
    double gf_risk() const { return s.gf[me] == BASE || gf_captive() ? 0 : risk(s.gf[me]); }
    double exposed() const {
        uint32_t m[4] = {mirror(0), mirror(1), mirror(2), mirror(3)};
        double x = 0;
        for (int q = 0; q < N; q++) {
            if (s.owner[q] != me || s.men[q] != 1) continue;
            double safe = 1;
            for (int p = 0; p < 4; p++) if (p != me) safe *= 1 - reach(p, q, m[p]);
            x += 1 - safe;
        }
        return x;
    }
    // Would a shot of mine kill p's godfather if it hit his square?
    bool gf_exposed(int p) const {
        int q = s.gf[p];
        if (p == me || q == BASE || type(q) == SAFE) return false;
        if (type(q) == DANGER || gf_captive(p)) return true;
        // Alone, he is hit unless he holds a hostage who isn't mine: then only the hostage dies.
        return !(s.men[q] & 3) && (s.host[q] == NONE || s.host[q] == me);
    }
    // Can I take p's godfather by landing on him, or kill him (he is my hostage or holds my man)?
    bool gf_takeable(int p) const {
        int q = s.gf[p];
        if (p == me || q == BASE) return false;
        if (gf_captive(p)) return s.owner[q] == me;
        return !(s.men[q] & 3) && (s.host[q] == NONE || s.host[q] == me);
    }
    // Average value of one shot of mine over the 14 wheel positions. gf(p) and soldier(p):
    // value of killing p's godfather or one of his soldiers; freed: of freeing one of my men.
    template <class G, class M> double shot_value(G gf, M soldier, double freed) const {
        double x = 0;
        for (int q = 0; q < N; q++) {
            if (type(q) == SAFE) continue;
            bool hit_host = s.host[q] != NONE && s.host[q] != me;
            if (hit_host) x += s.host_gf[q] ? gf(s.host[q]) : soldier(s.host[q]);
            int o = s.owner[q];
            if (o == NONE || o == me || (hit_host && type(q) != DANGER)) continue;
            int n = s.men[q] & 3;
            if ((s.men[q] & GF) && (type(q) == DANGER || !n)) x += gf(o);  // his soldiers die with him
            else x += soldier(o) * (type(q) == DANGER ? n : 1);
            if (s.host[q] == me) x += freed;
        }
        return x / 14;
    }
    // Average number of shots (0-2) which my next two dice can earn, extra die not counted.
    double expected_shots() const {
        uint32_t from[13] = {};  // from[d]: origins from which d reaches a shoot square alive
        uint32_t two = 0;        // origins with at least two men able to move
        int movers = 0, lone = 0;
        for (int o = 0; o <= N; o++) {
            int n = o == BASE ? s.base[me] : s.owner[o] == me ? s.men[o] & 3 : 0;
            bool g = o == BASE ? s.gf[me] == BASE : n && (s.men[o] & GF);
            if (!n && !g) continue;
            if (n + g > 1) two |= 1u << o;
            movers += n + g;
            lone = o;
            for (int d = 1; d <= (n ? 12 : 6); d++) {
                int q = target(me, o, d);
                if (type(q) != SHOOT || !can_land(s, me, q)) continue;
                bool dies = s.owner[q] != NONE && s.owner[q] != me && s.men[q] != 1 && s.men[q] != GF;
                if (!dies) from[d] |= 1u << o;
            }
        }
        int sum = 0;
        for (int a = 1; a <= 6; a++)
            for (int b = 1; b <= 6; b++) {
                uint32_t A = from[a], B = from[b], u = A | B;
                bool both = A && B && ((u & (u - 1)) || (A & B & two));
                // A soldier who is the only man able to move has to jump by the total.
                if (movers == 1 && s.gf[me] != BASE && can_land(s, me, target(me, lone, a + b))) A = B = 0;
                sum += both ? 2 : A || B || from[a + b] ? 1 : 0;
            }
        return sum / 36.0;
    }
    // On the track without a soldier of mine (alone, or captive): chance that one of my men
    // reaches him with my next throw. 0 in base or with company.
    double gf_join_chance() const {
        return s.gf[me] == BASE || gf_company() ? 0 : reach(me, s.gf[me]);
    }
    // Chance that neither of two dice gives p's godfather a safe landing: he would die (2 or 3
    // men of any other player) or may not land. 0 if he is in base or captive.
    double gf_stuck(int p) const {
        int g = s.gf[p], closed = 0;
        if (g == BASE || gf_captive(p)) return 0;
        for (int d = 1; d <= 6; d++) {
            int q = (g + d) % N;
            if (q == base_sq(p)) continue;  // the winning move is always possible
            bool dies = s.owner[q] != NONE && s.owner[q] != p && s.men[q] != 1 && s.men[q] != GF;
            closed += dies || !can_land(s, p, q);
        }
        return closed * closed / 36.0;
    }
    // Chance of winning of each player, before a throw is played (see win_chance.hpp).
    void win_chances(double* chance) const {
        double sum = 0;
        for (int turn = 0, p = s.player; turn < 4; turn++, p = s.next[p]) {
            Position w{s, p};
            int row = w.gf_captive() ? 0 : 1 + w.gf_progress();
            sum += chance[p] = std::exp(GF_STRENGTH[row][w.gf_company()] + SOLDIER_STRENGTH[w.soldiers()]
                + TURN_STRENGTH[turn] + BASE_STRENGTH * w.in_base() + HOSTAGE_STRENGTH * w.hostages());
        }
        for (int p = 0; p < 4; p++) chance[p] /= sum;
    }
    // The two special squares among the six from which one die can win: the safe one is
    // 6 squares before my base square, the danger one 3 squares before it.
    bool gf_on_home_safe() const { return s.gf[me] == (base_sq(me) - 6 + N) % N; }
    bool gf_on_home_danger() const { return s.gf[me] == (base_sq(me) - 3 + N) % N; }
    bool gf_holds() const {
        int q = s.gf[me];
        return q != BASE && !gf_captive() && s.host[q] != NONE;
    }
    // Would a hit on his square kill my godfather? 1 yes, 0 no, 1/3 if only one enemy's shot can.
    double gf_shot_risk() const {
        int q = s.gf[me];
        if (q == BASE || type(q) == SAFE) return 0;
        if (type(q) == DANGER || gf_captive()) return 1;
        return gf_company() ? 0 : gf_holds() ? 1 / 3.0 : 1;
    }
    // Only when he holds a hostage (whose owner may land there) or is one (his captor's side may).
    double gf_die_chance() const {
        int q = s.gf[me];
        return gf_captive() ? reach(s.owner[q], q) : gf_holds() && !gf_company() ? reach(s.host[q], q) : 0;
    }
    // In the same two cases: chance that one of my men reaches him with my next throw.
    double gf_catch_chance() const {
        return gf_captive() || (gf_holds() && !gf_company()) ? reach(me, s.gf[me]) : 0;
    }
    // Expected number of my soldiers a hit can kill, summed over squares (author's rule):
    // ordinary square 1, or 1/3 if I hold a hostage there (only his owner's shot kills
    // the captor); safe 0; danger: every soldier. A godfather alone is not counted.
    double exposed_shots() const {
        double x = 0;
        for (int q = 0; q < N; q++) {
            int n = s.men[q] & 3;
            if (s.owner[q] != me || !n || type(q) == SAFE) continue;
            x += type(q) == DANGER ? n : s.host[q] == NONE ? 1 : 1 / 3.0;
        }
        return x;
    }

private:
    template <class F> static int count(F f) { int n = 0; for (int q = 0; q < N; q++) n += f(q); return n; }
};

struct View : Position {
    Position before;
    const Play* play = nullptr;
    double* memo = nullptr;  // NAN until known
    // f() must depend only on `before`: computed once for all the plays of a throw.
    template <class F> double once(F f) const {
        if (!memo) return f();
        if (std::isnan(*memo)) *memo = f();
        return *memo;
    }
    // My men who died in this play by landing on two or more enemies; 9 if it was my godfather.
    int suicides() const {
        State t = before.s;
        int n = 0;
        for (int i = 0; play && i < play->n; i++) {
            Outcome o = move_man(t, me, play->m[i], nullptr);
            if (o == GF_DIES) return 9;
            n += o == DIES;
        }
        return n;
    }
    bool won() const { return s.winner == me; }
    // Only death brings a godfather back to his base.
    bool killed_gf(int p) const { return p != me && before.s.gf[p] != BASE && s.gf[p] == BASE; }
    int killed_soldiers(int p) const {  // 0 if his godfather died: that is counted above
        return p == me || killed_gf(p) ? 0 : std::max(0, s.dead[p] - before.s.dead[p]);
    }
};

struct Heuristic { const char* name; double (*score)(const View&); };

// A score which ranks by a first criterion, then a second one to break ties, and so on.
struct Ranking {
    double score = 0;
    // The next criterion: a whole number from 0 to max, higher is better.
    Ranking& then(int value, int max) {
        score = score * (max + 1) + (value < 0 ? 0 : value > max ? max : value);
        return *this;
    }
};

#include "heuristics.hpp"
#include "nnue.hpp"

namespace {

constexpr int N_HEUR = sizeof HEURISTICS / sizeof *HEURISTICS;

// After the heuristics come the networks (nnue.hpp), numbers N_HEUR to N_HEUR + 7, once loaded by a_nnue
double score_of(int h, const View& v) {
    return h < N_HEUR ? HEURISTICS[h].score(v) : nnue::score(h - N_HEUR, v.s, v.me);
}

// rollouts > 0: Monte Carlo. Each of the `candidates` best plays is tried in that many simulated
// games, where all four players use the heuristic; the best average is chosen.
// barriers = 1: the plays are compared two by two, game by game with the same luck: the first
// against the second, then the winner against the third, up to `candidates`. With n the
// points gap between them, stop and take the second when the sum of the differences reaches
// a0 + a1 n, stop and keep the first at -(b0 - b1 n), or after `rollouts` games. Barriers on
// the sum, not on a certainty, because looking often would make a certainty meaningless.
struct Player { int32_t heuristic, rollouts, candidates, barriers; double a0, a1, b0, b1; };

int best_by_score(const State& s, const Play* pl, int n, int h, Rng& r) {
    int best = 0, ties = 0;
    double top = -INFINITY, memo = NAN;
    for (int i = 0; i < n; i++) {
        View v{{pl[i].result, s.player}, {s, s.player}, &pl[i], &memo};
        double x = score_of(h, v);
        if (x > top) { top = x; best = i; ties = 1; }
        else if (x == top && r.below(++ties) == 0) best = i;
    }
    return best;
}

// Players who lost their turn because they can't move, when the turn of `from` has just ended
int skipped(const State& s, int from) {
    int k = 0;
    if (s.phase == THROW2) for (int p = s.next[from]; p != s.player; p = s.next[p]) k++;
    return k;
}

// Plays chance events up to the next throw with a real choice. false: game over or limit.
// turns, if given: counts the turns started, those of the skipped players included.
template <class L> bool chance(State& s, L& luck, int& throws, int limit, Play* pl, int& n, int64_t* turns = nullptr) {
    for (;;) {
        if (s.phase == OVER) return false;
        const int who = s.player;
        if (s.phase == SHOT) { shoot(s, luck.wheel(), nullptr); if (turns) *turns += skipped(s, who); continue; }
        if (throws >= limit) return false;
        const bool two = s.phase == THROW2;
        const int d = two ? luck.two_dice() : luck.one_die();
        if (turns) *turns += two;
        throw_dice(s, two ? 1 + d / 6 : 1 + d, two ? 1 + d % 6 : 0);
        throws++;
        n = list_plays(s, pl);
        if (n > 1) return true;
        s = pl[0].result;
        if (turns) *turns += skipped(s, who);
    }
}

#include "luck.hpp"

// A simulated game from t, h playing the four seats, at most `limit` throws. Returns State.winner.
int simulate(State t, Luck q, int h, int limit, int64_t* turns = nullptr) {
    if (h >= N_HEUR) return nnue::NETS[h - N_HEUR]->play_out(t, &q, limit, turns, INT64_MAX).winner;
    thread_local Play buf[MAX_PLAYS];
    int throws = 0, m;
    while (chance(t, q, throws, limit, buf, m, turns)) {
        const int who = t.player;
        t = buf[best_by_score(t, buf, m, h, q.ties)].result;
        if (turns) *turns += skipped(t, who);
    }
    return t.winner;
}

}  // namespace

// The same with a network: the quarters follow the game, and those of each play come from them.
template <int Q, int H> State nnue::Net<Q, H>::play_out(State t, void* luck_, int limit, int64_t* turns, int64_t stop) const {
    Luck& luck = *static_cast<Luck*>(luck_);
    thread_local Play buf[MAX_PLAYS];
    Acc acc[2], next;                       // acc[now]: quarters of the position `at`
    State at = t;
    int now = 0, throws = 0, m;
    bool first = true;
    while (chance(t, luck, throws, limit, buf, m, turns)) {
        const int who = t.player;
        if (first) fresh(t, acc[now]); else { update(at, acc[now], t, acc[!now]); now = !now; }
        first = false;
        at = t;
        int best = 0;
        double top = -INFINITY;
        for (int i = 0; i < m; i++) {
            const State& r = buf[i].result;
            if (r.winner == who) { best = i; break; }
            update(at, acc[now], r, next);
            double x;
            if (by_chance) { int32_t out[5]; last<true>(next, r, who, bucket(r), out); x = own_chance(out); }
            else x = last<false>(next, r, who, bucket(r), nullptr);
            if (x > top) { top = x; best = i; }
        }
        t = buf[best].result;
        if (turns) {
            *turns += skipped(t, who);
            if (*turns >= stop && t.phase == THROW2) break;
        }
    }
    return t;
}

template <int Q, int H> int64_t nnue::Net<Q, H>::check(State t, uint64_t seed) const {
    Play buf[MAX_PLAYS];
    Rng r{seed};
    Plain luck{r};
    Acc a, b, c;
    int throws = 0, m;
    int64_t plays = 0;
    State at = t;
    fresh(at, a);
    while (chance(t, luck, throws, 2000, buf, m)) {
        update(at, a, t, b);
        a = b; at = t;
        for (int i = 0; i < m; i++, plays++) {
            const State& s = buf[i].result;
            update(at, a, s, b);
            fresh(s, c);
            if (std::memcmp(&b, &c, sizeof b)) return -1;
            int32_t out[5];
            if (last<false>(b, s, at.player, bucket(s), nullptr) != last<true>(c, s, at.player, bucket(s), out)) return -1;
        }
        t = buf[r.below(m)].result;
    }
    return plays;
}

namespace {

double worth(int winner, int me) { return winner == me ? 1 : winner < 4 ? 0 : 0.25; }

thread_local int64_t rollouts_played = 0;

int best_by_rollouts(const State& s, const Play* pl, int n, Player p, int limit, Rng& r) {
    // Only the p.candidates plays which the heuristic likes best are simulated.
    double score[MAX_PLAYS];
    int order[MAX_PLAYS];
    for (int i = 0; i < n; i++) {
        if (pl[i].result.winner == s.player) return i;
        score[i] = score_of(p.heuristic, View{{pl[i].result, s.player}, {s, s.player}, &pl[i]});
        order[i] = i;
    }
    for (int i = n - 1; i > 0; i--) std::swap(order[i], order[r.below(i + 1)]);  // random between equals
    std::stable_sort(order, order + n, [&](int a, int b) { return score[a] > score[b]; });
    const uint64_t seed = r.next();
    if (p.barriers) {
        int kept = order[0];
        for (int j = 1; j < n && j < p.candidates; j++) {
        const int rival = order[j];
        const double gap = score[kept] - score[rival];
        const double yes = p.a0 + p.a1 * gap, no = p.b0 - p.b1 * gap;
        if (!(no > 0)) continue;
        const uint64_t luck = seed + uint64_t(j - 1) * 0x9E3779B97F4A7C15ull;  // new for each rival
        double sum = 0;
        for (int k = 1; k <= p.rollouts; k++) {
            for (int c = 0; c < 2; c++) {
                rollouts_played++;
                double x = worth(simulate(pl[c ? rival : kept].result, Luck{luck, uint64_t(k - 1)}, p.heuristic, limit), s.player);
                sum += c ? x : -x;
            }
            if (sum >= yes) { kept = rival; break; }
            if (sum <= -no) break;
        }
        }
        return kept;
    }
    double top = -1;
    int best = order[0];
    for (int c = 0; c < n && c < p.candidates; c++) {
        double x = 0;
        for (int k = 0; k < p.rollouts; k++)        // same luck for every play
            x += worth(simulate(pl[order[c]].result, Luck{seed, uint64_t(k)}, p.heuristic, limit), s.player);
        if (x > top) { top = x; best = order[c]; }  // equal: the heuristic's preference
    }
    return best;
}

}  // namespace

extern "C" {

// For tests: the first values of a game's luck. what: 0 two dice, 1 the extra die, 2 the wheel
void a_luck(uint64_t seed, int64_t from, int n, int what, int events, uint8_t* out) {
    for (int64_t i = from; i < from + n; i++) {
        Luck l{seed, uint64_t(i)};
        for (int k = 0; k < events; k++) *out++ = uint8_t(what == 0 ? l.two_dice() : what == 1 ? l.one_die() : l.wheel());
    }
}
double a_risk(const State* s, int me, int sq) { return Position{*s, me}.risk(sq); }
double a_exposed_shots(const State* s, int me) { return Position{*s, me}.exposed_shots(); }
void a_gf(const State* s, int me, double* out) {
    Position p{*s, me};
    out[0] = p.gf_shot_risk(); out[1] = p.gf_die_chance(); out[2] = p.gf_catch_chance();
}
int a_home(const State* s, int me) {
    Position p{*s, me};
    return p.gf_on_home_safe() + 2 * p.gf_on_home_danger();
}
void a_attack(const State* before, const State* after, int me, int p, int* out) {
    View v{{*after, me}, {*before, me}};
    out[0] = v.killed_gf(p); out[1] = v.killed_soldiers(p); out[2] = v.gf_exposed(p);
}
void a_setup(const State* s, int me, double* out) {  // values 100, 10 and 1, for tests
    Position v{*s, me};
    out[0] = 14 * v.shot_value([](int) { return 100.0; }, [](int) { return 10.0; }, 1);
    out[1] = 36 * v.expected_shots();
    for (int p = 0; p < 4; p++) out[2 + p] = v.gf_takeable(p);
}
double a_score(int h, const State* s, const Play* p) {
    return score_of(h, View{{p->result, s->player}, {*s, s->player}, p});
}
double a_stuck(const State* s, int p) { return Position{*s, p}.gf_stuck(p); }
void a_chances(const State* s, double* out) { Position{*s, 0}.win_chances(out); }
const char* a_name(int i) {
    static const char* const NETS[] = {"nnue0", "nnue1", "nnue2", "nnue3", "nnue4", "nnue5", "nnue6", "nnue7"};
    return i < N_HEUR ? HEURISTICS[i].name : i < N_HEUR + nnue::SLOTS ? NETS[i - N_HEUR] : nullptr;
}
// Loads a network. by_chance: ranks by its winning chance instead of its score. 0: the file is not one
int a_nnue(int slot, const char* path, int by_chance) {
    auto net = nnue::read(path);
    if (!net) return 0;
    net->by_chance = by_chance;
    nnue::NETS[slot] = std::move(net);
    return 1;
}
void a_nnue_outputs(int slot, const State* s, int me, int32_t* out) { nnue::NETS[slot]->outputs(*s, me, out); }
// Simulated games as in play_out, but where the quarters which follow the game are compared at each play with those
// calculated from nothing. Returns the number of plays compared, or -1 at a difference
int64_t a_nnue_check(int slot, uint64_t seed, int games) {
    int64_t plays = 0;
    for (int i = 0; i < games && plays >= 0; i++) {
        State s;
        const uint8_t o[4] = {0, 1, 2, 3};
        init(s, o);
        const int64_t k = nnue::NETS[slot]->check(s, seed + i);
        plays = k < 0 ? -1 : plays + k;
    }
    return plays;
}
// Whole games from the start, for the speed. Returns the number of throws
int64_t a_speed(int h, uint64_t seed, int games) {
    int64_t turns = 0;
    for (int i = 0; i < games; i++) {
        State s;
        const uint8_t o[4] = {0, 1, 2, 3};
        init(s, o);
        simulate(s, Luck{seed, uint64_t(i)}, h, 1000, &turns);
    }
    return turns;
}

// Processor time spent choosing by the players a and b of a_match, on all threads: nanoseconds a, b, choices a, b
static int64_t cpu_time() { timespec t; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t); return t.tv_sec * 1000000000ll + t.tv_nsec; }
static std::atomic<int64_t> spent[4];
void a_spent(int64_t* out) { for (int i = 0; i < 4; i++) out[i] = spent[i].exchange(0); }

// One game. The seed fixes the order of play, the dice and the wheel. Returns State.winner
// (255: stopped by the limit).
static int one_game(const Player* seats, uint64_t seed, int limit, int rollout_limit, int64_t* throws_total, int mask = 0) {
    thread_local Play pl[MAX_PLAYS];
    Rng luck{seed * 0xD1342543DE82EF95ull}, choice{luck.x ^ 0x5851F42D4C957F2Dull};
    luck.next(); choice.next();
    uint8_t o[4] = {0, 1, 2, 3};
    for (int i = 3; i > 0; i--) { int j = luck.below(i + 1); uint8_t t = o[i]; o[i] = o[j]; o[j] = t; }
    State s;
    init(s, o);
    int throws = 0, n;
    Plain dealt{luck};
    while (chance(s, dealt, throws, limit, pl, n)) {
        Player p = seats[s.player];
        const int side = !(mask >> s.player & 1);
        const int64_t start = p.rollouts ? cpu_time() : 0;
        int c = p.rollouts ? best_by_rollouts(s, pl, n, p, rollout_limit, choice)
                           : best_by_score(s, pl, n, p.heuristic, choice);
        if (p.rollouts) {
            spent[side] += cpu_time() - start;
            spent[2 + side]++;
        }
        s = pl[c].result;
    }
    *throws_total += throws;
    return s.winner;
}

// A group: games with the same seed and `a` in each possible choice of n_a seats, `b` in
// the others (n_a = 1 or 3: 4 games, 2: 6 games). *won: games won by the side of a; a draw
// or a stopped game counts n_a/4. Returns the number of stopped games.
int a_match(Player a, Player b, int n_a, uint64_t seed, int limit, int rollout_limit,
            double* won, int64_t* throws_total) {
    int stopped = 0;
    *won = 0;
    for (int mask = 0; mask < 16; mask++) {
        if (__builtin_popcount(mask) != n_a) continue;
        Player seats[4];
        for (int i = 0; i < 4; i++) seats[i] = mask >> i & 1 ? a : b;
        int w = one_game(seats, seed, limit, rollout_limit, throws_total, mask);
        if (w == 255) stopped++;
        *won += w < 4 ? double(mask >> w & 1) : n_a / 4.0;
    }
    return stopped;
}

// Data to tune when Monte Carlo should override the heuristic (sim/override.py). Plays games
// with heuristic h; in one decision out of `every`, compares its best two plays. Each row:
// points gap, then for 50, 200 and `rollouts` games the sum and the sum of squares of
// (result of the second - result of the first, same luck), then the sum over `rollouts`
// other games. Returns the number of rows written (at most max_rows).
int a_probe(int h, uint64_t seed, int every, int rollouts, int max_rows, double* out) {
    thread_local Play pl[MAX_PLAYS];
    Rng r{seed * 0xD1342543DE82EF95ull};
    r.next();
    int rows = 0;
    while (rows < max_rows) {
        uint8_t o[4] = {0, 1, 2, 3};
        for (int i = 3; i > 0; i--) { int j = r.below(i + 1); uint8_t x = o[i]; o[i] = o[j]; o[j] = x; }
        State s;
        init(s, o);
        int throws = 0, n;
        Plain dealt{r};
        while (rows < max_rows && chance(s, dealt, throws, 5000, pl, n)) {
            const int me = s.player;
            int best = best_by_score(s, pl, n, h, r), second = -1;
            double top = 0, next = -INFINITY;
            for (int i = 0; i < n; i++) {
                double x = score_of(h, View{{pl[i].result, me}, {s, me}, &pl[i]});
                if (i == best) top = x;
                else if (x > next) { next = x; second = i; }
            }
            if (pl[best].result.winner != me && r.below(every) == 0) {
                double* row = out + 8 * rows++;
                double sum = 0, sq = 0;
                *row++ = top - next;
                const uint64_t luck[2] = {r.next(), r.next()};      // other decks for the other games
                for (int k = 1; k <= 2 * rollouts; k++) {
                    double v[2];
                    for (int c = 0; c < 2; c++) v[c] = worth(simulate(pl[c ? second : best].result, Luck{luck[k > rollouts], uint64_t(k - 1) % rollouts}, h, 1000), me);
                    sum += v[1] - v[0];
                    sq += (v[1] - v[0]) * (v[1] - v[0]);
                    if (k == 50 || k == 200 || k == rollouts) { *row++ = sum; *row++ = sq; }
                    if (k == rollouts) sum = 0;
                }
                *row = sum;
            }
            s = pl[best].result;
        }
    }
    return rows;
}

// How many plays are worth simulating (sim/top_moves.py)? In one decision out of `every` of games
// played with h, tries the `top` plays it likes best, all with the same luck. Writes the number
// of plays, then for each: its score, its wins in `rollouts` games, its wins in as many others.
void a_probe_top(int h, uint64_t seed, int every, int rollouts, int top, double* out) {
    thread_local Play pl[MAX_PLAYS];
    Rng r{seed * 0xD1342543DE82EF95ull};
    r.next();
    for (;;) {
        uint8_t o[4] = {0, 1, 2, 3};
        for (int i = 3; i > 0; i--) { int j = r.below(i + 1); uint8_t x = o[i]; o[i] = o[j]; o[j] = x; }
        State s;
        init(s, o);
        int throws = 0, n;
        Plain dealt{r};
        while (chance(s, dealt, throws, 5000, pl, n)) {
            const int me = s.player;
            int best = best_by_score(s, pl, n, h, r);
            if (pl[best].result.winner == me || r.below(every)) { s = pl[best].result; continue; }
            double score[MAX_PLAYS];
            int order[MAX_PLAYS];
            for (int i = 0; i < n; i++) {
                score[i] = score_of(h, View{{pl[i].result, me}, {s, me}, &pl[i]});
                order[i] = i;
            }
            for (int i = n - 1; i > 0; i--) std::swap(order[i], order[r.below(i + 1)]);
            std::stable_sort(order, order + n, [&](int a, int b) { return score[a] > score[b]; });
            *out++ = n;
            const uint64_t luck[2] = {r.next(), r.next()};
            for (int c = 0; c < n && c < top; c++) {
                double won[2] = {0, 0};
                for (int k = 0; k < 2 * rollouts; k++)
                    won[k >= rollouts] += worth(simulate(pl[order[c]].result, Luck{luck[k >= rollouts], uint64_t(k % rollouts)}, h, 1000), me);
                *out++ = score[order[c]]; *out++ = won[0]; *out++ = won[1];
            }
            return;
        }
    }
}

// To choose the barriers of any player (nnue/barriers.py): in one decision out of `every`, the `top` plays h likes best, each
// tried in the same `rollouts` games. Writes their scores and, for each game, 1 if won, 2 if stopped by the limit, otherwise 0.
// Returns the number of plays tried.
int a_table(int h, uint64_t seed, int every, int rollouts, int top, double* score_out, uint8_t* out) {
    thread_local Play pl[MAX_PLAYS];
    Rng r{seed * 0xD1342543DE82EF95ull};
    r.next();
    for (;;) {
        uint8_t o[4] = {0, 1, 2, 3};
        for (int i = 3; i > 0; i--) { int j = r.below(i + 1); uint8_t x = o[i]; o[i] = o[j]; o[j] = x; }
        State s;
        init(s, o);
        int throws = 0, n;
        Plain dealt{r};
        while (chance(s, dealt, throws, 5000, pl, n)) {
            const int me = s.player;
            int best = best_by_score(s, pl, n, h, r);
            if (pl[best].result.winner == me || r.below(every)) { s = pl[best].result; continue; }
            double score[MAX_PLAYS];
            int order[MAX_PLAYS];
            for (int i = 0; i < n; i++) { score[i] = score_of(h, View{{pl[i].result, me}, {s, me}, &pl[i]}); order[i] = i; }
            std::stable_sort(order, order + n, [&](int a, int b) { return score[a] > score[b]; });
            const uint64_t luck = r.next();
            for (int c = 0; c < n && c < top; c++) {
                score_out[c] = score[order[c]];
                for (int k = 0; k < rollouts; k++) {
                    const int w = simulate(pl[order[c]].result, Luck{luck, uint64_t(k)}, h, 1000);
                    out[c * rollouts + k] = uint8_t(w == me ? 1 : w < 4 ? 0 : 2);
                }
            }
            return std::min(n, top);
        }
    }
}

// Compares two Monte Carlo players (sim/compare_mc.py) in one decision out of `every` of games
// played with the heuristic of a. Writes the simulated games used by a and by b, whether they
// chose differently, and then the wins of b's play - those of a's in `check` other games.
void a_compare(Player a, Player b, uint64_t seed, int every, int check, double* out) {
    thread_local Play pl[MAX_PLAYS];
    const int h = a.heuristic;
    Rng r{seed * 0xD1342543DE82EF95ull};
    r.next();
    for (;;) {
        uint8_t o[4] = {0, 1, 2, 3};
        for (int i = 3; i > 0; i--) { int j = r.below(i + 1); uint8_t x = o[i]; o[i] = o[j]; o[j] = x; }
        State s;
        init(s, o);
        int throws = 0, n;
        Plain dealt{r};
        while (chance(s, dealt, throws, 5000, pl, n)) {
            const int me = s.player;
            int best = best_by_score(s, pl, n, h, r);
            if (pl[best].result.winner == me || r.below(every)) { s = pl[best].result; continue; }
            int choice[2];
            const Rng same = r;  // the same luck for both players
            for (int i = 0; i < 2; i++) {
                r = same;
                rollouts_played = 0;
                choice[i] = best_by_rollouts(s, pl, n, i ? b : a, 1000, r);
                out[i] = double(rollouts_played);
            }
            out[2] = choice[0] != choice[1];
            out[3] = 0;
            const uint64_t luck = r.next();
            for (int k = 0; k < check && out[2]; k++) {
                for (int c = 0; c < 2; c++) out[3] += (c ? 1 : -1) * worth(simulate(pl[choice[c]].result, Luck{luck, uint64_t(k)}, h, 1000), me);
            }
            return;
        }
    }
}

}  // extern "C"
