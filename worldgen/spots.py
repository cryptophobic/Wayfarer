"""Step 7: find-spots. Every placed item lies hidden in a spot of its region (a boat on a lake,
a shed in the village, an old chest in the ruins: catalog.SPOTS), and a few empty spots are
scattered too, so searching is a choice. The player searches a spot to find what is in it.

Runs last, on its own random stream, so every world keeps the map, the puzzles and the
people it had before spots existed; only the spots are new. A spot sits on its cell (the
item's cell for a hiding place), on walkable tiles the player can reach inside the region.
"""
import random
from collections import deque

from .catalog import ITEMS as CATALOG, SPOTS, places, spots_of
from .terrain import WALKABLE
from .world import PlacedSpot

DECOYS = (0, 1, 1, 2)   # empty spots per region, one of these at random

# a fat world's village (village.py): where each spot belongs, by what was built there
AT = {"shed": ("shed",), "workshop": ("shed",), "barn": ("barn",), "stable": ("barn", "byre"),
      "chicken_coop": ("chicken coop",), "smithy": ("smithy",), "kitchen": ("house",), "cellar": ("house",),
      "attic": ("house",), "inn": ("inn", "house"), "well": ("well",), "garden": ("garden",),
      "orchard": ("garden",), "scarecrow": ("field", "garden"), "market_stall": ("green",),
      "old_cart": ("barn", "field"),
      "altar": ("altar",), "chapel": ("chapel",)}   # the ruins (ruins.py): before the altar that looks at the sealed spring


def place_spots(w):
    rng = random.Random(f"spots {w.seed}")   # its own stream: the rest of the world stays as it was
    w.spots = []
    used = {cell for _, cell in w.items.values()} | {n.cell for n in w.npcs}
    used |= {_cell_of(w, w.spawn), _cell_of(w, w.goal)}
    names = {}   # region -> spot names already there (no two boats in one region)

    laid = w.anchors if w.fat else {}
    for item in sorted(w.items):   # sorted: the same order every run
        region, cell = w.items[item]
        biome = w.biomes[region]
        options = (places(item, biome) if item in CATALOG else []) or spots_of(biome) or list(SPOTS.values())
        here = names.setdefault(region, set())
        if laid and region == w.start:
            # only what the village has, and the item goes where that is
            built = [s for s in options if _anchor_cells(w, s.name, used)] or \
                    [s for s in spots_of(biome) if _anchor_cells(w, s.name, used)]
            if built:
                fresh = [s for s in built if s.name not in here] or built
                spot = rng.choice(sorted(fresh, key=lambda s: s.name))
                cell = rng.choice(_anchor_cells(w, spot.name, used))
                used.add(cell)
                w.items[item] = (region, cell)
                here.add(spot.name)
                w.spots.append(PlacedSpot(spot.name, region, cell, item))
                continue
        fresh = [s for s in options if s.name not in here] or options
        spot = rng.choice(sorted(fresh, key=lambda s: s.name))
        here.add(spot.name)
        w.spots.append(PlacedSpot(spot.name, region, cell, item))

    for region in range(len(w.regions)):
        if region == w.finish:
            continue
        options = sorted((s for s in spots_of(w.biomes[region]) if s.name not in names.get(region, set())),
                         key=lambda s: s.name)
        count = rng.choice(DECOYS)
        if laid and region == w.start:
            # a village has more to look into: two or three of the places it has
            for _ in range(count + 1):
                built = [s for s in options if _anchor_cells(w, s.name, used)]
                if not built:
                    break
                spot = rng.choice(built)
                options.remove(spot)
                cell = rng.choice(_anchor_cells(w, spot.name, used))
                used.add(cell)
                w.spots.append(PlacedSpot(spot.name, region, cell, ""))
            continue
        if not options or not count:
            continue
        free = _free_cells(w, region, used)
        for _ in range(count):
            if not free or not options:
                break
            cell = rng.choice(free)
            spot = options.pop(rng.randrange(len(options)))
            laid_here = _anchor_cells(w, spot.name, used, region) if laid else []
            if laid_here:   # laid out (the ruins' altar): where its thing is
                cell = laid_here[0]
            used.add(cell)
            free = [c for c in free if _apart(w, c, cell)]
            w.spots.append(PlacedSpot(spot.name, region, cell, ""))
    if w.fat and not w.land:
        _piers(w)


def _piers(w):
    """A spot called "pier" goes out on its lake's pier (fishery.py), with what lies in it; a lake
    without one keeps the thing by the nets, and an empty spot there is dropped. Done last, so no
    other spot is drawn anew."""
    for s in [s for s in w.spots if s.name == "pier"]:
        at = next((_cell_of(w, t) for t in w.anchors.get("pier", ()) if w.owner[_cell_of(w, t)] == s.region), None)
        if at is not None:
            s.cell = at
            if s.item:
                w.items[s.item] = (s.region, at)
        elif s.item:
            s.name = "net_racks"
        else:
            w.spots.remove(s)


def _anchor_cells(w, name, used, region=None):
    """Cells where a spot of this name fits in a fat world's laid-out region (the village by
    default, or the ruins): by a thing of its kind, all four tiles walkable and reachable, away
    from what is placed already."""
    region = w.start if region is None else region
    tiles = [t for kind in AT.get(name, ()) for t in w.anchors.get(kind, ()) if w.owner[_cell_of(w, t)] == region]
    if not tiles:
        return []
    reach = _reachable_tiles(w, region)
    cells = sorted({_cell_of(w, t) for t in tiles})
    return [c for c in cells
            if all(_apart(w, c, u) for u in used)
            and all(WALKABLE[w.tiles[t]] and t in reach for t in _tiles_of(w, c))]


def _cell_of(w, tile):
    return (tile // w.tw // 2) * w.width + (tile % w.tw) // 2


def _tiles_of(w, cell):
    t = (cell // w.width * 2) * w.tw + cell % w.width * 2
    return (t, t + 1, t + w.tw, t + w.tw + 1)


def _apart(w, a, b, d=3):
    return abs(a % w.width - b % w.width) >= d or abs(a // w.width - b // w.width) >= d


def _free_cells(w, region, used):
    """Interior cells of the region whose four tiles are walkable and reachable from the region's
    doors, items and people without leaving the region, away from anything already placed."""
    reach = _reachable_tiles(w, region)
    return [c for c in w.interior_cells(region)
            if all(_apart(w, c, u) for u in used)
            and all(WALKABLE[w.tiles[t]] and t in reach for t in _tiles_of(w, c))]


def _reachable_tiles(w, region):
    def mine(t):
        return w.owner[_cell_of(w, t)] == region and WALKABLE[w.tiles[t]]

    starts = [_tiles_of(w, c)[0] for _, (r, c) in w.items.items() if r == region]
    starts += [_tiles_of(w, n.cell)[0] for n in w.npcs if n.region == region]
    for e in w.edges:   # just inside every door of the region
        if region in (e.a, e.b) and e.id in w.door_tiles:
            for t in w.door_tiles[e.id]:
                starts += [n for n in (t - 1, t + 1, t - w.tw, t + w.tw) if 0 <= n < len(w.tiles) and mine(n)]
    if region == w.start:
        starts.append(w.spawn)
    seen = {t for t in starts if mine(t)}
    q = deque(seen)
    while q:
        t = q.popleft()
        x = t % w.tw
        for n in ((t - 1) if x > 0 else -1, (t + 1) if x < w.tw - 1 else -1, t - w.tw, t + w.tw):
            if 0 <= n < len(w.tiles) and n not in seen and mine(n):
                seen.add(n)
                q.append(n)
    return seen
