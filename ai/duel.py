"""Two networks without search, 2 seats each, in the six seatings (50% = equal).

  python ai/duel.py runs/net-b03.pt runs/net-1h.pt --games 24000
"""
import argparse
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from games import Games
from match import load


def duel(a, b, games=24000, seed=1, limit=3000, threads=4):
    seats = np.zeros((6, 4), bool)            # True: a
    for k, two in enumerate(combinations(range(4), 2)): seats[k, list(two)] = True
    seats = seats[np.arange(games) % 6]
    g, score = Games(games, seed, limit=limit, games=1, threads=threads), np.full(games, 0.5)
    while (live := np.flatnonzero(g.n)).size:
        action, mine = np.full(games, -1, np.int32), seats[live, g.who[live]]
        for net, on in ((a, live[mine]), (b, live[~mine])):
            if not len(on): continue
            device, w = next(net.parameters()).device, int(g.n[on].max())
            t = lambda x: torch.as_tensor(x).to(device)
            with torch.inference_mode(), torch.autocast(device.type, torch.bfloat16):
                action[on] = net.policy(net.trunk(t(g.obs[on])), t(g.plays[on, :w]), t(g.n[on])).argmax(-1).cpu().numpy()
        g.step(action)
        done = live[g.over[live] > 0]
        done = done[g.winner[done] < 4]       # draw or limit: 50%
        score[done] = seats[done, g.winner[done]]
    return score.mean(), 1.96 * score.std() / games ** 0.5


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("a"); ap.add_argument("b")
    ap.add_argument("--games", type=int, default=24000)
    ap.add_argument("--seed", type=int, default=1)
    o = ap.parse_args()
    torch.set_num_threads(2)
    w, e = duel(load(o.a), load(o.b), o.games, o.seed)
    print(f"{o.a} {100 * w:.1f}% ± {100 * e:.1f} against {o.b}   ({o.games} games, 2 seats each, 50% = equal)")
