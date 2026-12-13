"""Agentes: aleatório, guloso, Star2.5, MCTS (UCT) e MCTS-RAVE.

Todos usam a mesma função de avaliação: diferença de pontuações virtuais (Eq. 4
do artigo). Nenhum usa heurística de domínio.
"""

import math
import random
import time

from .game import random_playout
from .tiles import ORIENTS


# ------------------------------------------------------------------ aleatório
class RandomAgent:
    name = "Aleatorio"

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def act(self, g):
        pl = g.placements()
        pos, oi = pl[self.rng.randrange(len(pl))]
        opts = g.meeple_options(pos, oi)
        k = self.rng.randrange(len(opts) + 1)
        return (pos, oi, opts[k - 1] if k > 0 else -1)


# ----------------------------------------------------------- ordenação (Star)
_ORDER = {"C": 0, "M": 1, "R": 2, None: 3, "F": 4}


def ordered_actions(g):
    """Ordenação de jogadas da Tab. II do artigo: cidade, mosteiro, estrada,
    sem meeple, campo."""
    acts = g.legal_actions()
    tid = g.tile

    def key(a):
        m = a[2]
        return _ORDER[None] if m < 0 else _ORDER[ORIENTS[tid][a[1]].feats[m][0]]

    acts.sort(key=key)
    return acts


# --------------------------------------------------------------------- guloso
class GreedyAgent:
    """Profundidade 1: maximiza a recompensa imediata (pontuação virtual)."""

    name = "Guloso"

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def act(self, g):
        p = g.player
        best, best_v = [], -1e9
        for a in g.legal_actions():
            h = g.copy()
            h.play(a)
            v = h.reward(p)
            if v > best_v:
                best, best_v = [a], v
            elif v == best_v:
                best.append(a)
        return best[self.rng.randrange(len(best))]


# -------------------------------------------------------------------- Star2.5
class _SearchAborted(Exception):
    pass


class Star25Agent:
    """*-minimax (Ballard, 1983) com poda Star1 nos nós de acaso e fase de
    sondagem Star2.5 (sonda as `probe` primeiras jogadas de cada sucessor).

    depth conta camadas de decisão: depth=1 é o guloso; depth=2 é
    max -> acaso -> min; depth=3 é max -> acaso -> min -> acaso -> max.
    A avaliação nas folhas é a Eq. 4 limitada a [L, U].
    """

    name = "Star2.5"

    def __init__(self, depth=2, probe=1, L=-100.0, U=100.0, node_limit=None, seed=None):
        self.depth = depth
        self.probe = probe
        self.L = L
        self.U = U
        self.node_limit = node_limit
        self.rng = random.Random(seed)
        self.nodes = 0
        self.last_stats = {}

    def _eval(self, g):
        self.nodes += 1
        if self.limit is not None and self.nodes > self.limit:
            raise _SearchAborted
        v = g.reward(self.me)
        return self.L if v < self.L else self.U if v > self.U else v

    def _search(self, g, depth):
        alpha = self.L - 1
        best = None
        for a in ordered_actions(g):
            h = g.copy()
            h.play(a)
            v = self._chance(h, depth - 1, alpha, self.U + 1)
            if best is None or v > alpha:
                alpha, best = v, a
        return best

    def act(self, g):
        """Sem node_limit: busca direto na profundidade `depth`. Com node_limit:
        aprofundamento iterativo; a profundidade d-1 é sempre concluída e a d é
        abandonada se passar de node_limit avaliações (joga-se a de d-1)."""
        self.me = g.player
        self.nodes = 0
        t0 = time.perf_counter()
        if self.node_limit is None or self.depth <= 2:
            self.limit = None
            best = self._search(g, self.depth)
            reached = self.depth
        else:
            self.limit = None
            best = self._search(g, self.depth - 1)
            reached = self.depth - 1
            self.limit = self.nodes + self.node_limit
            try:
                best = self._search(g, self.depth)
                reached = self.depth
            except _SearchAborted:
                pass
        self.last_stats = {"nodes": self.nodes, "depth_reached": reached,
                           "full_depth": 1 if reached == self.depth else 0,
                           "time": time.perf_counter() - t0}
        return best

    # nó de decisão (max se for o agente, min se for o oponente)
    def _decision(self, g, depth, alpha, beta, limit=None):
        acts = ordered_actions(g)
        if limit is not None:
            acts = acts[:limit]
        maxi = g.player == self.me
        if not acts:
            return self._eval(g)
        val = -1e9 if maxi else 1e9
        for a in acts:
            h = g.copy()
            h.play(a)
            v = self._chance(h, depth - 1, alpha, beta) if depth > 1 else self._eval(h)
            if maxi:
                if v > val:
                    val = v
                if val > alpha:
                    alpha = val
            else:
                if v < val:
                    val = v
                if val < beta:
                    beta = val
            if alpha >= beta:
                break
        return val

    def _outcomes(self, g):
        tot = g.remaining
        return [(tid, c / tot) for tid, c in enumerate(g.counts) if c > 0]

    def _succ(self, g, tid):
        h = g.copy()
        h.draw(tid)
        if not h.placements():
            return None
        return h

    def _chance(self, g, depth, alpha, beta):
        if depth == 0 or g.remaining == 0:
            return self._eval(g)
        L, U = self.L, self.U
        outs = self._outcomes(g)
        succ = [self._succ(g, tid) for tid, _ in outs]
        maxi_next = (g.player == self.me)
        # ---- fase de sondagem (Star2): limites a partir de poucas jogadas
        if self.probe > 0:
            bound_sum = 0.0
            for (tid, p), h in zip(outs, succ):
                if h is None:
                    b = self._eval(g)
                else:
                    b = self._decision(h, depth, L, U, limit=self.probe)
                bound_sum += p * b
            # sucessor min: sonda dá limite superior; max: limite inferior
            if not maxi_next and bound_sum <= alpha:
                return bound_sum
            if maxi_next and bound_sum >= beta:
                return bound_sum
        # ---- busca completa com janelas Star1
        S = 0.0
        P = 0.0
        for (tid, p), h in zip(outs, succ):
            P += p
            R = max(0.0, 1.0 - P)
            a_i = (alpha - S - R * U) / p
            b_i = (beta - S - R * L) / p
            if h is None:
                v = self._eval(g)
            else:
                v = self._decision(h, depth, max(L, a_i), min(U, b_i))
            if v <= a_i:
                return alpha
            if v >= b_i:
                return beta
            S += p * v
        return S


