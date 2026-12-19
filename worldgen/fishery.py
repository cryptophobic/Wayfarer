"""The fisherman on the lake nearest a fat village (recipe: worldgen/data/fishery.json): a jetty of
boards out from the bank over the water, the fisherman at its end looking out, a rowboat lying
along it, and on the bank a rack of nets drying, a barrel and a crate.

Runs after the village and the ruins, before the paths are carved, like the woodland: the jetty is
boards (walkable, forbidden to the paths), the things on the bank are 'prop' (no one walks
through); its root is on the bank one walks to from the lake's door without crossing water. The fisherman and the boat take no tile (w = h = 0
for him, the boat's tiles stay water). Its own random draws; a world without a lake within reach
is made exactly as before.
"""
import json
from collections import deque
from pathlib import Path

from .ruins import plan_groups

RECIPE = json.loads((Path(__file__).parent / "data" / "fishery.json").read_text(encoding="utf-8"))
FACING = {(0, -1): "n", (0, 1): "s", (1, 0): "e", (-1, 0): "w"}


def _hops(w):
    """Each region's number of doors from the village."""
    near = {r: [] for r in range(len(w.regions))}
    for e in w.edges:
        if e.door is not None:
            near[e.a].append((e.b, e))
            near[e.b].append((e.a, e))
    hops, q = {w.start: (0, None)}, deque([w.start])
    while q:
        r = q.popleft()
        for n, e in near[r]:
            if n not in hops:
                hops[n] = (hops[r][0] + 1, e)
                q.append(n)
    return hops


def plan_fishery(tb, materials, hubs, targets):
    w = tb.w
    if not w.fat:
        return
    hops = _hops(w)
    lakes = sorted((hops[r][0], -len(w.regions[r]), r) for r, b in enumerate(w.biomes) if b == "lake" and r in hops)
    fished = None
    for _, _, r in lakes:
        if _jetty(tb, r, hops[r][1], materials, hubs, targets):
            fished = r
            break
    if w.land:
        return
    # a landing pier on every big lake but the fisherman's and the next nearest, left quiet;
    # the find-spot "pier" is on it (spots.py), a lake without one has no such spot
    P = RECIPE["pier"]
    for _, _, r in [l for l in lakes if l[2] != fished][1:]:
        wet = sum(1 for t, m in enumerate(tb.tiles) if m == materials["water"] and tb.region[t] == r)
        if wet >= P["least_water"]:
            _pier(tb, r, hops[r][1], materials, hubs, P)


