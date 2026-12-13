"""Experimentos do artigo. Rodar com PyPy:

    pypy3.11 experiments.py <experimento> [--workers 11]

Cada partida vira uma linha JSON em results/<experimento>.jsonl. O script é
retomável: partidas já registradas são puladas.

Experimentos
  pilot      : verificação rápida
  vsrandom   : réplica da Tab. IV (agentes como 2o jogador contra o aleatório)
  headtohead : réplica das Tabs. V-VII (partidas espelhadas)
  budget     : MCTS com orçamentos diferentes contra Star2.5 (custo x força)
  cparam     : sensibilidade à constante C (recompensa bruta, como no artigo)
  sims       : simulações por expansão s com orçamento fixo
  stability  : variabilidade da jogada recomendada entre sementes
  branching  : fator de ramificação ao longo da partida
"""

import argparse
import json
import os
import random
import sys
import time
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from carcassonne.agents import GreedyAgent, MCTSAgent, RandomAgent, Star25Agent  # noqa: E402
from carcassonne.game import Game, random_deck  # noqa: E402
from carcassonne.match import play_game  # noqa: E402

RESULTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def make_agent(spec, seed):
    kind = spec["kind"]
    kw = {k: v for k, v in spec.items() if k not in ("kind", "label")}
    if kind == "random":
        return RandomAgent(seed)
    if kind == "greedy":
        return GreedyAgent(seed)
    if kind == "star":
        return Star25Agent(seed=seed, **kw)
    if kind == "mcts":
        return MCTSAgent(seed=seed, **kw)
    if kind == "rave":
        return MCTSAgent(seed=seed, rave=True, **kw)
    raise ValueError(kind)


def label(spec):
    return spec.get("label") or spec["kind"]


def game_job(job):
    """job: dict com a, b (specs), deck_seed, swap (se True, b joga primeiro)."""
    deck = random_deck(random.Random(job["deck_seed"]))
    a = make_agent(job["a"], job["deck_seed"] * 7 + 1)
    b = make_agent(job["b"], job["deck_seed"] * 7 + 2)
    agents = [b, a] if job["swap"] else [a, b]
    t0 = time.time()
    r = play_game(agents, deck, trace=job.get("trace", False))
    ia = 1 if job["swap"] else 0  # índice do agente A
    out = dict(job)
    out.update({
        "score_a": r["scores"][ia],
        "score_b": r["scores"][1 - ia],
        "reward_a": r["scores"][ia] - r["scores"][1 - ia],
        "time_a": r["time"][ia],
        "time_b": r["time"][1 - ia],
        "iters_a": r["iters"][ia],
        "iters_b": r["iters"][1 - ia],
        "meeples_a": r["meeples_placed"][ia],
        "meeples_b": r["meeples_placed"][1 - ia],
        "twm_a": r["turns_with_meeple"][ia],
        "twm_b": r["turns_with_meeple"][1 - ia],
        "turns": r["turns"],
        "full_depth_a": r["full_depth"][ia],
        "full_depth_b": r["full_depth"][1 - ia],
        "wall": time.time() - t0,
    })
    if job.get("trace"):
        out["traj"] = [(s[ia], s[1 - ia]) for s in r["traj"]]
    return out


def key_of(job):
    return json.dumps({k: job[k] for k in ("group", "a", "b", "deck_seed", "swap")}, sort_keys=True)


def read_done(path):
    """Linhas já registradas em path (.jsonl). Uma última linha truncada (execução
    interrompida no meio da escrita) é removida do arquivo, para que a retomada
    não quebre nem grave a próxima partida colada a ela."""
    if not os.path.exists(path):
        return []
    with open(path, "rb") as f:
        data = f.read()
    lines = data.split(b"\n")
    # sem \n final, o último pedaço é uma escrita incompleta
    bad = lines.pop() != b""
    rows = []
    for i, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except ValueError:
            if i != len(lines) - 1:
                raise  # só a última linha pode estar truncada
            lines.pop()
            bad = True
    if bad:
        keep = sum(len(line) + 1 for line in lines)
        print(f"[{os.path.basename(path)}] descartando última linha truncada "
              f"({len(data) - keep} bytes)", flush=True)
        with open(path, "r+b") as f:
            f.truncate(keep)
    return rows


def run_jobs(name, jobs, workers):
    os.makedirs(RESULTS, exist_ok=True)
    path = os.path.join(RESULTS, name + ".jsonl")
    done = {key_of(j) for j in read_done(path)}
    todo = [j for j in jobs if key_of(j) not in done]
    # partidas mais caras primeiro, para equilibrar a carga
    todo.sort(key=lambda j: -j.get("cost", 1))
    print(f"[{name}] {len(jobs)} partidas, {len(todo)} a rodar", flush=True)
    t0 = time.time()
    with Pool(workers) as pool, open(path, "a") as f:
        for i, out in enumerate(pool.imap_unordered(game_job, todo), 1):
            f.write(json.dumps(out) + "\n")
            f.flush()
            print(f"[{name}] {i}/{len(todo)} {out['group']} A={out['reward_a']:+d} "
                  f"({time.time() - t0:.0f}s)", flush=True)


def mirrored(group, a, b, n_decks, seed0, cost=1, trace=False):
    jobs = []
    for d in range(n_decks):
        for swap in (False, True):
            jobs.append({"group": group, "a": a, "b": b, "deck_seed": seed0 + d,
                         "swap": swap, "cost": cost, "trace": trace})
    return jobs


