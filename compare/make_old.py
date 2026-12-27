"""Builds a repaired copy of the old rules (old-code/ itself is never changed)."""
import subprocess, sys, sysconfig
from pathlib import Path

root = Path(__file__).parents[1]
out = root / "compare" / "build"
out.mkdir(exist_ok=True)
src = (root / "old-code/gameLogic.pyx").read_text()
FIXES = [
    # name, old, new, number of occurrences
    ("remove() shifted too far and wrote outside the list",
     "    for j in range(n-1):\n", "    for j in range(n-i-1):\n", 1),
    ("killGodftaher1 typo", "killGodftaher1", "killGodfather1", 1),
    ("lone godfather shot on second square: square still counted him",
     "                if(b.squares[s2][b.occupant[s2]]==1):\n                    killGodfather(b,b.occupant[s2])\n",
     "                if(b.squares[s2][b.occupant[s2]]==1):\n                    killGodfather(b,b.occupant[s2])\n                    b.occupant[s2]=4\n", 1),
    ("captive godfather shot on second square: square still counted him",
     "                if b.squares[s2][b.hostage[s2]]&8:\n                    killGodfather(b,b.hostage[s2])\n",
     "                if b.squares[s2][b.hostage[s2]]&8:\n                    killGodfather(b,b.hostage[s2])\n                    b.hostage[s2]=4\n", 1),
    ("the same two on the first square",
     "    if not (killGodfather1&4):\n        killGodfather(b,killGodfather1)",
     "    if not (killGodfather1&4):\n        if b.hostage[s]==killGodfather1:\n            b.hostage[s]=4\n"
     "        if b.occupant[s]==killGodfather1 and b.squares[s][killGodfather1]==1:\n            b.occupant[s]=4\n"
     "        killGodfather(b,killGodfather1)", 1),
    ("danger square: a man of the shooter holding a hostage was forgotten (first square)",
     "                b.squares[s][b.hostage[s]]=0\n                b.occupant[s]=4\n",
     "                b.squares[s][b.hostage[s]]=0\n                if b.occupant[s]!=player:\n                    b.occupant[s]=4\n", 1),
    ("the same on the second square",
     "                b.squares[s2][b.hostage[s2]]=0\n                b.occupant[s2]=4\n",
     "                b.squares[s2][b.hostage[s2]]=0\n                if b.occupant[s2]!=player:\n                    b.occupant[s2]=4\n", 1),
]
only = sys.argv[1:]          # "none": build without the fixes, to see what they change
for name, a, b, k in FIXES:
    assert src.count(a) == k, (name, src.count(a))
    if only != ["none"]:
        src = src.replace(a, b)
mod = "old_raw" if only == ["none"] else "old_fixed"
src += '''

cdef void load(BoardState *b, int[:, ::1] sq, int player, int shots) noexcept:
    cdef unsigned int order[4]
    cdef int i, p
    memset(b, 0, sizeof(BoardState))
    for i in range(4):
        order[i] = (i + 1) % 4
    newGame(b, order, player)
    for i in range(29):
        for p in range(4):
            b.squares[i][p] = sq[i, p]
    buildInfoFromSquares(b)
    b.shootToShoot = shots

cdef bytes save(BoardState *b):
    cdef int i, p
    return bytes([b.squares[i][p] & 255 for i in range(29) for p in range(4)]
                 + [b.nSoldiers[p] & 255 for p in range(4)] + [b.shootToShoot & 255, b.playerToPlay & 255])

def plays(int[:, ::1] sq, int player, int d0, int d1, bint dumb=True):
    """Set of (position, wins) after each listed play; d1=0 for a single die."""
    cdef BoardState b, c
    cdef unsigned int moves[4096][2]
    cdef unsigned int dice[2]
    cdef unsigned int n, i, k, m, o, t
    cdef bint won
    load(&b, sq, player, 0)
    dice[0] = d0; dice[1] = d1
    if dumb: n = legalMoveListDumb(&b, moves, dice, 2 if d1 else 1, player)
    else: n = legalMoveList(&b, moves, dice, 2 if d1 else 1, player)
    res = {}
    for i in range(n):
        c = b
        won = False
        for k in range(2):
            m = moves[i][k]
            if m == 0: break
            o = (m >> 1) & 31
            if (m & 1) and o and customMod(o + (m >> 6)) == b.baseLocation[player]:
                won = True
                break
            applyMove(&c, player, m)
        res[b"WIN" if won else save(&c)] = [(moves[i][k] & 1, (moves[i][k] >> 1) & 31, moves[i][k] >> 6) for k in range(2)]
    return res

def shot(int[:, ::1] sq, int player, int wheel):
    cdef BoardState b, c
    load(&b, sq, player, 0)
    resolveShoot(&b, player, wheel + 1)
    # The old checkConsistency compares with base locations it never sets: start from a copy.
    c = b
    buildInfoFromSquares(&c)
    return save(&b), isSame(&b, &c)
'''
(out / f"{mod}.pyx").write_text(src)
(out / f"{mod}.pxd").write_text((root / "old-code/gameLogic.pxd").read_text())
py = [sys.executable, "-m"]
subprocess.run(py + ["cython", "-3", "-X", "legacy_implicit_noexcept=True", f"{mod}.pyx"], cwd=out, check=True)
inc = next(Path.home().glob(".local/share/uv/python/cpython-3.12*/include/python3.12"))
subprocess.run(py + ["ziglang", "cc", "-O1", "-w", "-fno-sanitize=undefined", "-shared", "-fPIC", f"-I{inc}",
                     "-I" + __import__("numpy").get_include(),
                     f"{mod}.c", "-o", mod + sysconfig.get_config_var("EXT_SUFFIX")], cwd=out, check=True)
print("built", mod)
