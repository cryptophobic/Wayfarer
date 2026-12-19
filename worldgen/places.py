"""Things placed by hand in one world: worldgen/data/places/<seed>_<width>x<height>[_fat].json
(the size in cells, as `tools/export.py --size` takes it; coordinates in tiles, as the exported
geometry has them: x east, y south, 0 0 the north-west corner).

    {"buildings": [{"kind": "house", "x": 210, "y": 96, "w": 6, "h": 4, "facing": "s"}],
     "props":     [{"kind": "bench", "x": 200, "y": 90, "w": 2, "h": 1, "facing": "n"},
                   {"kind": "villager", "role": "fiddler", "x": 204, "y": 91, "facing": "w"}],
     "clear":     [{"x": 180, "y": 80, "w": 10, "h": 6}],
     "npcs":      [{"kind": "herb witch", "name": "Edda", "x": 264, "y": 238}],
     "spots":     [{"name": "tussock", "x": 202, "y": 252}]}

buildings: a building's material on its tiles (house, barn, byre, shed, smithy, well, haystack),
           its front on a long side (a 6 x 4 house looks n or s); "use": "inn" makes a house the inn;
props: a thing, beast or villager ("prop" tiles; w h default 1, 0 0 for one on a wall);
clear: tiles the generator leaves alone (it puts nothing there; paths may still cross them).
npcs: people who live there whatever the puzzles are (the herb witch at her fire): one you can
      talk to, with no hint of their own (the hints go to the puzzles' own people); a path is
      carved to them like to any other.
spots: find-spots with nothing in them, kept where they are whatever is drawn: a region named here
       has these empty spots and no others (the ones with an item in them stay as drawn);
       {"none": true, "x", "y"}: the region of that tile has none.
Buildings, props and people block the way, and they are laid before any path is carved: the paths go
round them, and if one would cut a door, an item or a person off, generation fails loudly here
rather than a world coming out that can't be walked. Nothing else changes: a world without a
places file is made exactly as before.
"""
import json
from pathlib import Path

FOLDER = Path(__file__).parent / "data" / "places"
BUILDINGS = ("house", "barn", "byre", "shed", "smithy", "well", "haystack")


def places_path(world):
    return FOLDER / f"{world.seed}_{world.width}x{world.height}{'_fat' if world.fat else ''}.json"


def residents_by_hand(world):
    """The world's hand-placed people (its places file's "npcs"), before the paths are planned."""
    from .world import Npc
    path = places_path(world)
    if not path.exists():
        return
    for i, n in enumerate(json.loads(path.read_text(encoding="utf-8")).get("npcs", [])):
        cell = n["y"] // 2 * world.width + n["x"] // 2
        region = world.owner[cell]
        if region < 0:
            raise ValueError(f"{path.name}: npcs[{i}] {n['kind']} stands in a wall between regions")
        if any(m.cell == cell for m in world.npcs):
            raise ValueError(f"{path.name}: npcs[{i}] {n['kind']} stands where someone else does")
        world.npcs.append(Npc(region, cell, n["kind"], n["name"], []))


