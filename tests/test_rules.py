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

