"""Overnight parameter sweep (RULES_HISTORY.md §4 and §6, stage 2).

    .venv/bin/python tools/sweep.py --preset smoke --out runs/smoke      # a few minutes
    caffeinate -i .venv/bin/python tools/sweep.py --preset night --out runs/night
    .venv/bin/python tools/sweep.py --report runs/night                  # rewrite report.md only
    .venv/bin/python tools/sweep.py --recheck runs/night --out runs/check -n 100   # candidates again

Numbers, enemy behaviour and turn order are all variables. Every config of the grid is a set of
overrides on tactics/data/*.json ("troll.hp" changes a unit, "club.damage" an ability) for the
preset's scenario (`knight_rogue_vs_troll` unless the preset names another; SCENARIOS holds what
each scenario's goals check). Three stages, each on all cores:

  A  weak player (greedy, guessing the enemy script among ENEMY_SCRIPTS, narrowing the guesses
     from what it sees) on every config: a cheap first look.
  B  strong honest player (2 turns ahead, guessing) on configs picked from A: where the weak
     player wins sometimes but not always, spread over every (script, initiative) pair.
  C  the ladder for the best of B: the exploit finder (2 turns ahead, knows the script) and MCTS.

Goals (for the strong honest player, B; a scenario may set its own, as the random encounter knight_mage_vs_wolves does): heroes win 80-95%; 6-10 rounds; a win costs a teammate
in 20-50% of wins; every hero ability is used; for scenarios with spirit (design_notes.md §15),
30-70% of wins without a kill (`spared`: every beaten enemy yielded). The ladder (C): the weak player wins clearly less
than the strong one, the exploit finder no less. `distance` = how far a config is from the goals
(0 = all met). Results go to <out>/A.jsonl, B.jsonl, C.jsonl as they come, so a stopped run
resumes where it left off; <out>/report.md is rewritten after every stage.

`--recheck DIR` takes the configs of an earlier run whose strong-player numbers (win, rounds,
costly) met the goals and plays them again with every agent, n battles each: 10 battles per
config is a wide interval (80% is anywhere from about 49 to 94%), and rules may have changed since.
"""
import argparse
import hashlib
import itertools
import json
import os
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tactics.agents import Planner, play_battle  # noqa: E402
from tactics.config import apply_params, build, load  # noqa: E402
from tactics.mcts import MCTS  # noqa: E402
from tactics.script import SCRIPTS  # noqa: E402

