#!/bin/sh
# Roda todos os experimentos em sequência (PyPy). Retomável.
set -e
cd "$(dirname "$0")"
PY=${PY:-$(uv python find pypy3.11)}
W=${W:-10}
for e in pilot stability cparam budget sims headtohead vsrandom; do
  $PY experiments.py $e --workers $W
done
# branching reescreve results/branching.json inteiro: só roda se ainda não existe
if [ ! -f results/branching.json ]; then
  $PY experiments.py branching
fi
echo ALL_DONE
