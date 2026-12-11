"""Peças do jogo base de Carcassonne (72 peças, letras A-X).

Convenções
----------
Lados: N=0, E=1, S=2, W=3. Rotação horária por 90 graus leva o lado s em s+1.

Cada lado tem duas "meias-portas" de campo, numeradas no sentido horário:
  N: a = metade oeste, b = metade leste
  E: a = metade norte, b = metade sul
  S: a = metade leste, b = metade oeste
  W: a = metade sul,   b = metade norte
Índice da meia-porta: 2*lado + k (k=0 para a, 1 para b), de 0 a 7.
A meia-porta (s, k) encosta na meia-porta (s+2 mod 4, 1-k) da peça vizinha.

Cada feature da peça é (tipo, portas, extra):
  tipo 'C' (cidade): portas = lados; extra = número de escudos
  tipo 'R' (estrada): portas = lados
  tipo 'F' (campo): portas = meias-portas; extra = índices das cidades adjacentes
  tipo 'M' (mosteiro): sem portas
"""

N, E, S, W = 0, 1, 2, 3


def hp(code):
    """'Na' -> 0, 'Nb' -> 1, 'Ea' -> 2, ..."""
    side = "NESW".index(code[0])
    return 2 * side + (0 if code[1] == "a" else 1)


def F(ports, adj=()):
    return ("F", tuple(hp(p) for p in ports.split()), tuple(adj))


def C(sides, shield=0):
    return ("C", tuple("NESW".index(c) for c in sides), shield)


def R(sides):
    return ("R", tuple("NESW".index(c) for c in sides), 0)


MON = ("M", (), 0)
ALL_FIELD = "Na Nb Ea Eb Sa Sb Wa Wb"

# letra: (quantidade, lista de features). Índices de cidades em F(...) referem-se
# à posição da feature na lista.
TILE_DEFS = {
    "A": (2, [MON, R("S"), F(ALL_FIELD)]),
    "B": (4, [MON, F(ALL_FIELD)]),
    "C": (1, [C("NESW", 1)]),
    "D": (4, [C("N"), R("EW"), F("Ea Wb", [0]), F("Eb Sa Sb Wa")]),  # 1 é a peça inicial
    "E": (5, [C("N"), F("Ea Eb Sa Sb Wa Wb", [0])]),
    "F": (2, [C("EW", 1), F("Na Nb", [0]), F("Sa Sb", [0])]),
    "G": (1, [C("EW"), F("Na Nb", [0]), F("Sa Sb", [0])]),
    "H": (3, [C("N"), C("S"), F("Ea Eb Wa Wb", [0, 1])]),
    "I": (2, [C("N"), C("E"), F("Sa Sb Wa Wb", [0, 1])]),
    "J": (3, [C("N"), R("ES"), F("Ea Sb Wa Wb", [0]), F("Eb Sa")]),
    "K": (3, [C("N"), R("WS"), F("Ea Eb Sa Wb", [0]), F("Sb Wa")]),
    "L": (3, [C("N"), R("E"), R("S"), R("W"), F("Ea Wb", [0]), F("Eb Sa"), F("Sb Wa")]),
    "M": (2, [C("NW", 1), F("Ea Eb Sa Sb", [0])]),
    "N": (3, [C("NW"), F("Ea Eb Sa Sb", [0])]),
    "O": (2, [C("NW", 1), R("ES"), F("Ea Sb", [0]), F("Eb Sa")]),
    "P": (3, [C("NW"), R("ES"), F("Ea Sb", [0]), F("Eb Sa")]),
    "Q": (1, [C("NEW", 1), F("Sa Sb", [0])]),
    "R": (3, [C("NEW"), F("Sa Sb", [0])]),
    "S": (2, [C("NEW", 1), R("S"), F("Sa", [0]), F("Sb", [0])]),
    "T": (1, [C("NEW"), R("S"), F("Sa", [0]), F("Sb", [0])]),
    "U": (8, [R("NS"), F("Nb Ea Eb Sa"), F("Sb Wa Wb Na")]),
    "V": (9, [R("WS"), F("Sb Wa"), F("Na Nb Ea Eb Sa Wb")]),
    "W": (4, [R("ESW"), F("Wb Na Nb Ea"), F("Eb Sa"), F("Sb Wa")]),
    "X": (1, [R("N"), R("E"), R("S"), R("W"), F("Nb Ea"), F("Eb Sa"), F("Sb Wa"), F("Wb Na")]),
}

LETTERS = sorted(TILE_DEFS)
START_LETTER = "D"


def _validate():
    total = sum(n for n, _ in TILE_DEFS.values())
    assert total == 72, total
    for letter, (_, feats) in TILE_DEFS.items():
        sides = [None] * 4
        halves = [False] * 8
        for t, ports, extra in feats:
            if t in "CR":
                for s in ports:
                    assert sides[s] is None, (letter, s)
                    sides[s] = t
            elif t == "F":
                for h in ports:
                    assert not halves[h], (letter, h)
                    halves[h] = True
                for ci in extra:
                    assert feats[ci][0] == "C"
        for s in range(4):
            if sides[s] is None:  # lado de campo: as duas metades precisam existir
                assert halves[2 * s] and halves[2 * s + 1], (letter, s)
            elif sides[s] == "R":
                assert halves[2 * s] and halves[2 * s + 1], (letter, s)
            else:
                assert not halves[2 * s] and not halves[2 * s + 1], (letter, s)


_validate()


class Orientation:
    """Uma peça numa rotação. Tudo pré-calculado para o motor do jogo."""

    __slots__ = ("letter", "tid", "rot", "edges", "feats", "side_feat", "half_feat", "key")

    def __init__(self, letter, tid, rot):
        self.letter = letter
        self.tid = tid
        self.rot = rot
        feats = []
        side_feat = [-1] * 4
        half_feat = [-1] * 8
        for i, (t, ports, extra) in enumerate(TILE_DEFS[letter][1]):
            if t in "CR":
                rp = tuple((s + rot) % 4 for s in ports)
                for s in rp:
                    side_feat[s] = i
            elif t == "F":
                rp = tuple((h + 2 * rot) % 8 for h in ports)
                for h in rp:
                    half_feat[h] = i
            else:
                rp = ()
            feats.append((t, rp, extra))
        self.feats = tuple(feats)
        self.side_feat = tuple(side_feat)
        self.half_feat = tuple(half_feat)
        self.edges = tuple(
            feats[side_feat[s]][0] if side_feat[s] >= 0 else "F" for s in range(4)
        )
        # chave canônica para eliminar rotações equivalentes (peças simétricas)
        self.key = (
            self.edges,
            tuple(
                (t, tuple(sorted(p)), extra if t != "F" else len(extra))
                for t, p, extra in sorted(feats, key=lambda f: (f[0], sorted(f[1])))
            ),
        )


TILE_IDS = {letter: i for i, letter in enumerate(LETTERS)}
ORIENTS = []  # ORIENTS[tid] = lista de Orientation distintas
for _letter in LETTERS:
    seen = set()
    lst = []
    for _r in range(4):
        o = Orientation(_letter, TILE_IDS[_letter], _r)
        if o.key not in seen:
            seen.add(o.key)
            lst.append(o)
    ORIENTS.append(lst)

COUNTS = [TILE_DEFS[l][0] for l in LETTERS]
START_TID = TILE_IDS[START_LETTER]