SCENARIOS = {    # what the goals check per scenario: hero abilities, how B groups configs, spared wins
    "knight_rogue_vs_troll": dict(
        abilities=(("knight", "sword"), ("knight", "challenge"), ("knight", "block"),
                   ("rogue", "backstab"), ("rogue", "dagger"), ("rogue", "bow")),
        group=("troll.script", "troll.initiative"), spared=None),
    "monk_knight_vs_brigands": dict(
        abilities=(("monk", "calm"), ("monk", "sermon"), ("knight", "sword"), ("knight", "challenge")),
        group=("brigand.script", "brigand.fear"), spared=(0.30, 0.70)),
    # a random encounter (design_notes.md §15): easier and shorter than a key fight; no challenge
    # in the goals, wolves don't care whom they look at (finding 19)
    "knight_mage_vs_wolves": dict(
        abilities=(("knight", "sword"), ("knight", "block"), ("mage", "fire_wave"),
                   ("mage", "lightning")),
        group=("place.enemies", "wolf.script", "place.power"), spared=None,
        goals={"win": (0.90, 0.98), "rounds": (3.0, 6.0), "costly": (0.05, 0.25)}),
}
PRESETS = {
    "smoke": dict(grid={"troll.hp": [120, 160], "troll.initiative": [8, 12],
                        "troll.script": ["brute", "steady"]},
                  n=(4, 2, 2), b_max=4, c_max=2),
    "night": dict(grid={"troll.hp": [100, 120, 140, 160, 180, 200, 220, 240],
                        "club.damage": [10, 20, 30],
                        "troll.move": [2, 3, 4],
                        "troll.initiative": [8, 12, 16],
                        "troll.script": ["brute", "steady", "finisher", "nearest", "weakest"],
                        "knight.hp": [60, 80, 100],
                        "rogue.hp": [20, 30, 40]},
                  n=(12, 10, 10), b_max=600, c_max=60),
    # after finding 13: the dagger strikes twice; move and initiative mattered little, so move is
    # fixed at 3 and the troll may be tougher; more battles per config, fewer configs for B
    "night2": dict(grid={"troll.hp": [140, 160, 180, 200, 220, 240, 260, 280],
                         "club.damage": [10, 20, 30],
                         "troll.initiative": [8, 12, 16],
                         "troll.script": ["brute", "steady", "finisher", "nearest", "weakest"],
                         "knight.hp": [60, 80, 100],
                         "rogue.hp": [20, 30, 40]},
                   n=(20, 20, 20), b_max=400, c_max=40),
}
# after §10: agents narrow their guesses from what they see, so they can guess every script
PRESETS["night3"] = PRESETS["night2"]
# spirit (§15): a monk who never strikes and a knight against two brigands who can give up
PRESETS["spirit"] = dict(scenario="monk_knight_vs_brigands",
                         grid={"calm.calm": [10, 20, 30],
                               "calm.range": [1, 2],
                               "brigand.fear": [0.5, 1.0, 1.5],
                               "brigand.hp": [60, 80, 100],
                               "brigand.script": ["brute", "finisher", "nearest"],
                               "club.damage": [10, 20],
                               "monk.hp": [40, 60],
                               "knight.hp": [60, 80, 100]},
                         n=(20, 20, 20), b_max=400, c_max=40)
# the mage (§12): a knight and a mage against a pack of three wolves, the strength of the place
PRESETS["mage"] = dict(scenario="knight_mage_vs_wolves",
                       grid={"fire_wave.damage": [10, 20, 30],
                             "place.power": [0, 1, 2],
                             "wolf.hp": [40, 60, 80],
                             "wolf.fear": [0.0, 1.0, 2.0],
                             "wolf.script": ["nearest", "weakest", "finisher"],
                             "bite.damage": [10, 20],
                             "mage.hp": [30, 40, 50]},
                       n=(20, 20, 20), b_max=400, c_max=40)
# finding 19: the knight alone can't hold three wolves; try two (2x2), a tougher knight, fear that
# breaks the pack later
PRESETS["mage2"] = dict(scenario="knight_mage_vs_wolves",
                        grid={"place.enemies": [2, 3],
                              "knight.hp": [60, 80],
                              "wolf.fear": [0.5, 1.0],
                              "place.power": [0, 1, 2],
                              "wolf.hp": [40, 60, 80],
                              "wolf.script": ["nearest", "weakest", "finisher"],
                              "bite.damage": [10, 20]},
                        n=(20, 20, 20), b_max=400, c_max=40)
# stances: Gart against the pack, around the best of mage2 (the grid was the shield's store,
# RULES_HISTORY.md §13; since §20 it is how high his blow level goes)
PRESETS["stance"] = dict(scenario="knight_mage_vs_wolves",
                         grid={"knight.levels": [2, 3],
                               "place.enemies": [2, 3],
                               "wolf.fear": [0.5, 1.0],
                               "place.power": [0, 1, 2],
                               "wolf.hp": [60, 80],
                               "wolf.script": ["nearest", "weakest"],
                               "bite.damage": [10, 20]},
                         n=(20, 20, 20), b_max=400, c_max=40)
# the challenge no longer halves damage: the troll fight again, with the stances
PRESETS["stance_troll"] = dict(scenario="knight_rogue_vs_troll",
                               grid={"knight.levels": [2, 3],
                                     "troll.hp": [200, 230, 260],
                                     "club.damage": [10, 20],
                                     "troll.script": ["finisher", "brute"]},
                               n=(20, 20, 20), b_max=400, c_max=40)
