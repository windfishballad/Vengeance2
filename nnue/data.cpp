// Teacher's games and training batches for the small network (nnue/README.md).
#include "../ai/games.cpp"

extern "C" {

struct Record {            // one decision of the teacher; the plays are listed again from s, always in the same order
    State s;
    uint8_t n, winner;     // legal plays; winner of the game: 0-3, 4 draw, 255 unknown
    uint8_t play[2];       // the play chosen, and another one drawn at random
    uint16_t chance[2][4]; // winning chances of the four players after these two plays, by the teacher, x 65535
};

int d_sizes(int i) { const int z[] = {sizeof(Record), sizeof(State)}; return z[i]; }

// The position of each game (after g_step), and what the network sees after play k[i] of game i (k -1: nothing).
// wins: 1 if one of the legal plays wins at once. over: the winner if this play ends the game, otherwise 255
void d_look(const Game* g, int n, const int32_t* k, uint8_t* s, uint8_t* obs, uint8_t* who, uint8_t* over, uint8_t* wins) {
    for (int i = 0; i < n; i++) {
        if (s) std::memcpy(s + sizeof(State) * i, &g[i].s, sizeof(State));
        if (wins) { wins[i] = 0; for (int j = 0; j < g[i].n; j++) wins[i] |= g[i].plays[j].result.winner == g[i].s.player; }
        if (!k || k[i] < 0) continue;
        const State& r = g[i].plays[k[i]].result;
        over[i] = r.phase == OVER ? r.winner : 255;
        who[i] = r.player;
        if (r.phase != OVER) encode(r, obs + OBS * i);
    }
}

// Inputs for PyTorch, of the decisions which[0..count-1]. The quarters of a play are those of the position before it plus
// a few inputs and minus a few others: a bag for each quarter of each decision (4 x count), then of each play (4 x plays).
//   index    inputs, key x FEATURES + input; sign: 1 or -1; start: where each bag begins, and the end
//   parent   for each quarter of a play: the bag of the position before to add to it, or `4 x count` if none is
//   order    for each play: its four quarters in playing order, from the player who has just played; set: last layers
//   target   winning chances for the two plays of each decision, from the player who has just played; won: the same from the result
// Returns the number of plays. at[i]: first play of decision i.
int64_t d_batch(const Record* rec, const int64_t* which, int count, int32_t* index, int8_t* sign, int64_t* start_root,
                int64_t* n_root, int32_t* index2, int8_t* sign2, int64_t* start, int32_t* parent, int32_t* order,
                int32_t* set, int32_t* at, float* target, float* won, int64_t* n_index) {
    thread_local Play pl[MAX_PLAYS];
    int64_t a = 0, b = 0, plays = 0;
    for (int i = 0; i < count; i++) {
        const Record& r = rec[which[i]];
        const int me = r.s.player, n = list_plays(r.s, pl);
        if (n != r.n) __builtin_trap();
        int k[4];
        for (int p = 0; p < 4; p++) {
            k[p] = nnue::key(r.s, p);
            start_root[4 * i + p] = a;
            nnue::inputs(r.s, p, [&](int x) { sign[a] = 1; index[a++] = k[p] * nnue::FEATURES + x; });
        }
        at[i] = int32_t(plays);
        for (int j = 0; j < n; j++, plays++) {
            const State& t = pl[j].result;
            const uint32_t diff = nnue::changed(r.s, t);
            for (int p = 0; p < 4; p++) {
                const int kt = nnue::key(t, p);
                start[4 * plays + p] = b;
                auto put = [&](int x, int sg) { sign2[b] = int8_t(sg); index2[b++] = kt * nnue::FEATURES + x; };
                parent[4 * plays + p] = kt == k[p] ? 4 * i + p : 4 * count;
                if (kt != k[p]) { nnue::inputs(t, p, [&](int x) { put(x, 1); }); continue; }
                for (uint32_t d = diff; d; d &= d - 1) {
                    const int q = __builtin_ctz(d), at0 = (q - 7 * p + N) % N * nnue::PIECES;
                    const int c = nnue::SQUARES.id[p][nnue::content(r.s, q)], e = nnue::SQUARES.id[p][nnue::content(t, q)];
                    for (int x = 0; x < nnue::SQUARES.n[c]; x++) put(at0 + nnue::SQUARES.piece[c][x], -1);
                    for (int x = 0; x < nnue::SQUARES.n[e]; x++) put(at0 + nnue::SQUARES.piece[e][x], 1);
                }
                for (int o = 0; o < 4; o++) {
                    const int w = 9 * ((o - p) & 3);
                    if (r.s.base[o] != t.base[o]) { put(nnue::IN_BASE + w + r.s.base[o], -1); put(nnue::IN_BASE + w + t.base[o], 1); }
                    if (r.s.dead[o] != t.dead[o]) { put(nnue::IN_DEAD + w + r.s.dead[o], -1); put(nnue::IN_DEAD + w + t.dead[o], 1); }
                }
            }
            for (int c = 0, p = me; c < 4; c++, p = t.next[p]) order[4 * plays + c] = p;
            set[plays] = nnue::bucket(t);
        }
        for (int c = 0, p = me; c < 4; c++, p = r.s.next[p]) {
            for (int e = 0; e < 2; e++) target[8 * i + 4 * e + c] = r.chance[e][p] / 65535.f;
            won[4 * i + c] = r.winner == 255 ? -1.f : r.winner == 4 ? 0.25f : float(r.winner == p);
        }
    }
    *n_root = a; n_index[0] = b;
    return plays;
}

}  // extern "C"
