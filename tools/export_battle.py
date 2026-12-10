"""A battle log (tactics/replay.py) played out for other engines: the board, and after every action
what happened (events) and where everyone stands (state). Unity plays this back without knowing
the rules; the rules stay in tactics/core.py.

    .venv/bin/python tools/export_battle.py tactics/demo/logs              # every log in a folder
    .venv/bin/python tools/export_battle.py LOG.json [...] [--out DIR]     # default exports/battles/

One document per log, `format` "wayfarer-battle":

    {"format", "version", "source": log file name, "scenario", "seed", "about",
     "board": {"width", "height", "blocked": [{"x", "y"}], "power"},
     "units": [{"id", "side", "kind", "label", "labelEn", "hp", "shield", "levels", "fear", "move",
                "initiative", "abilities"}],
     "abilities": [{"name", "uk", "en", "range", "area", "damage", "delay", "delay_turns"}],
     "start": STATE,
     "steps": [{"action": {"kind", "dir", "ability", "target", "x", "y", "ally"},
                "actor", "events": [EVENT], "state": STATE}],
     "result": {"winner", "round"}}

    STATE = {"round", "active", "mp", "winner", "queue", "next",
             "units": [{"id", "alive", "x", "y", "fx", "fy", "hp", "spirit", "shield", "stance", "level",
                        "trick", "focus", "casting", "cx", "cy", "cast_left", "held", "guarded", "winded"}]}
    Turn order: `queue` is who still acts this round, the active unit first (a unit that waited,
    Rhen's trick, stands at its end); `next` is the next round's order as it stands now (core's
    own ordering: Initiative, a rally, a sermon); deaths and new rallies or sermons may change it
    before the round comes. `trick` (Rhen): a trick (wait, slip) at hand.
    Stances (game_system/tactics/rules/gart_stances.md): `levels` > 0 marks a unit with stances
    and says how high its blow level goes; `level` is where it is now. The shield has no store
    any more and nobody is winded: `shield` is always 0 and `winded` false, kept so an older
    reader still parses the document.
    EVENT = {"type", "unit", "target", "ability", "amount", "x", "y", "note"}

Cells are board cells, y grows downwards (as in core). Missing ids are -1, missing cells -1,
missing strings "". An event's fields by type (the tuples of core.step):
    moved unit x y | dashed unit | used unit ability (target | x y) | guarded unit
    stance unit note=stance ("" = none) | level unit amount=level | turned/unmoved/held unit=who turns target=to whom
    rallied unit target=by amount | cast unit ability x y (target=ally it is tied to)
    landed unit ability x y | hit/opportunity unit=attacker ability target amount=damage
    blocked unit amount=soaked | woke unit | interrupted unit | calmed unit target
    wary unit (it has taken a once-per-enemy blow, the backstab, and won't take another)
    cooling unit ability (the ability rests: its cooldown has begun)
    died unit | yielded unit | shaken unit target=who fell amount note=near|alone|both
    sat unit | ended unit
An event of a type not listed keeps its type and its raw fields in `note`.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tactics import replay  # noqa: E402
from tactics.config import build  # noqa: E402
from tactics.core import _order, step  # noqa: E402

VERSION = 1
OUT = ROOT / "exports" / "battles"


def _labels(units, cfg, lang):
    """"Вовк", or "Вовк 2" when there are several: as the battle screen names them."""
    kinds = [u.spec.kind for u in units]
    out = {}
    for u in units:
        same = [x for x in units if x.spec.kind == u.spec.kind]
        n = same.index(u) + 1
        out[u.id] = cfg.word(u.spec.kind, lang) + (f" {n}" if kinds.count(u.spec.kind) > 1 else "")
    return out


def state(b, all_ids):
    here = {u.id: u for u in b.units}
    units = []
    for uid in all_ids:
        u = here.get(uid)
        if u is None:
            units.append({"id": uid, "alive": False})
            continue
        cast = u.casting[1] if u.casting else (-1, -1)
        units.append({"id": u.id, "alive": True, "x": u.pos[0], "y": u.pos[1],
                      "fx": u.facing[0], "fy": u.facing[1], "hp": u.hp, "spirit": u.spirit,
                      "shield": 0, "stance": u.stance or "", "level": u.level, "trick": u.trick,
                      "focus": -1 if u.focus is None else u.focus,
                      "casting": u.casting[0] if u.casting else "", "cx": cast[0], "cy": cast[1],
                      "cast_left": u.cast_left,
                      "held": u.held, "guarded": u.guarded, "winded": False})
    active = b.active
    return {"round": b.round, "active": -1 if active is None else active.id, "mp": b.mp,
            "winner": -1 if b.winner is None else b.winner,
            "queue": [] if b.winner is not None else [i for i in b.queue if i in here],
            "next": [] if b.winner is not None else list(_order(b.units)), "units": units}


def _cell(c):
    return {"x": c[0], "y": c[1]} if isinstance(c, tuple) else {}


def event(e):
    kind, args = e[0], e[1:]
    d = {"type": kind, "unit": -1, "target": -1, "ability": "", "amount": 0, "x": -1, "y": -1, "note": ""}
    if kind in ("dashed", "guarded", "woke", "interrupted", "died", "yielded",
                "sat", "ended", "wary"):
        d["unit"] = args[0]
    elif kind == "moved":
        d.update(unit=args[0], **_cell(args[1]))
    elif kind == "used":
        d.update(unit=args[0], ability=args[1])
        d.update(_cell(args[2])) if isinstance(args[2], tuple) else d.update(target=args[2])
    elif kind == "stance":
        d.update(unit=args[0], note=args[1] or "")
    elif kind in ("turned", "unmoved", "held", "calmed"):
        d.update(unit=args[0], target=args[1])
    elif kind == "rallied":
        d.update(unit=args[0], target=args[1], amount=args[2])
    elif kind in ("cast", "landed"):
        d.update(unit=args[0], ability=args[1], **_cell(args[2]))
        if len(args) > 3:
            d["target"] = args[3]
    elif kind in ("hit", "opportunity"):
        d.update(unit=args[0], ability=args[1], target=args[2], amount=args[3])
    elif kind == "cooling":
        d.update(unit=args[0], ability=args[1])
    elif kind == "gathers":
        d.update(unit=args[0], ability=args[1], amount=args[2])
    elif kind in ("blocked", "level"):
        d.update(unit=args[0], amount=args[1])
    elif kind == "shaken":
        d.update(unit=args[0], target=args[1], amount=args[2], note=args[3])
    else:
        d["note"] = json.dumps(args, ensure_ascii=False, default=str)
    return d


def action(a):
    d = {"kind": a[0], "dir": "", "ability": "", "target": -1, "x": -1, "y": -1, "ally": -1}
    if a[0] == "move":
        d["dir"] = a[1]
    elif a[0] == "use":
        d["ability"] = a[1]
        d.update(_cell(a[2])) if isinstance(a[2], tuple) else d.update(target=a[2])
        if len(a) > 3:
            d["ally"] = a[3]
    return d


def header(cfg, key, seed, b, source=""):
    """The document up to its steps: the board, the units, their abilities, the start."""
    ids = [u.id for u in b.units]
    uk, en = _labels(b.units, cfg, "uk"), _labels(b.units, cfg, "en")
    used = sorted({a.name for u in b.units for a in u.spec.abilities})
    return {
        "format": "wayfarer-battle", "version": VERSION, "source": source,
        "scenario": key, "seed": seed, "about": cfg.scenarios[key].get("about", ""),
        "board": {"width": b.width, "height": b.height, "power": b.power,
                  "blocked": [{"x": x, "y": y} for x, y in sorted(b.blocked)]},
        "units": [{"id": u.id, "side": u.side, "kind": u.spec.kind, "label": uk[u.id], "labelEn": en[u.id],
                   "hp": u.spec.hp, "shield": 0,
                   "levels": u.spec.levels if u.spec.stances else 0, "fear": u.spec.fear,
                   "move": u.spec.move, "initiative": u.spec.initiative,
                   "abilities": [a.name for a in u.spec.abilities]} for u in b.units],
        "abilities": [{"name": n, "uk": cfg.word(n, "uk"), "en": cfg.word(n, "en"),
                       "range": cfg.abilities[n].range, "area": cfg.abilities[n].area,
                       "damage": cfg.abilities[n].damage, "delay": bool(cfg.abilities[n].delay),
                       "delay_turns": int(cfg.abilities[n].delay)} for n in used],
        "start": state(b, ids),
        "steps": [],
    }


def record_step(b, a, ids):
    """Play one action: (the battle after it, its step for the document)."""
    actor = b.active.id
    b, events = step(b, a)
    return b, {"action": action(a), "actor": actor, "events": [event(e) for e in events], "state": state(b, ids)}


def export(path):
    cfg, key, seed, actions, raw = replay.load(path)
    b = build(cfg, key, seed)
    ids = [u.id for u in b.units]
    doc = header(cfg, key, seed, b, Path(path).name)
    for a in actions:
        b, st = record_step(b, a, ids)
        doc["steps"].append(st)
    doc["result"] = {"winner": -1 if b.winner is None else b.winner, "round": b.round}
    logged = raw.get("result")
    if logged and logged.get("winner") is not None and logged["winner"] != b.winner:
        raise ValueError(f"{path}: plays back to winner {b.winner}, the log says {logged['winner']}")
    return doc


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("logs", nargs="+", help="battle logs, or folders of them")
    ap.add_argument("--out", default=str(OUT), help="folder for the exports (default exports/battles/)")
    args = ap.parse_args()
    files = []
    for p in map(Path, args.logs):
        files += sorted(p.glob("*.json")) if p.is_dir() else [p]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for f in files:
        doc = export(f)
        target = out / f.name
        target.write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{target}  {len(doc['steps'])} steps, winner {doc['result']['winner']}, "
              f"round {doc['result']['round']}")


if __name__ == "__main__":
    main()
