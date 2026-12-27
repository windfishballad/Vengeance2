"""SPSA: tunes all the weights of `weighted` (heuristics.hpp) together.

  python sim/spsa.py --minutes 15 --threads 12

Each step moves every weight up or down at random, plays the two opposite versions with the
same dice against the same opponents, and moves the weights towards the better one. It works
on a snapshot of the code in runs/spsa-<date>/, where it also writes log.txt and best.json.
"""
import argparse, ctypes as C, json, os, random, re, shutil, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
ap = argparse.ArgumentParser()
ap.add_argument("--minutes", type=float, default=15)
ap.add_argument("--threads", type=int, default=12)
ap.add_argument("--games", type=int, default=3000, help="per version and opponent in one step")
ap.add_argument("--opponents", default="naive2,careful6,runner")
ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--gain", type=float, default=8)
ap.add_argument("--dynamic", choices=["slopes", "all"], help="tune `dynamic`: only the slopes of the "
                "careful_tuned weights, or everything with the new terms")
ap.add_argument("--mixed", choices=["all", "tree"], help="tune `mixed`: careful_slopes and the indicators of the "
                "human_tree family (all), or only what these players look at, without slopes (tree)")
ap.add_argument("--start", help="best.json of an earlier dynamic run to start from")
o = ap.parse_args()

run = HERE.parent / "runs" / (time.strftime("spsa-%Y%m%d-%H%M%S") + (f"-{o.mixed}" if o.mixed else ""))
run.mkdir(parents=True)
for f in ("engine.cpp", "arena.cpp", "arena.py", "heuristics.hpp", "win_chance.hpp", "luck.hpp"):
    shutil.copy(HERE / f, run)
src = (run / "heuristics.hpp").read_text()
listed = lambda enum, end: re.search(r"enum " + enum + r" \{(.*?)" + end, src, re.S)[1].replace("\n", "").replace(" ", "").strip(",").split(",")
table = lambda name: [float(x) for x in re.sub(r"/\*.*?\*/", "", re.search(name + r"\[N_WEIGHTS\] = \{(.*?)\}", src, re.S)[1]).split(",")]
names, start = listed("Weight", "N_WEIGHTS"), table("CAREFUL6")
if o.dynamic:
    more = [n.split("=")[0] for n in listed("MoreWeights", "N_ALL")]
    start = table("CAREFUL_TUNED") + [0.0] * len(more)
    names += more
    start, names = start + [0.0] * len(start), names + [n + "_slope" for n in names]
    if o.start:
        saved = json.loads(Path(o.start).read_text())["weights"]
        start = [saved[n] for n in names]
if o.mixed:
    more = [n.split("=")[0] for n in listed("MoreWeights", "N_ALL")]
    tree = [n.split("=")[0] for n in listed("TreeWeights", "N_MIX")]
    names, old = names + more + tree, len(names) + len(more)
    slopes = [float(x) for x in re.sub(r"//.*", "", re.search(r"CAREFUL_SLOPES\[2 \* N_ALL\] = \{(.*?)\}", src, re.S)[1]).split(",")]
    assert len(slopes) == 2 * old
    zero = [0.0] * len(tree)
    start = slopes[:old] + zero + slopes[old:] + zero
    if o.mixed == "tree":                   # by hand, about the order of the tree
        hand = dict(W_SAFE=20, W_DANGER=15, W_COMPANY=120, W_CATCH=.6, W_SAFE_ALONE=.5, W_SOLDIER=12, W_KILL_GF=60, W_KILL_SOLDIER=40, W_SHOT=5,
                    W_EXPECTED=5, W_ZONE=40, W_WAIT=60, W_KILLABLE=60, W_FOLLOWER=20, W_TWO=6, W_RECOVERY=6, W_WAY_SAFE=3, W_WAY_DANGER=21,
                    W_MEN_HELD=4, W_GFS_HELD=6, W_DANGEROUS=100, W_OPEN=2)
        start = [float(hand.get(n, 0)) for n in names] + [0.0] * len(names)
    names = names + [n + "_slope" for n in names]
    if o.start:
        saved = json.loads(Path(o.start).read_text())["weights"]
        start = [saved[n] for n in names]
assert len(names) == len(start)
FUNCTION, SIZE = ("dynamic", "2 * N_ALL") if o.dynamic else ("mixed", "2 * N_MIX") if o.mixed else ("weighted", "N_WEIGHTS")
src = src.replace("const Heuristic HEURISTICS[] = {", """double TUNE[2][SIZE];
double tune_a(const View& v) { return FUNCTION(v, TUNE[0]); }
double tune_b(const View& v) { return FUNCTION(v, TUNE[1]); }
extern "C" void a_tune(int i, const double* w) { for (int k = 0; k < SIZE; k++) TUNE[i][k] = w[k]; }

const Heuristic HEURISTICS[] = {
    {"tune_a", tune_a},
    {"tune_b", tune_b},""".replace("SIZE", SIZE).replace("FUNCTION", FUNCTION))
(run / "heuristics.hpp").write_text(src)
sys.path.insert(0, str(run))
import arena
lib, heur = arena.load()
A, B = arena.parse("tune_a", heur), arena.parse("tune_b", heur)
opponents = [arena.parse(n, heur) for n in o.opponents.split(",")]
log = open(run / "log.txt", "w", buffering=1)


