"""Abilities, units (archetypes) and scenarios as JSON in tactics/data/, so they can be changed
and tried without touching code (the battle screen reloads them with R / Options).

abilities.json  name -> {name: {uk, en, ru}, damage, range, target, requires, weak_spot, hits, turns,
                         guard, calm, area, delay, surge, stance, taunt, exposes, rally,
                         rally_range, wait, slip, group,
                         about}
units.json      name -> {name: {uk, en, ru}, hp, move, initiative, abilities: [...], script,
                         knows: [unit kinds whose weak spots it knows], fear (how fast its
                         spirit falls, 0 = never breaks), spirit (what it starts with; its HP
                         by default), stances (true: the defense and attack stances and blow
                         levels in attack), levels, bonus, about}
scenarios.json  name -> {rules: {...}, board: {width, height, rocks: [min, max] | blocked: [[x, y]]},
                         power: the strength of the place (0 by default; spells with surge grow),
                         heroes: [entry], enemies: [entry], about}
                entry = {unit, at: [x, y], focus: unit name of a hero, plus any unit field to override}

`about` is a free comment anywhere. Unknown keys are errors, so typos don't pass silently.
"""
import json
import random
from dataclasses import dataclass, fields, replace
from pathlib import Path

from tactics.core import Ability, Rules, UnitSpec, new_battle
from tactics.script import SCRIPTS

DATA = Path(__file__).parent / "data"
ABILITY_KEYS = {f.name for f in fields(Ability)} - {"name"} | {"name", "about"}
UNIT_KEYS = {"name", "hp", "move", "initiative", "abilities", "script", "knows", "fear", "stances", "levels", "bonus",
             "grief", "grief_once", "spirit", "about"}
ENTRY_KEYS = UNIT_KEYS - {"name", "about"} | {"unit", "at", "focus"}
SCENARIO_KEYS = {"rules", "board", "power", "heroes", "enemies", "about"}
BOARD_KEYS = {"width", "height", "rocks", "blocked"}
RULE_KEYS = {f.name for f in fields(Rules)}


@dataclass
class Config:
    abilities: dict          # name -> Ability
    units: dict              # name -> raw dict
    scenarios: dict          # name -> raw dict
    names: dict              # unit or ability name -> {lang: word}

    def word(self, key, lang):
        return self.names.get(key, {}).get(lang, key)


def _check(where, d, allowed):
    extra = set(d) - allowed
    if extra:
        raise ValueError(f"{where}: unknown keys {sorted(extra)}; allowed {sorted(allowed)}")


def load(folder=DATA):
    folder = Path(folder)
    raw = {n: json.loads((folder / f"{n}.json").read_text(encoding="utf-8"))
           for n in ("abilities", "units", "scenarios")}
    names, abilities = {}, {}
    for key, a in raw["abilities"].items():
        _check(f"abilities.json {key}", a, ABILITY_KEYS)
        names[key] = a.get("name", {})
        kw = {k: v for k, v in a.items() if k not in ("name", "about")}
        if kw.get("target", "enemy") not in ("enemy", "self", "cell", "ally"):
            raise ValueError(f"abilities.json {key}: target must be 'enemy', 'self' or 'cell'")
        if kw.get("requires") not in (None, "unseen", "behind", "seen"):
            raise ValueError(f"abilities.json {key}: requires must be 'unseen', 'behind' or 'seen'")
        if kw.get("stance") not in (None, "defense", "attack"):
            raise ValueError(f"abilities.json {key}: stance must be 'defense' or 'attack'")
        abilities[key] = Ability(key, **kw)
    for key, u in raw["units"].items():
        _check(f"units.json {key}", u, UNIT_KEYS)
        names[key] = u.get("name", {})
    cfg = Config(abilities, raw["units"], raw["scenarios"], names)
    for key, s in cfg.scenarios.items():
        _check(f"scenarios.json {key}", s, SCENARIO_KEYS)
        _check(f"scenarios.json {key} rules", s.get("rules", {}), RULE_KEYS)
        _check(f"scenarios.json {key} board", s.get("board", {}), BOARD_KEYS)
        for e in s["heroes"] + s["enemies"]:
            _check(f"scenarios.json {key} {e.get('unit')}", e, ENTRY_KEYS)
            spec(cfg, e["unit"], e, where=f"scenarios.json {key}")
    return cfg


def spec(cfg, unit, overrides=(), where="units.json"):
    if unit not in cfg.units:
        raise ValueError(f"{where}: unknown unit {unit!r}")
    d = {k: v for k, v in cfg.units[unit].items() if k not in ("name", "about")}
    d.update({k: v for k, v in dict(overrides).items() if k in UNIT_KEYS})
    for a in d["abilities"]:
        if a not in cfg.abilities:
            raise ValueError(f"{where}: {unit} has unknown ability {a!r}")
    if d.get("script") is not None and d["script"] not in SCRIPTS:
        raise ValueError(f"{where}: {unit} has unknown script {d['script']!r}; know {list(SCRIPTS)}")
    d["abilities"] = tuple(cfg.abilities[a] for a in d["abilities"])
    d["knows"] = tuple(d.get("knows", ()))
    return UnitSpec(unit, **d)


