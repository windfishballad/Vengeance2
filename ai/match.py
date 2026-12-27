"""One network player against three copies of a heuristic, in all seats (25% = equal strength).

  python ai/match.py runs/ppo-.../last.pt naive2 careful_slopes --games 4000
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from games import HEURISTICS, NET, Games
from net import Net


def match(net, opponent, games=2048, seed=1, limit=3000, sample=False, threads=4):
    """Share of wins, 95% margin, games stopped at the limit (counted as 25%), throws per game"""
    seats = np.full((games, 4), HEURISTICS.index(opponent), np.uint8)
    me = np.arange(games) % 4
    seats[np.arange(games), me] = NET
    g = Games(games, seed, seats, limit=limit, games=1, threads=threads)
    device = next(net.parameters()).device
    score, length, stopped = np.zeros(games), np.zeros(games), 0
    while (live := np.flatnonzero(g.n)).size:
        t = lambda x: torch.as_tensor(x[live]).to(device)
        n = t(g.n)
        with torch.inference_mode(), torch.autocast(device.type, torch.bfloat16):
            p = net.policy(net.trunk(t(g.obs)), t(g.plays), n)
        a = torch.multinomial(p.exp(), 1)[:, 0] if sample else p.argmax(-1)
        action = np.full(games, -1, np.int32)
        action[live] = a.cpu().numpy()
        g.step(action)
        for i in live[g.over[live] > 0]:
            score[i] = 0.25 if g.winner[i] == 4 else g.winner[i] == me[i]
            stopped += g.over[i] == 2
            length[i] = g.length[i]
    return score.mean(), 1.96 * score.std() / games ** 0.5, stopped, length.mean()


def load(path, device="cuda"):
    c = torch.load(path, map_location=device, weights_only=True)
    net = Net(**c["config"]).to(device)
    net.load_state_dict(c["net"])
    return net.eval()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("net")
    ap.add_argument("opponents", nargs="+")
    ap.add_argument("--games", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--sample", action="store_true", help="play at random following the policy, not its favourite")
    o = ap.parse_args()
    net = load(o.net)
    for h in o.opponents:
        w, e, s, l = match(net, h, o.games, o.seed, sample=o.sample)
        print(f"1 network against 3 {h:16} {100 * w:5.1f}% ± {100 * e:.1f}   {l:.0f} throws each, {s} stopped", flush=True)
