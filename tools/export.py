"""Export a generated world as JSON documents for other engines (Unity).

    .venv/bin/python tools/export.py 42                    # -> exports/world_42/
    .venv/bin/python tools/export.py 42 --out some/dir     # -> some/dir/{manifest,geometry,entities}.json

A world is a folder of documents, split by how they live, not by entity type:

    manifest.json   which documents make up the world
    geometry.json   the map: big, never changes during play
    entities.json   what stands on the map: small, the starting state that a save game changes

The shape is plain on purpose, so Unity's JsonUtility can read it into [Serializable] classes:
only objects, arrays, strings, ints and bools, no maps keyed by name, no nulls (-1 / "" instead).
Every document starts with "format", "version" and "seed"; the reader checks that all of a
world's documents carry the manifest's seed. Bump a document's version when its shape changes.
New kinds of documents (units, content, text) are new entries in the manifest's "files";
readers ignore kinds they don't know.

Coordinates are tiles: x to the right, y DOWN (row-major, tile index = y * tileWidth + x), as in
the pygame game. In Unity a natural mapping is (x, y) -> world (x, 0, tileHeight - y).
The world is generated on a coarse grid of cells, each cell = cellSize x cellSize tiles; regions
own cells, and walls / doors between regions are whole cells, so they are 2 tiles thick.
Region ids are indices into geometry's "regions"; entities refer to regions by these ids.

manifest.json
  {"format": "wayfarer-manifest", "version": 1, "seed": 42,
   "files": [{"kind": "geometry", "path": "geometry.json"}, {"kind": "entities", "path": "entities.json"}]}

geometry.json
  {"format": "wayfarer-geometry", "version": 1, "seed": 42,
   "tileWidth": 180, "tileHeight": 132, "cellSize": 2, "cellWidth": 90, "cellHeight": 66,
   "materials": [{"id": 0, "name": "grass", "walkable": true}, ...],
   "tiles": [ material id per tile, tileWidth * tileHeight of them ],
   "cellRegion": [ region id per cell, -1 = wall between regions (doors are wall cells too) ],
   "land": "" | one of the six lands (worldgen/data/lands.json),
   "regions": [{"id", "biome", "kind", "nameEn", "nameUk", "cells", "centerX", "centerY"}]}
                    # biome: one of the eight the rules know (meadow, forest, hills, lake, swamp, ruins,
                    # village, tower; under the ground: cave, crypt, mine, cellar, tunnel); kind: what the
                    # region is in its land (peat_bog, quarry, burnt_forest...), the biome itself with no land.
                    # Draw by kind, fall back to the biome.

dungeons.json       only with --dungeons (optional: a reader that does not know it shows the world above)
  {"format": "wayfarer-dungeons", "version": 1, "seed": 42,
   "surface": {"x", "y", "w", "h"},        # the tiles that are the world above; the rows below it in
                                           # geometry.json hold the dungeons, each in its own "sheet"
   "dungeons": [{"kind": "cave" | "crypt" | "mine" | "cellar" | "tunnel", "region", "sheet": {x, y, w, h},
                 "ways": [{"x", "y",              # the blocking tile above ("mouth": its material)
                           "toX", "toY",          # where you stand after going down
                           "footX", "footY",      # the blocking tile below ("foot")
                           "upX", "upY",          # where you stand after coming up
                           "region"}]}],          # the region above it stands in
   "foes": [{"region", "units": [{"unit", "x", "y"}],   # who holds a place, standing on these tiles
             "trigger": [{"x", "y"}],                    # stepping on one starts the battle
             "board": {x, y, w, h},                      # the tiles that are the battle's board, one tile = one cell
             "retreat": {"x", "y"}}]}                    # where a party that lost or fled finds itself

entities.json
  {"format": "wayfarer-entities", "version": 1, "seed": 42,
   "startRegion": 3, "finishRegion": 17,            # village and tower
   "spawn": {"x": .., "y": ..}, "goal": {"x": .., "y": ..},   # player start, tower entrance
   "doors": [{"id", "a", "b", "kind": "tree" | "shortcut", "x", "y",   # top-left tile of the 2x2 door
              "obstacle": "" | name, "obstacleUk", "opensFrom": -1 | region}],
   "items": [{"name", "nameUk", "region", "x", "y",       # where it lies at the start (2x2 cell)
              "spot": "" | name}],                          # the find-spot it hides in (optional field)
   "npcs": [{"name", "nameUk", "kind", "region", "x", "y"}],
   "spots": [{"name", "nameUk", "whereEn", "whereUk", "region", "x", "y",   # find-spots (catalog.SPOTS):
              "item": "" | name}]}                          # a boat, a shed... searched to find what is in
                                                            # it; "" = empty. Optional: older exports lack it.
                                                            # An item with a spot lies on the spot's cell.

rules.json          what the game's rules are in this world, so another engine can play it without
                    worldgen/rules.py; every sentence a verb says comes ready-made in both languages
  {"format": "wayfarer-rules", "version": 1, "seed": 42,
   "items": [{"name", "nameEn", "nameUk", "emits": [message], "foundEn", "foundUk",   # every item in this world
              "usesEn": [way], "usesUk": [way],     # what it can do: "burn", "спалити" (one per emit)
              "spent": bool}],                      # used up when it clears a lock (optional field)
   "locks": [{"door", "obstacle", "handles": [message],             # a door's obstacle and what clears it
              "reactions": [{"messages": [message], "en", "uk"}],   # said when an item with one of these clears it
              "blocksEn", "blocksUk", "blocksEmptyEn", "blocksEmptyUk"}],   # bumping into it (with / without items)
   "noEffect": [{"item", "door", "en", "uk"}],                      # every item that does nothing to a lock
   "recipes": [{"item", "ingredients": [name], "station": "" | name, "stationBiomes": [biome],
                "madeEn", "madeUk", "needStationEn", "needStationUk"}],
   "walkthrough": [{"round", "kind": "get" | "craft" | "open", "item", "region", "door", "items": [name]}]}
                    # the checker's playthrough (verify.solve): get item in region, craft item,
                    # open door with items; -1 / "" where a field does not apply

  The rules, as GameState plays them: an item is used on a lock; the first reaction whose messages meet
  the item's emits clears it (else noEffect). Crafting takes the ingredients (used up) and needs, if
  any, to stand in a region of a stationBiome. A shortcut (doors.kind) opens only from doors.opensFrom.
  An item with "spent" leaves the inventory when it clears a lock (a wrong use costs nothing); the
  others are tools and are never used up. Items hidden in a spot are found by searching it (dialogue.spots).

dialogue.json       what people and the game say, ready-made in both languages
  {"format": "wayfarer-dialogue", "version": 1, "seed": 42,
   "lines": [{"key", "en", "uk"}],          # intro, won, searchedAlready, nothingToUseOn, gateThisSide,
                                            # gateOtherSide, gateOpened, nothingToCraft, topicWho, topicWay, topicBye
   "npcs": [{"npc", "nameEn", "nameUk", "greetingEn", "greetingUk", "whoEn", "whoUk",   # npc: index into entities.npcs
             "wayEn", "wayUk", "wayNext": -1 | region,      # "where should I go?" and the region it names
             "facts": [{"kind": "obstacle" | "item" | "recipe", "item": "" | name, "region": -1 | r,
                        "door": -1 | id, "near": -1 | r, "far": -1 | r,
                        "topicEn", "topicUk", "textEn", "textUk"}]}],
   "spots": [{"spot", "foundEn", "foundUk", "emptyEn", "emptyUk"}]}   # spot: index into entities.spots

  Talking, as GameState does it: topics are who, way, every obstacle fact, and the item and recipe
  facts once one of that NPC's obstacle facts has been asked; then bye. Asking a fact writes it in the
  journal; asking the way and the facts names regions (wayNext and the finish, near/far/region).

Russian: every field with "Uk" (or a "uk" key) has a "Ru" ("ru") twin (regions nameRu; doors obstacleRu; items, npcs nameRu; spots nameRu, whereRu; rules
items nameRu, foundRu, usesRu; reactions and noEffect ru; locks blocksRu, blocksEmptyRu; recipes
madeRu, needStationRu; dialogue lines ru; npcs nameRu, greetingRu, whoRu, wayRu; facts topicRu,
textRu; spots foundRu, emptyRu).

Every world is solvable by construction (worldgen/verify.py); the export changes nothing in it.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from game.text import LANGUAGES  # noqa: E402
from worldgen import generate, solve  # noqa: E402
from worldgen.rules import STATIONS, send  # noqa: E402
from game.text import RU_SPOTS, RU_WAYS, UK_WAYS  # noqa: E402
from worldgen.regions import WALL  # noqa: E402
from worldgen.catalog import SPOTS  # noqa: E402
from worldgen.terrain import MATERIALS  # noqa: E402
from worldgen.lands import LANDS  # noqa: E402

CELL = 2

# what an item's message lets you do, for a menu (Ukrainian: game.text.UK_WAYS, plus the weapon's blow)
EN_WAYS = {"FIRE": "burn", "CUT": "cut through", "CHOP": "chop", "LIGHT": "light the way",
           "WATER": "put out a fire", "FOOD": "feed", "DIG": "dig", "CLIMB": "climb",
           "MUSIC": "lull to sleep", "GOLD": "bribe", "HIT": "hit"}
UK_MORE = {"HIT": "вдарити"}
RU_MORE = {"HIT": "ударить"}
VERSIONS = {"manifest": 1, "geometry": 1, "entities": 1, "rules": 1, "dialogue": 1, "dungeons": 1}
# Russian came later as fields beside the Ukrainian ones ("nameRu", "ru"...): readers that don't
# know them skip them, so the versions stay.


def header(kind, seed):
    return {"format": f"wayfarer-{kind}", "version": VERSIONS[kind], "seed": seed}


def export(w):
    """The world's documents: {"manifest": ..., "geometry": ..., "entities": ...}."""
    en, uk, ru = LANGUAGES["en"](w), LANGUAGES["uk"](w), LANGUAGES["ru"](w)

    def cell_xy(c):
        return {"x": c % w.width * CELL, "y": c // w.width * CELL}

    def tile_xy(t):
        return {"x": t % w.tw, "y": t // w.tw}

    regions = []
    for r, cells in enumerate(w.regions):
        xs = [c % w.width * CELL + 1 for c in cells]
        ys = [c // w.width * CELL + 1 for c in cells]
        regions.append({"id": r, "biome": w.biomes[r], "kind": w.kinds[r] if w.land else w.biomes[r], "nameEn": en.region(r), "nameUk": uk.region(r), "nameRu": ru.region(r),
                        "cells": len(cells), "centerX": round(sum(xs) / len(xs)),
                        "centerY": round(sum(ys) / len(ys))})
    geometry = {
        **header("geometry", w.seed),
        "land": w.land,
        "tileWidth": w.tw, "tileHeight": w.th, "cellSize": CELL,
        "cellWidth": w.width, "cellHeight": w.height,
        "materials": [{"id": i, "name": m.name, "walkable": m.walkable} for i, m in enumerate(MATERIALS)],
        "tiles": list(w.tiles),
        "cellRegion": [-1 if o == WALL else o for o in w.owner],
        "regions": regions,
    }

    doors = []
    for e in w.edges:
        if e.kind not in ("tree", "shortcut"):
            continue
        top = min(w.door_tiles[e.id])
        doors.append({"id": e.id, "a": e.a, "b": e.b, "kind": e.kind, **tile_xy(top),
                      "obstacle": e.obstacle.name if e.obstacle else "",
                      "obstacleUk": uk.obstacle(e.obstacle) if e.obstacle else "",
                      "obstacleRu": ru.obstacle(e.obstacle) if e.obstacle else "",
                      "opensFrom": -1 if e.opens_from is None else e.opens_from})
    entities = {
        **header("entities", w.seed),
        "startRegion": w.start, "finishRegion": w.finish,
        "spawn": tile_xy(w.spawn), "goal": tile_xy(w.goal),
        "doors": doors,
        "items": [{"name": name, "nameUk": uk.item(name), "nameRu": ru.item(name), "region": r, **cell_xy(c),
                   "spot": (w.spot_of(name).name if w.spot_of(name) else "")}
                  for name, (r, c) in sorted(w.items.items())],
        "npcs": [{"name": n.name, "nameUk": uk.npc(n), "nameRu": ru.npc(n), "kind": n.kind, "region": n.region, **cell_xy(n.cell)}
                 for n in w.npcs],
        "spots": [{"name": s.name, "nameUk": SPOTS[s.name].uk, "nameRu": RU_SPOTS[s.name][0],
                   "whereEn": SPOTS[s.name].where, "whereUk": SPOTS[s.name].uk_where,
                   "whereRu": RU_SPOTS[s.name][1], "region": s.region, **cell_xy(s.cell), "item": s.item}
                  for s in w.spots],
        # a laid-out village's benches, barrels, wagons, beasts and villagers: each stands on its
        # tiles (x, y, w, h; the tiles are "prop", not walkable) and looks toward `facing` (n e s w)
        "props": w.props,
        # the buildings laid out on purpose (a fat village's, and any placed by hand): kind, tiles
        # (x, y, w, h, the same as their material on the map) and the way the front looks
        "buildings": w.buildings,
    }

    manifest = {
        **header("manifest", w.seed),
        "files": [{"kind": "geometry", "path": "geometry.json"},
                  {"kind": "entities", "path": "entities.json"},
                  {"kind": "rules", "path": "rules.json"},
                  {"kind": "dialogue", "path": "dialogue.json"}],
    }
    docs = {"manifest": manifest, "geometry": geometry, "entities": entities,
            "rules": rules(w, en, uk, ru), "dialogue": dialogue(w, en, uk, ru)}
    if w.dungeons:
        manifest["files"].append({"kind": "dungeons", "path": "dungeons.json"})
        docs["dungeons"] = dungeons(w)
    return docs


def dungeons(w):
    """dungeons.json: what lies under the world (worldgen/dungeons.py)."""
    def xy(t, a="x", b="y"):
        return {a: t % w.tw, b: t // w.tw}

    def rect(box):
        return dict(zip(("x", "y", "w", "h"), box))

    hosts = {}
    for e in w.edges:
        if e.kind == "stairs":
            hosts.setdefault(e.b, []).append(e.a)
    out = []
    for d in w.dungeons:
        ways = [{**xy(above), **xy(w.stairs[above], "toX", "toY"), **xy(below, "footX", "footY"),
                 **xy(w.stairs[below], "upX", "upY"), "region": host,
                 "mouth": MATERIALS[w.tiles[above]].name, "foot": MATERIALS[w.tiles[below]].name}
                for (above, below), host in zip(d.ways, hosts[d.region])]
        out.append({"kind": d.kind, "region": d.region, "sheet": rect(d.sheet), "ways": ways})
    return {
        **header("dungeons", w.seed),
        "surface": rect(w.sheets[0]),
        "dungeons": out,
        "foes": [{"region": p.region, "units": [{"unit": u, **xy(t)} for u, t in zip(p.kinds, p.tiles)],
                  "trigger": [xy(t) for t in sorted(p.trigger)], "board": rect(p.box), "retreat": xy(p.retreat)}
                 for p in w.foes],
    }


def rules(w, en, uk, ru):
    """rules.json: the rules of this world with every sentence they say, in every language."""
    names = set(w.items) | set(w.crafted)
    for r in w.crafted.values():
        names |= set(r.ingredients)
    def uses(n, table, unlock):   # a key's per-world UNLOCK_n opens a gate
        return [unlock if m.startswith("UNLOCK") else table.get(m, m.lower()) for m in sorted(w.item_types[n].emits)]
    items = [{"name": n, "nameEn": en.item(n), "nameUk": uk.item(n), "nameRu": ru.item(n),
              "emits": sorted(w.item_types[n].emits), "spent": w.item_types[n].spent,
              "foundEn": en.found(n), "foundUk": uk.found(n), "foundRu": ru.found(n),
              "usesEn": uses(n, EN_WAYS, "unlock a gate"), "usesUk": uses(n, {**UK_WAYS, **UK_MORE}, "відімкнути браму"),
              "usesRu": uses(n, {**RU_WAYS, **RU_MORE}, "отпереть ворота")}
             for n in sorted(names)]
    locks, no_effect = [], []
    for e in w.edges:
        if e.kind not in ("tree", "shortcut") or e.obstacle is None:
            continue
        o = e.obstacle
        reactions = []
        for b in list(o.type.behaviours) + ([None] if o.extra_handles else []):
            msgs = sorted(b.handles if b is not None else o.extra_handles)
            handler = send(o, frozenset(msgs))
            reactions.append({"messages": msgs, "en": en.reaction(handler, o), "uk": uk.reaction(handler, o),
                              "ru": ru.reaction(handler, o)})
        locks.append({"door": e.id, "obstacle": o.name, "handles": sorted(o.handles), "reactions": reactions,
                      "blocksEn": en.blocks(o), "blocksUk": uk.blocks(o),
                      "blocksEmptyEn": en.blocks(o, have_items=False), "blocksEmptyUk": uk.blocks(o, have_items=False),
                      "blocksRu": ru.blocks(o), "blocksEmptyRu": ru.blocks(o, have_items=False)})
        for n in sorted(names):
            if not w.item_types[n].emits & o.handles:
                no_effect.append({"item": n, "door": e.id, "en": en.no_effect(n, o), "uk": uk.no_effect(n, o),
                                  "ru": ru.no_effect(n, o)})
    recipes = [{"item": n, "ingredients": list(r.ingredients), "station": r.station or "",
                "stationBiomes": sorted(STATIONS[r.station]) if r.station else [],
                "madeEn": en.made(n, r.ingredients), "madeUk": uk.made(n, r.ingredients),
                "needStationEn": en.need_station(n, r.station) if r.station else "",
                "needStationUk": uk.need_station(n, r.station) if r.station else "",
                "madeRu": ru.made(n, r.ingredients),
                "needStationRu": ru.need_station(n, r.station) if r.station else ""}
               for n, r in sorted(w.crafted.items())]
    walkthrough = []
    for ev in solve(w).events:
        rnd, kind = ev[0], ev[1]
        step = {"round": rnd, "kind": kind, "item": "", "region": -1, "door": -1, "items": []}
        if kind == "get":
            step.update(item=ev[2], region=ev[3])
        elif kind == "craft":
            step.update(item=ev[2], items=list(ev[3].ingredients))
        else:
            step.update(door=ev[2], items=list(ev[3]))
        walkthrough.append(step)
    return {**header("rules", w.seed), "items": items, "locks": locks, "noEffect": no_effect,
            "recipes": recipes, "walkthrough": walkthrough}


def dialogue(w, en, uk, ru):
    """dialogue.json: what the people and the game say, in every language."""
    from game.state import GameState
    lines = [{"key": k, "en": f(en), "uk": f(uk), "ru": f(ru)} for k, f in (
        ("intro", lambda t: t.intro()), ("won", lambda t: t.won()),
        ("searchedAlready", lambda t: t.searched_already(None)), ("nothingToUseOn", lambda t: t.nothing_to_use_on()),
        ("gateThisSide", lambda t: t.gate_this_side()), ("gateOtherSide", lambda t: t.gate_other_side()),
        ("gateOpened", lambda t: t.gate_opened()), ("nothingToCraft", lambda t: t.nothing_to_craft()),
        ("topicWho", lambda t: t.topic_who()), ("topicWay", lambda t: t.topic_way()),
        ("topicBye", lambda t: t.topic_bye()))]
    state = GameState(w)
    npcs = []
    for i, n in enumerate(w.npcs):
        compass, hops, nxt = state.way(n.region)
        facts = []
        for f in n.facts:
            d = f.data
            facts.append({"kind": f.kind, "item": d.get("item", ""), "region": d.get("region", -1),
                          "door": d.get("edge", -1), "near": d.get("near", -1), "far": d.get("far", -1),
                          "topicEn": en.topic_fact(f), "topicUk": uk.topic_fact(f),
                          "textEn": en.fact(f), "textUk": uk.fact(f),
                          "topicRu": ru.topic_fact(f), "textRu": ru.fact(f)})
        npcs.append({"npc": i, "nameEn": en.npc(n), "nameUk": uk.npc(n),
                     "greetingEn": en.greeting(n), "greetingUk": uk.greeting(n),
                     "whoEn": en.who(n), "whoUk": uk.who(n),
                     "wayEn": en.way(n, compass, hops, nxt), "wayUk": uk.way(n, compass, hops, nxt),
                     "wayNext": -1 if nxt is None else nxt,
                     "nameRu": ru.npc(n), "greetingRu": ru.greeting(n), "whoRu": ru.who(n),
                     "wayRu": ru.way(n, compass, hops, nxt), "facts": facts})
    spots = [{"spot": i,
              "foundEn": en.found_in(s, s.item) if s.item else "", "foundUk": uk.found_in(s, s.item) if s.item else "",
              "emptyEn": en.nothing_in(s), "emptyUk": uk.nothing_in(s),
              "foundRu": ru.found_in(s, s.item) if s.item else "", "emptyRu": ru.nothing_in(s)}
             for i, s in enumerate(w.spots)]
    return {**header("dialogue", w.seed), "lines": lines, "npcs": npcs, "spots": spots}


def dumps(data):
    """Valid JSON a person can still read: one line per key, per region, door, item and NPC."""
    def one(v):
        return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    lines = []
    for key, v in data.items():
        if isinstance(v, list) and v and isinstance(v[0], dict):
            body = ",\n".join("  " + one(x) for x in v)
            lines.append(f' "{key}": [\n{body}\n ]')
        else:
            lines.append(f' "{key}": {one(v)}')
    return "{\n" + ",\n".join(lines) + "\n}\n"


def write(docs, out):
    """Write the documents into the folder `out`, at the paths the manifest names."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(dumps(docs["manifest"]), encoding="utf-8", newline="\n")
    for f in docs["manifest"]["files"]:
        (out / f["path"]).write_text(dumps(docs[f["kind"]]), encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int, nargs="?", default=42)
    ap.add_argument("--out", help="folder to write into (default exports/world_<seed>)")
    ap.add_argument("--size", default="90x66", help="the coarse grid, WIDTHxHEIGHT cells (a cell is 2x2 "
                    "tiles); 180x132 is four times the usual world: as many more regions, not bigger ones")
    ap.add_argument("--fat", action="store_true", help="big regions instead of more of them (the tower, "
                    "ruins and swamp stay the usual size), the village laid out with yards, fields and folk (village.py)")
    ap.add_argument("--land", choices=sorted(LANDS), help="one of the six lands (worldgen/data/lands.json): "
                    "its own kinds of region, names and dungeons")
    ap.add_argument("--dungeons", action="store_true", help="with what lies under the world (dungeons.json)")
    args = ap.parse_args()
    width, height = map(int, args.size.split("x"))
    big = ("" if args.size == "90x66" else f"_{args.size}") + ("_fat" if args.fat else "")
    out = Path(args.out or f"exports/world_{args.seed}{big}{'_' + args.land if args.land else ''}")
    docs = export(generate(args.seed, width, height, fat=args.fat, dungeons=args.dungeons, land=args.land))
    write(docs, out)
    g, e = docs["geometry"], docs["entities"]
    print(f"{out}/: {g['tileWidth']}x{g['tileHeight']} tiles, {len(g['regions'])} regions, "
          f"{len(e['doors'])} doors, {len(e['items'])} items, {len(e['npcs'])} NPCs")


if __name__ == "__main__":
    main()
