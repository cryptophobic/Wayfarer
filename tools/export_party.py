"""Export the heroes of the party for other engines (Unity's menu): who they are, their numbers
and what their abilities do, so the screen can show them without knowing the tactics rules.

    .venv/bin/python tools/export_party.py                 # -> exports/party.json
    .venv/bin/python tools/export_party.py --out DIR       # -> DIR/party.json

One document, plain for Unity's JsonUtility (objects, arrays, strings, numbers, bools; no nulls):

    {"format": "wayfarer-party", "version": 1,
     "heroes": [{"kind",                 # the unit key in tactics/data/units.json (knight, rogue...)
                 "nameUk", "nameEn",
                 "hp", "move", "initiative",
                 "shield",               # always 0: the shield has no store any more (kept for older readers)
                 "levels", "bonus",      # stances: how high the blow level goes and what a level adds; 0 = no stances
                 "spirit",               # spirit at the start; 0 = it never breaks
                 "roleUk",               # "Роль." from game_system/tactics/heroes/<hero>.md
                 "aboutEn",              # units.json "about", "" if none
                 "abilities": [{"key", "nameUk", "nameEn", "damage", "hits", "range", "area",
                                "whatUk", "whenUk",     # the hero file's table: what it does, when to use it
                                "aboutEn"}]}]}           # abilities.json "about"

The numbers come from tactics/data (the same the battles use); the Ukrainian descriptions from
the hero files, whose ability tables are | name | `key` | what it does | when to take it |.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

VERSION = 1
OUT = ROOT / "exports"
DATA = ROOT / "tactics" / "data"
HEROES = ROOT / "game_system" / "tactics" / "heroes"

# the party, in the order the menu lists it: unit key -> hero file
PARTY = (("knight", "gart"), ("rogue", "rhen"), ("mage", "kael"), ("monk", "eli"))


def _hero_file(name):
    """(role, {ability key: (what it does, when to take it)}) from a hero's file."""
    text = (HEROES / f"{name}.md").read_text(encoding="utf-8")
    role = ""
    m = re.search(r"^\*\*Роль\.\*\*\s*(.+?)(?:\n\s*\n)", text, re.S | re.M)
    if m:
        role = " ".join(m.group(1).split())
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[1].startswith("`") and cells[1].endswith("`"):
            rows[cells[1].strip("`")] = (cells[2], cells[3])
    return role, rows


def _plain(text, ability):
    """Markdown off: `taunt` becomes the ability's number for it (2), **bold** plain."""
    text = re.sub(r"`(\w+)`", lambda m: str(ability.get(m.group(1), m.group(1))), text)
    return text.replace("**", "")


def export():
    units = json.loads((DATA / "units.json").read_text(encoding="utf-8"))
    abilities = json.loads((DATA / "abilities.json").read_text(encoding="utf-8"))
    heroes = []
    for kind, file in PARTY:
        u = units[kind]
        role, rows = _hero_file(file)
        abs_ = []
        for key in u["abilities"]:
            a = abilities[key]
            what, when = (_plain(t, a) for t in rows.get(key, ("", "")))
            abs_.append({"key": key, "nameUk": a["name"]["uk"], "nameEn": a["name"]["en"],
                         "damage": a.get("damage", 0), "hits": a.get("hits", 1), "range": a.get("range", 1),
                         "area": a.get("area", 0), "whatUk": what, "whenUk": when, "aboutEn": a.get("about", "")})
        heroes.append({"kind": kind, "nameUk": u["name"]["uk"], "nameEn": u["name"]["en"],
                       "hp": u["hp"], "move": u["move"], "initiative": u["initiative"],
                       "shield": 0, "levels": u.get("levels", 3) if u.get("stances") else 0,
                       "bonus": u.get("bonus", 0.25) if u.get("stances") else 0.0, "spirit": u.get("spirit", 0) or (u["hp"] if u.get("fear") else 0),
                       "roleUk": role, "aboutEn": u.get("about", ""), "abilities": abs_})
    return {"format": "wayfarer-party", "version": VERSION, "heroes": heroes}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    doc = export()
    path = args.out / "party.json"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{path}: {', '.join(h['nameEn'] for h in doc['heroes'])}")


if __name__ == "__main__":
    main()
