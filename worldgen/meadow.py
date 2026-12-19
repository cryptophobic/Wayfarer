"""Haymaking on the meadow outside a fat village (recipe: worldgen/data/meadow.json): a stretch of
the first meadow by the gate half mown, mowers with scythes along the standing grass, haystacks
on the mown ground and women raking by them; the beekeeper's hives along the meadow's edge nearby.

Runs after the village, before the paths are carved, like the woodland: the mown ground is
'hayfield' (walkable; a path goes round it, as round a field), the stacks are 'haystack', the
hives and the folk 'prop' (no one walks through), all forbidden to the paths, a free tile kept
about each. A world without a meadow at the village gate is made exactly as before.
"""
import json
from pathlib import Path

from .ruins import plan_groups

RECIPE = json.loads((Path(__file__).parent / "data" / "meadow.json").read_text(encoding="utf-8"))


def plan_meadow(tb, materials, hubs, targets):
    w = tb.w
    if not w.fat:
        return
    gate = next((e for e in w.edges if e.door is not None and w.start in (e.a, e.b)
                 and w.biomes[e.b if e.a == w.start else e.a] == "meadow"), None)
    if gate is None:
        return
    r = gate.b if gate.a == w.start else gate.a
    _hayfield(tb, r, gate, materials, hubs[r])


def _hayfield(tb, r, gate, materials, hub):
    from .terrain import WALKABLE
    w, tw, th = tb.w, tb.tw, tb.th
    F = RECIPE["field"]
    long_, short = F["size"]
    least, best, most = F["beyond"]
    depth = tb.from_door(gate, r)
    cuttable = {materials["tree"], materials["bush"], materials["pine"]}

    def usable(t, edge=False):
        if tb.region[t] != r or t == hub or t in tb.forbidden or t in tb.clear:
            return False
        if edge:   # the ring round it: anything of the meadow, but not something laid down
            return True
        return t not in tb.reserved and t not in tb.path and (WALKABLE[tb.tiles[t]] or tb.tiles[t] in cuttable)

    choice = None
    for t, d in depth.items():
        if not least <= d <= most:
            continue
        cx, cy = t % tw, t // tw
        for along_x in (True, False):
            bw, bh = (long_, short) if along_x else (short, long_)
            x0, y0 = cx - bw // 2, cy - bh // 2
            if x0 < 1 or y0 < 1 or x0 + bw + 1 > tw or y0 + bh + 1 > th:
                continue
            ok, trees = True, 0
            for yy in range(y0 - 1, y0 + bh + 1):
                for xx in range(x0 - 1, x0 + bw + 1):
                    n = yy * tw + xx
                    inside = x0 <= xx < x0 + bw and y0 <= yy < y0 + bh
                    if not usable(n, edge=not inside):
                        ok = False
                        break
                    trees += inside and tb.tiles[n] in cuttable
                if not ok:
                    break
            if ok:
                key = (abs(d - best) + 0.4 * trees, t, along_x)
                if choice is None or key < choice[0]:
                    choice = (key, x0, y0, along_x)
    if choice is None:
        return
    _, x0, y0, along_x = choice
    bw, bh = (long_, short) if along_x else (short, long_)
    # the mown side: the long edge nearer the gate, so one comes out of the gate onto the stubble
    gx, gy = sum(t % tw for t in tb.cell_tiles(gate.door)) / 4, sum(t // tw for t in tb.cell_tiles(gate.door)) / 4
    if along_x:
        flip = abs(gy - (y0 + bh)) < abs(gy - y0)
    else:
        flip = abs(gx - (x0 + bw)) < abs(gx - x0)

    def at(u, v):
        """The tile u along the field, v across it from its mown edge."""
        v = (short - 1 - v) if flip else v
        return (x0 + u, y0 + v) if along_x else (x0 + v, y0 + u)

    ahead = "e" if along_x else "s"   # the way the mowers go
    back = ("s" if flip else "n") if along_x else ("e" if flip else "w")   # toward the mown edge
    mown = F["mown"]
    field = []
    for u in range(long_):
        for v in range(short):
            x, y = at(u, v)
            t = y * tw + x
            if v < mown:
                tb.tiles[t] = materials["hayfield"]
            elif tb.tiles[t] in cuttable:
                tb.tiles[t] = materials["grass"]
            field.append(t)
    tb.reserved.update(field)
    taken, folk = set(), set()

    def put(kind, u, v, uw=1, vw=1, near=False, **more):
        """Lay it down unless something is in the way or next to it (`near`: only folk not next to it)."""
        if not (0 <= u and u + uw <= long_ and 0 <= v and v + vw <= short):
            return False
        tiles = [at(u + i, v + j) for i in range(uw) for j in range(vw)]
        ring = {at(u + i, v + j) for i in range(-1, uw + 1) for j in range(-1, vw + 1)}
        if any(p in taken for p in tiles) or any(p in (folk if near else taken) for p in ring):
            return False
        xs, ys = [x for x, _ in tiles], [y for _, y in tiles]
        for x, y in tiles:
            t = y * tw + x
            tb.tiles[t] = materials["haystack" if kind == "haystack" else "prop"]
            tb.forbidden.add(t)
        taken.update(tiles)
        if kind == "villager":
            folk.update(tiles)
        thing = {"kind": kind, "x": min(xs), "y": min(ys), "w": max(xs) - min(xs) + 1, "h": max(ys) - min(ys) + 1, **more}
        (w.buildings if kind == "haystack" else w.props).append(thing)
        return True

    # the mowers along the standing grass, each a swath further out and a step behind the one before
    lead = long_ * 2 // 3
    for i in range(F["mowers"]):
        put("villager", lead - 2 * i, mown - 1 - i * F["swath"], role="mower", facing=ahead)
    # the stacks along the far edge of the mown ground, the women raking hay up to them
    stacks, u = [], 1
    while len(stacks) < F["haystacks"] and u + 2 <= long_ - 1:
        if put("haystack", u, 0, 2, 2, facing=back):
            stacks.append(u)
            u += 2 + F["apart"]
        else:
            u += 1
    behind = "w" if along_x else "n"   # back along the field
    for k, su in enumerate(stacks):
        # by turns a man pitching hay up onto the stack beside it, a woman raking the hay up to it
        role, face, spots = (("stacker", behind, [(su + 2, 1), (su + 2, 0), (su - 1, 1)]) if k % 2 == 0 else
                             ("haymaker", back, [(su, 3), (su + 1, 3), (su - 1, 2), (su + 2, 2)]))
        any(put("villager", u, v, near=True, role=role, facing=face) for u, v in spots)
    # the hives by the meadow's edge, near enough to be seen from the field
    cx, cy = at(long_ // 2, short // 2)
    plan_groups(tb, r, materials, hub, (cx + 0.5, cy + 0.5), RECIPE["groups"])
    if w.land:
        return
    # where they all sit down to eat, and what the beekeeper has about him by his hives
    plan_groups(tb, r, materials, hub, (cx + 0.5, cy + 0.5), RECIPE["meal"])
    keeper = next((p for p in w.props if p.get("role") == "beekeeper"), None)
    if keeper:
        plan_groups(tb, r, materials, hub, (keeper["x"] + 0.5, keeper["y"] + 0.5), RECIPE["by_the_hives"])