def say(*a):
    print(*a, flush=True)
    print(*a, file=log)


# One unit of u is 15% of the weight (at least a small amount). Shares stay below 1, because
# company must stay better than being catchable; other weights keep their sign.
SHARES, NEW = ("W_CATCH", "W_SAFE_ALONE"), {"W_WALL": 25, "W_MY_PATH": 8, "W_ISOLATE": 25, "W_AMBUSH": 20,
                                             "W_EXPECTED": 2, "W_ZONE": 15, "W_WAIT": 15, "W_KILLABLE": 20, "W_FOLLOWER": 8, "W_TWO": 4,
                                             "W_RECOVERY": 5, "W_WAY_SAFE": 3, "W_WAY_DANGER": 4, "W_MEN_HELD": 4, "W_GFS_HELD": 8,
                                             "W_DANGEROUS": 20, "W_OPEN": 1.5}
base = dict(zip(names, start))


def size(n):
    b = n.removesuffix("_slope")
    if b in NEW: return NEW[b]
    return 0.08 if b in SHARES + ("W_SETUP",) else max(1.5, .15 * base[b])


unit = [size(n) for n in names]
if o.dynamic == "slopes":                   # the others stay fixed
    unit = [s if n.endswith("_slope") and n.removesuffix("_slope") not in NEW else 0.0 for n, s in zip(names, unit)]
if o.mixed:                                 # the four terms of careful_dynamic stay out: they brought nothing
    out = {n.split("=")[0] for n in listed("MoreWeights", "N_ALL")}
    keep = (lambda n: n.removesuffix("_slope") not in out) if o.mixed == "all" else (lambda n: n in hand)
    unit = [s if keep(n) else 0.0 for n, s in zip(names, unit)]
free = [n.endswith("_slope") or n in NEW for n in names]  # may be negative
low = [-1e9 if f else 0.0 for f in free]
top = [.99 if n in SHARES else 1e9 for n in names]
weights = lambda u: [min(t, max(l, w + s * x)) for w, s, x, l, t in zip(start, unit, u, low, top)]


def put(i, w):
    lib.a_tune(i, (C.c_double * len(w))(*w))


def group(a):
    player, opp, seed = a
    won, thr = C.c_double(), C.c_int64()
    lib.a_match(player, opp, 2, seed, 5000, 1000, C.byref(won), C.byref(thr))
    return won.value / 6


def compare(ex, seed, n):
    """Mean over the opponents of (win rate of a - win rate of b), two against two, same dice."""
    jobs = [(p, q, seed + g) for q in opponents for g in range(n) for p in (A, B)]
    r = list(ex.map(group, jobs, chunksize=16))
    d = [r[i] - r[i + 1] for i in range(0, len(r), 2)]
    m = sum(d) / len(d)
    return m, 1.96 * (sum((x - m) ** 2 for x in d) / len(d) / (len(d) - 1)) ** .5


rng = random.Random(o.seed)
u, avg, n_avg, k, t0, last = [0.0] * len(start), [0.0] * len(start), 0, 0, time.time(), 0
say("weights", len(start), "opponents", o.opponents, "run", run)
with ThreadPoolExecutor(o.threads) as ex:
    end = t0 + 60 * o.minutes
    while time.time() < end:
        k += 1
        frac = (time.time() - t0) / (60 * o.minutes)
        c, a = 1.5 * (1 - .5 * frac), o.gain * (1 - .85 * frac)
        delta = [rng.choice((-1, 1)) for _ in u]
        put(0, weights([x + c * d for x, d in zip(u, delta)]))
        put(1, weights([x - c * d for x, d in zip(u, delta)]))
        diff, _ = compare(ex, 10**9 * o.seed + k * 100_000, o.games // 6)
        # Kept where the limits of the weights allow, so that u doesn't drift away beyond them.
        u = [min((t - w) / s, max((l - w) / s, x + a * diff / (2 * c) * d)) if s else 0.0
             for x, d, w, s, l, t in zip(u, delta, start, unit, low, top)]
        if frac > .6:                       # the answer: the average of the last 40%
            n_avg += 1
            avg = [m + (x - m) / n_avg for m, x in zip(avg, u)]
        if time.time() - last > 60:
            last = time.time()
            put(0, weights(u)); put(1, start)
            m, e = compare(ex, 7 * 10**12, 1500)
            say(f"{(last - t0) / 60:5.1f} min, step {k}: {100 * m:+.2f} ± {100 * e:.2f} points over the start")
            (run / "best.json").write_text(json.dumps(dict(step=k, weights=dict(zip(names, weights(u)))), indent=1))
    final = weights(avg if n_avg else u)
    put(0, final); put(1, start)
    m, e = compare(ex, 9 * 10**12, 10000)
    say(f"END, step {k}, on new dice: {100 * m:+.2f} ± {100 * e:.2f} points over the start")
for n, w, f in zip(names, start, final):
    say(f"  {n:16} {w:8.2f} -> {f:8.2f}")
(run / "best.json").write_text(json.dumps(dict(step=k, final=True, weights=dict(zip(names, final))), indent=1))
