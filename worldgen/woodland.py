"""The working wood behind a fat village's oak wood (recipe: worldgen/data/woodland.json): a
woodcutters' clearing in the dark wood past the oaks, stumps round it, the woodcutter's pile and
block, a felled tree, and the charcoal burner's pit nearby.

Runs after the village and the ruins, before the paths are carved, like them: what it puts down
is 'prop' (no one walks through), forbidden to the paths; a path is carved to the clearing's
middle. Its own random draws; a world without an oak wood is made exactly as before.
"""
import json
import random
from pathlib import Path

from .ruins import plan_groups

RECIPE = json.loads((Path(__file__).parent / "data" / "woodland.json").read_text(encoding="utf-8"))


def plan_woodland(tb, materials, hubs, targets):
    """In the dark wood (World.darkwood), some way in from the oak wood's door."""
    w = tb.w
    if w.darkwood is None:
        return
    r = w.darkwood
    door = next(e for e in w.edges if e.door is not None and {e.a, e.b} == {r, w.oakwood})
    depth, reach = tb.from_door(door, r), 0
    tw, th = tb.tw, tb.th
    C = RECIPE["clearing"]
    least, best, most = C["beyond"]
    rad = C["radius"]
    hub = hubs[r]
    trees = {materials["tree"], materials["pine"], materials["bush"]}

    def fits(t):
        x, y = t % tw, t // tw
        for yy in range(y - rad - 1, y + rad + 2):
            for xx in range(x - rad - 1, x + rad + 2):
                if not (0 <= xx < tw and 0 <= yy < th):
                    return False
                n = yy * tw + xx
                if (xx - x) ** 2 + (yy - y) ** 2 > (rad + 1) ** 2:
                    continue
                if tb.region[n] != r or n == hub or n in tb.forbidden or n in tb.clear:
                    return False
        return True

    # best at `best` in from the door; failing anywhere in least..most, then anywhere it fits
    spots = sorted((not least <= d - reach <= most, abs(d - reach - best), t) for t, d in depth.items())
    spots = [(k, t) for _, k, t in spots]
    centre = next((t for _, t in spots if fits(t)), None)
    if centre is None:
        return
    rng = random.Random(tb.w.seed * 104729 + r)
    cx, cy = centre % tw, centre // tw
    felled = []
    for yy in range(cy - rad, cy + rad + 1):
        for xx in range(cx - rad, cx + rad + 1):
            d2 = (xx - cx) ** 2 + (yy - cy) ** 2
            t = yy * tw + xx
            if d2 > rad * rad or t in tb.reserved:
                continue
            if tb.tiles[t] in trees:
                tb.tiles[t] = materials["grass"]
                if d2 >= 9:   # the middle stays open
                    felled.append(t)
    tb.reserved.add(centre)
    targets[r].append([centre])
    plan_groups(tb, r, materials, hub, (cx + 0.5, cy + 0.5), RECIPE["groups"])
    rng.shuffle(felled)
    left = 0
    for t in felled:
        if left >= C["stumps"]:
            break
        x, y = t % tw, t // tw
        if t in tb.forbidden or any(n in tb.forbidden for n in (t - 1, t + 1, t - tw, t + tw)):
            continue   # not against another thing: a way always goes past
        tb.tiles[t] = materials["prop"]
        tb.forbidden.add(t)
        tb.w.props.append({"kind": "stump", "x": x, "y": y, "w": 1, "h": 1, "facing": "nesw"[rng.randrange(4)]})
        left += 1
