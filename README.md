# Carcassonne + MCTS — reimplementação (DCC014, Grupo 6)

Reimplementação de Ameneyro, Galván e Kuri-Morales, *Playing Carcassonne with Monte Carlo
Tree Search* (IEEE SSCI 2020), usada no artigo em `../artigo`.

## Estrutura

| Arquivo | Conteúdo |
|---|---|
| `carcassonne/tiles.py` | as 72 peças do jogo base (A–X), rotações e conexões |
| `carcassonne/game.py` | motor: colocação, union-find das características, pontuação, pontuação virtual, política aleatória |
| `carcassonne/agents.py` | Aleatório, Guloso, Star2.5 (*-minimax com sondagem), MCTS (UCT) e MCTS-RAVE |
| `carcassonne/match.py` | partida entre dois agentes com sequência de peças fixa |
| `experiments.py` | experimentos E1–E6 (saída em `results/*.jsonl`, retomável) |
| `analysis.py` | estatística, tabelas (`../artigo/tabs`) e figuras (`../artigo/figs`) |
| `tests/test_rules.py` | testes de regras e de invariantes |

## Como rodar

```sh
uv python install pypy3.11                       # motor e experimentos (≈5x mais rápido que CPython)
PY=$(uv python find pypy3.11)
$PY tests/test_rules.py
W=10 ./run_all.sh                                # todos os experimentos (várias horas)

uv venv .venv-analise && uv pip install --python .venv-analise numpy scipy matplotlib
.venv-analise/bin/python analysis.py             # tabelas, figuras e results/summary.json
```

Um experimento isolado: `$PY experiments.py cparam --workers 10`.
Experimentos: `vsrandom`, `headtohead`, `budget`, `cparam`, `sims`, `stability`, `branching`.

## Decisões de implementação

- Orçamento do MCTS em **número de partidas simuladas por jogada** (iterações × `s`), não em tempo.
- O sorteio de peças é tratado com **nós de acaso explícitos** (um filho por tipo de peça sorteada).
- Recompensa: diferença de pontuações virtuais (Eq. 4 do artigo), sem normalização (`scale=1`).
- Star2.5 com sondagem `f=1` (o artigo usa 5; a poda é exata, então só o tempo muda).
- Peça sem posição legal é descartada (o artigo a devolve ao fundo da pilha).
