# Clean start: training the networks again from scratch

Written on 2026-12-27. **Nothing here runs until the author says so.**

## Why

- Until 2026-12-27 the play scores were rounded to steps of 1 or 2 (bf16 near -300). This changed the favourite play in
  about 9% of decisions, and looked like a policy change of about 0.03-0.04 (KL), over the limit of 0.03: most updates lost their
  second pass. Fixed in `ai/net.py` (the heads are in fp32).
- The settings of `net-8h` came from four runs with changing settings, never compared one by one.
- The game length the network learns doesn't count the turns of skipped players.

## 0. Before

1. Finish the small network's run with the fix (79.6 minutes left) and its match against `net-8h`:

       .venv/bin/python ai/train.py --minutes 79.6 --epochs 2 --lr 4.6064e-05 --lr-end 1e-5 --entropy 0.03 --seed 5 \
           --threads 4 --eval-minutes 5 --keep-minutes 30 --resume runs/net-small-fix-part.pt

   It is the same as the last 2 hours of `net-8h` but for the fix, so it tells what the fix is worth.
2. The graphics card and at least 4 processor threads must be free. A tmux session restarts a paused program at once:
   stop a run with Ctrl-C just after a save, never with a pause.

## 1. Code to write first (not done yet; about 7 lines each, with tests)

| Change | Why |
|---|---|
| Length counted with skipped players (`turns` in `ai/games.cpp`) | the site shows real rounds; old networks need a flag, since they learnt the other count |
| Log the policy loss, the share of clipped plays, the KL of each pass and the size of the raw scores | to see at once if something like the rounding comes back |
| Test against `careful_tree` too | the strongest hand-made player |
| `--stop-kl` as an option (0.03 now, written in the code) | to be able to test it |

## 2. Calibration (optional, about 4 h 30)

Six runs of 45 minutes from scratch, small network, constant learning rate. One setting changes at a time.

| Run | Learning rate | Entropy weight | Passes |
|---|---|---|---|
| A (reference) | 3e-4 | 0.03 | 2 |
| B | 1e-4 | 0.03 | 2 |
| C | 6e-4 | 0.03 | 2 |
| D | best of A-C | 0.01 | 2 |
| E | best of A-C | 0.05 | 2 |
| F | best of A-E | best of A-E | 1 |

Judge: matches of 24,000 games, 2 seats each (± 0.6), each run against the best so far. A difference under 1 point is
a tie: keep A's value. Short runs favour what learns fast, so this chooses the start of the training, not its end.

## 3. Small network, from scratch (8 h)

    .venv/bin/python ai/train.py --minutes 480 --width 128 --layers 4 --epochs 2 --lr 3e-4 --lr-end 1e-5 \
        --entropy 0.03 --seed 21 --threads 4 --eval-minutes 15 --keep-minutes 60

(or the settings found in step 2). About 750M decisions at 5 s per update, against 1,319M for `net-8h`.
Don't stop it halfway because the scores level off: the end of the falling learning rate brings part of the strength.

Afterwards, 24,000 games each: against `net-8h`, against the network of step 0, and each hourly copy against the one before.

- Beats `net-8h` by more than 1 point: use this recipe for the big one.
- About equal: 4 more hours from the last copy, learning rate 1e-4 to 1e-5, then compare again.
- Worse by more than 1 point: look for the reason before spending time on the big one.

## 4. Big network, from scratch, the same recipe (8 h, then up to about 30 h)

As step 3 with `--width 256 --layers 6 --seed 22`. It needs nearly all the memory of the card.

Two fair comparisons with the small one: after equal time, and after equal decisions. With two passes the big network
probably takes about 30 hours to see 1,319M decisions (measured with mostly one pass: 78M per hour; two passes: to be
measured in the first minutes).
A run made longer needs a new learning-rate plan: decide 8 h or 30 h at the start.

## 5. What decides which network we keep

1. Without search, 2 seats each, 24,000 games.
2. With search at equal *time* per move, not equal simulations: the big one is slower.
3. Against three `careful_tree`.
4. The value loss on the same games for both (guessing gives 1.386; `net-8h` got 1.174 on its own games).

## Time

| Step | Graphics card |
|---|---|
| 0. End of the current run | 1 h 20 |
| 2. Calibration (optional) | about 4 h 30 |
| 3. Small | 8 h |
| 4. Big | 8 h, or about 30 h for equal decisions |
| Matches | a few minutes each |

Without the calibration, one night gives the new small network and a second one the big one's first 8 hours.
