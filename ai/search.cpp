// MCTS for four players with dice and wheel. The formulas are in README.md.
// One tree per game; many trees advance together so that the network evaluates large batches.
#include "games.cpp"
#include <vector>

namespace {

enum Kind : uint8_t { DECISION, CHANCE, END };

struct Edge { float p; int32_t child, n; };
struct Node {
    State s;
    Kind kind;
    bool evaluated = false;
    int32_t first = -1, count = 0;  // its edges: plays, or outcomes of the dice or wheel
    int32_t win = -1;               // a play which wins at once
    float start = 0;                // turns ended between the root and here
    float v0[5], v[5];              // the network's estimate; the current value. Real seats. The fifth: turns
                                    // between the root and the end of the game, so that plain averages are exact
};
struct Params { float c; int32_t formula; };  // formula: 1 plain average, 2 corrected estimate

struct Tree {
    std::vector<Node> nodes;
    std::vector<Edge> edges;
    std::vector<std::pair<int, int>> path;  // (node, edge)
    int leaf, left;                         // position waiting for the network; simulations to do
};

void certain(Node& x, int winner) {
    x.kind = END;
    x.evaluated = true;
    for (int i = 0; i < 4; i++) x.v0[i] = x.v[i] = winner == NONE ? 0.25f : float(i == winner);
}

int add_node(Tree& t, const State& s, int parent = -1) {
    thread_local Play pl[MAX_PLAYS];
    Node x;
    x.s = s;
    x.kind = s.phase == PLAY ? DECISION : CHANCE;
    if (s.phase == OVER) certain(x, s.winner);
    if (s.phase == PLAY) {
        x.count = list_plays(s, pl);
        for (int k = 0; k < x.count; k++)
            if (pl[k].result.winner == s.player) { certain(x, s.player); x.win = k; break; }
    }
    if (parent >= 0) x.start = t.nodes[parent].start + (s.phase == THROW2 || s.phase == OVER) + skipped(s, t.nodes[parent].s.player);
    x.v0[4] = x.v[4] = x.start + (x.win >= 0);   // a win at once ends this turn
    t.nodes.push_back(x);
    return int(t.nodes.size()) - 1;
}

// The outcomes of the dice or wheel, those leading to the same position being merged.
void open_chance(Tree& t, int id) {
    thread_local Play pl[MAX_PLAYS];
    State out[21];
    float p[21];
    int n = 0;
    auto put = [&](const State& s, float q) {
        for (int i = 0; i < n; i++) if (!std::memcmp(&out[i], &s, sizeof s)) { p[i] += q; return; }
        out[n] = s; p[n++] = q;
    };
    const State s = t.nodes[id].s;
    if (s.phase == SHOT) {
        for (int w = 0; w < 14; w++) { State u = s; shoot(u, w, nullptr); put(u, 1 / 14.f); }
    } else {
        for (int a = 1; a <= 6; a++)
            for (int b = s.phase == THROW2 ? 1 : 0; b <= (s.phase == THROW2 ? a : 0); b++) {
                State u = s;
                throw_dice(u, a, b);
                if (list_plays(u, pl) == 1) u = pl[0].result;  // nothing to decide
                put(u, s.phase == THROW1 ? 1 / 6.f : a == b ? 1 / 36.f : 2 / 36.f);
            }
    }
    const int first = int(t.edges.size());
    for (int i = 0; i < n; i++) { int c = add_node(t, out[i], id); t.edges.push_back({p[i], c, 0}); }
    t.nodes[id].first = first;
    t.nodes[id].count = n;
}

void refresh(Tree& t, int id, const Params& q) {
    Node& x = t.nodes[id];
    const Edge* e = &t.edges[x.first];
    double v[5] = {}, total = 0;
    if (x.kind == DECISION || q.formula == 1) {
        // A decision counts its own evaluation as one visit; plain chance only the outcomes
        for (int k = 0; k < x.count; k++) {
            if (!e[k].n) continue;
            total += e[k].n;
            for (int i = 0; i < 5; i++) v[i] += double(e[k].n) * t.nodes[e[k].child].v[i];
        }
        if (x.kind == DECISION) { total += 1; for (int i = 0; i < 5; i++) v[i] += x.v0[i]; }
        for (int i = 0; i < 5; i++) x.v[i] = float(v[i] / total);
        return;
    }
    bool all = true;
    for (int k = 0; k < x.count; k++) {
        if (!e[k].n) { all = false; continue; }
        const Node& y = t.nodes[e[k].child];
        for (int i = 0; i < 5; i++) v[i] += e[k].p * y.v[i];
    }
    if (!all) {
        for (int i = 0; i < 5; i++) v[i] = x.v0[i];
        for (int k = 0; k < x.count; k++)
            if (e[k].n) { const Node& y = t.nodes[e[k].child]; for (int i = 0; i < 5; i++) v[i] += e[k].p * (y.v[i] - y.v0[i]); }
    }
    for (int i = 0; i < 5; i++) x.v[i] = float(v[i]);
}

void go_up(Tree& t, const Params& q) {
    for (int k = int(t.path.size()) - 1; k >= 0; k--) {
        t.edges[t.path[k].second].n++;
        refresh(t, t.path[k].first, q);
    }
}

int choose(const Tree& t, const Node& x, const Params& q) {
    const Edge* e = &t.edges[x.first];
    const int me = x.s.player;
    int total = 0, best = 0;
    for (int k = 0; k < x.count; k++) total += e[k].n;
    // Before any visit the policy alone decides, hence max(1, ...)
    const float u = q.c * std::sqrt(float(std::max(1, total)));
    float top = -INFINITY;
    for (int k = 0; k < x.count; k++) {
        // A play not yet tried is taken to be worth as much as the position
        float a = (e[k].n ? t.nodes[e[k].child].v[me] : x.v[me]) + u * e[k].p / float(1 + e[k].n);
        if (a > top) { top = a; best = k; }
    }
    return best;
}

// Goes down to a position the network has to evaluate (true). Ends of games need no network.
bool go_down(Tree& t, const Params& q) {
    thread_local Play pl[MAX_PLAYS];
    while (t.left > 0) {
        t.path.clear();
        int id = 0;
        for (;;) {
            if (!t.nodes[id].evaluated) { t.leaf = id; return true; }
            if (t.nodes[id].kind == END) break;
            int k = 0;
            if (t.nodes[id].kind == DECISION) {
                k = choose(t, t.nodes[id], q);
                if (t.edges[t.nodes[id].first + k].child < 0) {
                    list_plays(t.nodes[id].s, pl);
                    int c = add_node(t, pl[k].result, id);
                    t.edges[t.nodes[id].first + k].child = c;
                }
            } else {
                if (t.nodes[id].first < 0) open_chance(t, id);
                const Node& x = t.nodes[id];
                const Edge* e = &t.edges[x.first];
                int total = 1;
                for (int i = 0; i < x.count; i++) total += e[i].n;
                float top = -INFINITY;     // the outcome furthest behind its share
                for (int i = 0; i < x.count; i++) {
                    float a = e[i].p * float(total) - float(e[i].n);
                    if (a > top + 1e-6f) { top = a; k = i; }
                }
            }
            int e = t.nodes[id].first + k;
            t.path.push_back({id, e});
            id = t.edges[e].child;
        }
        t.left--;
        if (t.path.empty()) { t.left = 0; break; }  // the root itself wins at once
        go_up(t, q);
    }
    return false;
}

}  // namespace

