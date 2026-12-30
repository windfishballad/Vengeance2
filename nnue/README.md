# The small network for simulated games

A network small enough to rank plays inside the simulated games of the Monte Carlo player, on the processor. It learns from the large network (`ai/`), and replaces a heuristic anywhere: `@file.nnue` or `mc100:@file.nnue` in `sim/arena.py`.

## What it calculates

It scores the position **after** each legal play; the best score is played. A play which wins is chosen without it.

Four *quarters*, one per player $p$, share the same weights. For $p$ the board is turned so that his base is on square 3. With $k$ the place of his godfather (28 squares, in base, captive) and $x$ the 722 inputs of 0 or 1,

$$a_p = b + p_k + \sum_{f:\,x_f = 1} (S_f + T_{k,f}) \in \mathbb{R}^{Q}, \qquad Q = 64$$

where $S$ is the same for all places $k$ (this helps the training: rare places learn from the others). Once trained, $S + T + p$ is a single table of $30 \times 722$ rows.

| inputs | number |
|---|---|
| each square: soldiers by owner and number (4 x 3), godfathers of the 3 others, hostage by owner and kind (4 x 2) | 28 x 23 |
| soldiers in base, by player (0 to 8) | 4 x 9 |
| dead soldiers, by player | 4 x 9 |
| playing order of the three others | 6 |

The quarters are then put side by side, from the player who has just played and in playing order, and clipped: with $c(x) = \min(\max(x, 0), 1)$,

$$h_1 = c(W_1\, c(a) + b_1) \in \mathbb{R}^{16}, \quad h_2 = c(W_2 h_1 + b_2) \in \mathbb{R}^{32}, \quad (s, v_0, \dots, v_3) = W_3 h_2 + b_3$$

There are six sets of $W_1, W_2, W_3$: shots left (0, 1, 2), and extra die due or not. $s$ is the score, softmax$(v)$ the winning chances.

## Training

`teach.py`: the teacher plays against itself, drawing plays from its probabilities (3% at random). Kept for each decision: its probabilities $\pi$, its winning chances $V$ after the chosen play and after another one drawn at random, and the winner $z$.

$$L = -\sum_{\text{plays } i} \pi_i \log \text{softmax}(s)_i \; - \; 0.5 \sum_{p} y_p \log \text{softmax}(v)_p, \qquad y = 0.7\, V + 0.3\, z$$

`learn.py` trains with this. $W$ stays within $\pm 127/64$, the largest number a byte can hold.

## In whole numbers (`sim/nnue.hpp`)

1.0 is 508 in a quarter (16 bits) and 127 after it; $W$ is in 64ths (8 bits). A play changes about 3 squares, so quarters are updated by adding and subtracting rows; only the player whose godfather moves has his quarter calculated again. `check.py` verifies that C++ and PyTorch give the same whole numbers, and that following a game gives the same quarters as starting from nothing.

A last epoch trains with the same rounding (its gradient is that of the unrounded number), so that the network learns to live with it. The sums of a quarter must stay below 32,767: `learn.py` prints the largest one.

## Use

    python nnue/teach.py runs/net-small-clean-8h.pt <folder> --shards 11
    python nnue/learn.py <folder>/s1-*.rec.npy --out runs/a --nets 64x16 --epochs 3
    python nnue/learn.py <folder>/s1-*.rec.npy --out runs/r --nets 64x16 --rounded runs/a --epochs 1 --lr 3e-4
    python nnue/check.py runs/r-64x16 <folder>/s1-010
    python nnue/speed.py --threads 8 @runs/r-64x16.nnue careful_slopes
    python sim/arena.py mc100:@runs/r-64x16.nnue careful_tree
