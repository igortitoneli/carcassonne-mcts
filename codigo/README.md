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
| `tests/test_independent.py` | pontuação conferida por um recontador independente |
| `tests/test_star.py` | poda do Star2.5 = expectimax sem poda (d=2) |
| `requirements.txt` | versões das bibliotecas da análise |

## Como rodar

```sh
uv python install pypy3.11                       # motor e experimentos (≈5x mais rápido que CPython)
PY=$(uv python find pypy3.11)
for t in tests/test_*.py; do $PY "$t"; done
W=10 ./run_all.sh                                # todos os experimentos (≈ 83 h de CPU; ≈ 8–12 h com 10 processos)

uv venv .venv-analise && uv pip install --python .venv-analise -r requirements.txt
.venv-analise/bin/python analysis.py             # tabelas, figuras e results/summary.json
```

Um experimento isolado: `$PY experiments.py cparam --workers 10`.
Experimentos: `vsrandom`, `headtohead`, `budget`, `cparam`, `sims`, `stability`, `branching` e `pilot` (4 partidas de teste, não usadas no artigo). O `run_all.sh` roda todos; `branching` só roda se `results/branching.json` não existir, porque reescreve o arquivo inteiro.

## Decisões de implementação

- Orçamento do MCTS em **número de partidas simuladas por jogada** (iterações × `s`), não em tempo.
- O sorteio de peças é tratado com **nós de acaso explícitos** (um filho por tipo de peça sorteada).
- Recompensa: diferença de pontuações virtuais (Eq. 4 do artigo), sem normalização (`scale=1`).
- Star2.5 com sondagem `f=1` (o artigo usa 5). Sem limite de avaliações a poda é exata e `f` só muda o tempo
  (mesmo valor que o expectimax sem poda; ver `tests/test_star.py`); com o limite de 10⁶ avaliações usado em `d=3`, as avaliações
  da sondagem contam para o limite e `f` decide se a profundidade 3 termina, então nosso `d=3` não equivale ao do artigo.
  Com `f=1`, pela definição do artigo (§II-D), o agente é tecnicamente um Star2.
- Folhas do Star2.5 limitadas a `[L,U] = [-100, 100]`, o que mantém a poda exata.
- Star2.5 com `d=2` como adversário principal; `d=3` só com aprofundamento iterativo e limite de 10⁶ avaliações
  (`node_limit`), porque a busca completa em `d=3` foi inviável em Python.
- Peça sem posição legal é descartada (o artigo a devolve ao fundo da pilha).
- `s=1` simulação por expansão nos experimentos principais (o artigo usa `s=100`; o efeito de `s` é estudado no E5).

## Resultados principais

| Experimento | Resultado |
|---|---|
| MCTS × Star2.5 (d=2), 60 partidas | 46/12/2: 78% com empate = ½ (76,7% só vitórias), p < 10⁻⁵ — artigo, contra d=3: 85,0% (82,9% só vitórias) |
| MCTS-RAVE × Star2.5 (d=2), 60 partidas | 47/11/2: 80% com empate = ½ (78,3% só vitórias), p < 10⁻⁵ — artigo, contra d=3: 82,1% (81,4% só vitórias) |
| MCTS × MCTS-RAVE, 60 partidas | 31/29 (p = 0,90): inconclusivo (IC 39–64%) |
| Orçamento | 30 sim.: 0% · 300: 56% · 3000: 87% de vitórias contra Star2.5 |
| Constante C | C=3: 74% · C=300: 24% (Friedman p ≈ 1,6·10⁻⁵); entre C=0 e C=30 as diferenças não são significativas |
| s por expansão (3000 sim.) | s=1: 37/50 · s=100: 1/50 |
| Variabilidade | concordância da jogada entre sementes: 31% (100 sim.) → 82% (10 000 sim.) |

O adversário principal (Star2.5 com d=2) é mais raso que o do artigo (d=3), e o MCTS com 3000 simulações usa cerca
de 16× o tempo por jogada do Star2.5. Com tempo equivalente (300 simulações) o MCTS vence 56% (IC 42–69%), e contra
d≤3, 65% (IC 43–82%, n=20); nenhuma das duas diferenças é significativa.

Resumo numérico completo em `results/summary.json`.
