# The network and its training

One network plays the four seats and learns only from the results of its own games. The heuristics of `sim/` are opponents for the tests, never teachers.

    python ai/train.py --minutes 60                       # from scratch
    python ai/train.py --minutes 60 --resume RUN/last.pt  # go on
    python ai/match.py RUN/last.pt naive2 careful_slopes   # 1 network against 3, 25% = equal

| File | Content |
|---|---|
| `games.cpp`, `games.py` | thousands of games side by side: inputs, legal plays, dice, wheel |
| `net.py` | the network |
| `train.py` | PPO; each run keeps its log, network and code in `runs/ppo-<date>/` |
| `match.py` | matches against the heuristics |
| `duel.py` | matches between two networks |
| `search.cpp`, `search.py` | the tree search with the network, for many games at once |
| `recorded.py` | the network as one recorded program, for fast analysis in the browser game |
| `headroom.cpp`, `headroom.py` | how much the choices of a network can still be improved |
| `attention.py` | what each attention head looks at |

## Inputs

The board is turned so that the player to move is player 0, with his base on square 3. Player p has his base on 7p + 3.

- `x_s`, square s = 0..27, 21 numbers: type (5), owner (5), his soldiers 0-3 (4), his godfather (1), owner of the hostage (5), the hostage is a godfather (1).
- `y_p`, player p = 0..3, 52 numbers: in base 0-8 (9), dead 0-8 (9), godfather in base or 0-27 squares past his base (29), captive (1), turns until he plays (4).
- `z`, the turn, 14 numbers: dice showing 1..6 (6), shots left 0-2 (3), extra die due (1), phase (4).

## Network (width d = 128, 4 layers, 4 heads: 911,681 parameters)

    h_s = W_sq x_s + E_sq[s]    h_(28+p) = W_pl y_p + E_pl[p]    h_32 = W_tu z + e_tu

Each layer:

    h <- h + Attention(LN(h))
    h <- h + W2 GELU(W1 LN(h) + b1) + b2

    Attention, head k:  S_ij = q_i . k_j / sqrt(d / heads) + B_k[r(i,j)],  A = softmax over j,  sum_j A_ij v_j

`r(i,j)`, 90 values: distance between squares (28), from a player's base to a square (28), the same from the square (28), difference of seats (4), from the turn (1), to the turn (1). At the end, `u = LN(h)`.

    win chances:  l_p = w . GELU(W u_(28+p) + b) + c            v = softmax(l)
    turns left:   g = W' GELU(W u_32 + b) + b'                  sum_k softmax(g)_k c_k,  c_k = 5 (exp(0.2452 k) - 1), k = 0..31
    policy:       m_j = GELU(W_o u_origin + W_t u_reached + G[godfather] + P[j])
                  s_a = w . GELU(W_a sum_j m_j + W_g u_32 + b)  softmax over the legal plays

A man who leaves the base has the player's own token as origin. The higher die is always listed first. With a double, moves whose order doesn't matter are put in the order of the player's own numbering.

## Targets and loss

From one decision to the next, with R the result (1 for the winner, 1/4 each for a draw) and d the turns ended meanwhile:

    target_t = R if the game ended,  else (1 - lambda) v_(t+1) + lambda target_(t+1)
    length_t = d + (0 if the game ended,  else (1 - lambda) turns_(t+1) + lambda length_(t+1))
    Adv = target - v, for the player who decides, normalised

    L = - mean min(rho Adv, clip(rho, 1 - eps, 1 + eps) Adv)      rho = pi_new / pi_old
        - 0.5  mean sum_p target_p log v_p
        - 0.01 mean entropy(pi)
        - 0.1  mean sum_k two_hot(length)_k log softmax(g)_k

Throws with a single legal play are played without asking the network. The value and the length are also trained on some positions just after a play, before any dice or wheel (`--chance`), which the search will need.

## Search (`search.cpp`, `search.py`)

Values are 4 numbers, one per player, in real seats. At a decision, player i takes the play with the highest

    Q_i(s,a) + c P(s,a) sqrt(sum_b N(s,b)) / (1 + N(s,a))

At dice and wheel, the results leading to the same position are merged and their probabilities added. The next one visited is the furthest behind its share: largest P(o) (N + 1) - N(o). Both use the same formula:

    V = v_net(before) + sum over the outcomes seen of P(o) [V(o) - v_net(o)]
    V = sum_o P(o) V(o)     once all have been seen

So luck alone never moves V, and one simulation costs one evaluation. Evaluating all the outcomes at once was rejected: too many evaluations spent on unlikely outcomes at the leaves.

    decision:  V(s) = (v_net(s) + sum_a N(s,a) Q(s,a)) / (1 + sum_a N(s,a)),  Q(s,a) = V after the play a

The play chosen is the most visited; pi_search(a) = N(s,a) / sum_b N(s,b) trains the policy.

### Later: prefer shorter games when winning

When a player's chance is close to 1, all his plays look the same and nothing pushes him to finish. The search then also carries M, the expected turns left, up the tree like V (plus the turns ended on the way), and the choice of a play, at the nodes and at the end, uses

    Q_i(s,a) + f(V_i(s)) clamp(k (M(s) - M(s,a)), -m, m)      f(v) = max(0, (v - 0.8) / 0.2),  m about 0.01-0.02

V itself stays the pure chance of winning, and training targets don't change. To check first: the games which never end against `random`.

## Comparing two sizes of network (decided, not written yet)

Both search, with visits in the inverse ratio of their measured time per evaluation, so that both use the same compute (example: 6 times slower, 600 visits against 100). Time is measured on the GPU at the batch size of real play, not deduced from the number of parameters. Repeat at several budgets: the winner may change with the time allowed. 2 seats against 2, all six seatings.
