"""Star2.5 com poda = expectimax sem poda, em d=2 (rodar: pypy3 -m pytest ou
python tests/test_star.py).

A poda Star1/Star2.5 é exata: a jogada escolhida tem de ter o mesmo valor que a
melhor jogada do expectimax completo (max -> acaso -> min -> avaliação), com as
mesmas convenções do agente (folha limitada a [L, U]; peça sem posição legal
avaliada no estado atual).
"""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from carcassonne.agents import RandomAgent, Star25Agent, ordered_actions
from carcassonne.game import Game

L, U = -100.0, 100.0


def clamp(v):
    return max(L, min(U, v))


def position(seed, turn):
    rng = random.Random(seed)
    g = Game()
    ag = RandomAgent(seed)
    for _ in range(turn):
        if not g.draw_playable(rng):
            break
        g.play(ag.act(g))
    assert g.draw_playable(rng)
    return g


def expectimax_d2(g):
    """{jogada: valor} na raiz, sem poda."""
    me = g.player
    out = {}
    for a in ordered_actions(g):
        h = g.copy()
        h.play(a)
        if h.remaining == 0:
            out[a] = clamp(h.reward(me))
            continue
        v = 0.0
        for tid, c in enumerate(h.counts):
            if not c:
                continue
            k = h.copy()
            k.draw(tid)
            acts = ordered_actions(k)
            if not acts:
                m = clamp(h.reward(me))
            else:
                m = U
                for b in acts:
                    z = k.copy()
                    z.play(b)
                    m = min(m, clamp(z.reward(me)))
            v += c / h.remaining * m
        out[a] = v
    return out


def test_star_pruning_matches_expectimax_d2():
    # posições em que o guloso (d=1) erra a melhor jogada de d=2, mais uma do início
    for seed, turn in ((100, 3), (101, 10), (105, 38), (106, 45), (114, 37)):
        g = position(seed, turn)
        values = expectimax_d2(g)
        best = max(values.values())
        for probe in (0, 1, 5):
            a = Star25Agent(depth=2, probe=probe).act(g.copy())
            assert abs(values[a] - best) < 1e-9, (seed, turn, probe, a, values[a], best)


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)
