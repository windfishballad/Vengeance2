# The game in the browser

    python game/server.py          then http://localhost:8020

| File | Content |
|---|---|
| `game.cpp` | man-by-man moves, one search tree for continuous thinking, Monte Carlo on several threads. Rules: `sim/engine.cpp` |
| `table.py` | one game: throws, moves, undo, validation, shots, and what happened for the animations |
| `players.py` | the AIs and their settings; the analyst, who thinks about the table all the time |
| `server.py` | answers the page. One game at a time, only from this computer |
| `web/` | the page (Three.js, copied in `web/vendor`) |

To change: names and colours in `web/families.js`; models in `web/models.json` (GLB files in `web/models/`); the board drawing in `web/board.js`. New networks named `runs/net-*.pt` appear in the lists after reloading the page.

Search on one position: up to 1024 positions go to the network together, fewer while the tree is small (1/24 of its simulations). Two batches are on their way: the graphics card computes one while the processor prepares the other. The network is started as one recorded program (`ai/recorded.py`). While a position waits, its path counts as visited (O) in the exploration term only, `c P sqrt(sum N + O) / (1 + N + O)`; nothing is invented in the values. About 750 bytes per simulation.

Search, then games (`Deep`, the default analysis): a search of 100,000 simulations picks the play; then the network alone plays whole games from there, all four seats, and their results correct the chances of the search, which count as 1,700 games. Plays nearly as good (within 1 point) are played too, up to three, with the same luck. `check_deep.py` compared both with 600 games between players who search, after 100 positions (net-8h, 20,000 games each): typical error 1.2 points for the search, 1.1 when it thinks as long as the games take, 0.7 for the games. The squared error is lower by 0.93 ± 0.61 points².

Monte Carlo at a decision compares the 3 favourite plays of the heuristic with the same luck, drops one when it is 3.5 standard errors behind, and shows the chances after the best.

"Show best move" appears when a person has played something else than the analysis AI prefers (a different resulting position, not only another order), as soon as the play is complete and still after validating, until the next throw played by a person. Before validating, the comparison follows the analysis as it goes on; afterwards it keeps the last opinion, so a very fast move is judged by a short analysis. The game waits while the best move is on the board. No button when the analysis is off.

Above the button, the verdict on the play: best, or its cost. Cost = the player's chance after the analyst's play minus his chance after his own, each position being thought about separately by the same AI with the same effort (`Judge`: half of the time limit each, or the full number of simulations each; at most 1/16 of the memory each). With Monte Carlo both get the same luck, and the margin is shown. A play which comes out equal or better is called as good as the best.

A real board ("Real board", or "Follow a game on a real board" in a new game): the page copies a game played elsewhere. Men are dragged freely, or by the rules; a man put on a square lands as in the game (hostages, deaths), and can be put among the dead or back in base. The turn, the phase, the dice and the position of the wheel are given by hand, and the analysis AI shows the chances and its best move. Undo goes back through everything; the game left aside is kept.

Turns count one for each player, those who can't move and are skipped included. Networks trained before 2026-12-28 learnt the length without the skipped ones.

Tests: `pytest tests/test_game.py tests/test_real_board.py`
