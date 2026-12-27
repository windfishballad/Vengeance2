# Vengeance à Chicago: an AI trained by self-play

Starting document for Claude Code on the training machine (one RTX 5090, 32 GB).

**Goal:** train a small transformer from scratch, by reinforcement learning only, to play the four-player board game "Vengeance à Chicago" well.

**Existing code:** https://github.com/windfishballad/Vengeance
- `vengeance.py`: pygame version, for people to play.
- `gameLogic.pyx`: fast Cython version of the rules.
- `AI/AI.pyx`: unfinished hand-written evaluation. Its values are a good start for a rule-based opponent.

The rules below come from this code and were then discussed with the author. The author has confirmed them. When the code and this document disagree, this document wins; ask the author if in doubt.

## 1. Rules

### Board
- 28 squares in a circle, numbered 0 to 27. Men always move forward (increasing numbers).
- The type depends on the number modulo 7: 0 danger, 1 neutral, 2 shoot, 3 base, 4 safe, 5 shoot, 6 neutral.
- The base squares are 3, 10, 17 and 24, one for each player.
- Each player has 1 godfather and 8 soldiers, all in their base (off the track) at the start.
- The order of play is chosen before the game. It need not follow the order of the bases around the board.

### Winning
- A player wins at once when their godfather, coming from the track, lands exactly on their own base square with a single die.
- This works even if the square is occupied, by enemies or by three of their own men.
- Placing the godfather on the base square straight from the base, with a 1, is not a win: he has to go around.

### Turn
1. Throw two dice.
2. Move with both dice if possible (see "Moves").
3. Fire the shots earned, one by one.
4. If the two dice were equal: throw one more die, play it, and fire the shots it earned. There is no further throw.
5. The next player plays. A player who has no man able to move, whatever the dice, is skipped.

### Moves
- A soldier moves by one die, or by the total of both dice in a single jump. A jump has no effect on the squares in between.
- The godfather moves by a single die only, never the total.
- **Each man moves at most once per throw.** He can move again with the extra die after a double. After landing on a square, a *different* man already there may move on with the other die. So a soldier can leave the square just landed on only if another soldier was already there.
- The godfather can leave a square only if at least one of his soldiers is there with him. He can always leave the base.
- From the base, a man reaches the player's base square with 1, the next square with 2, and so on.
- Moving is compulsory while a legal move remains. The player may choose a first move after which the other die can't be played. Exception: if only the soldier who has just moved could use the other die, he must make the single jump by the total instead. If that jump is not legal, he may stop after one die.
- A man can't land on:
  - a square with 3 men of his own;
  - a square where a man of another player holds a hostage who isn't his.
- Exception: the winning move is always allowed.
- The godfather may pass his own base square without stopping on it. He has not won, and must go around again.

### Leaving a square
- If the last man on a square leaves, the hostage he held is free, and becomes an ordinary man on that square.

### Coming around
- When a man on the track passes or lands on his own base square, one dead soldier of that player (if any) returns to the base. He can be played with the die which is left.
- This happens before the effects of landing, so even if the man then dies.

### Landing
| On the square | Effect |
|---|---|
| Nobody, or own men without a hostage | The man joins |
| One enemy, alone and without a hostage | He becomes the hostage of the man who lands. This includes a godfather |
| Two or three enemies | The man who lands dies |
| One own man holding a hostage | The hostage dies |
| One enemy holding one of the player's own men | The captor dies, the hostage is free |

- So a captor is always alone on his square, and there is at most one hostage per square. Hostages can't move.
- A man who survives landing on a shoot square earns one shot.

### Death of a godfather
- All the player's men are removed. The player restarts with the godfather and 3 soldiers in the base; the other 5 are dead. Hostages held by the removed men are free.
- Nobody is ever eliminated.
- If none of the four players has a man able to move, the game is a draw (25% each).
- **If a player's own godfather dies by landing on two or more enemies, the turn ends at once:** the dice left, the shots earned and the extra die of a double are all lost.

### Shots
- A wheel with 14 positions hits squares i and i + 14, which are always of the same type.
- The player who shoots never loses men.
- Safe squares: no effect.
- Danger squares: all enemies die, hostages included. A hostage belonging to the shooter becomes free.
- Other squares, for each of the two:
  - a hostage belonging to an enemy: only he dies;
  - otherwise one enemy dies, a soldier before the godfather. If he held one of the shooter's men, that man is free.
- The two squares are hit simultaneously: choose the victims on both before removing anyone. For example, a lone godfather is hit on one square, and on the other his soldier holds a hostage: the hostage dies from the shot, then the soldier dies with his godfather.
- The wheel is meant to be fair: 1/14 each. The pygame version also allows unequal probabilities and a choice of direction, because the real wheel was in doubt. Make the 14 probabilities a parameter. With a fair wheel the direction doesn't matter, so don't make it a decision.

### Known bugs in the existing code (don't copy)
- `vengeance.py:1517` writes to `self.menToKill`, which doesn't exist: it should crash when an enemy hostage is on the second square hit. With an enemy hostage on the first square only, the second square isn't hit, so a lone godfather there survives.
- `vengeance.py:1291` compares (`==`) instead of assigning `diceToThrow`, so a skipped player can leave one die to the next.
- `vengeance.py`: after the godfather dies by his own move, shots and the extra die are kept. They should be lost.
- `gameLogic.pyx:1439` has a typo (`killGodftaher1`): a lone godfather on the first square hit survives.
- `gameLogic.pyx`, `hasSideEffect`: when a soldier joins the lone godfather on a shoot square, `legalMoveList` lets the same soldier move again and misses the godfather's move. `legalMoveListDumb` looks right here.

