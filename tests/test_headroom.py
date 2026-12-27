"""Monte Carlo with the network (ai/headroom.py): every game is counted once, for the right play."""
import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).parents[1] / "ai"))
import headroom as H
from net import Net

torch.set_num_threads(4)


def test_all_games_are_counted(monkeypatch):
    torch.manual_seed(1)
    net = Net(d=16, layers=1, heads=2).eval()
    store, who, n, value, top, prob = H.decisions(net, 12, 1, every=5, threads=2)
    assert (n > 1).all() and (top < n[:, None])[np.arange(3) < n[:, None]].all()
    assert (np.diff(prob) <= 0).all()
    seen, score = [], H.score
    monkeypatch.setattr(H, "score", lambda g, job, done, *a: (seen.extend(job[done]), score(g, job, done, *a))[1])
    wins, _ = H.simulate(net, store, who, n, top, 8, 1000, slots=100, threads=2, limit=100)
    legal = np.arange(3) < n[:, None]
    assert sorted(seen) == [j for j in range(12 * 48) if legal[j // 48, j // 16 % 3]]
    assert wins.shape == (12, 3, 2) and (wins[~legal] == 0).all() and (wins <= 8).all()
    # Same luck, same games: whatever the number of slots
    again, _ = H.simulate(net, store, who, n, top, 8, 1000, slots=333, threads=1, limit=100)
    assert np.abs(again - wins).sum() < 0.03 * legal.sum() * 16
    # Out of time: whole decisions only
    few, _ = H.simulate(net, store, who, n, top, 8, 0, slots=100, threads=2, limit=100)
    assert 0 < len(few) < 12 and np.abs(few - wins[:len(few)]).sum() < 0.05 * legal.sum() * 16
