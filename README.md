# Vengeance à Chicago

The four-player board game, playable in the browser against computer players:
hand-made ones, and neural networks which learnt only by playing against
themselves. The rules are in [vengeance-start.md](vengeance-start.md).

## Start

Written for Linux with Python 3.12. The C++ parts are compiled at the first use,
the compiler comes with the Python packages. An NVIDIA card is needed to train,
and makes the analysis much faster.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    mkdir -p runs && cp nets/*.pt runs/
    .venv/bin/python sim/build.py
    .venv/bin/python game/server.py        # then http://localhost:8020

## Folders

| Folder | Content |
|---|---|
| [game/](game/README.md) | the game in the browser, its players and the analysis |
| [ai/](ai/README.md) | the network, its training by self-play and the tree search |
| `sim/` | the rules engine (`engine.cpp`), the hand-made players (`heuristics.hpp`), matches (`arena.py`) and their tuning (`spsa.py`) |
| `tests/` | the tests |
| `compare/` | compares the engine with the rules of the first version |
| `nets/` | trained networks: `net-small-clean-8h` (small, the best one so far), `net-8h` (small, before it) and `net-big-20h` (big, only to play) |
| `results/` | matches, tuning and training logs, and earlier versions of the hand-made players |
| `docs/` | the plan of the next training, and the decision tree of one hand-made player |
| `runs/` | made by the programs, not in the repository |

## Tests

    .venv/bin/python -m pytest tests

`compare/` needs the [first version](https://github.com/windfishballad/Vengeance):
`git clone https://github.com/windfishballad/Vengeance old-code`, then run
`compare/make_old.py` and `compare/compare.py`.

The Three.js library in `game/web/vendor` has its own MIT license.
