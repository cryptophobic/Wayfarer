"""Small fixed battles to measure things on (lab/scenes.json).

A scene is a scenario in the engine's own format (board, rules, power, heroes, enemies; every
unit placed), with units and abilities taken from the game's data, so a scene always plays by the
game's current numbers. The lab adds its own plain units (lab/data: a warrior with nothing but a
blow), for building up from the simplest battle one mechanic at a time. Diagonal steps are on unless the scene's rules say otherwise, as in the
game's arenas. Two more keys: `rounds` (the battle is cut off after this many; 12 by
default) and `set` (overrides like the game's presets: {"wolf.hp": 4}).

A scene's name may carry changes, which is how a mechanic is switched off to see what it is worth:

    rogue_wolf                    the scene as written
    rogue_wolf-backstab           no hero has the backstab
    rogue_wolf-backstab-slip      ... nor the slip
    rogue_wolf+wolf.hp=4          an override on top (any key the game's --set takes)
"""
import json
import re
from dataclasses import dataclass
from pathlib import Path

from lab.engine import config

FILE = Path(__file__).parent / "scenes.json"
DATA = Path(__file__).parent / "data"    # the lab's own plain units and abilities, next to the game's
ROUNDS = 12
RULES = {"diagonal": True}               # as the game's arenas play now; a scene may say otherwise


@dataclass(frozen=True)
class Scene:
    name: str
    battle: object                       # the starting position (immutable, shared)
    rounds: int                          # the battle is cut off when this round is over

    @property
    def heroes(self):
        return [u for u in self.battle.units if u.side == 0]


def names():
    return list(json.loads(FILE.read_text(encoding="utf-8")))


def _number(v):
    for kind in (int, float):
        try:
            return kind(v)
        except ValueError:
            pass
    return v


def load(name):
    base, *changes = re.split(r"(?=[-+])", name)
    raw = json.loads(FILE.read_text(encoding="utf-8"))
    if base not in raw:
        raise ValueError(f"no scene {base!r}; know {sorted(raw)}")
    s = dict(raw[base])
    rounds, sets = s.pop("rounds", ROUNDS), dict(s.pop("set", {}))
    without = set()
    for c in changes:
        if c[0] == "-":
            without.add(c[1:])
        else:
            k, v = c[1:].split("=")
            sets[k] = _number(v)
    cfg, own = config.load(), config.load(DATA)
    cfg = config.Config({**cfg.abilities, **own.abilities}, {**cfg.units, **own.units}, {}, cfg.names)
    for a in without:
        if a not in cfg.abilities:
            raise ValueError(f"{name}: no ability {a!r}")
    s["heroes"] = [{**e, "abilities": [a for a in e.get("abilities", cfg.units[e["unit"]]["abilities"])
                                       if a not in without]} for e in s["heroes"]]
    s["board"] = {"blocked": [], **s.get("board", {})}       # no rocks unless the scene places them
    s["rules"] = {**RULES, **s.get("rules", {})}
    for e in s["heroes"] + s["enemies"]:
        if "at" not in e:
            raise ValueError(f"{name}: {e['unit']} has no `at`; a scene is a fixed position")
    cfg = config.Config(cfg.abilities, cfg.units, {name: s}, cfg.names)
    if "place.rounds" in sets:
        rounds = sets.pop("place.rounds")
    cfg = config.apply_params(cfg, sets)
    return Scene(name, config.build(cfg, name), rounds)
