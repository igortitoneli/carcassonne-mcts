"""Partida entre dois agentes com sequência de peças fixa (para partidas espelhadas)."""

import time

from .game import Game, random_deck


def play_game(agents, deck, trace=False):
    """agents[0] joga primeiro. deck: lista de tids (71 peças).

    Retorna dict com pontuações finais, estatísticas e (opcional) a trajetória
    das pontuações virtuais ao longo da partida.
    """
    g = Game()
    i = 0
    times = [0.0, 0.0]
    iters = [[], []]
    full = [[], []]
    traj = []
    while i < len(deck):
        tid = deck[i]
        i += 1
        g.draw(tid)
        if not g.placements():
            g.discard()
            continue
        p = g.player
        t0 = time.perf_counter()
        a = agents[p].act(g.copy())
        times[p] += time.perf_counter() - t0
        st = getattr(agents[p], "last_stats", None)
        if st:
            it = st.get("iters", 0)
            if it is not None:  # None = jogada forçada (sem busca)
                iters[p].append(it)
            if "full_depth" in st:
                full[p].append(st["full_depth"])
        g.play(a)
        if trace:
            traj.append(g.virtual_scores())
    v = g.virtual_scores()
    return {
        "scores": v,
        "reward0": v[0] - v[1],
        "time": times,
        "turns": g.turn,
        "meeples_placed": g.meeples_placed,
        "turns_with_meeple": g.turns_with_meeple,
        "iters": [sum(x) / len(x) if x else 0 for x in iters],
        "full_depth": [sum(x) / len(x) if x else None for x in full],
        "traj": traj,
    }


__all__ = ["play_game", "random_deck"]
