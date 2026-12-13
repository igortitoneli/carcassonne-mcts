"""Re-pontuador independente (rodar: pypy3 -m pytest ou python tests/test_independent.py).

Joga partidas aleatórias e, depois de cada jogada, recalcula todas as features do
zero (flood fill sobre o tabuleiro, sem o union-find incremental do motor), com
controle próprio dos meeples. Compara com o motor: meeples legais, pontos de
features completadas, devolução de meeples e pontuação virtual final.
"""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from carcassonne.game import DELTA, Game
from carcassonne.tiles import ORIENTS


def components(board):
    """board: pos -> Orientation. Devolve (find, info) das features conexas."""
    nodes = {}

    def find(x):
        while nodes[x] != x:
            nodes[x] = nodes[nodes[x]]
            x = nodes[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            nodes[rb] = ra

    for pos, o in board.items():
        for i in range(len(o.feats)):
            nodes[(pos, i)] = (pos, i)
    open_feats = set()
    for (x, y), o in board.items():
        for s in range(4):
            dx, dy = DELTA[s]
            npos = (x + dx, y + dy)
            nb = board.get(npos)
            lf = o.side_feat[s]
            if nb is None:
                if lf >= 0:
                    open_feats.add(((x, y), lf))
                continue
            s2 = (s + 2) % 4
            if lf >= 0:
                union(((x, y), lf), (npos, nb.side_feat[s2]))
            for k in (0, 1):
                hf = o.half_feat[2 * s + k]
                if hf >= 0:
                    union(((x, y), hf), (npos, nb.half_feat[2 * s2 + 1 - k]))
    comp = {}
    for n in nodes:
        comp.setdefault(find(n), []).append(n)
    info = {}
    for r, members in comp.items():
        p0, f0 = members[0]
        info[r] = {
            "type": board[p0].feats[f0][0],
            "members": members,
            "tiles": {p for p, _ in members},
            "open": any(m in open_feats for m in members),
            "shields": sum(board[p].feats[f][2] for p, f in members if board[p].feats[f][0] == "C"),
        }
    return find, info


def mon_neighbors(board, pos):
    x, y = pos
    return sum(1 for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy) and (x + dx, y + dy) in board)


def check_game(seed, pmeeple):
    rng = random.Random(seed)
    g = Game()
    board = {(0, 0): g.board[(0, 0)][0]}
    meeples = []  # (pos, feature, jogador)
    scores = [0, 0]
    avail = [7, 7]
    while g.draw_playable(rng):
        p = g.player
        pl = g.placements()
        pos, oi = pl[rng.randrange(len(pl))]
        o = ORIENTS[g.tile][oi]
        opts = g.meeple_options(pos, oi)
        # legalidade: a feature, já unida ao tabuleiro, não pode ter meeple
        b2 = dict(board)
        b2[pos] = o
        find, info = components(b2)
        claimed = {find((mp, mf)) for mp, mf, _ in meeples}
        indep = [] if avail[p] == 0 else [i for i in range(len(o.feats)) if find((pos, i)) not in claimed]
        assert sorted(opts) == sorted(indep), (seed, g.turn, o.letter, opts, indep)
        m = rng.choice(opts) if opts and rng.random() < pmeeple else -1
        g.play((pos, oi, m))
        board = b2
        if m >= 0:
            meeples.append((pos, m, p))
            avail[p] -= 1
        # cidades e estradas completadas por esta peça
        for r, inf in info.items():
            if inf["type"] not in "CR" or inf["open"] or pos not in inf["tiles"]:
                continue
            own = [q for mp, mf, q in meeples if find((mp, mf)) == r]
            if not own:
                continue
            pts = 2 * (len(inf["tiles"]) + inf["shields"]) if inf["type"] == "C" else len(inf["tiles"])
            a, b = own.count(0), own.count(1)
            if a >= b:
                scores[0] += pts
            if b >= a:
                scores[1] += pts
            meeples = [mm for mm in meeples if find((mm[0], mm[1])) != r]
            avail[0] += a
            avail[1] += b
        # mosteiros completados
        for mm in list(meeples):
            mp, mf, q = mm
            if (board[mp].feats[mf][0] == "M" and abs(mp[0] - pos[0]) <= 1 and abs(mp[1] - pos[1]) <= 1
                    and mon_neighbors(board, mp) == 8):
                scores[q] += 9
                avail[q] += 1
                meeples.remove(mm)
        assert scores == g.scores, (seed, g.turn, scores, g.scores)
        assert avail == g.meeples, (seed, g.turn, avail, g.meeples)
    # pontuação final (features incompletas e campos)
    find, info = components(board)
    v = list(scores)
    by_root = {}
    for mp, mf, q in meeples:
        by_root.setdefault(find((mp, mf)), []).append((mp, q))
    for r, ms in by_root.items():
        inf = info[r]
        t = inf["type"]
        if t == "C":
            pts = len(inf["tiles"]) + inf["shields"]
        elif t == "R":
            pts = len(inf["tiles"])
        elif t == "M":
            pts = 1 + mon_neighbors(board, ms[0][0])
        else:
            cities = set()
            for fp, ff in inf["members"]:
                for ci in board[fp].feats[ff][2]:
                    cr = find((fp, ci))
                    if not info[cr]["open"]:
                        cities.add(cr)
            pts = 3 * len(cities)
        a = sum(1 for _, q in ms if q == 0)
        b = len(ms) - a
        if a >= b:
            v[0] += pts
        if b >= a:
            v[1] += pts
    assert tuple(v) == g.virtual_scores(), (seed, v, g.virtual_scores())


def test_independent_rescorer():
    # inclui 78 e 153, as sementes em que o motor antigo oferecia um campo ilegal
    for seed in list(range(100)) + [153]:
        check_game(seed, pmeeple=(0.2, 0.6, 1.0)[seed % 3])


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); print("ok", k)
