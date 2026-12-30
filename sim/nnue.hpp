// A small network which scores the position after a play, fast enough for simulated games on the processor
// (see nnue/README.md). Four quarters, one per player p, share the same weights: p's quarter sees the board turned so
// that his base is on square 3, and each input is (place of p's godfather) x (something on the board). They are sums,
// so only what differs between two positions has to be added and subtracted.
#include <immintrin.h>
#include <sys/mman.h>
#include <cstddef>
#include <cstdio>
#include <memory>

namespace nnue {

// Inputs of a quarter: 28 squares x 23, men in base 4 x 9, dead 4 x 9, playing order 6. Places of the godfather: 28 squares, base, captive.
constexpr int PIECES = 23, IN_BASE = N * PIECES, IN_DEAD = IN_BASE + 36, IN_ORDER = IN_DEAD + 36, FEATURES = IN_ORDER + 6, KEYS = 30;
constexpr int SHIFT = 2, ONE = 127, W_SCALE = 64, H2 = 32, BUCKETS = 6;      // 1.0 is 127 << SHIFT in a quarter, 127 after it
constexpr int CONTENTS = 74;                                                 // 0 empty, and the 72 others

inline int content(const State& s, int q) { return s.owner[q] | s.men[q] << 3 | s.host[q] << 6 | s.host_gf[q] << 9; }

// Inputs of one square for player p. His own godfather is not one of them: he is the key (when captive, he is also a hostage).
struct Squares {
    uint8_t id[4][1024] = {};           // number of the content, seen by p; 0 empty
    uint8_t n[CONTENTS] = {}, piece[CONTENTS][3] = {};
    Squares() {
        int count = 1;
        int seen[1024];
        for (int& x : seen) x = 0;
        for (int p = 0; p < 4; p++)
            for (int o = 0; o < 4; o++) for (int m = 1; m < 7; m++) for (int h = 0; h <= 4; h++) for (int g = 0; g < 2; g++) {
                if ((m & 3) + (m >> 2) > 3 || (h == NONE && g) || h == o || (h < 4 && m != 1 && m != GF)) continue;
                const int a = (o - p) & 3, b = h == NONE ? NONE : (h - p) & 3, r = a | m << 3 | b << 6 | g << 9;
                if (!seen[r]) {
                    const int c = seen[r] = count++;
                    if (m & 3) piece[c][n[c]++] = uint8_t(3 * a + (m & 3) - 1);
                    if ((m & GF) && a) piece[c][n[c]++] = uint8_t(11 + a);
                    if (b < 4) piece[c][n[c]++] = uint8_t(15 + 2 * b + g);
                }
                id[p][o | m << 3 | h << 6 | g << 9] = uint8_t(seen[r]);
            }
        if (count > CONTENTS) __builtin_trap();
    }
};
inline const Squares SQUARES;

inline int key(const State& s, int p) {
    const int g = s.gf[p];
    if (g == BASE) return 28;
    return s.host[g] == p && s.host_gf[g] ? 29 : (g - 7 * p + N) % N;
}
inline int order(const State& s, int p) {      // of the three others: 0 to 5
    const int a = (s.next[p] - p) & 3, b = (s.next[s.next[p]] - p) & 3;
    return 2 * (a - 1) + (b > 6 - a - b);
}
inline uint32_t changed(const State& a, const State& b) {
    auto diff = [](const uint8_t* x, const uint8_t* y) {
        const __mmask32 k = (1u << N) - 1;
        return _mm256_cmpneq_epi8_mask(_mm256_maskz_loadu_epi8(k, x), _mm256_maskz_loadu_epi8(k, y));
    };
    return diff(a.owner, b.owner) | diff(a.men, b.men) | diff(a.host, b.host) | diff(a.host_gf, b.host_gf);
}
// Which of the six sets of last layers: shots left (0-2), extra die due
inline int bucket(const State& s) { return 2 * std::min<int>(s.shots, 2) + (s.extra || s.phase == THROW1); }

// Calls f(input) for each input of p's quarter
template <class F> void inputs(const State& s, int p, F f) {
    for (int q = 0; q < N; q++) {
        const int c = SQUARES.id[p][content(s, q)];
        for (int i = 0; i < SQUARES.n[c]; i++) f((q - 7 * p + N) % N * PIECES + SQUARES.piece[c][i]);
    }
    for (int o = 0; o < 4; o++) { const int r = (o - p) & 3; f(IN_BASE + 9 * r + s.base[o]); f(IN_DEAD + 9 * r + s.dead[o]); }
    f(IN_ORDER + order(s, p));
}

struct Any {                                   // a network of any size
    virtual ~Any() {}
    virtual void outputs(const State& s, int me, int32_t* out) const = 0;       // score, then the four chances (logits)
    // stop: ends before the first throw of a player once so many turns have started
    virtual State play_out(State t, void* luck, int limit, int64_t* turns, int64_t stop) const = 0;
    virtual int64_t check(State t, uint64_t seed) const = 0;
    bool by_chance = false;
};

template <int Q, int H> struct Net : Any {     // Q numbers per quarter, then H, 32, 5
    static constexpr int V = Q / 32;           // registers per quarter
    struct Acc { alignas(64) int16_t x[4][Q]; };
    struct alignas(64) Weights {
        int16_t square[KEYS][N][CONTENTS][Q];  // sums over the inputs of a square
        int16_t base[KEYS][4][9][Q], dead[KEYS][4][9][Q], order[KEYS][6][Q];     // order: bias included
        int8_t w1[BUCKETS][Q][4 * H];          // in fours: Q groups of 4 inputs, for each of the H outputs
        int32_t b1[BUCKETS][H];
        int8_t w2[BUCKETS][H / 4][4 * H2];
        int32_t b2[BUCKETS][H2];
        int8_t w3[BUCKETS][5][H2];
        int32_t b3[BUCKETS][5];
    };
    Weights* w;

    Net() {
        w = static_cast<Weights*>(aligned_alloc(1 << 21, (sizeof(Weights) + (1 << 21) - 1) >> 21 << 21));
        madvise(w, sizeof(Weights), MADV_HUGEPAGE);
        std::memset(static_cast<void*>(w), 0, sizeof(Weights));
    }
    ~Net() { free(w); }

    bool read(FILE* f) {
        std::vector<int16_t> t(size_t(KEYS) * FEATURES * Q), b(Q);
        auto get = [&](auto* p, size_t n) { return fread(p, sizeof *p, n, f) == n; };
        if (!get(t.data(), t.size()) || !get(b.data(), b.size())) return false;
        for (int k = 0; k < KEYS; k++) {
            auto add = [&](int16_t* to, int input) { for (int i = 0; i < Q; i++) to[i] = int16_t(to[i] + t[(size_t(k) * FEATURES + input) * Q + i]); };
            for (int q = 0; q < N; q++) for (int c = 0; c < CONTENTS; c++)
                for (int i = 0; i < SQUARES.n[c]; i++) add(w->square[k][q][c], q * PIECES + SQUARES.piece[c][i]);
            for (int r = 0; r < 4; r++) for (int n = 0; n < 9; n++) { add(w->base[k][r][n], IN_BASE + 9 * r + n); add(w->dead[k][r][n], IN_DEAD + 9 * r + n); }
            for (int o = 0; o < 6; o++) { add(w->order[k][o], IN_ORDER + o); for (int i = 0; i < Q; i++) w->order[k][o][i] += b[i]; }
        }
        for (int u = 0; u < BUCKETS; u++) {
            std::vector<int8_t> a(H * 4 * Q), c(H2 * H), d(5 * H2);
            if (!get(a.data(), a.size()) || !get(w->b1[u], H) || !get(c.data(), c.size()) || !get(w->b2[u], H2) || !get(d.data(), d.size()) || !get(w->b3[u], 5)) return false;
            for (int o = 0; o < H; o++) for (int i = 0; i < 4 * Q; i++) w->w1[u][i / 4][4 * o + i % 4] = a[o * 4 * Q + i];
            for (int o = 0; o < H2; o++) for (int i = 0; i < H; i++) w->w2[u][i / 4][4 * o + i % 4] = c[o * H + i];
            std::memcpy(w->w3[u], d.data(), d.size());
        }
        return true;
    }

    struct Sum {                               // a quarter in registers
        __m512i v[V];
        void load(const int16_t* p) { for (int i = 0; i < V; i++) v[i] = _mm512_loadu_si512(p + 32 * i); }
        void store(int16_t* p) const { for (int i = 0; i < V; i++) _mm512_storeu_si512(p + 32 * i, v[i]); }
        void add(const int16_t* p) { for (int i = 0; i < V; i++) v[i] = _mm512_add_epi16(v[i], _mm512_loadu_si512(p + 32 * i)); }
        void sub(const int16_t* p) { for (int i = 0; i < V; i++) v[i] = _mm512_sub_epi16(v[i], _mm512_loadu_si512(p + 32 * i)); }
    };

    static int turned(int q, int p) { const int r = q - 7 * p; return r < 0 ? r + N : r; }

    void fresh(const State& s, uint32_t full, int p, int k, Sum& x) const {
        x.load(w->order[k][order(s, p)]);
        for (int o = 0; o < 4; o++) { const int r = (o - p) & 3; x.add(w->base[k][r][s.base[o]]); x.add(w->dead[k][r][s.dead[o]]); }
        for (; full; full &= full - 1) {
            const int q = __builtin_ctz(full);
            x.add(w->square[k][turned(q, p)][SQUARES.id[p][content(s, q)]]);
        }
    }
    static uint32_t occupied(const State& s) {
        const __mmask32 k = (1u << N) - 1;
        return _mm256_mask_cmpneq_epi8_mask(k, _mm256_maskz_loadu_epi8(k, s.owner), _mm256_set1_epi8(NONE));
    }
    void fresh(const State& s, Acc& a) const {
        for (int p = 0; p < 4; p++) { Sum x; fresh(s, occupied(s), p, key(s, p), x); x.store(a.x[p]); }
    }

    // The quarters of t from those of s
    void update(const State& s, const Acc& a, const State& t, Acc& b) const {
        const uint32_t diff = changed(s, t);
        int sq[N], was[N], is[N], n = 0;
        for (uint32_t d = diff; d; d &= d - 1) { const int q = sq[n] = __builtin_ctz(d); was[n] = content(s, q); is[n++] = content(t, q); }
        uint64_t men, men2;                    // base and dead, one byte each
        static_assert(offsetof(State, dead) == offsetof(State, base) + 4);
        std::memcpy(&men, s.base, 8); std::memcpy(&men2, t.base, 8);
        men ^= men2;
        const uint8_t *from = reinterpret_cast<const uint8_t*>(&s) + offsetof(State, base), *to = reinterpret_cast<const uint8_t*>(&t) + offsetof(State, base);
        for (int p = 0; p < 4; p++) {
            const int k = key(t, p);
            Sum x;
            if (k != key(s, p)) fresh(t, occupied(t), p, k, x);
            else {
                x.load(a.x[p]);
                for (int i = 0; i < n; i++) {
                    const auto* v = w->square[k][turned(sq[i], p)];
                    const int c = SQUARES.id[p][was[i]], d = SQUARES.id[p][is[i]];
                    if (c) x.sub(v[c]);
                    if (d) x.add(v[d]);
                }
                for (uint64_t d = men; d; ) {
                    const int i = __builtin_ctzll(d) / 8, r = (i - p) & 3;      // i: 0-3 base, 4-7 dead
                    const auto& v = (i < 4 ? w->base : w->dead)[k][r];
                    x.sub(v[from[i]]); x.add(v[to[i]]);
                    d &= ~(255ull << 8 * i);
                }
            }
            x.store(b.x[p]);
        }
    }

    // x rounded to units of 1/127, between 0 and 1. HO numbers of 32 bits to bytes.
    template <int HO> static void clip(const __m512i* v, uint8_t* to) {
        for (int i = 0; i < HO / 16; i++) {
            __m512i x = _mm512_srai_epi32(_mm512_add_epi32(v[i], _mm512_set1_epi32(W_SCALE / 2)), 6);
            x = _mm512_min_epi32(_mm512_max_epi32(x, _mm512_setzero_si512()), _mm512_set1_epi32(ONE));
            _mm_storeu_si128(reinterpret_cast<__m128i*>(to + 16 * i), _mm512_cvtepi32_epi8(x));
        }
    }
    static int32_t dot(const uint8_t* x, const int8_t* y) {
        return _mm512_reduce_add_epi32(_mm512_zextsi256_si512(_mm256_dpbusd_epi32(_mm256_setzero_si256(), _mm256_loadu_si256(reinterpret_cast<const __m256i*>(x)), _mm256_loadu_si256(reinterpret_cast<const __m256i*>(y)))));
    }

    // The last layers, for `me` who has just played. out: score only, or the five numbers
    template <bool ALL> int32_t last(const Acc& a, const State& s, int me, int u, int32_t* out) const {
        alignas(64) uint8_t in[4 * Q], h1[H], h2[H2];
        for (int j = 0, p = me; j < 4; j++, p = s.next[p])
            for (int i = 0; i < V; i++) {
                __m512i x = _mm512_load_si512(a.x[p] + 32 * i);
                x = _mm512_srai_epi16(_mm512_adds_epi16(x, _mm512_set1_epi16(1 << (SHIFT - 1))), SHIFT);
                x = _mm512_min_epi16(_mm512_max_epi16(x, _mm512_setzero_si512()), _mm512_set1_epi16(ONE));
                _mm256_store_si256(reinterpret_cast<__m256i*>(in + j * Q + 32 * i), _mm512_cvtepi16_epi8(x));
            }
        constexpr int R = H / 16;
        __m512i v[4][R];
        for (int c = 0; c < 4; c++) for (int r = 0; r < R; r++) v[c][r] = c ? _mm512_setzero_si512() : _mm512_loadu_si512(w->b1[u] + 16 * r);
        const int32_t* four = reinterpret_cast<const int32_t*>(in);
        for (int i = 0; i < Q; i += 4)
            for (int c = 0; c < 4; c++) {
                const __m512i x = _mm512_set1_epi32(four[i + c]);
                for (int r = 0; r < R; r++) v[c][r] = _mm512_dpbusd_epi32(v[c][r], x, _mm512_loadu_si512(w->w1[u][i + c] + 64 * r));
            }
        for (int r = 0; r < R; r++) v[0][r] = _mm512_add_epi32(_mm512_add_epi32(v[0][r], v[1][r]), _mm512_add_epi32(v[2][r], v[3][r]));
        clip<H>(v[0], h1);
        __m512i y[2] = {_mm512_loadu_si512(w->b2[u]), _mm512_loadu_si512(w->b2[u] + 16)};
        four = reinterpret_cast<const int32_t*>(h1);
        for (int i = 0; i < H / 4; i++)
            for (int r = 0; r < 2; r++) y[r] = _mm512_dpbusd_epi32(y[r], _mm512_set1_epi32(four[i]), _mm512_loadu_si512(w->w2[u][i] + 64 * r));
        clip<H2>(y, h2);
        if (!ALL) return w->b3[u][0] + dot(h2, w->w3[u][0]);
        for (int o = 0; o < 5; o++) out[o] = w->b3[u][o] + dot(h2, w->w3[u][o]);
        return out[0];
    }

    void outputs(const State& s, int me, int32_t* out) const override {
        Acc a;
        fresh(s, a);
        last<true>(a, s, me, bucket(s), out);
    }

    State play_out(State t, void* luck, int limit, int64_t* turns, int64_t stop) const override;
    int64_t check(State t, uint64_t seed) const override;
};

inline double own_chance(const int32_t* out) {            // log of the chance of the player who has just played
    double sum = 0;
    for (int i = 1; i < 5; i++) sum += std::exp((out[i] - out[1]) / double(ONE * W_SCALE));
    return -std::log(sum);
}

constexpr int SLOTS = 8;
inline std::unique_ptr<Any> NETS[SLOTS];

inline std::unique_ptr<Any> read(const char* path) {
    std::unique_ptr<Any> r;
    FILE* f = std::fopen(path, "rb");
    int32_t head[3];                                      // 'NNUE', Q, H
    if (f && fread(head, 4, 3, f) == 3 && head[0] == 0x45554E4E) {
        auto make = [&](auto* net) { r.reset(net); if (!net->read(f)) r.reset(); };
        const int q = head[1], h = head[2];
        if (h == 16) { if (q == 32) make(new Net<32, 16>); if (q == 64) make(new Net<64, 16>); if (q == 128) make(new Net<128, 16>); }
        if (h == 32) { if (q == 32) make(new Net<32, 32>); if (q == 64) make(new Net<64, 32>); if (q == 128) make(new Net<128, 32>); }
    }
    if (f) std::fclose(f);
    return r;
}

inline double score(int slot, const State& s, int me) {   // from nothing; a win is above everything
    if (s.winner == me) return INFINITY;
    int32_t out[5];
    NETS[slot]->outputs(s, me, out);
    return NETS[slot]->by_chance ? own_chance(out) : out[0] / double(ONE * W_SCALE);
}
}  // namespace nnue
