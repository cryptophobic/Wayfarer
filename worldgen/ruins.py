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
    put(A["kind"], ax, ay, aw, ah, FACING[side])
    # the find-spot before the altar, on the side away from the spring: one to three tiles out
    sx, sy = SIDES[side]
    mx, my = ax + aw // 2, ay + ah // 2
    for k in range(1, 4):
        tx, ty = mx + sx * (k + (aw // 2 if sx else ah // 2)), my + sy * (k + (ah // 2 if sy else aw // 2))
        if 0 <= tx < tw and 0 <= ty < tb.th:
            w.anchors.setdefault("altar", []).append(ty * tw + tx)
