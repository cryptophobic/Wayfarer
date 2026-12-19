"""Last touches of a fat world that the find-spots ask for: a spot that says "orchard" on a meadow
stands in one (fruit trees in rows), "nets drying" has the racks by it, and willows lean over
the lakes from their banks (recipe: worldgen/data/dressing.json).

Runs after the spots, on its own random stream, and only puts down 'prop' tiles with a ring of
walkable ground about each, none next to another: so nothing is ever cut off, and the map, the
puzzles and the spots stay as they were. The six lands (lands.py) have their own recipes.
"""
import json
import random
from pathlib import Path

from .spots import _cell_of, _tiles_of
from .terrain import M, WALKABLE

RECIPE = json.loads((Path(__file__).parent / "data" / "dressing.json").read_text(encoding="utf-8"))


def dress(w):
    if not w.fat or w.land:
        return
    rng = random.Random(f"dressing {w.seed}")
    tw, th = w.tw, w.th
    kept = set()   # doors, people, items, spots, the start and the goal: a tile clear about each
    cells = [c for _, c in w.items.values()] + [n.cell for n in w.npcs] + [s.cell for s in w.spots]
    for t in ([t for c in cells for t in _tiles_of(w, c)] + [t for ts in w.door_tiles.values() for t in ts]
              + [w.spawn, w.goal]):
        kept.update((t // tw + dy) * tw + t % tw + dx for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    off = {M["door"], M["boards"], M["hayfield"], M["field"], M["garden"]}

    def region(t):
        return w.owner[_cell_of(w, t)]

    def room(x, y, ww, hh, r):
        for yy in range(y - 1, y + hh + 1):
            for xx in range(x - 1, x + ww + 1):
                if not (0 <= xx < tw and 0 <= yy < th):
                    return False
                t = yy * tw + xx
                if region(t) != r or not WALKABLE[w.tiles[t]] or w.tiles[t] in off or t in kept:
                    return False
        return True

    def put(kind, x, y, ww, hh, facing):
        for yy in range(y, y + hh):
            for xx in range(x, x + ww):
                w.tiles[yy * tw + xx] = M["prop"]
        w.props.append({"kind": kind, "x": x, "y": y, "w": ww, "h": hh, "facing": facing})

    for s in w.spots:
        sx, sy = s.cell % w.width * 2, s.cell // w.width * 2
        if s.name == "orchard" and w.biomes[s.region] == "meadow":
            O = RECIPE["orchard"]
            for row in range(-O["rows"], O["rows"] + 1):
                for k in range(-O["trees"], O["trees"] + 1):
                    x, y = sx + k * O["every"] + (row % 2), sy + row * O["every"]
                    if room(x, y, 1, 1, s.region):
                        put("fruit tree", x, y, 1, 1, "s")
        if s.name == "net_racks":
            N, placed = RECIPE["net racks"], 0
            near = sorted((abs(dx) + abs(dy), dy, dx) for dy in range(-N["within"], N["within"] + 1)
                          for dx in range(-N["within"], N["within"] + 1))
            for _, dy, dx in near:
                if placed < N["count"] and room(sx + dx, sy + dy, N["length"], 1, s.region):
                    put("net rack", sx + dx, sy + dy, N["length"], 1, "s")
                    placed += 1

    _village(w, put, region, off)

    W = RECIPE["willows"]
    for r, biome in enumerate(w.biomes):
        if biome != "lake":
            continue
        water = [t for t in range(len(w.tiles)) if w.tiles[t] == M["water"] and region(t) == r]
        wet = set(water)
        bank = {}   # a tile of the bank -> the way to the water
        for t in water:
            for n, way in ((t - tw, "s"), (t + tw, "n"), (t - 1, "e"), (t + 1, "w")):
                for k in range(2):
                    b = n + k * (n - t)
                    if 0 <= b < len(w.tiles) and b not in wet:
                        bank.setdefault(b, way)
        order = sorted(bank)
        rng.shuffle(order)
        stood = []
        for t in order:
            if len(stood) >= min(W["most"], len(water) // W["one_to_water"]):
                break
            x, y = t % tw, t // tw
            # its crown hangs over the water before it: the ring need be free only behind and beside
            if any(max(abs(x - a), abs(y - b)) < W["apart"] for a, b in stood) or not _bank(w, t, r, region, off, kept):
                continue
            put("willow", x, y, 1, 1, bank[t])
            stood.append((x, y))


def _bank(w, t, r, region, off, kept):
    """May a tree stand here on the bank: the ground of its ring still hangs together without it."""
    tw = w.tw
    ring = [t - tw - 1, t - tw, t - tw + 1, t + 1, t + tw + 1, t + tw, t + tw - 1, t - 1]
    if t in kept or not WALKABLE[w.tiles[t]] or w.tiles[t] in off:
        return False
    if any(not 0 <= n < len(w.tiles) or region(n) != r or w.tiles[n] in off or w.tiles[n] == M["prop"] for n in ring):
        return False
    dry = [WALKABLE[w.tiles[n]] for n in ring]
    # going round the ring, the dry tiles make one unbroken run (a way past the trunk stays)
    return sum(1 for a, b in zip(dry, dry[1:] + dry[:1]) if a != b) <= 2 and sum(dry) >= 4


STEP = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}


def _village(w, put, region, off):
    """The village set right after it is all laid down, so nothing else in it moves: the smith turned
    to his anvil, the windmill with no beds at its foot and its wagon beside it (not before the
    door), the bucket by the well against its wall, more tables and water for the dogs at the inn."""
    tw, V = w.tw, RECIPE["village"]
    grass = M["grass"]

    def find(kind, **more):
        return next((p for p in w.props if p["kind"] == kind and all(p.get(k) == v for k, v in more.items())), None)

    def tiles(x, y, ww, hh):
        return [yy * tw + xx for yy in range(y, y + hh) for xx in range(x, x + ww)]

    def own(p):
        return tiles(p["x"], p["y"], p["w"], p["h"])

    spots = {t for s in w.spots for t in _tiles_of(w, s.cell)}

    def open_(ts, soft=False):
        return all(WALKABLE[w.tiles[t]] and w.tiles[t] not in off and t not in spots
                   and not (soft and w.tiles[t] == M["dirt"]) for t in ts)

    def whole(ts):
        """With these tiles taken, does the ground round them still hang together?"""
        xs, ys = [t % tw for t in ts], [t // tw for t in ts]
        near = {yy * tw + xx for yy in range(min(ys) - 4, max(ys) + 5) for xx in range(min(xs) - 4, max(xs) + 5)
                if WALKABLE[w.tiles[yy * tw + xx]]}

        def parts(left):
            n = 0
            while left:
                n += 1
                stack = [left.pop()]
                while stack:
                    t = stack.pop()
                    for b in (t - 1, t + 1, t - tw, t + tw):
                        if b in left:
                            left.discard(b)
                            stack.append(b)
            return n
        return parts(near - set(ts)) <= parts(set(near))

    def move(p, x, y, ww, hh, facing, ground=grass):
        for t in own(p):
            w.tiles[t] = ground
        p.update(x=x, y=y, w=ww, h=hh, facing=facing)
        for t in own(p):
            w.tiles[t] = M["prop"]

    smith, anvil = find("villager", role="smith"), find("anvil")
    if smith and anvil:
        dx, dy = anvil["x"] - smith["x"], anvil["y"] - smith["y"]
        smith["facing"] = next((f for f, d in STEP.items() if d == (dx, dy)), smith["facing"])

    mill = find("windmill")
    if mill:
        x, y, n, k = mill["x"], mill["y"], mill["w"], V["mill_clear"]
        for t in tiles(x - k, y - k, n + 2 * k, n + 2 * k):   # whole beds, not a corner of one
            if w.tiles[t] != M["garden"]:
                continue
            bed, stack = {t}, [t]
            while stack:
                u = stack.pop()
                for b in (u - 1, u + 1, u - tw, u + tw):
                    if b not in bed and w.tiles[b] == M["garden"]:
                        bed.add(b)
                        stack.append(b)
            if len(bed) <= V["mill_bed"]:
                for u in bed:
                    w.tiles[u] = grass
        fx, fy = STEP[mill["facing"]]
        wagons = [p for p in w.props if p["kind"] == "wagon" and abs(p["x"] - x) <= n + 2 and abs(p["y"] - y) <= n + 2]
        miller = find("villager", role="miller")
        for wagon in wagons[:1]:
            was = own(wagon)
            for t in was:
                w.tiles[t] = grass
            for side, off_ in ((1, n + 1), (-1, -3), (1, n), (-1, -2)):   # a tile off the wall, else right by it
                at = (x + off_, y, 2, n) if fy else (x, y + off_, n, 2)
                if open_(tiles(*at), soft=True) and whole(tiles(*at)):
                    for t in was:
                        w.tiles[t] = M["prop"]
                    move(wagon, *at, "s" if fy else "e")
                    if miller:   # at the corner by the wagon, the way in clear
                        mx = (x if side < 0 else x + n - 1) if fy else (x + n if fx > 0 else x - 1)
                        my = (y + n if fy > 0 else y - 1) if fy else (y if side < 0 else y + n - 1)
                        if (mx, my) != (miller["x"], miller["y"]) and WALKABLE[w.tiles[my * tw + mx]]:
                            move(miller, mx, my, 1, 1, mill["facing"])
                    break
            else:
                for t in was:
                    w.tiles[t] = M["prop"]

    well = next((b for b in w.buildings if b["kind"] == "well"), None)
    if well:   # against its wall, taking no tile of its own: a way round the well on every side
        for p in w.props:
            if p["kind"] == "bucket" and -2 <= p["x"] - well["x"] <= 3 and -2 <= p["y"] - well["y"] <= 3:
                for t in own(p):
                    w.tiles[t] = grass
                p.update(w=0, h=0, use="by the well")

    inn = next((b for b in w.buildings if b.get("use") == "inn"), None)
    table = find("table", use="inn")
    if inn and table and table["facing"] in "ns":
        benches = [p for p in w.props if p["kind"] == "bench" and p["x"] == table["x"] and abs(p["y"] - table["y"]) == 1]
        for shift in V["inn_table_at"]:
            sets = [(p, (p["x"] + shift, p["y"], p["w"], p["h"])) for p in [table] + benches]
            ts = [t for _, at in sets for t in tiles(*at)]
            if open_(ts) and whole(ts):
                for p, at in sets:
                    put(p["kind"], *at, p["facing"])
                    if "use" in p:
                        w.props[-1]["use"] = p["use"]
                break
        barrel = next((p for p in w.props if p["kind"] == "barrel" and inn["x"] - 1 <= p["x"] <= inn["x"] + inn["w"]
                       and abs(p["y"] - inn["y"] - inn["h"]) <= 1), None)
        if barrel:
            for dx in (-1, 1):
                at = (barrel["x"] + dx, barrel["y"], 1, 1)
                if open_(tiles(*at)) and whole(tiles(*at)):
                    put("bucket", *at, table["facing"])
                    w.props[-1]["use"] = "dogs' water"
                    break
