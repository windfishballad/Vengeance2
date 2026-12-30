#!/bin/bash
# First judgment of small networks: speed, then Monte Carlo at equal time against the hand-made players.
#   nnue/judge.sh <threads> <net without .nnue>...
cd "$(dirname "$0")/.." || exit
T=$1; shift
PY=${PY:-python}; export OMP_NUM_THREADS=1
HAND="careful_tree careful_slopes brother_v4"
nets=(); for n in "$@"; do nets+=("@$n.nnue"); done
[ -n "$SKIP" ] || $PY nnue/speed.py --threads 8 --seconds 4 "${nets[@]}" $HAND
echo "== barriers"
rm -f runs/barriers.txt
for p in "${nets[@]}" $HAND; do $PY nnue/barriers.py "$p" --threads "$T" --seconds 45 2>/dev/null | tee -a runs/barriers.txt; done
