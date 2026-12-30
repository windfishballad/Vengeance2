"""C++ against PyTorch:  python nnue/check.py runs/q64 /mnt/wsl/ssd2/vengeance-nnue/games/s1-010
1. the scores of nnue.hpp and those of PyTorch in whole numbers must be the same to the last bit;
2. quarters which follow a game must be the same as quarters calculated from nothing (random plays)."""
import ctypes as C
import sys
from pathlib import Path

import numpy as np
import torch

from data import Shard
from small import Small
from learn import to_gpu

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sim"))
import arena

lib, names = arena.load()
lib.a_nnue_check.restype = C.c_int64
lib.a_nnue_check.argtypes = [C.c_int, C.c_uint64, C.c_int]
c = torch.load(sys.argv[1] + ".pt", weights_only=True)
net = Small(**c["config"]).cuda()
net.load_state_dict(c["net"])
assert lib.a_nnue(0, (sys.argv[1] + ".nnue").encode(), 0)
shard = Shard(sys.argv[2])
which = np.sort(np.random.default_rng(1).permutation(len(shard))[:3000])
b = to_gpu(shard.batch(which))
whole, real = net.forward_whole(b).cpu().numpy(), net(b).detach().cpu().numpy()
out, got = (C.c_int32 * 5)(), []
size, result = lib.v_sizes(1), lib.v_sizes(1) - lib.v_sizes(0)
for w in which:
    s = shard.rec["s"][w].copy()
    plays = np.zeros((256, size), np.uint8)
    n = lib.v_plays(s.ctypes.data_as(C.c_void_p), plays.ctypes.data_as(C.c_void_p))
    for i in range(n):
        lib.a_nnue_outputs(0, C.c_void_p(plays.ctypes.data + i * size + result), int(s[-7]), out)
        got.append(list(out))
got = np.array(got)
print(f"{len(got)} plays: {'the same' if (got == whole).all() else 'DIFFERENT'} in C++ and PyTorch; rounding changes a score by {np.abs(whole / 8128 - real)[:, 0].mean():.4f} on average")
n = lib.a_nnue_check(0, 5, 300)
print(f"followed against from nothing: {'DIFFERENT' if n < 0 else f'the same for {n} plays'}")