# after Rhen's trick, the challenge as a status and the finisher that doesn't chase what it can't
# catch (RULES_HISTORY.md §14, findings 22-23): the troll at 20-23 got too easy, so heavier
PRESETS["troll2"] = dict(scenario="knight_rogue_vs_troll",
                         grid={"troll.hp": [230, 260, 290, 320],
                               "club.damage": [10, 20],
                               "troll.script": ["finisher", "brute"],
                               "troll.initiative": [10, 12]},
                         n=(20, 20, 20), b_max=400, c_max=40)
# troll2 sent only 3 configs to the strong player: the weak one either always lost or (finisher,
# Initiative 12) found the tank cycle and won in 15+ rounds; every config to B this time
PRESETS["troll3"] = dict(scenario="knight_rogue_vs_troll",
                         grid={"troll.hp": [260, 290, 320],
                               "club.damage": [10],
                               "troll.script": ["finisher", "brute"],
                               "troll.initiative": [10, 12]},
                         n=(20, 20, 20), b_max=12, c_max=12, every_b=True)
PRESETS["mage_smoke"] = dict(scenario="knight_mage_vs_wolves",
                             grid={"place.power": [0, 2], "wolf.fear": [0.0, 2.0]},
                             n=(4, 2, 2), b_max=4, c_max=2)
PRESETS["spirit_smoke"] = dict(scenario="monk_knight_vs_brigands",
                               grid={"calm.calm": [10, 30], "brigand.fear": [0.5, 1.5]},
                               n=(4, 2, 2), b_max=4, c_max=2)
GOALS = {"win": (0.80, 0.95), "rounds": (6.0, 10.0), "costly": (0.20, 0.50)}
ENEMY_SCRIPTS = ("brute", "steady", "finisher", "nearest", "weakest")   # every guess an agent tries
assert all(g in SCRIPTS for g in ENEMY_SCRIPTS)
AGENTS = {
    "weak": lambda seed: Planner(1, guesses=ENEMY_SCRIPTS),
    "strong": lambda seed: Planner(2, guesses=ENEMY_SCRIPTS),
    "exploit": lambda seed: Planner(2),
    "mcts": lambda seed: MCTS(300, seed=seed, guesses=ENEMY_SCRIPTS),
    # the strong player who wants to spare: each kill costs about as much as an enemy standing
    "pacifist": lambda seed: Planner(2, guesses=ENEMY_SCRIPTS, mercy=400),
}
MAX_ROUNDS = 30

_BASE = None


configure = apply_params   # the sweep's name for it


def config_id(params):
    return hashlib.sha1(json.dumps(params, sort_keys=True).encode()).hexdigest()[:12]


def play(task):
    """One config, one agent, n placements: the summary of those battles."""
    global _BASE
    if _BASE is None:
        _BASE = load()
    params, agent, n, scenario = task
    cfg = configure(_BASE, params)
    wins, costly, spared, rounds, unfinished = 0, 0, 0, [], 0
    used, taken = Counter(), Counter()
    for seed in range(n):
        b = build(cfg, scenario, seed)
        kind = {u.id: u.spec.kind for u in b.units}
        side = {u.id: u.side for u in b.units}
        f, log = play_battle(b, AGENTS[agent](seed), MAX_ROUNDS)
        rounds.append(f.round)
        dead = {side[e[1]] for e in log if e[0] == "died"}
        if f.winner == 0:
            wins += 1
            costly += 0 in dead
            spared += 1 not in dead
        elif f.winner is None:
            unfinished += 1
        for e in log:
            if e[0] == "used":
                used[f"{kind[e[1]]}.{e[2]}"] += 1
            elif e[0] in ("hit", "opportunity"):
                taken[kind[e[3]]] += e[4]
    return {"id": config_id(params), "params": params, "agent": agent, "n": n, "scenario": scenario,
            "win": wins / n, "costly": costly / wins if wins else 0.0,
            "spared": spared / wins if wins else 0.0,
            "rounds": sum(rounds) / n, "unfinished": unfinished / n,
            "used": {k: v / n for k, v in used.items()}, "taken": {k: v / n for k, v in taken.items()}}


