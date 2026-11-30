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
   "regions": [{"id", "biome", "nameEn", "nameUk", "cells", "centerX", "centerY"}]}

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

Every world is solvable by construction (worldgen/verify.py); the export changes nothing in it.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from game.text import LANGUAGES  # noqa: E402
from worldgen import generate  # noqa: E402
from worldgen.regions import WALL  # noqa: E402
from worldgen.catalog import SPOTS  # noqa: E402
from worldgen.terrain import MATERIALS  # noqa: E402

CELL = 2
VERSIONS = {"manifest": 1, "geometry": 1, "entities": 1}


def header(kind, seed):
    return {"format": f"wayfarer-{kind}", "version": VERSIONS[kind], "seed": seed}


def export(w):
    """The world's documents: {"manifest": ..., "geometry": ..., "entities": ...}."""
    en, uk = LANGUAGES["en"](w), LANGUAGES["uk"](w)

    def cell_xy(c):
        return {"x": c % w.width * CELL, "y": c // w.width * CELL}

    def tile_xy(t):
        return {"x": t % w.tw, "y": t // w.tw}

    regions = []
    for r, cells in enumerate(w.regions):
        xs = [c % w.width * CELL + 1 for c in cells]
        ys = [c // w.width * CELL + 1 for c in cells]
        regions.append({"id": r, "biome": w.biomes[r], "nameEn": en.region(r), "nameUk": uk.region(r),
                        "cells": len(cells), "centerX": round(sum(xs) / len(xs)),
                        "centerY": round(sum(ys) / len(ys))})
    geometry = {
        **header("geometry", w.seed),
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
                      "opensFrom": -1 if e.opens_from is None else e.opens_from})
    entities = {
        **header("entities", w.seed),
        "startRegion": w.start, "finishRegion": w.finish,
        "spawn": tile_xy(w.spawn), "goal": tile_xy(w.goal),
        "doors": doors,
        "items": [{"name": name, "nameUk": uk.item(name), "region": r, **cell_xy(c),
                   "spot": (w.spot_of(name).name if w.spot_of(name) else "")}
                  for name, (r, c) in sorted(w.items.items())],
        "npcs": [{"name": n.name, "nameUk": uk.npc(n), "kind": n.kind, "region": n.region, **cell_xy(n.cell)}
                 for n in w.npcs],
        "spots": [{"name": s.name, "nameUk": SPOTS[s.name].uk, "whereEn": SPOTS[s.name].where,
                   "whereUk": SPOTS[s.name].uk_where, "region": s.region, **cell_xy(s.cell), "item": s.item}
                  for s in w.spots],
    }

    manifest = {
        **header("manifest", w.seed),
        "files": [{"kind": "geometry", "path": "geometry.json"},
                  {"kind": "entities", "path": "entities.json"}],
    }
    return {"manifest": manifest, "geometry": geometry, "entities": entities}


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
    (out / "manifest.json").write_text(dumps(docs["manifest"]))
    for f in docs["manifest"]["files"]:
        (out / f["path"]).write_text(dumps(docs[f["kind"]]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int, nargs="?", default=42)
    ap.add_argument("--out", help="folder to write into (default exports/world_<seed>)")
    ap.add_argument("--size", default="90x66", help="the coarse grid, WIDTHxHEIGHT cells (a cell is 2x2 "
                    "tiles); 180x132 is four times the usual world: as many more regions, not bigger ones")
    args = ap.parse_args()
    width, height = map(int, args.size.split("x"))
    big = "" if args.size == "90x66" else f"_{args.size}"
    out = Path(args.out or f"exports/world_{args.seed}{big}")
    docs = export(generate(args.seed, width, height))
    write(docs, out)
    g, e = docs["geometry"], docs["entities"]
    print(f"{out}/: {g['tileWidth']}x{g['tileHeight']} tiles, {len(g['regions'])} regions, "
          f"{len(e['doors'])} doors, {len(e['items'])} items, {len(e['npcs'])} NPCs")


if __name__ == "__main__":
    main()