extern "C" {

// g_step for some of the games only: the others wait where they are.
void s_step(Game* g, const int32_t* which, int count, const int32_t* action, int limit, int games,
            uint8_t* after, uint8_t* after_who, int32_t* turns, uint8_t* over, uint8_t* winner,
            int32_t* length, uint8_t* obs, uint8_t* who, int32_t* n, uint8_t* plays) {
    for (int k = 0; k < count; k++)
        g_step(g, action, which[k], which[k] + 1, limit, games, after, after_who, turns, over, winner, length, obs, who, n, plays);
}

Tree* s_new(int n) { return new Tree[n]; }
void s_free(Tree* t) { delete[] t; }

// games: the positions to search are those of the games `slot` (all at a decision).
void s_begin(Tree* t, const Game* games, const int32_t* slot, int lo, int hi, int simulations) {
    for (int i = lo; i < hi; i++) {
        t[i].nodes.clear(); t[i].edges.clear();
        t[i].left = simulations + 1;       // the first one evaluates the root
        add_node(t[i], games[slot[i]].s);
    }
}

void s_begin_at(Tree* t, const State* s, int simulations) {
    t->nodes.clear(); t->edges.clear(); t->left = simulations + 1; add_node(*t, *s);
}

// n: -1 nothing to evaluate, the search is over; 0 value only; otherwise the number of plays
void s_down(Tree* t, int lo, int hi, float c, int formula, uint8_t* obs, int32_t* n, uint8_t* plays) {
    thread_local Play pl[MAX_PLAYS];
    const Params q{c, formula};
    for (int i = lo; i < hi; i++) {
        if (!go_down(t[i], q)) { n[i] = -1; continue; }
        const Node& x = t[i].nodes[t[i].leaf];
        encode(x.s, obs + OBS * i);
        n[i] = x.kind == DECISION ? x.count : 0;
        if (n[i]) { list_plays(x.s, pl); encode_plays(x.s, pl, n[i], plays + PLAY_BYTES * MAX_LISTED * i); }
    }
}

// value: 4 per tree, from the player to move; policy: MAX_LISTED per tree
void s_up(Tree* t, int lo, int hi, float c, int formula, const int32_t* n, const float* value, const float* policy) {
    const Params q{c, formula};
    for (int i = lo; i < hi; i++) {
        if (n[i] < 0) continue;
        Node& x = t[i].nodes[t[i].leaf];
        for (int r = 0; r < 4; r++) { int p = (x.s.player + r) % 4; x.v0[p] = x.v[p] = value[4 * i + r]; }
        x.evaluated = true;
        if (n[i]) {
            x.first = int(t[i].edges.size());
            for (int k = 0; k < n[i]; k++) t[i].edges.push_back({policy[MAX_LISTED * i + k], -1, 0});
        }
        t[i].left--;
        go_up(t[i], q);
    }
}

// Visits of each play at the root, and its value for the four players (from the player to move)
void s_result(const Tree* t, int lo, int hi, int32_t* visits, float* value) {
    for (int i = lo; i < hi; i++) {
        const Node& x = t[i].nodes[0];
        std::memset(visits + MAX_LISTED * i, 0, 4 * MAX_LISTED);
        if (x.win >= 0) visits[MAX_LISTED * i + x.win] = 1;
        else for (int k = 0; k < x.count; k++) visits[MAX_LISTED * i + k] = t[i].edges[x.first + k].n;
        for (int r = 0; r < 4; r++) value[4 * i + r] = x.v[(x.s.player + r) % 4];
    }
}

// Checks a tree; 0 if it is sound. For the tests.
int s_check(const Tree* t, int* nodes, int* depth) {
    *nodes = int(t->nodes.size()); *depth = 0;
    std::vector<std::pair<int, int>> todo{{0, 0}};
    while (!todo.empty()) {
        auto [id, d] = todo.back(); todo.pop_back();
        const Node& x = t->nodes[id];
        *depth = std::max(*depth, d);
        if (x.evaluated) { double s = 0; for (int i = 0; i < 4; i++) s += x.v[i]; if (std::fabs(s - 1) > 1e-3) return 1; }
        if (x.first < 0) continue;
        double p = 0;
        for (int k = 0; k < x.count; k++) {
            const Edge& e = t->edges[x.first + k];
            p += e.p;
            if (e.n && (e.child < 0 || !t->nodes[e.child].evaluated)) return 2;
            if (e.child < 0) continue;
            const Node& y = t->nodes[e.child];
            if (y.start != x.start + (y.s.phase == THROW2 || y.s.phase == OVER) + skipped(y.s, x.s.player) || y.v[4] < y.start) return 5;
            if (y.first >= 0 && y.kind != END) {   // visits: one to evaluate it, then its own
                int m = 0;
                for (int j = 0; j < y.count; j++) m += t->edges[y.first + j].n;
                if (m != e.n - 1) return 3;
            }
            todo.push_back({e.child, d + 1});
        }
        if (std::fabs(p - 1) > 1e-3) return 4;
    }
    return 0;
}

}  // extern "C"