def distance(r):
    """How far a strong player's result is from the goals; 0 means every goal is met."""
    d = 0.0
    sc = SCENARIOS[r.get("scenario", "knight_rogue_vs_troll")]
    goals = dict(goals_for(sc), **({"spared": sc["spared"]} if sc["spared"] else {}))
    for key, (lo, hi) in goals.items():
        v = r[key]
        d += max(0.0, lo - v, v - hi) / (hi - lo)
    for kind, ability in sc["abilities"]:
        d += max(0.0, 0.3 - r["used"].get(f"{kind}.{ability}", 0.0))
    return round(d, 3)


def goals_for(sc):
    return dict(GOALS, **sc.get("goals", {}))


def read(path):
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            out[(r["id"], r["agent"])] = r
    return out


def run_stage(name, tasks, path, workers):
    done = read(path)
    todo = [t for t in tasks if (config_id(t[0]), t[1]) not in done]
    print(f"stage {name}: {len(tasks)} tasks, {len(tasks) - len(todo)} already done", flush=True)
    if todo:
        start = time.time()
        with Pool(workers) as pool, path.open("a", encoding="utf-8") as f:
            for i, r in enumerate(pool.imap_unordered(play, todo, chunksize=1), 1):
                f.write(json.dumps(r) + "\n")
                f.flush()
                done[(r["id"], r["agent"])] = r
                if i % 25 == 0 or i == len(todo):
                    el = time.time() - start
                    print(f"  {name}: {i}/{len(todo)}  {el / 60:.0f} min, about "
                          f"{el / i * (len(todo) - i) / 60:.0f} min left", flush=True)
    return done


def meets_numbers(r):
    goals = goals_for(SCENARIOS[r.get("scenario", "knight_rogue_vs_troll")])
    return all(lo <= r[key] <= hi for key, (lo, hi) in goals.items())


def recheck(src, out, n, workers):
    B = read(src / "B.jsonl")
    picked = [r for r in B.values() if r["agent"] == "strong" and meets_numbers(r)]
    print(f"recheck: {len(picked)} configs from {src}, {n} battles per agent", flush=True)
    out.mkdir(parents=True, exist_ok=True)
    for stage, agents in (("A", ("weak",)), ("B", ("strong",)), ("C", ("exploit", "mcts"))):
        run_stage(stage, [(r["params"], a, n, r.get("scenario", "knight_rogue_vs_troll"))
                          for r in picked for a in agents], out / f"{stage}.jsonl", workers)
        report(out, f"recheck of {src.name}")


def pick_for_b(a_results, b_max, group, rounds=(4, 14), win=(0.2, 0.9)):
    """Configs where the weak player wins sometimes but not always, spread evenly over every
    combination of the `group` params (e.g. script and initiative), closest to a coin flip first."""
    groups = defaultdict(list)
    for r in a_results:
        if win[0] <= r["win"] <= win[1] and rounds[0] <= r["rounds"] <= rounds[1]:
            p = r["params"]
            groups[tuple(p.get(k) for k in group)].append(r)
    for g in groups.values():
        g.sort(key=lambda r: abs(r["win"] - 0.55))
    picked = []
    for i in itertools.count():
        layer = [g[i] for g in groups.values() if i < len(g)]
        if not layer or len(picked) >= b_max:
            break
        picked += layer[:b_max - len(picked)]
    return picked