def build(cfg, name, seed=0, rules=None, sets=()):
    """A new battle for scenario `name`. Positions without `at` and rocks are seeded random:
    heroes in the left three columns, enemies in the right three, rocks in between.
    rules: overrides on top of the scenario's; sets: ["troll.hp=220", "place.power=2", ...]."""
    s = cfg.scenarios[name]
    board = s.get("board", {})
    w, h = board.get("width", 15), board.get("height", 9)
    rng = random.Random(seed)
    taken = {tuple(e["at"]) for e in s["heroes"] + s["enemies"] if "at" in e}
    if "blocked" in board:
        blocked = [tuple(c) for c in board["blocked"]]
    else:
        lo, hi = board.get("rocks", [3, 8])
        middle = [(x, y) for x in range(4, w - 4) for y in range(h) if (x, y) not in taken]
        blocked = rng.sample(middle, rng.randint(lo, hi))
    placements, focus_names = [], []
    for side, team, cols in ((0, s["heroes"], range(0, 3)), (1, s["enemies"], range(w - 3, w))):
        free_cells = [(x, y) for x in cols for y in range(h) if (x, y) not in taken]
        for e in team:
            pos = tuple(e["at"]) if "at" in e else free_cells.pop(rng.randrange(len(free_cells)))
            sp = spec(cfg, e["unit"], e)
            for item in sets:
                kind, rest = item.split(".", 1)
                field, value = rest.split("=")
                if kind == sp.kind:
                    sp = replace(sp, **parse_params(f"{field}={value}"))
            placements.append((sp, side, pos))
            focus_names.append(e.get("focus"))
    hero_ids = {}
    for i, (sp, side, _) in enumerate(placements):
        if side == 0:
            hero_ids.setdefault(sp.kind, i)
    focus = {i: hero_ids[f] for i, f in enumerate(focus_names) if f in hero_ids}
    r = {**s.get("rules", {}), **(rules or {})}
    power = s.get("power", 0)
    for item in sets:
        if item.startswith("place.power="):
            power = int(item.split("=")[1])
    return new_battle(placements, Rules(**r), w, h, blocked, focus, power)


def parse_params(text):
    """'wolf.grief=1,wolf.script=steady' -> {'wolf.grief': 1, 'wolf.script': 'steady'} for
    apply_params (numbers become int or float, anything else stays a string)."""
    out = {}
    for item in filter(None, text.split(",")):
        k, v = item.split("=")
        for kind in (int, float):
            try:
                v = kind(v)
                break
            except ValueError:
                pass
        out[k.strip()] = v
    return out


def parse_rules(text):
    """'opportunity=0,unseen=any' -> {'opportunity': False, 'unseen': 'any'}"""
    out = {}
    for item in filter(None, text.split(",")):
        k, v = item.split("=")
        default = getattr(Rules(), k)
        out[k] = bool(int(v)) if isinstance(default, bool) else type(default)(v)
    return out


# --- demo arenas and stat presets (tactics/demo/) -------------------------------------------------
DEMO = Path(__file__).parent / "demo"
ARENA_KEYS = {"about", "board", "rules", "power", "heroes", "enemies", "stats"}
ARENA_ENTRY_KEYS = ENTRY_KEYS | {"control"}
STATS_KEYS = {"about", "arena", "set"}


def apply_params(cfg, params):
    """A Config with overrides applied, the same keys as a sweep's: 'unit.field' changes a unit,
    'ability.field' an ability, 'place.power' the strength of the place and 'place.enemies' how
    many of the listed enemies take part (the first N), in every scenario."""
    abilities, units = dict(cfg.abilities), {k: dict(v) for k, v in cfg.units.items()}
    scenarios = cfg.scenarios
    for key, value in params.items():
        name, field = key.split(".")
        if key == "place.power":
            scenarios = {k: {**s, "power": value} for k, s in scenarios.items()}
        elif key == "place.enemies":
            scenarios = {k: {**s, "enemies": s["enemies"][:value]} for k, s in scenarios.items()}
        elif name in abilities:
            if field not in ABILITY_KEYS - {"name", "about"}:
                raise ValueError(f"{key!r}: abilities have no field {field!r}")
            abilities[name] = replace(abilities[name], **{field: value})
        elif name in units:
            if field not in UNIT_KEYS - {"name", "about"}:
                raise ValueError(f"{key!r}: units have no field {field!r}")
            units[name][field] = value
        else:
            raise ValueError(f"unknown unit or ability in {key!r}")
    return Config(abilities, units, scenarios, cfg.names)