# ----------------------------------------------------------------------- MCTS
class _Decision:
    __slots__ = ("player", "untried", "children", "n", "w", "amaf", "tile")

    def __init__(self, g, rng):
        self.player = g.player
        self.tile = g.tile
        acts = g.legal_actions()
        rng.shuffle(acts)
        self.untried = acts
        self.children = {}  # action -> _Chance
        self.n = 0
        self.w = 0.0
        self.amaf = {}  # action -> [n, w]  (só RAVE)


class _Chance:
    __slots__ = ("children", "n", "w")

    def __init__(self):
        self.children = {}  # tid -> _Decision (None se fim de jogo)
        self.n = 0
        self.w = 0.0


class MCTSAgent:
    """MCTS com UCT (Eq. 1). O sorteio da próxima peça é tratado com nós de
    acaso explícitos: a cada iteração a peça é amostrada do baralho restante e
    o nó de decisão correspondente é criado ou reutilizado.

    budget: número de partidas simuladas por jogada (iterações x s).
    s: simulações por etapa de simulação (o artigo usa 100).
    C: constante de exploração (o artigo usa 3).
    scale: divide a recompensa (1 = escala bruta do artigo).
    time_limit: alternativa ao budget, em segundos.
    """

    name = "MCTS"

    def __init__(self, budget=500, s=1, C=3.0, scale=1.0, time_limit=None,
                 rave=False, b=10.0, seed=None):
        self.budget = budget
        self.s = s
        self.C = C
        self.scale = scale
        self.time_limit = time_limit
        self.rave = rave
        self.b = b
        self.rng = random.Random(seed)
        self.last_stats = {}
        if rave:
            self.name = "MCTS-RAVE"

    def _select(self, node, root_player):
        C = self.C
        logn = math.log(node.n)
        sign = 1.0 if node.player == root_player else -1.0
        best, best_v = None, -1e18
        if self.rave:
            b2 = self.b * self.b
            amaf = node.amaf
            for a, ch in node.children.items():
                q = sign * ch.w / ch.n
                st = amaf.get(a)
                if st is not None and st[0] > 0:
                    nt = st[0]
                    beta = nt / (ch.n + nt + 4.0 * ch.n * nt * b2)
                    q = (1 - beta) * q + beta * sign * st[1] / nt
                v = q + C * math.sqrt(logn / ch.n)
                if v > best_v:
                    best, best_v = a, v
        else:
            for a, ch in node.children.items():
                v = sign * ch.w / ch.n + C * math.sqrt(logn / ch.n)
                if v > best_v:
                    best, best_v = a, v
        return best

    def act(self, g):
        rng = self.rng
        rp = g.player
        root = _Decision(g, rng)
        if len(root.untried) == 1:
            # jogada forçada: sem busca; iters=None para não entrar na média
            self.last_stats = {"iters": None, "playouts": 0, "root_children": 1,
                               "forced": True}
            return root.untried[0]
        t0 = time.perf_counter()
        playouts = 0
        iters = 0
        max_depth = 0
        while True:
            if self.time_limit is not None:
                if time.perf_counter() - t0 >= self.time_limit:
                    break
            elif playouts >= self.budget:
                break
            iters += 1
            h = g.copy()
            node = root
            path = [root]
            tree_moves = []  # (player, chave) para AMAF
            # ---- seleção e expansão
            while True:
                if node.untried:
                    a = node.untried.pop()
                    tree_moves.append((node.player, (node.tile,) + a))
                    h.play(a)
                    ch = _Chance()
                    node.children[a] = ch
                    path.append(ch)
                    break
                if not node.children:  # sem jogadas (não ocorre)
                    break
                a = self._select(node, rp)
                tree_moves.append((node.player, (node.tile,) + a))
                h.play(a)
                ch = node.children[a]
                path.append(ch)
                if h.remaining == 0:
                    break
                if not h.draw_playable(rng):
                    break
                tid = h.tile
                nxt = ch.children.get(tid)
                if nxt is None:
                    nxt = _Decision(h, rng)
                    ch.children[tid] = nxt
                path.append(nxt)
                node = nxt
            max_depth = max(max_depth, len(path))
            # ---- simulação
            total = 0.0
            sims = []
            for _ in range(self.s):
                sim = h.copy()
                if self.rave:
                    moves = _recording_playout(sim, rng)
                    r = sim.reward(rp) / self.scale
                    sims.append((moves, r))
                else:
                    random_playout(sim, rng)
                    r = sim.reward(rp) / self.scale
                total += r
            playouts += self.s
            r = total / self.s
            # ---- retropropagação
            for nd in path:
                nd.n += 1
                nd.w += r
            if self.rave:
                self._update_amaf(path, tree_moves, sims)
        # ---- recomendação: filho da raiz com mais visitas
        best = max(root.children.items(), key=lambda kv: kv[1].n)[0]
        self.last_stats = {
            "iters": iters,
            "playouts": playouts,
            "root_children": len(root.children) + len(root.untried),
            "root_expanded": len(root.children),
            "best_visits": root.children[best].n,
            "depth": max_depth,
            "time": time.perf_counter() - t0,
        }
        return best

    def _update_amaf(self, path, tree_moves, sims):
        # nós de decisão do caminho: path[0], path[2], path[4], ...
        decisions = [nd for nd in path if isinstance(nd, _Decision)]
        for moves, r in sims:
            for di, nd in enumerate(decisions):
                later = set()
                for pl, key in tree_moves[di:]:
                    if pl == nd.player:
                        later.add(key)
                for pl, key in moves:
                    if pl == nd.player:
                        later.add(key)
                amaf = nd.amaf
                tile = nd.tile
                for a in nd.children:
                    if (tile,) + a in later:
                        st = amaf.get(a)
                        if st is None:
                            amaf[a] = [1, r]
                        else:
                            st[0] += 1
                            st[1] += r


def _recording_playout(g, rng):
    moves = []
    while True:
        if g.tile is None:
            if not g.draw_playable(rng):
                return moves
        pl = g.placements()
        pos, oi = pl[rng.randrange(len(pl))]
        opts = g.meeple_options(pos, oi)
        k = rng.randrange(len(opts) + 1)
        a = (pos, oi, opts[k - 1] if k > 0 else -1)
        moves.append((g.player, (g.tile,) + a))
        g.play(a)
