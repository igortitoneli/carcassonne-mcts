"""Motor do jogo base de Carcassonne para 2 jogadores.

Regras implementadas (2a edição, sem expansões):
  * cidade completa: 2 pontos por peça + 2 por escudo; incompleta no fim: 1 + 1;
  * estrada: 1 ponto por peça (completa ou não);
  * mosteiro: 9 pontos completo; no fim, 1 + número de vizinhas;
  * campo (só no fim): 3 pontos por cidade completa adjacente;
  * maioria de meeples leva os pontos; empate dá os pontos a todos os empatados;
  * 7 meeples por jogador; meeple volta ao completar cidade, estrada ou mosteiro;
  * peça sem posição legal é descartada e outra é sacada.

A "pontuação virtual" de um jogador é a pontuação que ele teria se o jogo acabasse
no estado atual (Ameneyro et al., 2020, Seç. III).
"""

import random

from .tiles import COUNTS, ORIENTS, START_TID

DELTA = ((0, -1), (1, 0), (0, 1), (-1, 0))  # N, E, S, W (y cresce para o sul)
NUM_TIDS = len(COUNTS)

# FIT[constraint] = lista de (tid, oi) compatível; constraint = tupla de 4 (None|'C'|'R'|'F')
_FIT_CACHE = {}


def fits(constraint):
    r = _FIT_CACHE.get(constraint)
    if r is None:
        r = []
        for tid in range(NUM_TIDS):
            lst = []
            for oi, o in enumerate(ORIENTS[tid]):
                e = o.edges
                ok = True
                for s in range(4):
                    c = constraint[s]
                    if c is not None and c != e[s]:
                        ok = False
                        break
                if ok:
                    lst.append(oi)
            r.append(tuple(lst))
        r = tuple(r)
        _FIT_CACHE[constraint] = r
    return r


