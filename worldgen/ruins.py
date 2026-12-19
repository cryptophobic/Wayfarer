"""A fat world's ruins laid out as what they were (recipe: worldgen/data/ruins.json): a sanctuary
round a spring the Church sealed. The dry basin with the seal stands near the region's middle, the
altar before it looking at it; the find-spot 'altar' goes in front of the altar (world.anchors).

Runs after the hand placements and the village, before the paths are carved: what it puts down is
'prop' (no one walks through), forbidden to the paths, so they go round it. It never covers the
region's middle (where the paths meet), a door, an item or a person. A world without ruins, or one
that is not fat, is made exactly as before.
"""
import json
from pathlib import Path

RECIPE = json.loads((Path(__file__).parent / "data" / "ruins.json").read_text(encoding="utf-8"))
SIDES = {"n": (0, -1), "s": (0, 1), "w": (-1, 0), "e": (1, 0)}
FACING = {"n": "s", "s": "n", "w": "e", "e": "w"}   # standing on that side of the spring, it looks this way


def plan_ruins(tb, r, materials, hub):
    w, tw = tb.w, tb.tw

    def free(x, y, ww, hh, ring=0):
        for yy in range(y - ring, y + hh + ring):
            for xx in range(x - ring, x + ww + ring):
                if not (0 <= xx < tw and 0 <= yy < tb.th):
                    return False
                t = yy * tw + xx
                if (tb.region[t] != r or t == hub or t in tb.reserved or t in tb.forbidden
                        or t in tb.path or t in tb.clear):
                    return False
        return True

    def put(kind, x, y, ww, hh, facing):
        for yy in range(y, y + hh):
            for xx in range(x, x + ww):
                t = yy * tw + xx
                tb.tiles[t] = materials["prop"]
                tb.forbidden.add(t)
        w.props.append({"kind": kind, "x": x, "y": y, "w": ww, "h": hh, "facing": facing})

    S, A = RECIPE["spring"], RECIPE["altar"]
    n = S["size"]
    hx, hy = hub % tw, hub // tw
    along, deep = A["size"]
    best = None
    for y in range(hy - S["search"], hy + S["search"] + 1):
        for x in range(hx - S["search"], hx + S["search"] + 1):
            if not free(x, y, n, n, S["ring"]):
                continue
            cx, cy = x + n / 2, y + n / 2
            # the altar on the side toward the middle (the way the paths come in)
            dx, dy = hx + 0.5 - cx, hy + 0.5 - cy
            order = sorted(SIDES, key=lambda s: -(SIDES[s][0] * dx + SIDES[s][1] * dy))
            for side in order:
                sx, sy = SIDES[side]
                if sx == 0:   # north or south: the altar lies along x
                    ax, ay, aw, ah = x + n // 2 - along // 2, (y - A["gap"] - deep if sy < 0 else y + n + A["gap"]), along, deep
                else:
                    ax, ay, aw, ah = (x - A["gap"] - deep if sx < 0 else x + n + A["gap"]), y + n // 2 - along // 2, deep, along
                if free(ax, ay, aw, ah, 1):
                    key = ((cx - hx) ** 2 + (cy - hy) ** 2, y, x)
                    if best is None or key < best[0]:
                        best = (key, x, y, side, (ax, ay, aw, ah))
                    break
    if best is None:
        return
    _, x, y, side, (ax, ay, aw, ah) = best
    put(S["kind"], x, y, n, n, "s")
    spring = (x + n / 2, y + n / 2)
    put(A["kind"], ax, ay, aw, ah, FACING[side])
    # the find-spot before the altar, on the side away from the spring: one to three tiles out
    sx, sy = SIDES[side]
    mx, my = ax + aw // 2, ay + ah // 2
    for k in range(1, 4):
        tx, ty = mx + sx * (k + (aw // 2 if sx else ah // 2)), my + sy * (k + (ah // 2 if sy else aw // 2))
        if 0 <= tx < tw and 0 <= ty < tb.th:
            w.anchors.setdefault("altar", []).append(ty * tw + tx)
    plan_groups(tb, r, materials, hub, spring)



def _turn(item, rot, bw, bh):
    """An item of a group laid out looking south, turned `rot` quarter turns clockwise inside the
    group's box (bw x bh): its footprint and facing turned with it."""
    x, y, w, h = item["dx"], item["dy"], item.get("w", 1), item.get("h", 1)
    for _ in range(rot):
        x, y, w, h = bh - y - h, x, h, w
        bw, bh = bh, bw
    facing = item.get("facing", "s")
    if facing in ("n", "e", "s", "w"):
        facing = "nesw"[("nesw".index(facing) + rot) % 4]
    return x, y, w, h, facing


def plan_groups(tb, r, materials, hub, spring, groups=None):
    """Who lives in the ruins now (ruins.json `groups`): each group's props laid where they fit,
    a free tile round each group so a way always goes past it."""
    from .terrain import WALKABLE
    w, tw = tb.w, tb.tw
    sx, sy = spring
    walkable = {m for m, ok in enumerate(WALKABLE) if ok}
    rubbish = {materials["stone wall"], materials["rubble"]}

    def ok(x, y, ww, hh):
        for yy in range(y, y + hh):
            for xx in range(x, x + ww):
                if not (0 <= xx < tw and 0 <= yy < tb.th):
                    return False
                t = yy * tw + xx
                if (tb.region[t] != r or t == hub or t in tb.reserved or t in tb.forbidden
                        or t in tb.path or t in tb.clear):
                    return False
        return True

    laid = {}   # kind -> [(x, y)] middles
    for g in (RECIPE.get("groups", []) if groups is None else groups):
        items = g["items"]
        bw = max(i["dx"] + i.get("w", 1) for i in items)
        bh = max(i["dy"] + i.get("h", 1) for i in items)
        least, best, most = g["distance"]
        apart = g.get("apart", 0)
        placed = []
        for _ in range(g.get("count", 1)):
            choice = None
            for rot in (range(4) if g.get("turn", True) else (0,)):
                gw, gh = (bw, bh) if rot % 2 == 0 else (bh, bw)
                turned = [_turn(i, rot, bw, bh) for i in items]
                for y in range(int(sy) - most - gh, int(sy) + most + 1):
                    for x in range(int(sx) - most - gw, int(sx) + most + 1):
                        cx, cy = x + gw / 2, y + gh / 2
                        d = ((cx - sx) ** 2 + (cy - sy) ** 2) ** 0.5
                        if not least <= d <= most:
                            continue
                        if any(abs(cx - px) < apart and abs(cy - py) < apart for px, py in placed):
                            continue
                        if not ok(x - 1, y - 1, gw + 2, gh + 2):
                            continue
                        if g.get("open") and not all(   # out in the open: nothing standing within two tiles
                                0 <= xx < tw and 0 <= yy < tb.th and tb.tiles[yy * tw + xx] in walkable
                                for yy in range(y - 2, y + gh + 2) for xx in range(x - 2, x + gw + 2)):
                            continue
                        # what would be cleared: old walls and rubble on it and `clear` tiles round
                        c = g.get("clear", 0)
                        cleared = [t for t in _box(tb, r, x - c, y - c, gw + 2 * c, gh + 2 * c)
                                   if tb.tiles[t] in rubbish and t not in tb.forbidden and t not in tb.reserved]
                        score = abs(d - best) + len(cleared) * 0.15
                        if g.get("near"):
                            near = laid.get(g["near"], [])
                            if not near:
                                continue
                            score = min(abs(cx - px) + abs(cy - py) for px, py in near)
                        if g.get("wall"):   # old walls round it (not walkable, in the region)
                            walls = sum(1 for yy in range(y - 2, y + gh + 2) for xx in range(x - 2, x + gw + 2)
                                        if 0 <= xx < tw and 0 <= yy < tb.th and tb.region[yy * tw + xx] == r
                                        and tb.tiles[yy * tw + xx] not in walkable)
                            score -= walls * 0.5
                        key = (score, rot, y, x)
                        if choice is None or key < choice[0]:
                            choice = (key, x, y, gw, gh, turned, cleared)
            if choice is None:
                break
            _, x, y, gw, gh, turned, cleared = choice
            for t in cleared:   # the folk made room for themselves
                tb.tiles[t] = materials["floor"]
            for item, (ix, iy, iw, ih, facing) in zip(items, turned):
                if facing == "spring":
                    dx, dy = sx - (x + ix + 0.5), sy - (y + iy + 0.5)
                    facing = ("e" if dx > 0 else "w") if abs(dx) > abs(dy) else ("s" if dy > 0 else "n")
                prop = {"kind": item["kind"], "x": x + ix, "y": y + iy, "w": iw, "h": ih, "facing": facing}
                if "role" in item:
                    prop["role"] = item["role"]
                if "load" in item:
                    prop["load"] = item["load"]
                for yy in range(prop["y"], prop["y"] + ih):
                    for xx in range(prop["x"], prop["x"] + iw):
                        t = yy * tw + xx
                        tb.tiles[t] = materials["prop"]
                        tb.forbidden.add(t)
                w.props.append(prop)
                laid.setdefault(item["kind"], []).append((prop["x"] + iw / 2, prop["y"] + ih / 2))
                if item.get("anchor"):   # its find-spot just before its front
                    fx, fy = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}[facing]
                    mx, my = prop["x"] + iw // 2, prop["y"] + ih // 2
                    for k in range(1, 4):
                        ax = mx + fx * (k + (iw // 2 if fx else 0))
                        ay = my + fy * (k + (ih // 2 if fy else 0))
                        if 0 <= ax < tw and 0 <= ay < tb.th:
                            w.anchors.setdefault(item["anchor"], []).append(ay * tw + ax)
                            # the find-spot's cell (2 x 2 tiles) cleared of rubble, so it can be one
                            cx0, cy0 = ax // 2 * 2, ay // 2 * 2
                            for t in _box(tb, r, cx0, cy0, 2, 2):
                                if tb.tiles[t] in rubbish and t not in tb.forbidden and t not in tb.reserved:
                                    tb.tiles[t] = materials["floor"]
            placed.append((x + gw / 2, y + gh / 2))


def _box(tb, r, x, y, w, h):
    """The region's tiles in a box (cut by the map's edge)."""
    return [yy * tb.tw + xx for yy in range(max(0, y), min(tb.th, y + h)) for xx in range(max(0, x), min(tb.tw, x + w))
            if tb.region[yy * tb.tw + xx] == r]
