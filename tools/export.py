"""Export a generated world as JSON for other engines (Unity).

    .venv/bin/python tools/export.py 42                    # -> exports/world_42.json
    .venv/bin/python tools/export.py 42 --out x.json

The shape is plain on purpose, so Unity's JsonUtility can read it into [Serializable] classes:
only objects, arrays, strings, ints and bools, no maps keyed by name, no nulls (-1 / "" instead).

Coordinates are tiles: x to the right, y DOWN (row-major, tile index = y * tileWidth + x), as in
the pygame game. In Unity a natural mapping is (x, y) -> world (x, 0, tileHeight - 1 - y).
The world is generated on a coarse grid of cells, each cell = cellSize x cellSize tiles; regions
own cells, and walls / doors between regions are whole cells, so they are 2 tiles thick.

{
  "format": "wayfarer-world", "version": 1, "seed": 42,
  "tileWidth": 180, "tileHeight": 132, "cellSize": 2, "cellWidth": 90, "cellHeight": 66,
  "materials": [{"id": 0, "name": "grass", "walkable": true}, ...],
  "tiles": [ material id per tile, tileWidth * tileHeight of them ],
  "cellRegion": [ region id per cell, -1 = wall between regions (doors are wall cells too) ],
  "startRegion": 3, "finishRegion": 17,            # village and tower
  "spawn": {"x": .., "y": ..}, "goal": {"x": .., "y": ..},   # player start, tower entrance
  "regions": [{"id", "biome", "nameEn", "nameUk", "cells", "centerX", "centerY"}],
  "doors": [{"id", "a", "b", "kind": "tree" | "shortcut", "x", "y",   # top-left tile of the 2x2 door
             "obstacle": "" | name, "obstacleUk", "opensFrom": -1 | region}],
  "items": [{"name", "nameUk", "region", "x", "y"}],      # where it lies at the start (2x2 cell)
  "npcs": [{"name", "nameUk", "kind", "region", "x", "y"}]
}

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
from worldgen.terrain import MATERIALS  # noqa: E402

CELL = 2


def export(w):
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
    doors = []
    for e in w.edges:
        if e.kind not in ("tree", "shortcut"):
            continue
        top = min(w.door_tiles[e.id])
        doors.append({"id": e.id, "a": e.a, "b": e.b, "kind": e.kind, **tile_xy(top),
                      "obstacle": e.obstacle.name if e.obstacle else "",
                      "obstacleUk": uk.obstacle(e.obstacle) if e.obstacle else "",
                      "opensFrom": -1 if e.opens_from is None else e.opens_from})
    items = [{"name": name, "nameUk": uk.item(name), "region": r, **cell_xy(c)}
             for name, (r, c) in sorted(w.items.items())]
    npcs = [{"name": n.name, "nameUk": uk.npc(n), "kind": n.kind, "region": n.region, **cell_xy(n.cell)}
            for n in w.npcs]
    return {
        "format": "wayfarer-world", "version": 1, "seed": w.seed,
        "tileWidth": w.tw, "tileHeight": w.th, "cellSize": CELL,
        "cellWidth": w.width, "cellHeight": w.height,
        "materials": [{"id": i, "name": m.name, "walkable": m.walkable} for i, m in enumerate(MATERIALS)],
        "tiles": list(w.tiles),
        "cellRegion": [-1 if o == WALL else o for o in w.owner],
        "startRegion": w.start, "finishRegion": w.finish,
        "spawn": tile_xy(w.spawn), "goal": tile_xy(w.goal),
        "regions": regions, "doors": doors, "items": items, "npcs": npcs,
    }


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int, nargs="?", default=42)
    ap.add_argument("--out")
    args = ap.parse_args()
    out = Path(args.out or f"exports/world_{args.seed}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    data = export(generate(args.seed))
    out.write_text(dumps(data))
    print(f"{out}: {data['tileWidth']}x{data['tileHeight']} tiles, {len(data['regions'])} regions, "
          f"{len(data['doors'])} doors, {len(data['items'])} items, {len(data['npcs'])} NPCs")


if __name__ == "__main__":
    main()