class Game:
    __slots__ = (
        "board", "frontier", "parent", "ftype", "open", "tiles", "shields",
        "m0", "m1", "cityadj", "monpos", "claimed", "scores", "meeples",
        "counts", "remaining", "player", "tile", "turn", "meeples_placed",
        "turns_with_meeple",
    )

    def __init__(self, init=True):
        if not init:
            return
        self.board = {}  # pos -> (Orientation, tupla de fids)
        self.frontier = {}  # pos vazia -> lista [N,E,S,W] de restrições
        self.parent = []
        self.ftype = []
        self.open = []  # portas abertas (cidade/estrada)
        self.tiles = []  # frozenset de posições (cidade/estrada)
        self.shields = []
        self.m0 = []
        self.m1 = []
        self.cityadj = []  # campos: tupla de fids de cidades adjacentes
        self.monpos = []  # mosteiro: posição; outros: None
        self.claimed = []  # fids (talvez não-raiz) com meeple ainda no tabuleiro
        self.scores = [0, 0]
        self.meeples = [7, 7]
        self.counts = list(COUNTS)
        self.counts[START_TID] -= 1
        self.remaining = sum(self.counts)
        self.player = 0
        self.tile = None
        self.turn = 0
        self.meeples_placed = [0, 0]
        self.turns_with_meeple = [0, 0]
        self._place((0, 0), ORIENTS[START_TID][0], -1, None)

    # ------------------------------------------------------------------ cópia
    def copy(self):
        g = Game(False)
        g.board = self.board.copy()
        g.frontier = {p: c.copy() for p, c in self.frontier.items()}
        g.parent = self.parent.copy()
        g.ftype = self.ftype.copy()
        g.open = self.open.copy()
        g.tiles = self.tiles.copy()
        g.shields = self.shields.copy()
        g.m0 = self.m0.copy()
        g.m1 = self.m1.copy()
        g.cityadj = self.cityadj.copy()
        g.monpos = self.monpos.copy()
        g.claimed = self.claimed.copy()
        g.scores = self.scores.copy()
        g.meeples = self.meeples.copy()
        g.counts = self.counts.copy()
        g.remaining = self.remaining
        g.player = self.player
        g.tile = self.tile
        g.turn = self.turn
        g.meeples_placed = self.meeples_placed.copy()
        g.turns_with_meeple = self.turns_with_meeple.copy()
        return g

    # ------------------------------------------------------------ union-find
    def find(self, f):
        parent = self.parent
        r = f
        while parent[r] != r:
            r = parent[r]
        while parent[f] != r:
            parent[f], f = r, parent[f]
        return r

    def _union(self, a, b, closes):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            if closes:
                self.open[ra] -= 2
            return ra
        if len(self.tiles[ra] or ()) < len(self.tiles[rb] or ()):
            ra, rb = rb, ra
        self.parent[rb] = ra
        if closes:
            self.open[ra] += self.open[rb] - 2
            self.tiles[ra] = self.tiles[ra] | self.tiles[rb]
            self.shields[ra] += self.shields[rb]
        else:  # campo
            self.cityadj[ra] = self.cityadj[ra] + self.cityadj[rb]
        self.m0[ra] += self.m0[rb]
        self.m1[ra] += self.m1[rb]
        return ra

    # ----------------------------------------------------------- jogadas
    def draw(self, tid):
        """Coloca a peça tid na mão do jogador da vez."""
        self.counts[tid] -= 1
        self.remaining -= 1
        self.tile = tid

    def placements(self, tid=None):
        """Lista de (pos, oi) legais para a peça tid."""
        if tid is None:
            tid = self.tile
        out = []
        for pos, c in self.frontier.items():
            for oi in fits(tuple(c))[tid]:
                out.append((pos, oi))
        return out

    def meeple_options(self, pos, oi, tid=None):
        """Índices de features locais onde o jogador da vez pode pôr meeple."""
        if self.meeples[self.player] == 0:
            return []
        if tid is None:
            tid = self.tile
        o = ORIENTS[tid][oi]
        board = self.board
        # touch[r] = features locais que se unem à feature vizinha de raiz r
        touch = {}
        x, y = pos
        for s in range(4):
            dx, dy = DELTA[s]
            nb = board.get((x + dx, y + dy))
            if nb is None:
                continue
            no, nf = nb
            s2 = (s + 2) & 3
            lf = o.side_feat[s]
            if lf >= 0:
                touch.setdefault(self.find(nf[no.side_feat[s2]]), set()).add(lf)
            for k in (0, 1):
                lf = o.half_feat[2 * s + k]
                if lf >= 0:
                    touch.setdefault(self.find(nf[no.half_feat[2 * s2 + 1 - k]]), set()).add(lf)
        busy = set()
        for r, lfs in touch.items():
            if self.m0[r] or self.m1[r]:
                busy |= lfs
        # Duas features locais que tocam a mesma raiz viram uma só depois da
        # colocação (ex.: dois campos da peça ligados pelo tabuleiro); se uma
        # delas cai numa feature ocupada, a outra também.
        changed = bool(busy)
        while changed:
            changed = False
            for lfs in touch.values():
                if lfs & busy and not lfs <= busy:
                    busy |= lfs
                    changed = True
        return [i for i in range(len(o.feats)) if i not in busy]

    def legal_actions(self):
        acts = []
        for pos, oi in self.placements():
            acts.append((pos, oi, -1))
            for m in self.meeple_options(pos, oi):
                acts.append((pos, oi, m))
        return acts

    def play(self, action):
        """Aplica a ação (pos, oi, meeple) do jogador da vez e passa a vez."""
        pos, oi, m = action
        p = self.player
        if self.meeples[p] > 0:
            self.turns_with_meeple[p] += 1
        self._place(pos, ORIENTS[self.tile][oi], m, p)
        self.tile = None
        self.player = 1 - p
        self.turn += 1

    def discard(self):
        """Peça sem posição legal: descartada (o jogador saca outra)."""
        self.tile = None

    # ------------------------------------------------------- colocação
    def _place(self, pos, o, meeple, p):
        parent, ftype = self.parent, self.ftype
        base = len(parent)
        fids = []
        for i, (t, ports, extra) in enumerate(o.feats):
            fid = base + i
            parent.append(fid)
            ftype.append(t)
            if t == "C" or t == "R":
                self.open.append(len(ports))
                self.tiles.append(frozenset((pos,)))
                self.shields.append(extra if t == "C" else 0)
                self.cityadj.append(None)
                self.monpos.append(None)
            elif t == "F":
                self.open.append(0)
                self.tiles.append(None)
                self.shields.append(0)
                self.cityadj.append(tuple(base + c for c in extra))
                self.monpos.append(None)
            else:  # mosteiro
                self.open.append(0)
                self.tiles.append(None)
                self.shields.append(0)
                self.cityadj.append(None)
                self.monpos.append(pos)
            self.m0.append(0)
            self.m1.append(0)
            fids.append(fid)
        fids = tuple(fids)
        board = self.board
        board[pos] = (o, fids)
        self.frontier.pop(pos, None)
        x, y = pos
        touched = []
        for s in range(4):
            dx, dy = DELTA[s]
            npos = (x + dx, y + dy)
            nb = board.get(npos)
            if nb is None:
                c = self.frontier.get(npos)
                if c is None:
                    c = [None, None, None, None]
                    self.frontier[npos] = c
                c[(s + 2) & 3] = o.edges[s]
                continue
            no, nf = nb
            s2 = (s + 2) & 3
            lf = o.side_feat[s]
            if lf >= 0:
                self._union(fids[lf], nf[no.side_feat[s2]], True)
                touched.append(fids[lf])
            for k in (0, 1):
                lf = o.half_feat[2 * s + k]
                if lf >= 0:
                    self._union(fids[lf], nf[no.half_feat[2 * s2 + 1 - k]], False)
        if meeple >= 0:
            r = self.find(fids[meeple])
            if p == 0:
                self.m0[r] += 1
            else:
                self.m1[r] += 1
            self.meeples[p] -= 1
            self.meeples_placed[p] += 1
            self.claimed.append(r)
        # cidades/estradas completadas
        for i, (t, ports, extra) in enumerate(o.feats):
            if t == "C" or t == "R":
                r = self.find(fids[i])
                if self.open[r] == 0 and (self.m0[r] or self.m1[r]):
                    pts = 2 * (len(self.tiles[r]) + self.shields[r]) if t == "C" else len(self.tiles[r])
                    self._award(r, pts)
        # mosteiros completados (a peça nova ou vizinhas)
        if self.claimed:
            for f in list(self.claimed):
                mp = self.monpos[f]
                if mp is not None and abs(mp[0] - x) <= 1 and abs(mp[1] - y) <= 1:
                    if self._mon_neighbors(mp) == 8:
                        self._award(f, 9)

    def _mon_neighbors(self, mp):
        x, y = mp
        b = self.board
        n = 0
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                if (dx or dy) and (x + dx, y + dy) in b:
                    n += 1
        return n

    def _award(self, r, pts):
        a, b = self.m0[r], self.m1[r]
        if a >= b and a > 0:
            self.scores[0] += pts
        if b >= a and b > 0:
            self.scores[1] += pts
        self.meeples[0] += a
        self.meeples[1] += b
        self.m0[r] = 0
        self.m1[r] = 0
        self.claimed = [f for f in self.claimed if self.find(f) != r]

    # ------------------------------------------------------- pontuação
    def virtual_scores(self):
        """Pontuação se o jogo acabasse agora (no fim do jogo, é a final)."""
        v0, v1 = self.scores
        seen = set()
        for f in self.claimed:
            r = self.find(f)
            if r in seen:
                continue
            seen.add(r)
            a, b = self.m0[r], self.m1[r]
            if a == 0 and b == 0:
                continue
            t = self.ftype[r]
            if t == "C":
                pts = len(self.tiles[r]) + self.shields[r]
            elif t == "R":
                pts = len(self.tiles[r])
            elif t == "M":
                pts = 1 + self._mon_neighbors(self.monpos[r])
            else:
                cities = set()
                for c in self.cityadj[r]:
                    rc = self.find(c)
                    if self.open[rc] == 0:
                        cities.add(rc)
                pts = 3 * len(cities)
            if a >= b:
                v0 += pts
            if b >= a:
                v1 += pts
        return v0, v1

    def reward(self, p):
        """Recompensa do jogador p: diferença de pontuações virtuais (Eq. 4)."""
        v0, v1 = self.virtual_scores()
        return v0 - v1 if p == 0 else v1 - v0

    # ---------------------------------------------------- sorteio
    def sample_tile(self, rng):
        k = rng.randrange(self.remaining)
        for tid, c in enumerate(self.counts):
            if k < c:
                return tid
            k -= c
        raise RuntimeError("baralho vazio")

    def draw_playable(self, rng):
        """Saca peças aleatórias até uma ter posição legal. False se acabou."""
        while self.remaining > 0:
            tid = self.sample_tile(rng)
            self.draw(tid)
            if self.placements():
                return True
            self.discard()
        return False


def random_deck(rng):
    deck = []
    for tid, c in enumerate(COUNTS):
        deck += [tid] * (c - (1 if tid == START_TID else 0))
    rng.shuffle(deck)
    return deck


def random_playout(g, rng):
    """Política padrão do artigo: posição uniforme, depois meeple uniforme
    (incluindo não colocar). Joga até o fim a partir de um estado sem peça na mão."""
    while True:
        if g.tile is None:
            if not g.draw_playable(rng):
                return g
        pl = g.placements()
        pos, oi = pl[rng.randrange(len(pl))]
        opts = g.meeple_options(pos, oi)
        k = rng.randrange(len(opts) + 1)
        g.play((pos, oi, opts[k - 1] if k > 0 else -1))
