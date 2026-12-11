"""Export the heroes of the party for other engines (Unity's menu): who they are, their numbers
and what their abilities do, so the screen can show them without knowing the tactics rules.

    .venv/bin/python tools/export_party.py                 # -> exports/party.json
    .venv/bin/python tools/export_party.py --out DIR       # -> DIR/party.json

One document, plain for Unity's JsonUtility (objects, arrays, strings, numbers, bools; no nulls):

    {"format": "wayfarer-party", "version": 1,
     "heroes": [{"kind",                 # the unit key in tactics/data/units.json (knight, rogue...)
                 "nameUk", "nameEn", "nameRu",
                 "hp", "move", "initiative",
                 "shield",               # always 0: the shield has no store any more (kept for older readers)
                 "levels", "bonus",      # stances: how high the blow level goes and what a level adds; 0 = no stances
                 "spirit",               # spirit at the start; 0 = it never breaks
                 "roleUk",               # "Роль." from game_system/tactics/heroes/<hero>.md
                 "roleEn", "roleRu",     # its translation (tools/party_text.json), "" if out of date
                 "aboutEn",              # units.json "about", "" if none
                 "abilities": [{"key", "nameUk", "nameEn", "nameRu", "damage", "hits", "range", "area",
                                "whatUk", "whenUk",     # the hero file's table: what it does, when to use it
                                "whatEn", "whenEn", "whatRu", "whenRu",   # translated, "" if out of date
                                "aboutEn"}]}]}           # abilities.json "about"

The numbers come from tactics/data (the same the battles use); the Ukrainian descriptions from
the hero files, whose ability tables are | name | `key` | what it does | when to take it |.
English and Russian for those come from tools/party_text.json, which keeps the Ukrainian it was
translated from: when a hero file changes, the old translation is left out ("", the reader falls
back to Ukrainian) and the export says which. Translate the new text there by hand.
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
TRANSLATIONS = ROOT / "tools" / "party_text.json"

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
    """Markdown off: `taunt` becomes the ability's number for it (2), a flag (`once`) goes with
    its brackets, **bold** and *italics* plain."""
    def value(m):
        v = ability.get(m.group(1), m.group(1))
        return "" if isinstance(v, bool) else str(v)
    text = re.sub(r"`(\w+)`", value, text)
    return text.replace(" ()", "").replace("*", "")


def _translated(entry, uk, stale, where):
    """(en, ru) of a text from party_text.json, or ("", "") if it was made from other Ukrainian."""
    if not entry:
        stale.append(f"{where}: no translation")
        return "", ""
    if entry["uk"] != uk:
        stale.append(f"{where}: the Ukrainian changed")
        return "", ""
    return entry["en"], entry["ru"]


def export(stale=None):
    """The document; `stale` (a list) collects the texts whose translation is out of date."""
    stale = [] if stale is None else stale
    units = json.loads((DATA / "units.json").read_text(encoding="utf-8"))
    abilities = json.loads((DATA / "abilities.json").read_text(encoding="utf-8"))
    texts = json.loads(TRANSLATIONS.read_text(encoding="utf-8"))
    heroes = []
    for kind, file in PARTY:
        u = units[kind]
        role, rows = _hero_file(file)
        tr = texts.get(file, {})
        role_en, role_ru = _translated(tr.get("role"), role, stale, f"{file} role")
        abs_ = []
        for key in u["abilities"]:
            a = abilities[key]
            raw = rows.get(key, ("", ""))
            what, when = (_plain(t, a) for t in raw)
            words = {}
            for field, uk in zip(("what", "when"), raw):
                en, ru = _translated(tr.get("abilities", {}).get(key, {}).get(field), uk, stale, f"{file} {key} {field}")
                words[field] = (_plain(en, a), _plain(ru, a))
            abs_.append({"key": key, "nameUk": a["name"]["uk"], "nameEn": a["name"]["en"], "nameRu": a["name"]["ru"],
                         "damage": a.get("damage", 0), "hits": a.get("hits", 1), "range": a.get("range", 1),
                         "area": a.get("area", 0), "whatUk": what, "whenUk": when, "aboutEn": a.get("about", ""),
                         "whatEn": words["what"][0], "whenEn": words["when"][0],
                         "whatRu": words["what"][1], "whenRu": words["when"][1]})
        heroes.append({"kind": kind, "nameUk": u["name"]["uk"], "nameEn": u["name"]["en"], "nameRu": u["name"]["ru"],
                       "hp": u["hp"], "move": u["move"], "initiative": u["initiative"],
                       "shield": 0, "levels": u.get("levels", 3) if u.get("stances") else 0,
                       "bonus": u.get("bonus", 0.25) if u.get("stances") else 0.0, "spirit": u.get("spirit", 0) or (u["hp"] if u.get("fear") else 0),
                       "roleUk": _plain(role, {}), "aboutEn": u.get("about", ""),
                       "roleEn": _plain(role_en, {}), "roleRu": _plain(role_ru, {}),
                       "abilities": abs_})
    return {"format": "wayfarer-party", "version": VERSION, "heroes": heroes}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    stale = []
    doc = export(stale)
    path = args.out / "party.json"
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{path}: {', '.join(h['nameEn'] for h in doc['heroes'])}")
    for s in stale:
        print(f"  untranslated ({TRANSLATIONS.name}): {s}")


if __name__ == "__main__":
    main()
