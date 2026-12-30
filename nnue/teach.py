"""The teacher plays against itself; every decision is kept with its play probabilities and winning chances.

  python nnue/teach.py runs/net-small-clean-8h.pt /mnt/wsl/ssd2/vengeance-nnue/games --shards 10
"""
import argparse
import sys
import time
from pathlib import Path

import numpy as np
import torch

from data import RECORD, STATE, lib
from games import OBS, Games
from match import load

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("teacher")
    ap.add_argument("out")
    ap.add_argument("--shards", type=int, default=10)
    ap.add_argument("--games", type=int, default=16384, help="side by side")
    ap.add_argument("--steps", type=int, default=600, help="decisions of each game in a shard")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--random", type=float, default=0.03, help="share of the plays drawn at random, for more varied positions")
    o = ap.parse_args()
    torch.manual_seed(o.seed)
    rng = np.random.default_rng(o.seed)
    net, N = load(o.teacher), o.games
    g = Games(N, o.seed, limit=3000, threads=o.threads)
    dev = "cuda"

    def chances(obs, who, over):
        """by seat, x 65535; a finished game has its result"""
        v = net.value(net.trunk(torch.as_tensor(obs).to(dev)))[0].exp().cpu().numpy()
        out = np.empty((N, 4), np.float32)
        np.put_along_axis(out, (who[:, None].astype(np.int64) + np.arange(4)) % 4, v, 1)
        done = over != 255
        out[done] = np.where(over[done, None] == 4, 0.25, over[done, None] == np.arange(4))
        return np.round(out * 65535).astype(np.uint16)

    # Spread over the games: at the start they would all be in the opening
    warm, start = 150, time.time()
    for shard in range(-1, o.shards):
        T = warm if shard < 0 else o.steps
        rec, logs, keep, ends = np.zeros((T, N), RECORD), [], np.zeros((T, N), bool), np.full((T, N), 255, np.uint8)
        for t in range(T):
            n = torch.as_tensor(g.n).to(dev)
            with torch.inference_mode(), torch.autocast(dev, torch.bfloat16):
                p = net.policy(net.trunk(torch.as_tensor(g.obs).to(dev)), torch.as_tensor(g.plays[:, :g.n.max()]).to(dev), n)
                a = torch.multinomial(p.exp(), 1)[:, 0]
                any_ = (torch.rand(N, device=dev) * n).long().clamp_max(n - 1)
                a = torch.where(torch.rand(N, device=dev) < o.random, any_, a).cpu().numpy().astype(np.int32)
                if shard >= 0:
                    r = rec[t]
                    other = ((a + rng.integers(1, np.maximum(g.n, 2))) % g.n).astype(np.int32)
                    wins, s = np.empty(N, np.uint8), np.empty((N, STATE), np.uint8)
                    for e, k in enumerate((a, other)):
                        obs, who, over = np.zeros((N, OBS), np.uint8), np.empty(N, np.uint8), np.empty(N, np.uint8)
                        lib.d_look(g.ptr, N, k.ctypes.data, s.ctypes.data, obs.ctypes.data, who.ctypes.data, over.ctypes.data, wins.ctypes.data)
                        r["chance"][:, e], r["play"][:, e] = chances(obs, who, over), k
                    r["s"], r["n"] = s, g.n
                    keep[t] = wins == 0         # a winning play is always chosen without the network
                    w = keep[t]
                    legal = torch.arange(p.shape[1], device=dev) < n[:, None]
                    logs.append(p[legal & torch.as_tensor(w).to(dev)[:, None]].half().cpu().numpy())
            g.step(a)
            ends[t] = np.where(g.over > 0, g.winner, 255)
        if shard < 0: continue
        w = np.full(N, 255, np.uint8)           # winners, from the end
        for t in range(T - 1, -1, -1):
            w = np.where(ends[t] != 255, ends[t], w)
            rec[t]["winner"] = w
        path = Path(o.out) / f"s{o.seed}-{shard:03d}"
        np.save(f"{path}.rec.npy", rec[keep])
        np.save(f"{path}.logp.npy", np.concatenate(logs))
        print(f"{path.name}: {keep.sum()} decisions, {rec['n'][keep].mean():.1f} plays each, {(rec['winner'] == 255).mean():.1%} without result, {time.time() - start:.0f} s", flush=True)
