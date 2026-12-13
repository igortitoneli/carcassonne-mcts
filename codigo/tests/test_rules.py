"""Testes de regras do motor (rodar: pypy3 -m pytest ou python tests/test_rules.py)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from carcassonne.game import Game
from carcassonne.tiles import ORIENTS, TILE_IDS


def oi_of(letter, rot):
    for i, o in enumerate(ORIENTS[TILE_IDS[letter]]):
        if o.rot == rot:
            return i
    raise KeyError


def put(g, letter, pos, rot, meeple=-1):
    g.draw(TILE_IDS[letter])
    oi = oi_of(letter, rot)
    assert (pos, oi) in g.placements(), (letter, pos, rot)
    if meeple >= 0:
        assert meeple in g.meeple_options(pos, oi), (letter, pos, rot, meeple)
    g.play((pos, oi, meeple))


def test_city_two_tiles():
    g = Game()
    # E girada 180: cidade virada para o sul, fecha a cidade da peça inicial
    put(g, "E", (0, -1), 2, meeple=0)
    assert g.scores == [4, 0]
    assert g.meeples == [7, 7]


def test_road_and_virtual():
    g = Game()
    put(g, "U", (1, 0), 1, meeple=0)  # estrada reta leste-oeste com meeple
    assert g.virtual_scores() == (2, 0)
    put(g, "V", (-1, 0), 2)  # curva E-N: não fecha
    assert g.virtual_scores() == (3, 0)


def test_illegal_edge():
    g = Game()
    g.draw(TILE_IDS["B"])  # mosteiro: só campo, não encosta na cidade (N da inicial)
    assert ((0, -1), 0) not in g.placements()


def test_field_scores_completed_city():
    g = Game()
    put(g, "E", (0, -1), 2)          # fecha cidade sem meeple
    put(g, "U", (1, 0), 1, meeple=2)  # feature 2 = campo ao norte da estrada
    v = g.virtual_scores()
    # o campo ao norte da estrada encosta na cidade completa: 3 pontos para P1
    assert v == (0, 3), v


def test_monastery():
    g = Game()
    put(g, "B", (0, 1), 0, meeple=0)  # mosteiro ao sul da inicial
    assert g.virtual_scores()[0] == 2  # 1 + 1 vizinha


def test_monastery_completed():
    g = Game()
    put(g, "B", (0, 1), 0, meeple=0)  # P1: mosteiro ao sul da inicial
    # cerca o mosteiro; nenhuma outra feature tem meeple
    for letter, pos, rot in (("U", (1, 0), 1), ("U", (-1, 0), 1), ("E", (1, 1), 1),
                             ("E", (-1, 1), 3), ("E", (0, 2), 2), ("B", (-1, 2), 0)):
        put(g, letter, pos, rot)
    assert g.scores == [0, 0] and g.virtual_scores() == (8, 0)  # 1 + 7 vizinhas
    put(g, "B", (1, 2), 0)  # 8a vizinha: completo, 9 pontos e meeple de volta
    assert g.scores == [9, 0], g.scores
    assert g.meeples == [7, 7]
    assert g.virtual_scores() == (9, 0)


def test_city_shield():
    g = Game()
    # M girada 180: cidade S-E com escudo, ligada à cidade da inicial
    put(g, "M", (0, -1), 2, meeple=0)
    assert g.virtual_scores() == (3, 0)  # incompleta: 2 peças + 1 escudo
    put(g, "E", (1, -1), 3)  # fecha a cidade pelo leste
    assert g.scores == [8, 0], g.scores  # completa: 2 * (3 peças + 1 escudo)
    assert g.meeples == [7, 7]


def test_road_completed():
    g = Game()
    put(g, "A", (1, 0), 1, meeple=1)  # estrada da A para o oeste: fecha o leste
    assert g.meeples == [6, 7]
    put(g, "A", (-1, 0), 3)  # fecha o oeste
    assert g.scores == [3, 0], g.scores  # 3 peças, meeple volta
    assert g.meeples == [7, 7]


def test_meeple_blocked_on_occupied_road():
    g = Game()
    put(g, "A", (1, 0), 1, meeple=1)  # P1 ocupa a estrada da inicial
    g.draw(TILE_IDS["U"])
    oi = oi_of("U", 1)
    # U deitada no oeste: a estrada (0) continua a da inicial; os campos estão livres
    assert g.meeple_options((-1, 0), oi) == [1, 2]


def test_majority_tie_road():
    g = Game()
    put(g, "A", (1, 0), 1, meeple=1)   # P1: estrada da inicial
    put(g, "V", (0, 1), 0, meeple=0)   # P2: outra estrada, separada
    put(g, "V", (-1, 0), 3)            # P1
    g.draw(TILE_IDS["V"])              # P2: esta peça une as duas estradas
    oi = oi_of("V", 2)
    assert 0 not in g.meeple_options((-1, 1), oi)
    g.play(((-1, 1), oi, -1))
    assert g.virtual_scores() == (5, 5)  # empate: os dois levam os pontos
    put(g, "A", (0, 2), 2)             # P1 fecha a estrada (6 peças)
    assert g.scores == [6, 6], g.scores
    assert g.meeples == [7, 7]


# Partida aleatória de semente 78 (como em tests/test_independent.py, meeple com
# prob. 0,2) até a jogada 20: (peça, posição, rotação, meeple).
SEED78 = [
    ("J", (0, -1), 2, -1), ("M", (1, -1), 2, -1), ("H", (2, -1), 1, -1), ("K", (2, 0), 3, -1),
    ("A", (2, 1), 2, -1), ("J", (-1, -1), 0, -1), ("V", (1, -2), 1, 1), ("U", (0, 1), 1, -1),
    ("D", (3, 1), 1, 2), ("E", (-2, -1), 3, -1), ("P", (1, -3), 0, -1), ("V", (2, 2), 3, -1),
    ("U", (2, 3), 0, -1), ("L", (0, -2), 0, -1), ("Q", (3, -1), 0, 1), ("G", (1, 2), 1, -1),
    ("N", (3, 3), 1, 0), ("A", (2, -3), 1, -1), ("T", (3, -2), 3, -1), ("V", (4, -2), 1, -1),
]


def test_field_merge_through_new_tile_seed78():
    """Regressão: os dois campos da V em (3,0) tocam o mesmo campo do tabuleiro;
    ao colocar a peça, o campo 1 se une ao campo 2, que já tem meeples de P1."""
    g = Game()
    for letter, pos, rot, m in SEED78:
        put(g, letter, pos, rot, m)
    assert g.turn == 20
    g.draw(TILE_IDS["V"])
    oi = oi_of("V", 0)
    assert g.meeple_options((3, 0), oi) == [0]  # só a estrada
    # depois da colocação os dois campos são o mesmo, e ele já está ocupado
    g.play(((3, 0), oi, -1))
    f1, f2 = (g.find(f) for f in g.board[(3, 0)][1][1:])
    assert f1 == f2 and g.m0[f1] == 2


def test_fuzz_meeples_conserved():
    import random
    rng = random.Random(7)
    for _ in range(300):
        g = Game()
        while g.draw_playable(rng):
            pl = g.placements()
            pos, oi = pl[rng.randrange(len(pl))]
            opts = g.meeple_options(pos, oi)
            g.play((pos, oi, rng.choice(opts) if opts and rng.random() < .6 else -1))
            on0 = sum(g.m0[r] for r in range(len(g.parent)) if g.parent[r] == r)
            on1 = sum(g.m1[r] for r in range(len(g.parent)) if g.parent[r] == r)
            assert on0 + g.meeples[0] == 7 and on1 + g.meeples[1] == 7
            assert min(g.open[r] for r in range(len(g.parent)) if g.parent[r] == r) >= 0

if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)

