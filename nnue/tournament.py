"""The tournament between six ways of using the two networks (nnue/two.py), about 2 s a move of work.

  python nnue/tournament.py run FOLDER --blocks 10 --together 3 --threads 24      goes on where it stopped; Ctrl-C at any time
  python nnue/tournament.py show FOLDER

Blocks of 360 games: the 15 groups of 4 players out of 6, in their 24 seat orders. In each game, POSITIONS decisions drawn at
random are kept, and all six give their chances for them after the game: whose chances predict the results best?
"""
import argparse, itertools, json, os, random, signal, subprocess, sys, time
from pathlib import Path

import numpy as np

POSITIONS, LIMIT, FLOOR = 3, 1500, 5e-4        # LIMIT: throws, then nobody wins. FLOOR: the smallest chance in the log loss
HERE = Path(__file__).resolve().parent


def seats(game, names):
    """the four players of game number `game`; the order inside a block is shuffled, the same for everybody"""
    block, i = divmod(game, 360)
    order = list(range(360)); random.Random(1000 + block).shuffle(order)
    group, turn = divmod(order[i], 24)
    four = list(itertools.combinations(names, 4))[group]
    return [four[k] for k in list(itertools.permutations(range(4)))[turn]]


def done(folder):
    out = {}
    for f in sorted(folder.glob("games-*.jsonl")):
        for line in open(f):
            try: g = json.loads(line)
            except ValueError: continue             # the end of a line lost in a stop
            out[g["game"]] = g
    return out


def play(E, veng, ways, game, seed):
    r, names = random.Random(seed), list(ways)
    who, order = seats(game, names), [0, 1, 2, 3]
    r.shuffle(order)
    import ctypes as C
    s = veng.State(); veng.lib.v_init(C.byref(s), (C.c_uint8 * 4)(*order))
    kept, seen, throws, spent, moves, start = [], 0, 0, dict.fromkeys(who, 0.0), dict.fromkeys(who, 0), time.time()
    keep = random.Random(seed + 1)
    while s.phase != veng.OVER and throws < LIMIT:
        if s.phase == veng.SHOT: veng.lib.v_shoot(C.byref(s), r.randrange(14), None); continue
        a, b = r.randint(1, 6), r.randint(1, 6)
        veng.lib.v_dice(C.byref(s), *((max(a, b), min(a, b)) if s.phase == veng.THROW2 else (a, 0))); throws += 1
        plays = veng.legal_plays(s)
        k = 0
        if len(plays) > 1:
            seen += 1                                # each decision of the game has the same chance to be kept
            if len(kept) < POSITIONS: kept.append((seen, bytes(s)))
            elif (j := keep.randrange(seen)) < POSITIONS: kept[j] = (seen, bytes(s))
            name, t = who[s.player], time.time()
            k = E.choose(ways[name], s, r.getrandbits(62), playing=True)[0]
            spent[name] += time.time() - t; moves[name] += 1
        s = plays[k].result.copy()
    winner = int(s.winner) if s.phase == veng.OVER else 4
    judged = [dict(decision=n, state=q.hex(), chances={name: [round(float(x), 5) for x in E.choose(way, veng.State.from_buffer_copy(q), r.getrandbits(62))[1]] for name, way in ways.items()}) for n, q in kept]
    return dict(game=game, seats=who, winner=winner, throws=throws, decisions=seen, seconds=round(time.time() - start, 1), spent={k: round(v, 2) for k, v in spent.items()}, moves=moves, positions=judged)


def worker(o):
    sys.path.insert(0, str(HERE))
    import two, veng
    folder = Path(o.folder)
    ways = json.loads((folder / "ways.json").read_text())
    E = two.Engine(o.threads, compiled=True)
    todo = [g for g in range(360 * o.blocks) if g not in done(folder)]
    f = open(folder / f"games-{o.worker}.jsonl", "a")
    if f.tell(): f.write("\n")
    # Each worker takes the next game nobody has taken; the marks are erased at each start
    for g in todo:
        try: os.close(os.open(folder / "taken" / str(g), os.O_CREAT | os.O_EXCL))
        except FileExistsError: continue
        x = play(E, veng, ways, g, 7_000_000 + g)
        f.write(json.dumps(x) + "\n"); f.flush(); os.fsync(f.fileno())
        print(f"{time.strftime('%m-%d %H:%M')} game {g}: {x['throws']} throws, {x['seconds']:.0f} s", flush=True)


def run(o):
    folder = Path(o.folder); (folder / "taken").mkdir(parents=True, exist_ok=True)
    if not (folder / "ways.json").exists():
        sys.path.insert(0, str(HERE)); import two
        (folder / "ways.json").write_text(json.dumps(two.WAYS, indent=1))
    for t in (folder / "taken").iterdir(): t.unlink()
    env = dict(os.environ, OMP_NUM_THREADS="1")
    ps = [subprocess.Popen([sys.executable, __file__, "worker", o.folder, "--worker", str(i), "--blocks", str(o.blocks), "--threads", str(max(1, o.threads // o.together))],
                           env=env, stdout=open(folder / f"log-{i}.txt", "a"), stderr=subprocess.STDOUT) for i in range(o.together)]
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(1))
    try:
        for p in ps: p.wait()
    finally:
        for p in ps: p.terminate()
    show(o)


def show(o):
    G = [g for g in done(Path(o.folder)).values()]
    names = list(json.loads((Path(o.folder) / "ways.json").read_text()))
    if not G: return print("no game yet")
    print(f"{len(G)} games, {np.mean([g['throws'] for g in G]):.0f} throws and {np.mean([g['decisions'] for g in G]):.0f} decisions each; {sum(g['winner'] == 4 for g in G)} without winner")
    print(f"{'':24}{'wins (25 % = equal)':>22}{'log loss':>12}{'against the first one':>26}{'s a move':>10}")
    loss = {n: [] for n in names}                   # average over the positions of a game: the game is the independent unit
    for g in G:
        if g["winner"] < 4 and g["positions"]:
            for n in names: loss[n].append(np.mean([-np.log(max(FLOOR, q["chances"][n][g["winner"]])) for q in g["positions"]]))
    for n in names:
        x = np.array([0.25 if g["winner"] == 4 else g["seats"][g["winner"]] == n for g in G if n in g["seats"]], float)
        l, d = np.array(loss[n]), np.array(loss[n]) - np.array(loss[names[0]])
        m = sum(g["moves"].get(n, 0) for g in G)
        print(f"{n:24}{100 * x.mean():14.1f} ± {196 * x.std() / len(x)**0.5:4.1f}{l.mean():13.4f}{d.mean():+16.4f} ± {1.96 * d.std() / len(d)**0.5:.4f}{sum(g['spent'].get(n, 0) for g in G) / max(1, m):10.2f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("run", "show", "worker")); ap.add_argument("folder")
    ap.add_argument("--blocks", type=int, default=10); ap.add_argument("--together", type=int, default=3); ap.add_argument("--threads", type=int, default=24); ap.add_argument("--worker", type=int, default=0)
    o = ap.parse_args()
    dict(run=run, show=show, worker=worker)[o.what](o)