# ---------------------------------------------------------------- specs
RND = {"kind": "random", "label": "Aleatorio"}
GREEDY = {"kind": "greedy", "label": "Guloso"}
STAR2 = {"kind": "star", "depth": 2, "probe": 1, "label": "Star2.5-d2"}
# profundidade 3 com aprofundamento iterativo: d=2 sempre, d=3 até 10^6 avaliações
STAR3 = {"kind": "star", "depth": 3, "probe": 1, "node_limit": 1_000_000, "label": "Star2.5-d3"}


def mcts(budget, C=3.0, s=1, scale=1.0, lab=None):
    return {"kind": "mcts", "budget": budget, "C": C, "s": s, "scale": scale,
            "label": lab or f"MCTS-{budget}"}


def rave(budget, C=3.0, s=1, b=10.0, lab=None):
    return {"kind": "rave", "budget": budget, "C": C, "s": s, "b": b,
            "label": lab or f"RAVE-{budget}"}


MAIN_BUDGET = 3000


def exp_jobs(name):
    if name == "pilot":
        return mirrored("pilot", mcts(300), STAR2, 2, 900)
    if name == "vsrandom":
        jobs = []
        for spec, cost, n in ((mcts(MAIN_BUDGET, lab="MCTS"), 3, 30), (rave(MAIN_BUDGET, lab="MCTS-RAVE"), 3, 30),
                              (STAR2, 1, 50), (GREEDY, 1, 50)):
            for d in range(n):
                # agente como 2o jogador, como na Tab. IV do artigo
                jobs.append({"group": label(spec), "a": spec, "b": RND, "deck_seed": 1000 + d,
                             "swap": True, "cost": cost})
        return jobs
    if name == "headtohead":
        jobs = []
        jobs += mirrored("MCTS x Star2.5", mcts(MAIN_BUDGET, lab="MCTS"), STAR2, 30, 2000, cost=3, trace=True)
        jobs += mirrored("MCTS-RAVE x Star2.5", rave(MAIN_BUDGET, lab="MCTS-RAVE"), STAR2, 30, 2000, cost=3, trace=True)
        jobs += mirrored("MCTS x MCTS-RAVE", mcts(MAIN_BUDGET, lab="MCTS"), rave(MAIN_BUDGET, lab="MCTS-RAVE"),
                         30, 3000, cost=6, trace=True)
        jobs += mirrored("MCTS x Star2.5-d3", mcts(MAIN_BUDGET, lab="MCTS"), STAR3, 10, 2500, cost=20, trace=True)
        return jobs
    if name == "budget":
        jobs = []
        for bud in (30, 100, 300, 1000, 3000):
            jobs += mirrored(f"budget={bud}", mcts(bud), STAR2, 25, 4000, cost=bud / 300 + 1)
        return jobs
    if name == "cparam":
        jobs = []
        for C in (0.0, 0.3, 3.0, 30.0, 300.0):
            jobs += mirrored(f"C={C:g}", mcts(1000, C=C, lab=f"MCTS-C{C:g}"), STAR2, 25, 5000, cost=4)
        return jobs
    if name == "sims":
        jobs = []
        for s in (1, 10, 100):
            jobs += mirrored(f"s={s}", mcts(3000, s=s, lab=f"MCTS-s{s}"), STAR2, 25, 6000, cost=10)
        return jobs
    raise ValueError(name)


# ------------------------------------------------------- estabilidade
def stability_job(job):
    rng = random.Random(job["state_seed"])
    g = Game()
    agent = RandomAgent(job["state_seed"])
    for _ in range(job["turn"]):
        if not g.draw_playable(rng):
            break
        g.play(agent.act(g))
    g.draw_playable(rng)
    out = []
    for rep in range(job["reps"]):
        ag = MCTSAgent(budget=job["budget"], seed=10_000 * rep + job["state_seed"])
        a = ag.act(g.copy())
        out.append({"action": list(map(str, a)), **ag.last_stats})
    return {**job, "n_actions": len(g.legal_actions()), "runs": out}


def run_stability(workers):
    os.makedirs(RESULTS, exist_ok=True)
    path = os.path.join(RESULTS, "stability.jsonl")
    jobs = []
    for st in range(24):
        for bud in (100, 300, 1000, 3000, 10000):
            jobs.append({"state_seed": 7000 + st, "turn": 10 + 2 * (st % 20), "budget": bud, "reps": 10})
    done = {(j["state_seed"], j["budget"]) for j in read_done(path)}
    todo = [j for j in jobs if (j["state_seed"], j["budget"]) not in done]
    todo.sort(key=lambda j: -j["budget"])
    with Pool(workers) as pool, open(path, "a") as f:
        for i, out in enumerate(pool.imap_unordered(stability_job, todo), 1):
            f.write(json.dumps(out) + "\n")
            f.flush()
            print(f"[stability] {i}/{len(todo)}", flush=True)


def run_branching():
    os.makedirs(RESULTS, exist_ok=True)
    rng = random.Random(11)
    rows = []
    for gi in range(200):
        g = Game()
        ag = RandomAgent(gi)
        while g.draw_playable(rng):
            rows.append({"game": gi, "turn": g.turn, "placements": len(g.placements()),
                         "actions": len(g.legal_actions()), "frontier": len(g.frontier)})
            g.play(ag.act(g))
    with open(os.path.join(RESULTS, "branching.json"), "w") as f:
        json.dump(rows, f)
    print("branching ok", len(rows))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("exp")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    args = ap.parse_args()
    if args.exp == "stability":
        run_stability(args.workers)
    elif args.exp == "branching":
        run_branching()
    else:
        run_jobs(args.exp, exp_jobs(args.exp), args.workers)