def _read(folder, name):
    path = Path(folder) / f"{name}.json"
    if not path.exists():
        known = sorted(p.stem for p in Path(folder).glob("*.json"))
        raise ValueError(f"no {path}; know {known}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_stats(name, demo=DEMO):
    """A stat preset: {about, arena: the arena it was made for, set: {"troll.hp": 20, ...}}."""
    s = _read(Path(demo) / "stats", name)
    _check(f"stats/{name}.json", s, STATS_KEYS)
    return s


def load_arena(cfg, name, stats=None, demo=DEMO):
    """A fixed demo arena from tactics/demo/arenas/<name>.json, with a stat preset applied (its
    own `stats`, or `stats` given here). Returns (config, scenario key, control): the config
    holds the arena as scenario 'arena:<name>'; control is the `control` of each entry in
    placement order (heroes, then enemies), None where the entry has none."""
    return add_arena(cfg, name, _read(Path(demo) / "arenas", name), stats, demo)


def add_arena(cfg, name, a, stats=None, demo=DEMO):
    """load_arena for an arena made on the spot (a dict in the arena file's format): a fight in
    the world, its board cut out of the map (game/encounter.py)."""
    where = f"arenas/{name}.json"
    _check(where, a, ARENA_KEYS)
    _check(f"{where} rules", a.get("rules", {}), RULE_KEYS)
    board = a.get("board", {})
    _check(f"{where} board", board, {"width", "height", "blocked"})
    w, h = board.get("width", 15), board.get("height", 9)
    walls = {tuple(c) for c in board.get("blocked", [])}
    taken = set()
    for c in walls:
        if not (0 <= c[0] < w and 0 <= c[1] < h):
            raise ValueError(f"{where}: wall {list(c)} is off the {w}x{h} board")
    for e in a["heroes"] + a["enemies"]:
        _check(f"{where} {e.get('unit')}", e, ARENA_ENTRY_KEYS)
        if "at" not in e:
            raise ValueError(f"{where}: {e['unit']} has no `at`; every unit of an arena is placed")
        c = tuple(e["at"])
        if not (0 <= c[0] < w and 0 <= c[1] < h) or c in walls or c in taken:
            raise ValueError(f"{where}: {e['unit']} at {list(c)} is off the board, on a wall or "
                             f"on another unit")
        taken.add(c)
    control = [e.get("control") for e in a["heroes"] + a["enemies"]]
    scenario = {k: v for k, v in a.items() if k not in ("stats",)}
    scenario["board"] = {"width": w, "height": h, "blocked": [list(c) for c in sorted(walls)]}
    for side in ("heroes", "enemies"):
        scenario[side] = [{k: v for k, v in e.items() if k != "control"} for e in a[side]]
    key = f"arena:{name}"
    cfg = Config(cfg.abilities, cfg.units, {**cfg.scenarios, key: scenario}, cfg.names)
    preset = stats or a.get("stats")
    if preset:
        cfg = apply_params(cfg, load_stats(preset, demo)["set"])
    n = len(cfg.scenarios[key]["heroes"]) + len(cfg.scenarios[key]["enemies"])
    for e in cfg.scenarios[key]["heroes"] + cfg.scenarios[key]["enemies"]:
        spec(cfg, e["unit"], e, where=where)
    return cfg, key, control[:n]


CONTROLS = ("human", "agent")


def apply_control(cfg, key, control):
    """Who plays each unit of scenario `key`. control: one value per entry (heroes, then
    enemies; None = as the unit is: its script if it has one, else a human), each 'human',
    'agent' (the planner, for that unit's own side) or a script name. Returns (config, the
    indices of agent units); human and agent units lose their script."""
    s = dict(cfg.scenarios[key])
    entries = s["heroes"] + s["enemies"]
    agents, out = set(), []
    for i, (e, c) in enumerate(zip(entries, list(control) + [None] * len(entries))):
        e = dict(e)
        if c in CONTROLS:
            e["script"] = None
            if c == "agent":
                agents.add(i)
        elif c is not None:
            if c not in SCRIPTS:
                raise ValueError(f"control {c!r}: say human, agent or a script {list(SCRIPTS)}")
            e["script"] = c
        out.append(e)
    s["heroes"], s["enemies"] = out[:len(s["heroes"])], out[len(s["heroes"]):]
    return Config(cfg.abilities, cfg.units, {**cfg.scenarios, key: s}, cfg.names), agents


def parse_control(text, cfg, key, control=None):
    """'troll=human,rogue=agent' (by kind), 'heroes=agent', 'enemies=human' on top of `control`
    (one value per entry of scenario `key`)."""
    s = cfg.scenarios[key]
    entries = [(0, e) for e in s["heroes"]] + [(1, e) for e in s["enemies"]]
    out = list(control or [None] * len(entries))
    out += [None] * (len(entries) - len(out))
    for item in filter(None, text.split(",")):
        who, value = item.split("=")
        hit = False
        for i, (side, e) in enumerate(entries):
            if who == e["unit"] or who == ("heroes", "enemies")[side]:
                out[i], hit = value, True
        if not hit:
            raise ValueError(f"control {who!r}: no such unit in {key}")
    return out