def report(out, preset):
    A, B, C = (read(out / f"{s}.jsonl") for s in "ABC")
    by_id = defaultdict(dict)
    for res in (A, B, C):
        for (cid, agent), r in res.items():
            by_id[cid][agent] = r
    rows = [(distance(v["strong"]), cid, v) for cid, v in by_id.items() if "strong" in v]
    rows.sort(key=lambda x: x[0])
    scenario = next((r.get("scenario") for r in A.values()), None) or "knight_rogue_vs_troll"
    spirit = bool(SCENARIOS[scenario]["spared"])
    g = goals_for(SCENARIOS[scenario])
    pct = lambda key: f"{g[key][0]:.0%}-{g[key][1]:.0%}"
    lines = [f"# Sweep report: {out.name}", "",
             f"Scenario `{scenario}`, preset `{preset}`. Configs: A {len(A)}, B {len(B)}, "
             f"C {len(C) // 2 if C else 0}.", "",
             "Goals for the strong honest player (2 turns ahead, guessing the script): "
             f"win {pct('win')}, {g['rounds'][0]:g}-{g['rounds'][1]:g} rounds, "
             f"a teammate lost in {pct('costly')} of wins, every hero ability used"
             + (", 30-70% of wins without a kill" if spirit else "") + ". `dist` 0 = all met.", "",
             "| dist | params | weak win | strong win | rounds | costly wins |"
             + (" no kill |" if spirit else "") + " exploit win | MCTS win |",
             "|---|---|---|---|---|---|" + ("---|" if spirit else "") + "---|---|"]
    for d, cid, v in rows[:30]:
        p = ", ".join(f"{k}={x}" for k, x in sorted(v["strong"]["params"].items()))
        s = v["strong"]
        cell = lambda agent: f"{v[agent]['win']:.0%}" if agent in v else "-"
        lines.append(f"| {d} | {p} | {cell('weak')} | {s['win']:.0%} | {s['rounds']:.1f} | "
                     f"{s['costly']:.0%} | " + (f"{s.get('spared', 0):.0%} | " if spirit else "")
                     + f"{cell('exploit')} | {cell('mcts')} |")
    good = [v["strong"]["params"] for d, _, v in rows if d == 0]
    lines += ["", f"Configs meeting every goal: {len(good)} of {len(rows)} tried by the strong player."]
    if good:
        lines += ["", "How often each value appears among them:", ""]
        for key in sorted(good[0]):
            counts = Counter(p[key] for p in good)
            lines.append(f"- {key}: " + ", ".join(f"{k} x{c}" for k, c in sorted(counts.items(), key=str)))
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"report: {out / 'report.md'} ({len(good)} configs meet every goal)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preset", default="smoke", choices=PRESETS)
    ap.add_argument("--out", default="runs/smoke")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--report", metavar="DIR", help="only rewrite the report of a run")
    ap.add_argument("--recheck", metavar="DIR", help="replay the candidates of a run with every agent")
    ap.add_argument("-n", type=int, default=100, help="battles per agent for --recheck")
    args = ap.parse_args()
    if args.report:
        return report(Path(args.report), "?")
    if args.recheck:
        return recheck(Path(args.recheck), Path(args.out), args.n, args.workers)
    pre = PRESETS[args.preset]
    scenario = pre.get("scenario", "knight_rogue_vs_troll")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    keys = sorted(pre["grid"])
    grid = [dict(zip(keys, vals)) for vals in itertools.product(*(pre["grid"][k] for k in keys))]
    na, nb, nc = pre["n"]
    print(f"{len(grid)} configs, {args.workers} workers", flush=True)

    A = run_stage("A", [(p, "weak", na, scenario) for p in grid], out / "A.jsonl", args.workers)
    report(out, args.preset)
    g = goals_for(SCENARIOS[scenario])            # the weak player's window around the goals
    if pre.get("every_b"):                        # the weak player is no guide here: all to B
        window = dict(rounds=(0, 999), win=(0.0, 1.0))
    else:
        window = dict(rounds=(g["rounds"][0] - 2, g["rounds"][1] + 4), win=(0.2, max(0.9, g["win"][1])))
    chosen = pick_for_b([r for (cid, ag), r in A.items() if ag == "weak"], pre["b_max"],
                        SCENARIOS[scenario]["group"], **window)
    B = run_stage("B", [(r["params"], "strong", nb, scenario) for r in chosen], out / "B.jsonl",
                  args.workers)
    report(out, args.preset)
    best = sorted((r for r in B.values()), key=distance)[:pre["c_max"]]
    tasks = [(r["params"], agent, nc, scenario) for r in best for agent in ("exploit", "mcts")]
    run_stage("C", tasks, out / "C.jsonl", args.workers)
    report(out, args.preset)


if __name__ == "__main__":
    main()
