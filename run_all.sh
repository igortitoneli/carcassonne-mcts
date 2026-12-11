#!/bin/sh
# Roda todos os experimentos em sequência (PyPy). Retomável.
set -e
cd "$(dirname "$0")"
PY=${PY:-$(uv python find pypy3.11)}
W=${W:-10}
for e in stability cparam budget sims headtohead vsrandom; do
  $PY experiments.py $e --workers $W
done
echo ALL_DONE
