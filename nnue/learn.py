"""Trains a small network on the teacher's games.

  python nnue/learn.py /mnt/wsl/ssd2/vengeance-nnue/games/s1-*.rec.npy --out runs/a --nets 64x16 32x16 --epochs 2
Nets: numbers per quarter x next layer, + "s" for the same table wherever the godfather is. They all learn from the same
batches. The last file is kept for the test. Writes <out>-<net>.pt and .nnue (whole numbers, for sim/arena.py: @file.nnue).
"""
import argparse
import json
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import torch

from data import Shard
from small import Small, loss


def to_gpu(b):
    return {k: torch.from_numpy(v).pin_memory().to("cuda", non_blocking=True) for k, v in b.items()}


def batches(paths, size, epochs, threads, rng):
    """Two files at a time, mixed; prepared by other threads"""
    q, stop = queue.Queue(12), object()

    def work():
        with ThreadPoolExecutor(threads) as pool:
            for _ in range(epochs):
                order = rng.permutation(len(paths))
                for i in range(0, len(order), 2):
                    shards = [Shard(paths[j]) for j in order[i:i + 2]]
                    lots = [(s, w) for s in shards for w in np.array_split(rng.permutation(len(s)), len(s) // size)]
                    rng.shuffle(lots)
                    waiting = []
                    for s, w in lots:
                        waiting.append(pool.submit(s.batch, np.sort(w)))
                        if len(waiting) > 2 * threads: q.put(waiting.pop(0).result())
                    for x in waiting: q.put(x.result())
        q.put(stop)
    threading.Thread(target=work, daemon=True).start()
    while (b := q.get()) is not stop:
        yield b


def test(net, shard, size=8192, n=12, whole=False):
    sums = {}
    with torch.no_grad():
        for i in range(n):
            b = to_gpu(shard.batch(np.arange(i, len(shard), len(shard) // size)[:size]))
            out = net.forward_whole(b) / (127 * 64) if whole else net(b)
            for k, v in loss(out.float(), b)[1].items(): sums[k] = sums.get(k, 0) + v.item() / n
    return sums


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--nets", nargs="+", default=["64x16"])
    ap.add_argument("--epochs", type=int, default=1)
    ap.add_argument("--batch", type=int, default=8192)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--threads", type=int, default=3)
    ap.add_argument("--rounded", metavar="FROM", help="continue the nets FROM-<net>.pt, now with the rounding of nnue.hpp (use --lr 3e-4 --epochs 1)")
    ap.add_argument("--seed", type=int, default=1)
    o = ap.parse_args()
    paths = sorted(f.removesuffix(".rec.npy") for f in o.files)
    held = Shard(paths[-1])
    train = paths[:-1] or paths
    total = o.epochs * sum(len(np.load(f"{p}.rec.npy", mmap_mode="r")) // o.batch for p in train)
    nets = {}
    for name in o.nets:
        torch.manual_seed(o.seed)
        net = Small(*map(int, name.rstrip("s").split("x")), not name.endswith("s")).cuda()
        if o.rounded:
            net.load_state_dict(torch.load(f"{o.rounded}-{name}.pt", weights_only=True)["net"])
            net.exact = True
        opt = torch.optim.Adam([p for p in net.parameters() if p.requires_grad], lr=o.lr, betas=(0.9, 0.99), eps=1e-10, fused=True)
        plan = torch.optim.lr_scheduler.LambdaLR(opt, lambda i: min(1, (i + 1) / 200) * (0.01 + 0.99 * 0.5 * (1 + np.cos(np.pi * min(1, i / total)))))
        nets[name] = net, opt, plan
    print(f"{total} steps of {o.batch} decisions, {', '.join(nets)}", flush=True)
    start, log = time.time(), open(f"{o.out}.jsonl", "w")

    def save():
        for name, (net, _, _) in nets.items():
            torch.save(dict(net=net.state_dict(), config=net.config), f"{o.out}-{name}.pt")
            net.write(f"{o.out}-{name}.nnue")
    for i, b in enumerate(batches(train, o.batch, o.epochs, o.threads, np.random.default_rng(o.seed)), 1):
        b = to_gpu(b)
        for net, opt, plan in nets.values():
            l, _ = loss(net(b), b)
            opt.zero_grad()
            l.backward()
            opt.step()
            plan.step()
            net.limit()
        if i % 2000 == 0 or i == total:
            save()
            for name, (net, _, _) in nets.items():
                r = dict(step=i, seconds=round(time.time() - start), net=name, **{k: round(v, 5) for k, v in test(net, held, n=3 if i < total else 12).items()})
                print(r, flush=True)
                log.write(json.dumps(r) + "\n"); log.flush()
    for name, (net, _, _) in nets.items():
        r = test(net, held, whole=True)
        print(name, "in whole numbers:", {k: round(v, 5) for k, v in r.items()}, "largest sum", net.largest, "of 32767", flush=True)