def _pier(tb, r, door, materials, hubs, P):
    """A broad pier of boards out over open water, a boat moored along it; its outer end's cell is
    an anchor for the find-spot. Posts, bollards and freight are the view's ("pier", no tile)."""
    w, tw = tb.w, tb.tw
    choice = _site(tb, r, door, materials, hubs, P)
    if choice is None:
        return
    _, x, y, dx, dy, sx, sy, length, bs = choice
    wide, boards = P["width"], set()
    for i in range(wide):
        tb.reserved.add((y + sy * i) * tw + x + sx * i)
        for k in range(1, length + 1):
            t = (y + sy * i + dy * k) * tw + x + sx * i + dx * k
            tb.tiles[t] = materials["boards"]
            tb.forbidden.add(t)
            tb.reserved.add(t)
            boards.add(t)
    xs, ys = [t % tw for t in boards], [t // tw for t in boards]
    facing = FACING[(dx, dy)]
    w.props.append({"kind": "pier", "x": min(xs), "y": min(ys), "w": 0, "h": 0, "facing": facing,
                    "length": length, "width": wide})
    bx, by, k0 = x + sx * bs, y + sy * bs, max(2, length - 3)
    far = 1 if bs > 0 else 0
    for k in (k0, k0 + 1):
        tb.reserved.add((by + dy * k) * tw + bx + dx * k)
    w.props.append({"kind": "rowboat", "x": bx + dx * k0 + (1 if dx > 0 else 0) + (far if sx else 0),
                    "y": by + dy * k0 + (1 if dy > 0 else 0) + (far if sy else 0), "w": 0, "h": 0, "facing": facing})
    # whole cells (2 x 2 tiles) of it, the outermost first
    cells = [t for t in boards if t % tw % 2 == 0 and t // tw % 2 == 0 and {t + 1, t + tw, t + tw + 1} <= boards]
    cells.sort(key=lambda t: (-(t % tw * dx + t // tw * dy), t))
    w.anchors.setdefault("pier", []).extend(cells[:1])


def _jetty(tb, r, door, materials, hubs, targets):
    w, tw = tb.w, tb.tw
    J = RECIPE["jetty"]
    wide, water = J["width"], materials["water"]

    def tile(x, y):
        return y * tw + x if 0 <= x < tw and 0 <= y < tb.th else None

    choice = _site(tb, r, door, materials, hubs, J)
    if choice is None:
        return False
    _, x, y, dx, dy, sx, sy, length, bs = choice
    facing = FACING[(dx, dy)]
    roots = [tile(x + sx * i, y + sy * i) for i in range(wide)]
    for i in range(wide):
        for k in range(1, length + 1):
            t = tile(x + sx * i + dx * k, y + sy * i + dy * k)
            tb.tiles[t] = materials["boards"]
            tb.forbidden.add(t)
            tb.reserved.add(t)
    tb.reserved.update(roots)   # no path carved to it: the bank is dry from the door already (a lake's
                                # paths start in its middle, out on the water, and would lay boards)
    # the fisherman: on the corner between the last two rows, in the middle across (no tile of his own)
    ends = [(x + sx * i + dx * k, y + sy * i + dy * k) for i in range(wide) for k in (length - 1, length)]
    fx = sum(px for px, _ in ends) / len(ends) + 0.5
    fy = sum(py for _, py in ends) / len(ends) + 0.5
    w.props.append({"kind": "villager", "role": "fisherman", "x": round(fx), "y": round(fy), "w": 0, "h": 0,
                    "facing": facing})
    # the boat along the jetty's outer end, its tiles left water: no tile of its own either, at
    # the corner on the far side of its row of water (the view sets it in the middle of the row)
    bx, by = x + sx * bs, y + sy * bs
    k0 = max(2, length - 2)
    for k in (k0, k0 + 1):
        tb.reserved.add(tile(bx + dx * k, by + dy * k))
    far = 1 if bs > 0 else 0   # the row's side away from the jetty
    # along the jetty: the corner between its two tiles; across: the row's far edge
    cx = bx + dx * k0 + (1 if dx > 0 else 0) + (far if sx else 0)
    cy = by + dy * k0 + (1 if dy > 0 else 0) + (far if sy else 0)
    w.props.append({"kind": "rowboat", "x": cx, "y": cy, "w": 0, "h": 0, "facing": facing})
    # the nets and the catch on the bank, round the root (never on the water: kept off it for the while)
    lake = {t for t in range(len(tb.tiles)) if tb.region[t] == r and tb.tiles[t] == water} - tb.clear
    tb.clear |= lake
    plan_groups(tb, r, materials, hubs[r], (x + sx * wide / 2 - dx * 0.5 + 0.5 * (1 - sx),
                                            y + sy * wide / 2 - dy * 0.5 + 0.5 * (1 - sy)), RECIPE["groups"])
    tb.clear -= lake
    return True


def _site(tb, r, door, materials, hubs, J):
    """Where a jetty of this recipe fits best: (key, x, y, dx, dy, sx, sy, length, boat's side) or None."""
    from .terrain import WALKABLE
    tw, th = tb.tw, tb.th
    wide, (short, long_), ahead, best = J["width"], J["length"], J["open"], J["from_door"]
    water = materials["water"]
    # the bank one walks to from the lake's door without crossing water (a path over the water
    # would be boards too, and a jetty with a boardwalk wound about it is no jetty)
    depth, q = {}, deque()
    if door is not None:
        for t in tb.cell_tiles(door.door):
            for n in (t - 1, t + 1, t - tw, t + tw):
                if 0 <= n < len(tb.region) and tb.region[n] == r and n not in depth \
                        and WALKABLE[tb.tiles[n]] and tb.tiles[n] != water:
                    depth[n] = 0
                    q.append(n)
    while q:
        t = q.popleft()
        for n in (t - 1, t + 1, t - tw, t + tw):
            if 0 <= n < len(tb.region) and tb.region[n] == r and n not in depth \
                    and WALKABLE[tb.tiles[n]] and tb.tiles[n] != water:
                depth[n] = depth[t] + 1
                q.append(n)

    def tile(x, y):
        return y * tw + x if 0 <= x < tw and 0 <= y < th else None

    def free(t):
        return t is not None and tb.region[t] == r and t not in tb.reserved and t not in tb.forbidden \
            and t not in tb.clear and t != hubs[r]

    def wet(x, y):
        t = tile(x, y)
        return free(t) and tb.tiles[t] == water

    def land(x, y):
        t = tile(x, y)
        return free(t) and tb.tiles[t] != water and WALKABLE[tb.tiles[t]]

    choice = None
    for t, d in sorted(depth.items()):
        x, y = t % tw, t // tw
        for (dx, dy) in FACING:
            sx, sy = abs(dy), abs(dx)   # across the jetty
            cols = [(x + sx * i, y + sy * i) for i in range(wide)]
            if not all(land(cx, cy) for cx, cy in cols):
                continue
            # as long as it can be: all water under it, open water ahead, room for the boat beside
            for length in range(long_, short - 1, -1):
                under = all(wet(cx + dx * k, cy + dy * k) for cx, cy in cols for k in range(1, length + 1))
                clear = all(wet(cx + dx * k, cy + dy * k) for cx, cy in cols for k in range(length + 1, length + 1 + ahead))
                if not (under and clear):
                    continue
                # a finger out into the water: water on both its sides past the bank's edge
                sides = [(x - sx, y - sy), (x + sx * wide, y + sy * wide)]
                if not all(wet(ox + dx * k, oy + dy * k) for ox, oy in sides for k in range(2, length + 1 + ahead)):
                    continue
                for bs in (-1, wide):   # the boat's side: left of the first column or right of the last
                    bx, by = x + sx * bs, y + sy * bs
                    if all(wet(bx + dx * k, by + dy * k) for k in range(2, length + 1)):
                        key = (abs(d - best), -length, t, dx, dy, bs)
                        if choice is None or key < choice[0]:
                            choice = (key, x, y, dx, dy, sx, sy, length, bs)
                        break
                break
    return choice