These were found by reading the code, not by running it.

## 2. Simulator

- C or C++, with a small state that can be copied cheaply, and a batch interface for Python that steps thousands of games at once.
- **Playing a throw is a single decision.** The engine lists every complete way to play the dice, and merges those which give the same position and the same shots. The extra die of a double is a separate decision. Man-by-man steps stay available for the display.
- Seeded random numbers. Dice and wheel results must also be settable from outside, for tests and for search.
- Tests, before any training:
  - one test per rule above, including every row of the landing table;
  - after every step of many random games: 9 men per player, at most 3 own men per square, a captor always alone, never two hostages;
  - rotating the board and the players by a quarter gives the same game;
  - random games compared with `legalMoveListDumb` and `applyMove`, after fixing the bugs above. Compare the sets of resulting positions, not the lists of moves. Explain every difference.
- Measure games per second, and the length of random games. **Nobody is eliminated, so games may be very long:** set a limit from these measurements.

## 3. Network

**Input:** always turn the board so that the player to move has base 0. About 35 tokens:
- 28 squares: type, number of soldiers and godfather for each player, hostage and his owner;
- 4 players: men in base, dead soldiers, where the godfather is, and how many turns until they play (the order of play may differ from the order of the bases);
- 1 to 3 for the turn: the dice thrown, shots left, and whether an extra die is due.

**Output:**
- Policy: one score for each legal play of the whole throw, computed from the squares its men leave and land on (and their order when it matters), then a softmax over the plays.
- Value: 4 numbers, the probability that each player wins (softmax).

**Size:** start with 4 layers of width 128, then try 6 of 256 (about 1 to 4 million parameters).

## 4. Training

1. **Opponents to measure against:** a random player, and a rule-based one (win if possible, avoid leaving the godfather alone, take hostages, advance).
2. **PPO by self-play, without search.** Reward only for winning. One network plays all the seats. In part of the games, some seats use older versions, so that it doesn't only learn to beat itself. For games stopped by the length limit, use the value network's estimate instead of counting a loss.
3. **Then search.** Each player maximises their own component of the value. Dice (21 different throws, or 6 for one die) and the wheel (14) are few enough to average exactly at shallow depth. Train the policy on the search results, AlphaZero style.

Rewards for intermediate goals are a last resort: they speed up the start, but bias how it plays.

**Measuring:** one new version against three copies of a reference, in all seats. Equal strength is 25% of wins. Give error margins: dice make results noisy, so expect to need thousands of games. Reuse the same dice with the seats changed to reduce the noise.

## 5. Steps

| Step | Done when |
|---|---|
| 1. Setup | PyTorch (CUDA 12.8 or newer) runs on the 5090 |
| 2. Simulator | All tests pass, and the differences with the old code are explained |
| 3. Opponents | The rule-based player clearly beats random ones |
| 4. Small PPO run | It beats random players within an hour or so. If not, look for a bug before scaling up |
| 5. Full PPO run | It clearly beats three rule-based players |
| 6. Search | Search with the same network beats the network alone |
| 7. Play | The author can play against it in the 3D version (section 6) |

Save checkpoints regularly, and keep a log of each run: settings, code version and results.

## 6. 3D version to play against the AI

Can start as soon as the simulator is tested (step 2), with the rule-based player as opponent. The trained network is plugged in later.

**Three separate parts:**
- **Rules:** the simulator of section 2, unchanged. Never write the rules a second time in the display.
- **Server:** a small local program which runs the simulator and the players (rule-based, network, network with search). It sends the position, the legal moves and what just happened, and receives the move chosen.
- **Display:** a web page in Three.js. It only shows the position, plays the animations and sends the clicks. It could be replaced later, by Unreal Engine for instance, without changing the rest.

**The server sends a list of events, not only the new position:** man moved, hostage taken, freed or killed, soldier back, wheel spun, men shot, godfather killed. The display needs them for the animations, and they make a readable log of the game.

**To have:**
- each of the 4 seats played by a person or by an AI;
- legal destinations highlighted when a man is chosen, and undo until the move is confirmed, as in the pygame version;
- dice and wheel which show the result drawn by the simulator. The animation never decides it;
- a slower or faster speed for the AI's moves;
- optionally, each player's chance of winning according to the network.

**Look:** a 1930s Chicago board game on a wooden table under a lamp. Four colours of men, with godfathers clearly different from soldiers, and hostages visibly held. Must stay readable from above.

**Models:** start with simple shapes made in code, and make the game fully playable with them. Then replace them one at a time with GLB files. Keep all the models in one folder with a table giving the file, scale and rotation of each, so that changing one needs no code. Aim for less than about 10,000 triangles per man, as there are 36 of them. Use one soldier and one godfather model, coloured for each player in code.

| Step | Done when |
|---|---|
| A. Server | A full game can be played by sending text commands |
| B. Simple display | A person can play a full game against three rule-based players |
| C. Models and mood | The GLB models, lighting, sounds and animations are in |
| D. Trained AI | The network plays any of the seats |
