"""Python access to data.cpp: the teacher's decisions as training batches. Recompiled when a source changes."""
import ctypes as C
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ai"))
FEATURES, KEYS, BUCKETS = 722, 30, 6


def load():
    so, sim = HERE / "libdata.so", HERE.parent / "sim"
    src = [HERE / "data.cpp", HERE.parent / "ai" / "games.cpp"] + [sim / f for f in ("engine.cpp", "arena.cpp", "heuristics.hpp", "win_chance.hpp", "luck.hpp", "nnue.hpp")]
    if not so.exists() or so.stat().st_mtime < max(f.stat().st_mtime for f in src):
        subprocess.run([sys.executable, "-m", "ziglang", "c++", "-std=c++17", "-O3", "-march=native",
                        "-fno-sanitize=undefined", "-shared", "-fPIC", str(src[0]), "-o", f"{so}.{os.getpid()}"], check=True)
        Path(f"{so}.{os.getpid()}").replace(so)
    lib = C.CDLL(str(so))
    p = C.c_void_p
    lib.d_look.argtypes = [p, C.c_int] + [p] * 6
    lib.d_batch.argtypes = [p, p, C.c_int] + [p] * 14
    lib.d_batch.restype = C.c_int64
    return lib


lib = load()
STATE = lib.d_sizes(1)
RECORD = np.dtype([("s", np.uint8, STATE), ("n", np.uint8), ("winner", np.uint8), ("play", np.uint8, 2), ("chance", np.uint16, (2, 4))], align=True)
assert RECORD.itemsize == lib.d_sizes(0)


class Shard:
    """A file of decisions: records, and the teacher's log-probabilities of their plays one after the other"""

    def __init__(self, path):
        self.rec = np.load(f"{path}.rec.npy", mmap_mode=None)
        self.logp = np.load(f"{path}.logp.npy")
        self.at = np.concatenate([[0], np.cumsum(self.rec["n"], dtype=np.int64)])

    def __len__(self):
        return len(self.rec)

    def batch(self, which):
        """dictionary of numpy arrays, see d_batch"""
        w = np.ascontiguousarray(which, np.int64)
        c, n = len(w), self.rec["n"][w].astype(np.int64)
        plays = int(n.sum())
        # a quarter has at most 32 + 4 + 9 inputs; a play changes at most a few squares, except for a godfather
        i1, s1 = np.empty(c * 200, np.int32), np.empty(c * 200, np.int8)
        i2, s2 = np.empty(plays * 200 + 4000, np.int32), np.empty(plays * 200 + 4000, np.int8)
        root, start = np.empty(4 * c, np.int64), np.empty(4 * plays, np.int64)
        parent, order, sets = np.empty(4 * plays, np.int32), np.empty(4 * plays, np.int32), np.empty(plays, np.int32)
        at, target, won = np.empty(c, np.int32), np.empty((c, 2, 4), np.float32), np.empty((c, 4), np.float32)
        a, b = C.c_int64(), C.c_int64()
        got = lib.d_batch(self.rec.ctypes.data, w.ctypes.data, c, *(x.ctypes.data for x in (i1, s1, root)), C.addressof(a),
                          *(x.ctypes.data for x in (i2, s2, start, parent, order, sets, at, target, won)), C.addressof(b))
        assert got == plays and a.value <= len(i1) and b.value <= len(i2)
        first = np.repeat(self.at[w] - np.concatenate([[0], np.cumsum(n)[:-1]]), n) + np.arange(plays)
        a, b = a.value, b.value
        return dict(index=np.concatenate([i1[:a], i2[:b]]), sign=np.concatenate([s1[:a], s2[:b]]),
                    start=np.concatenate([root, start + a]), parent=parent, order=order.reshape(-1, 4), sets=sets,
                    at=at, n=n, logp=self.logp[first], chosen=at[:, None] + self.rec["play"][w].astype(np.int32), target=target, won=won)
