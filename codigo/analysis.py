"""Análise dos resultados: tabelas LaTeX, figuras PDF e resumo numérico.

    .venv-analise/bin/python analysis.py

Lê results/*.jsonl e escreve em ../artigo/figs, ../artigo/tabs e results/summary.json.
"""

import json
import math
import os
from collections import Counter, defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from scipy import stats  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
ART = os.path.join(HERE, "..", "artigo")
FIGS = os.path.join(ART, "figs")
TABS = os.path.join(ART, "tabs")
os.makedirs(FIGS, exist_ok=True)
os.makedirs(TABS, exist_ok=True)

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 8,
    "axes.titlesize": 8,
    "axes.labelsize": 8,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "legend.fontsize": 7,
    "axes.edgecolor": INK2,
    "axes.labelcolor": INK,
    "xtick.color": INK2,
    "ytick.color": INK2,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "lines.linewidth": 1.4,
    "pdf.fonttype": 42,
})
W1 = 3.4  # largura de uma coluna IEEE (pol.)

SUMMARY = {}


def load(name):
    path = os.path.join(RES, name + ".jsonl")
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return [json.loads(line) for line in f]


def fmt(x, d=2):
    s = f"{x:.{d}f}"
    return s.replace(".", "{,}")


def fmt_p(p):
    if p < 1e-4:
        e = int(math.floor(math.log10(p)))
        return f"$<10^{{{e + 1}}}$"
    return "$" + fmt(p, 3) + "$"


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 2
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return c - h, c + h


def wld(rows):
    w = sum(r["reward_a"] > 0 for r in rows)
    l_ = sum(r["reward_a"] < 0 for r in rows)
    d = sum(r["reward_a"] == 0 for r in rows)
    return w, l_, d


def binom_p(w, l_):
    if w + l_ == 0:
        return float("nan")
    return stats.binomtest(w, w + l_, 0.5).pvalue


def per_move(rows, key):
    # cada agente joga ~metade das jogadas
    return np.mean([r[key] / max(1, r["turns"] / 2) for r in rows])


def pairs_by_deck(rows):
    """{baralho: diferença de recompensa de A, média das duas partidas do baralho}."""
    by = defaultdict(dict)
    for r in rows:
        by[r["deck_seed"]][r["swap"]] = r["reward_a"]
    return {d: (v[False] + v[True]) / 2 for d, v in by.items() if len(v) == 2}


def pairs(rows):
    """Diferença de recompensa de A somada nas duas partidas de cada baralho."""
    return np.array(list(pairs_by_deck(rows).values()))


def friedman_p(rows, groups):
    """Teste de Friedman entre os níveis (groups), em blocos por baralho: todos os
    níveis de um experimento usam os mesmos baralhos e sementes (delineamento em blocos)."""
    cols = [pairs_by_deck([r for r in rows if r["group"] == g]) for g in groups]
    decks = sorted(set.intersection(*(set(c) for c in cols)))
    return float(stats.friedmanchisquare(*([c[d] for d in decks] for c in cols)).pvalue)


def mean_ci(x):
    x = np.asarray(x, float)
    if len(x) < 2:
        return float("nan"), float("nan")
    m = x.mean()
    h = stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / math.sqrt(len(x))
    return m, h


# ---------------------------------------------------------------- vs aleatório
def table_vsrandom():
    rows = load("vsrandom")
    if not rows:
        return
    order = ["MCTS", "MCTS-RAVE", "Star2.5-d3", "Star2.5-d2", "Guloso"]
    by = defaultdict(list)
    for r in rows:
        by[r["group"]].append(r)
    lines = []
    out = {}
    for g in order:
        rs = by.get(g)
        if not rs:
            continue
        rew = np.array([r["reward_a"] for r in rs], float)
        sc = np.array([r["score_a"] for r in rs], float)
        m, h = mean_ci(rew)
        t = per_move(rs, "time_a")
        w, l_, d = wld(rs)
        out[g] = {"n": len(rs), "reward": m, "ci": h, "sd": rew.std(ddof=1), "score": sc.mean(),
                  "wins": w, "time_move": t}
        name = g.replace("Star2.5-d", "Star2.5 ($d{=}$") + (")" if g.startswith("Star") else "")
        lines.append(f"{name} & {len(rs)} & ${fmt(m)} \\pm {fmt(h)}$ & {fmt(rew.std(ddof=1))} & "
                     f"{fmt(sc.mean())} & {w}/{len(rs)} & {fmt(t, 2)} \\\\")
    SUMMARY["vsrandom"] = out
    with open(os.path.join(TABS, "vsrandom.tex"), "w") as f:
        f.write("\n".join(lines) + "\n")


