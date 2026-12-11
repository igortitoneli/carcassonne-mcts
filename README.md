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
- Star2.5 com `d=2` como adversário principal; `d=3` só com aprofundamento iterativo e limite de 10⁶ avaliações
  (`node_limit`), porque a busca completa em `d=3` foi inviável em Python.
- Peça sem posição legal é descartada (o artigo a devolve ao fundo da pilha).

## Resultados principais

| Experimento | Resultado |
|---|---|
| MCTS × Star2.5 (d=2), 60 partidas | 46/12/2 (78%), p < 10⁻⁵ — artigo: 82,9% |
| MCTS-RAVE × Star2.5 (d=2), 60 partidas | 47/11/2 (80%), p < 10⁻⁵ — artigo: 81,4% |
| MCTS × MCTS-RAVE, 60 partidas | 31/29 (p = 0,90): empate |
| Orçamento | 30 sim.: 0% · 300: 56% · 3000: 87% de vitórias contra Star2.5 |
| Constante C | C=3: 74% · C=300: 24% (Kruskal-Wallis p ≈ 9·10⁻⁶) |
| s por expansão (3000 sim.) | s=1: 37/50 · s=100: 1/50 |
| Variabilidade | concordância da jogada entre sementes: 31% (100 sim.) → 82% (10 000 sim.) |

Resumo numérico completo em `results/summary.json`.
