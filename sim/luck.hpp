// The luck of the simulated games. Plays are compared with the same luck: game number i has the same
// dice, shots and choices between equal plays for all of them. The throws of two dice, the extra die
// after a double, the shots and the ties each have their own sequence, so that a double or a shot in
// one of the games doesn't change the luck of the rest of it.
//
// Between games, luck is dealt from shuffled decks rather than drawn: in games 36g..36g+35, the k-th
// throw of two dice takes each of the 36 values once. The extra die has decks of 6 after its first
// eight throws, and the shots have decks of 14. In any one game all this is as random as real dice.
//
// The first four throws of two dice are also balanced together: any two of them take each pair of
// values once in 36^2 games, any three each triple once in 36^3, and all four once in 36^4 = 1,679,616;
// then their decks are shuffled again. With a, b, c, d the digits of i in base 36, throw k takes the card
// a + l b + l^2 c + l^3 d, l its own multiplier. It is a polynomial of l, so its values at as many
// points as it has terms give a, b... back. That needs numbers one can divide by the difference of any
// two multipliers, and there are none modulo 36: a card is an element of GF(4) and one of GF(9). GF(4)
// has four elements, hence four throws.
//
// The first eight extra dice are dealt in the same way, two dice to a card. Their games are numbered in
// another order within each group of 36, new for each group: with the same numbers, a double would
// always come with the same extra die.

const struct Cards {
    static constexpr int THROWS = 4;
    uint8_t add[36][36], times[THROWS][3][36];     // times[k][j][x] = x l^(j+1)
    static int mul4(int a, int b) { int r = (b & 1 ? a : 0) ^ (b & 2 ? a << 1 : 0); return r & 4 ? r ^ 7 : r; }   // t^2 = t + 1
    static int mul9(int a, int b) {                                                                                // t^2 = -1
        const int p = a % 3, q = a / 3, r = b % 3, s = b / 3;
        return (p * r + 2 * q * s) % 3 + 3 * ((p * s + q * r) % 3);
    }
    static int mul(int a, int b) { return 9 * mul4(a / 9, b / 9) + mul9(a % 9, b % 9); }
    Cards() {
        for (int a = 0; a < 36; a++)
            for (int b = 0; b < 36; b++) {
                const int p = a % 9, q = b % 9;
                add[a][b] = uint8_t(9 * (a / 9 ^ b / 9) + (p + q) % 3 + 3 * ((p / 3 + q / 3) % 3));
            }
        for (int k = 0; k < THROWS; k++)
            for (int x = 0; x < 36; x++)
                for (int j = 0, v = x; j < 3; j++) times[k][j][x] = uint8_t(v = mul(v, 10 * k));     // 10 k: element k of each
    }
    int operator()(int k, uint64_t i) const {
        int x = int(i % 36);
        for (int j = 0; j < 3; j++) x = add[x][times[k][j][(i /= 36) % 36]];
        return x;
    }
} CARDS;

// Shuffled decks of N cards, the k-th for the k-th event of a game. The last ones used are remembered, each in
// one place given by its numbers: games played side by side come back to the same decks in any order
template <int N> struct Decks {
    struct Deck { uint64_t seed = 0, group = ~0ull, k = 0; std::array<uint8_t, N> cards; };
    std::vector<Deck> kept{1024};
    const std::array<uint8_t, N>& deck(uint64_t s, uint64_t g, size_t k) {
        Deck& d = kept[(k + 97 * g + (s >> 32)) % 1024];
        if (s != d.seed || g != d.group || k != d.k) {
            d.seed = s; d.group = g; d.k = k;
            Rng r{Rng{s ^ Rng{g}.next()}.next() + k * 0xD1342543DE82EF95ull};
            r.next();
            for (int j = 0; j < N; j++) { const int at = r.below(j + 1); d.cards[j] = d.cards[at]; d.cards[at] = uint8_t(j); }
        }
        return d.cards;
    }
};

class Luck {
    uint64_t seeds[6], i;
    int throws = 0, extras = 0, shots = 0;
public:
    Rng ties{0};
    Luck(uint64_t seed, uint64_t game) : i(game) {
        Rng r{seed};
        for (uint64_t& x : seeds) x = r.next();
        ties.x = r.next() + i * 0xA0761D6478BD642Full;
        ties.next();
    }
    int two_dice() {        // 0..35
        const int k = throws++;
        if (k < Cards::THROWS) {
            thread_local Decks<36> first;
            return first.deck(seeds[0], i / (36 * 36 * 36 * 36), k)[CARDS(k, i)];
        }
        thread_local Decks<36> later;
        return later.deck(seeds[1], i / 36, k - Cards::THROWS)[i % 36];
    }
    int one_die() {         // 0..5
        const int k = extras++;
        if (k < 2 * Cards::THROWS) {
            thread_local Decks<36> first, order;
            const uint64_t j = i - i % 36 + order.deck(seeds[4], i / 36, 0)[i % 36];
            const int two = first.deck(seeds[5], i / (36 * 36 * 36 * 36), k / 2)[CARDS(k / 2, j)];
            return k % 2 ? two % 6 : two / 6;
        }
        thread_local Decks<6> later;
        return later.deck(seeds[2], i / 6, k - 2 * Cards::THROWS)[i % 6];
    }
    int wheel() { thread_local Decks<14> d; return d.deck(seeds[3], i / 14, shots++)[i % 14]; }
};

// Plain luck, all from one sequence: the games which are really played
struct Plain {
    Rng& r;
    int two_dice() { const int a = r.below(6); return 6 * a + r.below(6); }
    int one_die() { return two_dice() / 6; }
    int wheel() { return r.below(14); }
};