# --------------------------------------------------------- confrontos diretos
H2H = [("MCTS x Star2.5", "MCTS", "Star2.5 ($d{=}2$)"),
       ("MCTS-RAVE x Star2.5", "MCTS-RAVE", "Star2.5 ($d{=}2$)"),
       ("MCTS x MCTS-RAVE", "MCTS", "MCTS-RAVE"),
       ("MCTS x Star2.5-d3", "MCTS", "Star2.5 ($d{\\le}3$)")]


def table_h2h():
    rows = load("headtohead")
    if not rows:
        return
    lines = []
    lines2 = []
    out = {}
    for g, na, nb in H2H:
        rs = [r for r in rows if r["group"] == g]
        if not rs:
            continue
        first = [r for r in rs if not r["swap"]]
        second = [r for r in rs if r["swap"]]
        w, l_, d = wld(rs)
        w1 = wld(first)[0]
        w2 = wld(second)[0]
        p = binom_p(w, l_)
        pr = pairs(rs)
        pw = stats.wilcoxon(pr).pvalue if len(pr) > 5 and np.any(pr != 0) else float("nan")
        m1 = np.mean([r["reward_a"] for r in first]) if first else float("nan")
        m2 = np.mean([r["reward_a"] for r in second]) if second else float("nan")
        mp, hp = mean_ci(pr)
        lo, hi = wilson(w + 0.5 * d, len(rs))
        out[g] = {"n": len(rs), "w": w, "l": l_, "d": d, "w_first": w1, "n_first": len(first),
                  "w_second": w2, "n_second": len(second), "p_binom": p, "p_wilcoxon": pw,
                  "r_first": m1, "r_second": m2, "r_pair": mp, "r_pair_ci": hp,
                  "winrate": (w + 0.5 * d) / len(rs), "wilson": (lo, hi),
                  "meeples": (np.mean([r["meeples_a"] for r in rs]), np.mean([r["meeples_b"] for r in rs])),
                  "twm": (np.mean([r["twm_a"] / (r["turns"] / 2) for r in rs]),
                          np.mean([r["twm_b"] / (r["turns"] / 2) for r in rs])),
                  "time_move": (per_move(rs, "time_a"), per_move(rs, "time_b")),
                  "iters": (np.mean([r["iters_a"] for r in rs]), np.mean([r["iters_b"] for r in rs])),
                  "score": (np.mean([r["score_a"] for r in rs]), np.mean([r["score_b"] for r in rs])),
                  "full_depth_b": (np.mean([r["full_depth_b"] for r in rs]) if rs[0].get("full_depth_b") is not None else None),
                  "pair_sd": float(np.std(pr, ddof=1))}
        o = out[g]
        lines.append(
            f"{na} $\\times$ {nb} & {len(rs)} & {w1}/{len(first)} & {w2}/{len(second)} & "
            f"{w}/{l_}/{d} & ${fmt(m1)}$ / ${fmt(m2)}$ & {fmt_p(p)} & {fmt_p(pw)} \\\\")
        short = lambda x: x.replace("MCTS-RAVE", "RAVE").replace("Star2.5", "Star")
        lines2.append(
            f"{short(na)} $\\times$ {short(nb)} & {fmt(o['score'][0],1)} / {fmt(o['score'][1],1)} & "
            f"{fmt(o['meeples'][0],1)} / {fmt(o['meeples'][1],1)} & "
            f"{fmt(100*o['twm'][0],0)} / {fmt(100*o['twm'][1],0)} & "
            f"{fmt(o['time_move'][0],1)} / {fmt(o['time_move'][1],1)} \\\\")
    SUMMARY["h2h"] = out
    with open(os.path.join(TABS, "h2h.tex"), "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(TABS, "h2h_stats.tex"), "w") as f:
        f.write("\n".join(lines2) + "\n")
    fig_traj(rows)


def fig_traj(rows):
    rs = [r for r in rows if r["group"] == "MCTS x Star2.5" and r.get("traj")]
    if not rs:
        return
    fig, axes = plt.subplots(1, 2, figsize=(W1, 1.6), sharey=True)
    for ax, swap, title in ((axes[0], False, "MCTS joga primeiro"), (axes[1], True, "Star2.5 joga primeiro")):
        sub = [r for r in rs if r["swap"] == swap]
        L = min(len(r["traj"]) for r in sub)
        a = np.array([[t[0] for t in r["traj"][:L]] for r in sub], float)
        b = np.array([[t[1] for t in r["traj"][:L]] for r in sub], float)
        x = np.arange(1, L + 1)
        for arr, col, lab in ((a, BLUE, "MCTS"), (b, ORANGE, "Star2.5")):
            m = arr.mean(0)
            se = arr.std(0, ddof=1) / math.sqrt(len(arr))
            ax.fill_between(x, m - 1.96 * se, m + 1.96 * se, color=col, alpha=0.18, lw=0)
            ax.plot(x, m, color=col, label=lab)
        ax.set_title(title, color=INK)
        ax.set_xlabel("jogada")
        ax.set_xlim(1, L)
    axes[0].set_ylabel("pontuação virtual")
    axes[0].legend(frameon=False, loc="upper left")
    fig.tight_layout(pad=0.3)
    fig.savefig(os.path.join(FIGS, "traj.pdf"))
    plt.close(fig)
    # quando o MCTS passa a liderar (Star joga primeiro)
    sub = [r for r in rs if r["swap"]]
    L = min(len(r["traj"]) for r in sub)
    diff = np.array([[t[0] - t[1] for t in r["traj"][:L]] for r in sub], float).mean(0)
    lead = [i + 1 for i in range(L) if diff[i] > 0]
    SUMMARY["traj"] = {"star_first_mean_diff_min": float(diff.min()), "argmin": int(diff.argmin()) + 1,
                       "mcts_leads_from": lead[0] if lead else None, "L": L,
                       "mcts_first_mean_diff_half": float(np.array(
                           [[t[0] - t[1] for t in r["traj"][:L]] for r in rs if not r["swap"]]).mean(0)[L // 2])}


# --------------------------------------------------------------- orçamento
def winrate_series(rows, groups):
    xs, wr, lo, hi, rew, rci, tm = [], [], [], [], [], [], []
    for x, g in groups:
        rs = [r for r in rows if r["group"] == g]
        if not rs:
            continue
        w, l_, d = wld(rs)
        n = len(rs)
        a, b = wilson(w + 0.5 * d, n)
        m, h = mean_ci(pairs(rs))
        xs.append(x)
        wr.append((w + 0.5 * d) / n)
        lo.append(a)
        hi.append(b)
        rew.append(m)
        rci.append(h)
        tm.append(per_move(rs, "time_a"))
    return [np.array(v) for v in (xs, wr, lo, hi, rew, rci, tm)]


def fig_budget():
    rows = load("budget")
    if not rows:
        return
    budgets = sorted({int(r["group"].split("=")[1]) for r in rows})
    xs, wr, lo, hi, rew, rci, tm = winrate_series(rows, [(b, f"budget={b}") for b in budgets])
    fig, axes = plt.subplots(1, 2, figsize=(W1, 1.55))
    ax = axes[0]
    ax.fill_between(xs, lo * 100, hi * 100, color=BLUE, alpha=0.18, lw=0)
    ax.plot(xs, wr * 100, color=BLUE, marker="o", ms=3.5)
    ax.axhline(50, color=INK2, lw=0.8, ls="--")
    ax.set_xscale("log")
    ax.set_ylim(0, 100)
    ax.set_xlabel("simulações por jogada")
    ax.set_ylabel("vitórias do MCTS (%)")
    ax = axes[1]
    ax.plot(xs, tm, color=BLUE, marker="o", ms=3.5)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("simulações por jogada")
    ax.set_ylabel("tempo por jogada (s)")
    fig.tight_layout(pad=0.3)
    fig.savefig(os.path.join(FIGS, "budget.pdf"))
    plt.close(fig)
    SUMMARY["budget"] = {int(x): {"winrate": float(w), "lo": float(a), "hi": float(b), "reward": float(r),
                                  "reward_ci": float(c), "time_move": float(t)}
                         for x, w, a, b, r, c, t in zip(xs, wr, lo, hi, rew, rci, tm)}
    star_t = np.mean([per_move([r], "time_b") for r in rows])
    SUMMARY["budget_star_time"] = float(star_t)
    SUMMARY["budget_friedman_p"] = friedman_p(rows, [f"budget={int(x)}" for x in xs])


# ------------------------------------------------------------- parâmetro C
def fig_cparam():
    rows = load("cparam")
    if not rows:
        return
    cs = sorted({float(r["group"].split("=")[1]) for r in rows})
    xs, wr, lo, hi, rew, rci, tm = winrate_series(rows, [(c, f"C={c:g}") for c in cs])
    fig, ax = plt.subplots(figsize=(W1, 1.55))
    pos = np.arange(len(xs))
    ax.errorbar(pos, rew, yerr=rci, color=BLUE, marker="o", ms=3.5, capsize=2, lw=1.2)
    ax.axhline(0, color=INK2, lw=0.8, ls="--")
    ax.set_xticks(pos)
    ax.set_xticklabels([f"{c:g}" for c in xs])
    ax.set_xlabel("constante de exploração $C$")
    ax.set_ylabel("$\\bar r$ do MCTS (pontos)")
    lo_y = min(r - c for r, c in zip(rew, rci))
    hi_y = max(r + c for r, c in zip(rew, rci))
    ax.set_ylim(lo_y - 3, hi_y + 7)
    for p_, w, r, c in zip(pos, wr, rew, rci):
        ax.annotate(f"{100*w:.0f}% vit.", (p_, r + c + 1.2), ha="center", va="bottom", fontsize=6.5, color=INK2)
    fig.tight_layout(pad=0.3)
    fig.savefig(os.path.join(FIGS, "cparam.pdf"))
    plt.close(fig)
    SUMMARY["cparam"] = {float(x): {"winrate": float(w), "lo": float(a), "hi": float(b), "reward": float(r),
                                    "reward_ci": float(c)}
                         for x, w, a, b, r, c in zip(xs, wr, lo, hi, rew, rci)}
    # Friedman entre os valores de C (diferença pareada por baralho, blocos = baralhos)
    SUMMARY["cparam_friedman_p"] = friedman_p(rows, [f"C={c:g}" for c in cs])


# -------------------------------------------------------------- s por expansão
def table_sims():
    rows = load("sims")
    if not rows:
        return
    ss = sorted({int(r["group"].split("=")[1]) for r in rows})
    lines = []
    out = {}
    for s in ss:
        rs = [r for r in rows if r["group"] == f"s={s}"]
        w, l_, d = wld(rs)
        m, h = mean_ci(pairs(rs))
        it = np.mean([r["iters_a"] for r in rs])
        out[s] = {"n": len(rs), "w": w, "l": l_, "d": d, "reward": m, "ci": h, "iters": it,
                  "time_move": per_move(rs, "time_a")}
        lines.append(f"$s={s}$ & {fmt(it,0)} & {w}/{l_}/{d} & ${fmt(m)} \\pm {fmt(h)}$ \\\\")
    SUMMARY["sims"] = out
    SUMMARY["sims_friedman_p"] = friedman_p(rows, [f"s={s}" for s in ss])
    with open(os.path.join(TABS, "sims.tex"), "w") as f:
        f.write("\n".join(lines) + "\n")


# ------------------------------------------------------------- estabilidade
def fig_stability():
    rows = load("stability")
    if not rows:
        return
    budgets = sorted({r["budget"] for r in rows})
    agree, agree_ci, expanded, nact = [], [], [], []
    for b in budgets:
        rs = [r for r in rows if r["budget"] == b]
        ag = []
        ex = []
        for r in rs:
            acts = Counter(tuple(x["action"]) for x in r["runs"])
            ag.append(acts.most_common(1)[0][1] / len(r["runs"]))
            ex.append(np.mean([x.get("root_expanded", 1) / max(1, x.get("root_children", 1)) for x in r["runs"]]))
            nact.append(r["n_actions"])
        m, h = mean_ci(ag)
        agree.append(m)
        agree_ci.append(h)
        expanded.append(np.mean(ex))
    agree = np.array(agree)
    agree_ci = np.array(agree_ci)
    fig, ax = plt.subplots(figsize=(W1, 1.55))
    ax.fill_between(budgets, (agree - agree_ci) * 100, (agree + agree_ci) * 100, color=BLUE, alpha=0.18, lw=0)
    ax.plot(budgets, agree * 100, color=BLUE, marker="o", ms=3.5, label="concordância da jogada")
    ax.plot(budgets, np.array(expanded) * 100, color=ORANGE, marker="s", ms=3.5,
            label="filhos da raiz expandidos")
    ax.set_xscale("log")
    ax.set_ylim(0, 105)
    ax.set_xlabel("simulações por jogada")
    ax.set_ylabel("%")
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout(pad=0.3)
    fig.savefig(os.path.join(FIGS, "stability.pdf"))
    plt.close(fig)
    SUMMARY["stability"] = {int(b): {"agree": float(a), "ci": float(c), "expanded": float(e)}
                            for b, a, c, e in zip(budgets, agree, agree_ci, expanded)}
    SUMMARY["stability_n_actions"] = {"mean": float(np.mean(nact)), "min": int(min(nact)), "max": int(max(nact)),
                                      "states": len({r['state_seed'] for r in rows})}


# ------------------------------------------------------------- ramificação
def fig_branching():
    path = os.path.join(RES, "branching.json")
    if not os.path.exists(path):
        return
    with open(path) as f:
        rows = json.load(f)
    by = defaultdict(list)
    byp = defaultdict(list)
    for r in rows:
        by[r["turn"]].append(r["actions"])
        byp[r["turn"]].append(r["placements"])
    turns = sorted(by)
    mean_a = np.array([np.mean(by[t]) for t in turns])
    p10 = np.array([np.percentile(by[t], 10) for t in turns])
    p90 = np.array([np.percentile(by[t], 90) for t in turns])
    mean_p = np.array([np.mean(byp[t]) for t in turns])
    fig, ax = plt.subplots(figsize=(W1, 1.5))
    ax.fill_between(turns, p10, p90, color=BLUE, alpha=0.18, lw=0)
    ax.plot(turns, mean_a, color=BLUE, label="ações (posição + meeple)")
    ax.plot(turns, mean_p, color=ORANGE, label="só posições da peça")
    ax.set_xlabel("jogada")
    ax.set_ylabel("ações legais")
    ax.set_xlim(0, max(turns))
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout(pad=0.3)
    fig.savefig(os.path.join(FIGS, "branching.pdf"))
    plt.close(fig)
    allA = np.array([r["actions"] for r in rows])
    SUMMARY["branching"] = {"mean": float(allA.mean()), "median": float(np.median(allA)),
                            "p90": float(np.percentile(allA, 90)), "max": int(allA.max()),
                            "mean_placements": float(np.mean([r["placements"] for r in rows])),
                            "games": len({r["game"] for r in rows})}


if __name__ == "__main__":
    for fn in (fig_branching, fig_stability, fig_cparam, fig_budget, table_sims, table_vsrandom, table_h2h):
        try:
            fn()
            print("ok", fn.__name__)
        except Exception as e:  # noqa: BLE001
            print("FALHOU", fn.__name__, repr(e))
    with open(os.path.join(RES, "summary.json"), "w") as f:
        json.dump(SUMMARY, f, indent=1, default=float)
    print(json.dumps(SUMMARY, indent=1, default=float))