def spots_by_hand(world):
    """The world's hand-kept empty find-spots, after the drawn ones (spots.py)."""
    from .catalog import SPOTS
    from .spots import AT
    from .terrain import WALKABLE
    from .world import PlacedSpot
    path = places_path(world)
    if not path.exists():
        return
    kept = json.loads(path.read_text(encoding="utf-8")).get("spots", [])
    gone = [s for s in kept if s.get("none")]
    kept = [s for s in kept if not s.get("none")]
    here = [PlacedSpot(s["name"], world.owner[s["y"] // 2 * world.width + s["x"] // 2],
                       s["y"] // 2 * world.width + s["x"] // 2) for s in kept]
    regions = {s.region for s in here} | {world.owner[s["y"] // 2 * world.width + s["x"] // 2] for s in gone}
    world.spots = [s for s in world.spots if s.item or s.region not in regions]
    taken = {s.cell for s in world.spots} | {n.cell for n in world.npcs} | {c for _, c in world.items.values()}
    for i, s in enumerate(here):
        x, y = s.cell % world.width * 2, s.cell // world.width * 2
        tiles = [(y + dy) * world.tw + x + dx for dy in (0, 1) for dx in (0, 1)]
        if s.name not in SPOTS or s.cell in taken or not all(WALKABLE[world.tiles[t]] for t in tiles):
            raise ValueError(f"{path.name}: spots[{i}] {s.name} can't be at ({x}, {y})")
        taken.add(s.cell)
        world.spots.append(s)
        if s.name in AT:   # the hand knows where it belongs
            world.anchors.setdefault(AT[s.name][0], []).append(tiles[0])


def place_by_hand(tb, materials):
    """Lay the world's hand placements, if it has a file; before the village and the paths."""
    path = places_path(tb.w)
    if not path.exists():
        return
    doc = json.loads(path.read_text(encoding="utf-8"))
    w, tw, th = tb.w, tb.tw, tb.th
    taken = set()

    def tiles_of(entry, where):
        x, y, ww, hh = entry["x"], entry["y"], entry.get("w", 1), entry.get("h", 1)
        out = [(y + dy) * tw + x + dx for dy in range(hh) for dx in range(ww)]
        for t in out:
            tx, ty = t % tw, t // tw
            if not (0 <= x <= tx < tw and 0 <= y <= ty < th):
                raise ValueError(f"{path.name}: {where} goes off the map")
            if t in tb.reserved:
                raise ValueError(f"{path.name}: {where} covers a door, an item or a person ({tx}, {ty})")
            if tb.region[t] < 0:
                raise ValueError(f"{path.name}: {where} stands in a wall between regions ({tx}, {ty})")
            if t in taken or t in tb.forbidden:
                raise ValueError(f"{path.name}: {where} overlaps something ({tx}, {ty})")
        return out

    for i, b in enumerate(doc.get("buildings", [])):
        if b["kind"] not in BUILDINGS:
            raise ValueError(f"{path.name}: buildings[{i}] kind {b['kind']!r}: one of {', '.join(BUILDINGS)}")
        tiles = tiles_of(b, f"buildings[{i}] {b['kind']}")
        ww, hh, facing = b.get("w", 1), b.get("h", 1), b.get("facing", "s")
        if facing not in ("n", "e", "s", "w"):
            raise ValueError(f"{path.name}: buildings[{i}] facing {facing!r}: one of n e s w")
        if ww != hh and (facing in ("n", "s")) != (ww > hh) and b["kind"] not in ("well", "haystack"):
            # Unity builds a front on a long side only: a 6 x 4 house looks n or s, a 4 x 6 one e or w
            raise ValueError(f"{path.name}: buildings[{i}] {b['kind']} {ww}x{hh} can't look {facing}: its front is a long side")
        for t in tiles:
            tb.tiles[t] = materials[b["kind"]]
            tb.forbidden.add(t)
        taken.update(tiles)
        w.buildings.append({"kind": b["kind"], "x": b["x"], "y": b["y"], "w": b.get("w", 1), "h": b.get("h", 1),
                            "facing": b.get("facing", "s"), **{k: v for k, v in b.items()
                                                                if k not in ("kind", "x", "y", "w", "h", "facing")}})
    for i, p in enumerate(doc.get("props", [])):
        prop = {"kind": p["kind"], "x": p["x"], "y": p["y"], "w": p.get("w", 1), "h": p.get("h", 1),
                "facing": p.get("facing", "s"), **{k: v for k, v in p.items()
                                                   if k not in ("kind", "x", "y", "w", "h", "facing")}}
        tiles = tiles_of(prop, f"props[{i}] {p['kind']}")
        for t in tiles:
            tb.tiles[t] = materials["prop"]
            tb.forbidden.add(t)
        taken.update(tiles)
        w.props.append(prop)
    for c in doc.get("clear", []):
        tb.clear.update((c["y"] + dy) * tw + c["x"] + dx for dy in range(c["h"]) for dx in range(c["w"]))
