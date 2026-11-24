"""Battle logs: how a battle was set up and every action in it, so it plays back exactly.

The core is deterministic, so a battle is its start (config + scenario + seed) and its actions.
A log keeps a snapshot of the abilities, units and the scenario as they were (after stat presets
and who-plays-whom), so tuning tactics/data/ later doesn't change an old log; the names for the
screen come with it too.

    {"version", "scenario", "seed", "meta": {...}, "abilities", "units", "scenarios", "names",
     "actions": [["move", "left"], ["use", "sword", 2], ...], "result": {"winner", "round"}}

`record` / `save` write one, `load` reads it back as (config, scenario key, seed, actions, data),
`play` steps through it with every action checked (a log that no longer fits the rules raises;
the screen then stops playing it back and hands the battle over). Fields dropped from the code
since are left out, so an old log still opens.
Written by the battle screen (runs/battles/) and the stall finder (runs/stalls/); played by
`python -m game.battle --replay <file>`.
"""
import json
import time
from dataclasses import asdict
from pathlib import Path

from tactics.config import UNIT_KEYS, Config, build
from tactics.core import Ability, step

VERSION = 1
RUNS = Path(__file__).resolve().parent.parent / "runs"


def record(cfg, key, seed, **meta):
    """The head of a log: everything needed to build the same battle again."""
    return {"version": VERSION, "scenario": key, "seed": seed, "meta": meta,
            "abilities": {k: asdict(a) for k, a in cfg.abilities.items()},
            "units": cfg.units, "scenarios": {key: cfg.scenarios[key]}, "names": cfg.names}


def save(path, head, actions, battle=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    result = None if battle is None else {"winner": battle.winner, "round": battle.round}
    data = {**head, "actions": [list(a) for a in actions], "result": result}
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def stamp(label):
    """A file name for a new log: time first, so a folder lists them in order."""
    return f"{time.strftime('%Y%m%d-%H%M%S')}_{label.replace(':', '-')}.json"


def _action(a):
    """JSON lists back into tuples (a cell target is a pair inside the action)."""
    return tuple(_action(x) if isinstance(x, list) else x for x in a)


def load(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if d.get("version") != VERSION:
        raise ValueError(f"{path}: log version {d.get('version')}, this code reads {VERSION}")
    known = set(Ability.__dataclass_fields__)
    abilities = {k: Ability(**{f: tuple(v) if isinstance(v, list) else v for f, v in a.items()
                               if f in known}) for k, a in d["abilities"].items()}
    units = {k: {f: v for f, v in u.items() if f in UNIT_KEYS} for k, u in d["units"].items()}
    cfg = Config(abilities, units, d["scenarios"], d.get("names", {}))   # fields since dropped: off
    return cfg, d["scenario"], d["seed"], [_action(a) for a in d["actions"]], d


def play(path):
    """The battle at the end of a log, every action checked against the rules."""
    cfg, key, seed, actions, _ = load(path)
    b = build(cfg, key, seed)
    for a in actions:
        b, _ = step(b, a)
    return b
