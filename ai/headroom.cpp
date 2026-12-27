// Simulated games which start after a chosen play, for headroom.py.
#include "games.cpp"

extern "C" {

// For each k: slot[k] of `to` starts just after the play play[k] of the decision from[k], with the
// luck of luck[k], and goes to its next decision (see g_step for the outputs).
void h_start(Game* to, const int32_t* slot, const Game* decisions, const int32_t* from, const int32_t* play,
             const uint64_t* luck, int lo, int hi, int limit, const int32_t* none,
             uint8_t* after, uint8_t* after_who, int32_t* turns, uint8_t* over, uint8_t* winner,
             int32_t* length, uint8_t* obs, uint8_t* who, int32_t* n, uint8_t* plays) {
    for (int k = lo; k < hi; k++) {
        const int i = slot[k];
        Game& g = to[i];
        g.s = decisions[from[k]].plays[play[k]].result;
        g.throws = g.played = 0;
        std::memset(g.seat, NET, 4);
        g.rng.x = luck[k];
        g.rng.next();
        g_step(to, none, i, i + 1, limit, 1, after, after_who, turns, over, winner, length, obs, who, n, plays);
    }
}

}  // extern "C"
