"""A fat world's village (generate(fat=True)), laid out the way a real one grows.

Streets run from the green (the region's hub) out to every gate, and a track to the far fields
where no gate leads. Households line them on both sides, nearest the green first, each a strip
of land back from the street: the house with its door to the street, a yard behind with the
byre (or, every third, a barn with a haystack by it) and often a shed, and behind the yard the
vegetable garden. The green with the well is in the middle, where the lanes meet; the smithy
stands by a gate, away from the thatch; the pond lies toward the lake, or the farthest corner;
the open land farther out becomes strips of field.

The recipe (sizes, depths, chances, what stands where and who works there) is data:
worldgen/data/village.json. This file is only how a village grows from it.

Tiles are about a metre, so buildings are their real size (a house 6 x 4). Everything is laid
before the paths to doors, items and people are carved, and nothing goes on a tile those need.
Whatever was placed by hand (places.py) is already there and blocks: the village grows round it.
The village has its own random stream: tuning it moves nothing else in the world.

Whatever a find-spot can sit at is recorded in `world.anchors` (kind -> tiles in front of it),
so spots.py puts a barn spot at a barn and a scarecrow in a garden or a field. Every building is
recorded in `world.buildings` (kind, tiles, the way its front looks), every thing, beast and
villager in `world.props`; each stands on tiles no one walks through.
"""
import json
import math
import random
from collections import deque
from pathlib import Path

RECIPE = json.loads((Path(__file__).parent / "data" / "village.json").read_text(encoding="utf-8"))

LOOKS = {"street": (0, -1), "back": (0, 1), "along": (1, 0), "against": (-1, 0)}
# fields of a recipe's thing that say how to place it; the rest are written onto it as they are
HOW = {"kind", "role", "chance", "spots", "look", "one_in_village", "with", "on_wall", "anchor", "apart"}


def _largest_rect(tiles, tw, long, short):
    """The largest rectangle (x0, y0, x1, y1) wholly in a set of tiles, its sides at most long
    and short (either way round); None if the set is empty."""
    if not tiles:
        return None
    xs, ys = [t % tw for t in tiles], [t // tw for t in tiles]
    gx0, gy0, gx1, gy1 = min(xs), min(ys), max(xs), max(ys)
    best, rect = 0, None
    heights = [0] * (gx1 - gx0 + 1)
    for y in range(gy0, gy1 + 1):
        for i in range(len(heights)):
            heights[i] = heights[i] + 1 if y * tw + gx0 + i in tiles else 0
        # every run of columns: the lowest height over it (capped), the widest it may be
        for i in range(len(heights)):
            hmin = 10 ** 9
            for j in range(i, min(len(heights), i + long)):
                hmin = min(hmin, heights[j])
                if hmin == 0:
                    break
                wdt = j - i + 1
                hgt = min(hmin, long if wdt <= short else short)
                if wdt > short and hgt > short:
                    hgt = short
                if wdt * hgt > best:
                    best, rect = wdt * hgt, (gx0 + i, y - hgt + 1, gx0 + j, y)
    return rect


class VillagePlanner:
    def __init__(self, tb, r, materials, recipe=RECIPE):
        self.tb, self.w, self.r, self.M = tb, tb.w, r, materials
        self.R = recipe
        self.tw, self.th = tb.tw, tb.th
        self.rng = random.Random(f"village {self.w.seed}")
        self.taken = set()                  # tiles something stands or grows on
        self.anchors = {}                   # kind -> tiles in front of it
        self.edge = self._edge_distance()   # tile -> tiles to the region's edge
        self.keep = set()                   # tiles nothing may stand on: door paths, lanes
        self.homes = []                     # (frame, lines, out kind, shed, inn) per household
        self.forge = None                   # the smithy's frame
        self.well = None                    # the well's top-left tile
        self.props = self.w.props           # what was placed by hand is there already
        self.buildings = self.w.buildings
        self.taken_by_props = set()
        self.fair_tiles = set()             # the fair: its stalls, traders, goods and the room before them (groves keep off)
        self.field_wagons = []              # (x0, y0, x1, y1) of the fields that get a wagon at a corner

    # --- helpers ---------------------------------------------------------------
    def _edge_distance(self):
        tw, reg, r = self.tw, self.tb.region, self.r
        dist, q = {}, deque()
        for t, o in enumerate(reg):
            if o == r and any(reg[n] != r for n in (t - 1, t + 1, t - tw, t + tw)):
                dist[t] = 0
                q.append(t)
        while q:
            t = q.popleft()
            for n in (t - 1, t + 1, t - tw, t + tw):
                if reg[n] == r and n not in dist:
                    dist[n] = dist[t] + 1
                    q.append(n)
        return dist

    def free(self, t, margin=2):
        tb = self.tb
        return (self.edge.get(t, -1) >= margin and t not in self.taken and t not in tb.path
                and t not in tb.reserved and t not in tb.forbidden and t not in tb.clear)

    def anchor(self, kind, t):
        self.anchors.setdefault(kind, []).append(t)

    def put(self, tiles, material, block=True):
        for t in tiles:
            self.tb.tiles[t] = self.M[material]
            self.taken.add(t)
            if block:
                self.tb.forbidden.add(t)

    def building(self, kind, tiles, facing, **more):
        """Put a building and write it down: kind, its tiles' box, the way its front looks."""
        self.put(tiles, kind)
        tw = self.tw
        xs, ys = [t % tw for t in tiles], [t // tw for t in tiles]
        self.buildings.append({"kind": kind, "x": min(xs), "y": min(ys), "w": max(xs) - min(xs) + 1,
                               "h": max(ys) - min(ys) + 1, "facing": facing, **more})

    def _apart(self, tiles, gap):
        """No other building within `gap` tiles (roofs overhang their walls: with one tile
        between them two eaves all but touch)."""
        tw = self.tw
        for b in self.buildings:
            for t in tiles:
                x, y = t % tw, t // tw
                if b["x"] - gap <= x < b["x"] + b["w"] + gap and b["y"] - gap <= y < b["y"] + b["h"] + gap:
                    return False
        return True

    def ring_free(self, tiles, ring=1):
        """The tiles, and a ring round them, all free (buildings never touch)."""
        tw = self.tw
        want = set(tiles)
        for t in tiles:
            for dy in range(-ring, ring + 1):
                for dx in range(-ring, ring + 1):
                    want.add(t + dx + dy * tw)
        return all(self.free(t) for t in want)

    # --- the plan --------------------------------------------------------------
    def run(self, doors):
        streets = self._streets(doors)
        self._green()
        if streets:
            self._smithy(streets[0])
            self._households(streets)
        self._pond()
        self._fields()
        self._furnish()
        self.w.anchors = self.anchors

    def _streets(self, doors):
        """From the green out to every gate, nearest gate first; each street laid as the paths
        are (2 wide, dirt) and returned as its tiles from the green outward."""
        S = self.R["streets"]
        mine = [ts for eid, ts in sorted(doors.items()) if self.r in (self.w.edges[eid].a, self.w.edges[eid].b)]
        tw, hub = self.tw, self.w.spawn
        far = lambda t: abs(t % tw - hub % tw) + abs(t // tw - hub // tw)  # noqa: E731
        connected, streets = {hub}, []
        self.tb._lay(hub, "village", self.r)
        for gate in sorted(mine, key=lambda ts: (far(ts[0]), ts[0])):
            route = self.tb._dijkstra(self.r, connected, set(gate))
            route = [t for t in reversed(route) if self.tb.region[t] == self.r]
            for t in route:
                self.tb._lay(t, "village", self.r)
            connected.update(route)
            if len(route) >= S["min_length"]:
                streets.append(route)
        # and a track out to the far fields, where no gate leads
        gates = [t for ts in mine for t in ts]
        def away(t):
            near_gate = min((abs(t % tw - g % tw) + abs(t // tw - g // tw) for g in gates), default=0)
            return min(near_gate, far(t) * 2)
        inner = [t for t, e in self.edge.items() if e >= S["track_from_edge"]]
        if inner:
            end = max(inner, key=lambda t: (away(t), t))
            if away(end) > S["track_beyond"]:
                route = self.tb._dijkstra(self.r, connected, {end})
                route = [t for t in reversed(route) if self.tb.region[t] == self.r]
                for t in route:
                    self.tb._lay(t, "village", self.r)
                connected.update(route)
                streets.append(route)
        return streets

    def _green(self):
        """Keep the middle open, and dig the well at its edge."""
        G = self.R["green"]
        tw, hub = self.tw, self.w.spawn
        hx, hy = hub % tw, hub // tw
        r2, w2 = G["radius"] ** 2, G["well_from_middle"] ** 2
        green = [t for t in self.edge if (t % tw - hx) ** 2 + (t // tw - hy) ** 2 <= r2]
        spots = sorted(green, key=lambda t: (abs((t % tw - hx) ** 2 + (t // tw - hy) ** 2 - w2), t))
        for t in spots:
            well = [t, t + 1, t + tw, t + tw + 1]
            if self.ring_free(well):
                self.building("well", well, "s")
                self.well = t
                for n in (t - 1, t + 2, t - tw, t + 2 * tw):
                    if self.free(n, 1):
                        self.anchor("well", n)
                break
        for t in green:
            if self.free(t, 1):
                self.anchor("green", t)
        self.taken.update(green)

    def _frame(self, street, i):
        """At street tile i: (x, y, horizontal) by the street's direction there."""
        tw = self.tw
        a, b = street[max(0, i - 4)], street[min(len(street) - 1, i + 4)]
        dx, dy = b % tw - a % tw, b // tw - a // tw
        t = street[i]
        return t % tw, t // tw, abs(dx) >= abs(dy)

    def _rect(self, x, y, horiz, side, a0, a1, d0, d1):
        """Tiles of the rectangle a0 <= along < a1, d0 <= away < d1 in the street's frame."""
        tw, th = self.tw, self.th
        out = []
        for a in range(a0, a1):
            for d in range(d0, d1):
                tx, ty = (x + a, y + side * d) if horiz else (x + side * d, y + a)
                if not (0 <= tx < tw and 0 <= ty < th):
                    return None
                out.append(ty * tw + tx)
        return out

    def _part(self, frame, part, d):
        """A building of the recipe ({size, along, away}) whose line is `d` from the street."""
        x, y, horiz, side = frame
        (w, h), a = part["size"], part["along"]
        d += part.get("away", 0)
        return self._rect(x, y, horiz, side, a, a + w, d, d + h)

    def _front(self, x, y, horiz, side, a, d):
        return (y + side * d) * self.tw + x + a if horiz else (y + a) * self.tw + x + side * d

    def _trodden(self, tiles):
        """Bare earth where feet go (the door path, the yard): only over grass, never a building,
        a garden or the street."""
        soft = (self.M["grass"], self.M["flowers"])
        for t in tiles or []:
            if self.tb.tiles[t] in soft and t not in self.tb.path and t not in self.tb.forbidden:
                self.tb.tiles[t] = self.M["dirt"]

    def _door_path(self, x, y, horiz, side, a0, a1, d0, d1):
        """A two-wide path from the street to the middle of a front (the door is there)."""
        tiles = self._rect(x, y, horiz, side, a0, a1, d0, d1)
        self._trodden(tiles)
        self.keep.update(tiles or [])

    def _smithy(self, street):
        S, setback = self.R["smithy"], self.R["households"]["setback"]
        for i in range(S["street_from"], min(len(street), S["street_to"]), S["every"]):
            x, y, horiz = self._frame(street, i)
            for side in (1, -1):
                frame = (x, y, horiz, side)
                foot = self._part(frame, S, setback)
                if foot and self.ring_free(foot):
                    self.building("smithy", foot, self._facing(frame, *LOOKS["street"]))
                    middle = S["along"] + S["size"][0] // 2
                    self.anchor("smithy", self._front(x, y, horiz, side, middle, setback - 1))
                    self._door_path(x, y, horiz, side, middle - 1, middle + 1, 0, setback)
                    self.forge = frame
                    # the work yard before it, trampled bare
                    self._trodden(self._rect(x, y, horiz, side, S["along"], S["along"] + S["size"][0], 1, setback))
                    return

    def _households(self, streets):
        """Along every street, the nearest the green first: a village grows from its middle."""
        H = self.R["households"]
        rng, placed = self.rng, 0
        tw, hub = self.tw, self.w.spawn
        end = H["from_street_end"]
        spots = [(street, i) for street in streets for i in range(end, len(street) - end, H["every"])]
        spots.sort(key=lambda si: abs(si[0][si[1]] % tw - hub % tw) + abs(si[0][si[1]] // tw - hub // tw))
        for street, i in spots:
            for side in ((1, -1) if rng.random() < 0.5 else (-1, 1)):
                if placed >= H["max"]:
                    return
                # the first, nearest the green, is the inn: set back, a table out front
                if self._household(street, i, side, barn=placed % H["barn_every"] == 1, inn=placed == 0):
                    placed += 1

    def _household(self, street, i, side, barn, inn=False):
        H = self.R["households"]
        x, y, horiz = self._frame(street, i)
        frame = (x, y, horiz, side)
        R = self._rect
        d = H["setback"] + (H["inn_setback"] if inn else 0)
        house = self._part(frame, H["house"], d)
        yard0 = d + H["house"]["size"][1]
        d_yard = yard0 + H["yard"]
        out_kind = "barn" if barn else "byre"
        out = self._part(frame, H[out_kind], d_yard)
        hay = self._part(frame, H["haystack"], d_yard) if barn else None
        shed = None
        if not barn and self.rng.random() < H["shed"]["chance"]:
            shed = self._part(frame, H["shed"], d_yard)
        back = d_yard + H[out_kind]["size"][1] + 1
        g0, g1 = H["garden"]["along"]
        garden = R(x, y, horiz, side, g0, g1, back, back + H["garden"]["deep"])
        parts = [p for p in (house, out, hay, shed) if p is not None]
        if any(p is None for p in (house, out)) or not all(self.ring_free(p) and self._apart(p, H["apart"]) for p in parts):
            return False
        # all four buildings apart from each other as well as from the rest
        if len({t for p in parts for t in p}) != sum(len(p) for p in parts):
            return False
        street_look = self._facing(frame, *LOOKS["street"])
        middle = lambda part: H[part]["along"] + H[part]["size"][0] // 2  # noqa: E731
        self.building("house", house, street_look, **({"use": "inn"} if inn else {}))
        self.anchor("inn" if inn else "house", self._front(x, y, horiz, side, middle("house"), d - 1))
        lines = {"street": 0, "front": d, "yard": yard0, "back": d_yard}
        self.homes.append((frame, lines, out_kind, shed is not None, inn))
        self.building(out_kind, out, street_look)
        self.anchor(out_kind, self._front(x, y, horiz, side, middle(out_kind), d_yard - 1))
        if hay:
            self.building("haystack", hay, street_look)
        if shed:
            self.building("shed", shed, street_look)
            self.anchor("shed", self._front(x, y, horiz, side, middle("shed"), d_yard - 1))
        # the yard between house and outbuildings stays open ground, but no one else's
        yard = R(x, y, horiz, side, g0, g1, yard0, d_yard) or []
        self.taken.update(yard)
        # paths: street to the door in the middle of the front, and down the house's side into
        # the yard, which is trodden bare before the byre or barn doors
        m = middle("house")
        self._door_path(x, y, horiz, side, m - 1, m + 1, 0, d)
        lane = H["side_lane"][0] if self.rng.random() < 0.5 else H["side_lane"][1]
        self._trodden(R(x, y, horiz, side, lane, lane + 2, 0, d_yard))
        self.keep.update(R(x, y, horiz, side, lane, lane + 2, 0, d_yard) or [])
        t0, t1 = H["trodden_yard"]
        self._trodden(R(x, y, horiz, side, t0, t1, yard0, d_yard))
        if garden and all(self.free(t, 1) for t in garden):
            beds = [t for t in garden]
            self.put(beds, "garden", block=False)
            for t in beds[len(beds) // 3::len(beds) // 3 or 1]:
                self.anchor("garden", t)
        return True

    def _pond(self):
        """Toward the lake next door if there is one, else the corner farthest from the green."""
        P = self.R["pond"]
        w, tw, hub = self.w, self.tw, self.w.spawn
        lakes = [m for m, _ in w.adjacency(("tree", "shortcut", "closed"))[self.r] if w.biomes[m] == "lake"]
        if lakes:
            cx, cy = w.centroid(lakes[0])
            goal = (cx * 2, cy * 2)
        else:
            goal = None
        rx = P["rx"][0] + self.rng.random() * P["rx"][1]
        ry = P["ry"][0] + self.rng.random() * P["ry"][1]
        mx, my = math.ceil(sum(P["rx"])), math.ceil(sum(P["ry"]))
        s = P["shore"]
        best = None
        for c, e in self.edge.items():
            if e < P["from_edge"]:
                continue
            x, y = c % tw, c // tw
            pond = [(y + dy) * tw + x + dx for dy in range(-my, my + 1) for dx in range(-mx, mx + 1)
                    if (dx / rx) ** 2 + (dy / ry) ** 2 <= 1]
            if goal:
                score = -math.hypot(x - goal[0], y - goal[1])
            else:
                score = math.hypot(x - hub % tw, y - hub // tw)
            if best is not None and score <= best[0]:
                continue
            if not all(self.free(t, 1) for t in pond):
                continue
            # a shore all round: no wall, street or garden within `shore` tiles of the water
            near = {t + dx + dy * tw for t in pond for dy in range(-s, s + 1) for dx in range(-s, s + 1)}
            if any(t in self.taken or t in self.tb.path for t in near):
                continue
            best = (score, pond)
        if best:
            self.put(best[1], "water")
            shore = {n for t in best[1] for n in (t - 1, t + 1, t - tw, t + tw)} - set(best[1])
            for t in sorted(shore):
                if self.free(t, 1):
                    self.anchor("pond", t)
            self.taken.update(shore)

    def _fields(self):
        """Strips of field on the open land well away from the houses (the common pasture
        stays grass round the green)."""
        F = self.R["fields"]
        tw, hub = self.tw, self.w.spawn
        near = set()
        tb = self.tb
        q = deque((t, 0) for t in self.taken | tb.path | tb.reserved | tb.forbidden | tb.clear
                  if tb.region[t] == self.r)
        seen = {t for t, _ in q}
        while q:   # within `clear_of` tiles of anything
            t, d = q.popleft()
            near.add(t)
            if d >= F["clear_of"]:
                continue
            for n in (t - 1, t + 1, t - tw, t + tw):
                if n not in seen and tb.region[n] == self.r:
                    seen.add(n)
                    q.append((n, d + 1))
        hx, hy = hub % tw, hub // tw
        land = {t for t, e in self.edge.items()
                if e >= F["from_edge"] and t not in near and math.hypot(t % tw - hx, t // tw - hy) > F["from_green"]}
        # the land cut into plots, the biggest first: a long strip of field, or a kitchen garden
        # where only a small one fits; a grass balk a tile wide round each
        plots = []
        while True:
            rect = _largest_rect(land, tw, F["max_long"], F["max_short"])
            if not rect:
                break
            x0, y0, x1, y1 = rect
            w, h = x1 - x0 + 1, y1 - y0 + 1
            if min(w, h) < F["min_side"] or w * h < F["min_area"]:
                break
            tiles = [y * tw + x for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
            kind = "field" if w * h >= F["field_area"] else "garden"
            orchards = sum(1 for k, _ in plots if k == "orchard")
            fields_so_far = sum(1 for k, _ in plots if k == "field")
            # the biggest plot stays a field; then the wide ones are orchards until there are
            # `orchards`, and after that every orchard_of-th
            if (kind == "field" and min(w, h) >= F["orchard_min_side"] and fields_so_far >= 1
                    and (orchards < F["orchards"] or len(plots) % F["orchard_of"] == F["orchard_of"] - 1)):
                kind = "orchard"   # fruit trees in rows on the grass, no longer than orchard_max_long
                if w >= h:
                    x1 = min(x1, x0 + F["orchard_max_long"] - 1)
                else:
                    y1 = min(y1, y0 + F["orchard_max_long"] - 1)
                tiles = [y * tw + x for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
                # edge to edge: trees `orchard_every` apart along the long side, rows two tiles apart
                # across it, every other row shifted by one into the gaps of its neighbours
                k = F["orchard_every"]
                along_x = w >= h
                a0, a1, c0, c1 = (x0, x1, y0, y1) if along_x else (y0, y1, x0, x1)
                for row, c in enumerate(range(c0, c1 + 1, 2)):
                    for a in range(a0 + row % 2, a1 + 1, k):
                        self._tree(c * tw + a if along_x else a * tw + c)
            else:
                self.put(tiles, kind, block=False)
                if kind == "field" and fields_so_far < F["wagons"]:
                    self.field_wagons.append((x0, y0, x1, y1))
            plots.append((kind, tiles))
            land -= {y * tw + x for y in range(y0 - 1, y1 + 2) for x in range(x0 - 1, x1 + 2)}
        fields = [t for kind, tiles in plots if kind == "field" for t in tiles]
        for t in fields[::max(1, len(fields) // F["anchors"])]:
            self.anchor("field", t)
        for kind, tiles in plots:
            if kind == "garden":
                self.anchor("garden", tiles[len(tiles) // 2])

    def _field_wagon(self, x0, y0, x1, y1):
        """A wagon at a field's corner, along its long side, loaded from the harvest."""
        tw, F = self.tw, self.R["fields"]
        load = self._draw(F["wagon_load"])
        if x1 - x0 >= y1 - y0:   # long east-west: the wagon lies along it, at either end
            spots = [((x0, y0), (x0 + 3, y0 + 1), "e"), ((x1 - 3, y1 - 1), (x1, y1), "w")]
        else:
            spots = [((x0, y0), (x0 + 1, y0 + 3), "s"), ((x1 - 1, y1 - 3), (x1, y1), "n")]
        for (ax, ay), (bx, by), facing in spots:
            tiles = [y * tw + x for y in range(ay, by + 1) for x in range(ax, bx + 1)]
            if self._tiles_thing("wagon", tiles, facing, load=load):
                return

    def _tree(self, t):
        """A fruit tree on its tile (no one walks through it)."""
        self.tb.tiles[t] = self.M["prop"]
        self.taken_by_props.add(t)
        self.tb.forbidden.add(t)
        self.taken.add(t)
        self.props.append({"kind": "fruit tree", "x": t % self.tw, "y": t // self.tw, "w": 1, "h": 1, "facing": "s"})

    # --- the furnishing ---------------------------------------------------------
    def _open(self, t):
        tb = self.tb
        return (tb.region[t] == self.r and self.edge.get(t, -1) >= 1 and t not in self.keep
                and t not in tb.path and t not in tb.forbidden and t not in tb.reserved
                and t not in tb.clear and tb.tiles[t] in self.soft)

    def _facing(self, frame, da, dd):
        """A direction in a frame (along, away from the street) as a compass letter (y grows south)."""
        _, _, horiz, side = frame
        dx, dy = (da, side * dd) if horiz else (side * dd, da)
        return {(0, -1): "n", (1, 0): "e", (0, 1): "s", (-1, 0): "w"}[(dx, dy)]

    def _tiles_thing(self, kind, tiles, facing, **more):
        """Stand a thing on these tiles if they are all open; True if it went."""
        if not tiles or not all(self._open(t) for t in tiles):
            return False
        tw = self.tw
        for t in tiles:
            self.tb.tiles[t] = self.M["prop"]
            self.taken_by_props.add(t)
            self.tb.forbidden.add(t)
            self.taken.add(t)
        xs, ys = [t % tw for t in tiles], [t // tw for t in tiles]
        self.props.append({"kind": kind, "x": min(xs), "y": min(ys), "w": max(xs) - min(xs) + 1,
                           "h": max(ys) - min(ys) + 1, "facing": facing, **more})
        return True

    def _spot(self, kind, frame, lines, spot, look, **more):
        """A thing over one recipe spot [a0, a1, line, d0, d1] of a frame, looking `look` = (da, dd)."""
        a0, a1, line, d0, d1 = spot
        x, y, horiz, side = frame
        base = lines[line]
        tiles = self._rect(x, y, horiz, side, a0, a1, base + d0, base + d1)
        return self._tiles_thing(kind, tiles, self._facing(frame, *look), **more)

    def _anchor_before(self, prop, kind):
        """A find-spot's place in front of a thing (the coop's door): the tiles one to three out
        from the middle of the side it faces (spots.py keeps those whose cell stays clear)."""
        dx, dy = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}[prop["facing"]]
        cx = prop["x"] + (prop["w"] - 1) // 2 if dx == 0 else (prop["x"] + prop["w"] - 1 if dx > 0 else prop["x"])
        cy = prop["y"] + (prop["h"] - 1) // 2 if dy == 0 else (prop["y"] + prop["h"] - 1 if dy > 0 else prop["y"])
        for k in (1, 2, 3):
            x, y = cx + dx * k, cy + dy * k
            if 0 <= x < self.tw and 0 <= y < len(self.tb.tiles) // self.tw:
                self.anchor(kind, y * self.tw + x)

    def _draw(self, value):
        """A recipe value as it is, or one of {choice: weight} drawn (weights in order, summing to 1)."""
        if not isinstance(value, dict):
            return value
        r, total = self.rng.random(), 0.0
        for choice, weight in value.items():
            total += weight
            if r < total:
                return choice
        return choice

    def _item(self, item, frame, lines, done):
        """One entry of the recipe's furnishing at a household or the smithy; True if it went."""
        if "herd" in item:
            return self._herd(item, frame, lines, done)
        once = item.get("one_in_village") is True
        key = item.get("role") or item.get("kind")
        if once and key in done:
            return False
        if item.get("chance", 1) < 1 and self.rng.random() >= item["chance"]:
            return False
        look = LOOKS[item["look"]]
        if "on_wall" in item:
            # on the wall over a door: takes no tile (w, h 0), x y is the tile before it
            a, line, d = item["on_wall"]
            t = self._front(*frame, a, lines[line] + d)
            self.props.append({"kind": item["kind"], "x": t % self.tw, "y": t // self.tw, "w": 0, "h": 0,
                               "facing": self._facing(frame, *look)})
            return True
        if "role" in item:
            kind, more = "villager", {"role": item["role"]}
        else:
            kind, more = self._draw(item["kind"]), {}
        more.update({k: self._draw(v) for k, v in item.items() if k not in HOW and not k.startswith("_")})
        def clear(s):
            """With "apart": n, a spot n tiles off every building (eaves overhang their walls)."""
            if "apart" not in item:
                return True
            a0, a1, line, d0, d1 = s
            tiles = self._rect(*frame, a0, a1, lines[line] + d0, lines[line] + d1)
            return bool(tiles) and self._apart(tiles, item["apart"])
        went = any(clear(s) and self._spot(kind, frame, lines, s, look, **more) for s in item["spots"])
        if went and "anchor" in item:
            self._anchor_before(self.props[-1], item["anchor"])
        if went and once:
            done.add(key)
        if went and "with" in item:
            self._item(item["with"], frame, lines, done)
        return went

    def _fair(self, R):
        """A small fair round the well: stalls facing it, a trader behind each, goods at one end,
        a buyer or two before them. Whatever has no room is left out."""
        rng, tw = self.rng, self.tw
        cx, cy = self.well % tw + 1, self.well // tw + 1          # the well's middle (it is 2 x 2)
        lo, hi = R["from_well"]
        ring = [(cx + dx, cy + dy) for dy in range(-hi, hi + 1) for dx in range(-hi, hi + 1)
                if lo * lo <= dx * dx + dy * dy <= hi * hi]
        rng.shuffle(ring)
        # the widest open grass first: a fair spreads where the green is broad, not in a yard

        grass = {self.M[m] for m in R["on"]}

        def room(x, y):
            return sum(1 for dy in range(-3, 4) for dx in range(-3, 4)
                       if 0 <= x + dx < tw and self._open((y + dy) * tw + x + dx)
                       and self.tb.tiles[(y + dy) * tw + x + dx] in grass)
        ring.sort(key=lambda t: -room(*t))
        step = {"e": (1, 0), "w": (-1, 0), "n": (0, -1), "s": (0, 1)}
        back = {"e": "w", "w": "e", "n": "s", "s": "n"}
        core, fronts, buyers = [], [], list(R["buyers"])   # the stalls' own tiles; the room before them
        rng.shuffle(buyers)

        def put(stall, x, y, look):
            fx, fy = step[look]
            ax, ay = (0, 1) if fx else (1, 0)                   # along the stall's length
            length = stall["length"]
            tiles = [(x + ax * i, y + ay * i) for i in range(length)]
            # behind it the trader, or two (man and wife) at its two ends
            traders = stall.get("traders", [R["trader"]])
            at = [length // 2] if len(traders) == 1 else [0, length - 1]
            behinds = [(x + ax * i - fx, y + ay * i - fy) for i in at]
            end = (x + ax * length, y + ay * length)
            front = [(tx + fx, ty + fy) for tx, ty in tiles]
            own = tiles + behinds + [end]
            if any(abs(tx - px) <= R["apart"] and abs(ty - py) <= R["apart"] for tx, ty in own for px, py in core):
                return False
            if any(t in fronts for t in own) or any(t in core for t in front):
                return False   # nothing on another stall's room for buyers
            if not all(0 <= tx < tw and self._open(ty * tw + tx) for tx, ty in own):
                return False
            if not all(0 <= tx < tw and (self._open(ty * tw + tx) or ty * tw + tx in self.tb.path) for tx, ty in front):
                return False   # room before it for the buyers: open ground, or the road
            self._tiles_thing(stall["kind"], [ty * tw + tx for tx, ty in tiles], look)
            for (bx, by), role in zip(behinds, traders):
                self._tiles_thing("villager", [by * tw + bx], look, role=role)
            self._tiles_thing(self._draw(R["goods"]), [end[1] * tw + end[0]], look)
            if buyers and rng.random() < R["buyer_chance"]:
                bx, by = front[length // 2]
                self._tiles_thing("villager", [by * tw + bx], back[look], role=buyers.pop())
            core.extend(own)
            fronts.extend(front)
            self.fair_tiles.update(ty * tw + tx for tx, ty in own + front)
            return True

        # the first stall where the green is broadest, facing the well; the others in two rows
        # facing each other across a lane (`lane` tiles between their fronts' rows and theirs):
        # one in its row beside it, one across, and so on (buyers turn from one to the other)
        first, rows = None, {0: [], 1: []}
        for stall in R["stalls"]:
            if first is None:
                for x, y in ring:
                    dx, dy = cx - x, cy - y
                    look = ("e" if dx > 0 else "w") if abs(dx) >= abs(dy) else ("s" if dy > 0 else "n")
                    if put(stall, x, y, look):
                        first = (x, y, look)
                        rows[0].append(0)
                        break
                continue
            x1, y1, look1 = first
            fx, fy = step[look1]
            ax, ay = (0, 1) if fx else (1, 0)
            depth = R["lane"] + 1
            done = False
            # the row with fewer stalls first (the first row on a tie), then the other
            for row in sorted(rows, key=lambda k: (len(rows[k]), k)):
                taken = rows[row] or rows[0]
                mid = sum(taken) / len(taken)
                for shift in sorted(range(-10, 11), key=lambda k: (abs(k - mid), k)):
                    x = x1 + fx * depth * row + ax * shift
                    y = y1 + fy * depth * row + ay * shift
                    if put(stall, x, y, back[look1] if row else look1):
                        rows[row].append(shift)
                        done = True
                        break
                if done:
                    break

    def _herd(self, item, frame, lines, done):
        """Beasts loose in the yard: one, or two by `more_chance`; the first may be the village's
        one of a kind (the bull, only `among` its own herd). The herd is one kind a yard, drawn once."""
        rng = self.rng
        herd = self._draw(item["herd"])
        (a0, a1), ((l0, o0), (l1, o1)) = item["along"], item["away"]
        w, h = item["size"]
        shift = item.get("or_shift", 0)
        one = item.get("one_in_village")
        for _ in range(1 + (rng.random() < item.get("more_chance", 0))):
            a = rng.randrange(a0, a1)
            dd = rng.randrange(lines[l0] + o0, lines[l1] + o1)
            look = LOOKS["along"] if rng.random() < 0.5 else LOOKS["against"]
            spots = [[a, a + w, "street", dd, dd + h], [a + shift, a + shift + w, "street", dd, dd + h]]
            if one and one.get("among", herd) == herd and one["kind"] not in done and rng.random() < one["chance"]:
                if any(self._spot(one["kind"], frame, lines, s, look) for s in spots):
                    done.add(one["kind"])
                continue
            any(self._spot(herd, frame, lines, s, look) for s in spots)

    def _furnish(self):
        M = self.M
        self.soft = (M["grass"], M["flowers"], M["dirt"], M["garden"], M["field"])
        # the cells find-spots will use (spots.py puts items on an anchor's cell): a building's few
        # are kept clear; of the wide ones (the green, gardens, fields, the pond's shore) only those
        # nothing came to stand on stay anchors
        def cell(t):
            x, y = t % self.tw // 2 * 2, t // self.tw // 2 * 2
            return {y * self.tw + x, y * self.tw + x + 1, (y + 1) * self.tw + x, (y + 1) * self.tw + x + 1}
        wide = ("green", "garden", "field", "pond")
        for kind, tiles in self.anchors.items():
            if kind not in wide:
                for t in tiles:
                    self.keep.update(cell(t))
        self._windmill()
        self._furnish_all()
        self._groves()
        for kind in wide:
            if kind in self.anchors:
                self.anchors[kind] = [t for t in self.anchors[kind] if not cell(t) & self.taken_by_props]

    def _windmill(self):
        """The windmill out past the fields, as far from the green as there is room, open to the
        wind (nothing standing round it), a field close by to bring the grain from; its door
        toward the village, a wagon of sacks before it and the miller by the wagon."""
        W = self.R.get("windmill")
        if not W:
            return
        tw, hub, tb, n = self.tw, self.w.spawn, self.tb, W["size"]
        hx, hy = hub % tw, hub // tw
        fields = [t for t in self.edge if tb.tiles[t] == self.M["field"]]
        if not fields:
            return
        best = None
        for t, e in self.edge.items():
            x, y = t % tw, t // tw
            if e < W["from_edge"]:
                continue
            tiles = [(y + j) * tw + x + i for j in range(n) for i in range(n)]
            cx, cy = x + (n - 1) / 2, y + (n - 1) / 2
            far = math.hypot(cx - hx, cy - hy)
            if best and far <= best[0]:
                continue
            if not all(self._open(u) and tb.tiles[u] != self.M["field"] for u in tiles):
                continue
            if not self._apart(tiles, W["apart"]):   # its knoll clear of the houses
                continue
            # open round about: `open` tiles of nothing standing (fields are fine, they are low)
            o = W["open"]
            ring = [(y + j) * tw + x + i for j in range(-o, n + o) for i in range(-o, n + o)]
            if not all(u in self.edge and u not in self.taken_by_props and tb.tiles[u] in self.soft for u in ring):
                continue
            if min(abs(f % tw - cx) + abs(f // tw - cy) for f in fields) > W["field_within"] + n / 2:
                continue
            best = (far, x, y, tiles)
        if not best:
            return
        _, x, y, tiles = best
        # the door to the village: the side the green is on
        dx, dy = hx - (x + (n - 1) / 2), hy - (y + (n - 1) / 2)
        facing = ("e" if dx > 0 else "w") if abs(dx) >= abs(dy) else ("s" if dy > 0 else "n")
        if not self._tiles_thing("windmill", tiles, facing):
            return
        # before the door: a lane of trodden ground kept clear, then the wagon across it, the miller by it
        fx, fy = {"n": (0, -1), "s": (0, 1), "e": (1, 0), "w": (-1, 0)}[facing]
        mx, my = x + n // 2, y + n // 2
        door = [(my + fy * k) * tw + mx + fx * k for k in range(n // 2 + 1, n // 2 + 2)]
        self.keep.update(door)
        self._footpath(door[0])
        for side in (1, -1):
            # the wagon two tiles out, alongside the wall, its load sacks of grain
            if fx:
                ax = mx + fx * (n // 2 + 2)
                wt = [(yy) * tw + xx for yy in range(my + side, my + side * 5, side) for xx in (ax, ax + fx)]
                wfacing = "s" if side > 0 else "n"
            else:
                ay = my + fy * (n // 2 + 2)
                wt = [yy * tw + xx for xx in range(mx + side, mx + side * 5, side) for yy in (ay, ay + fy)]
                wfacing = "e" if side > 0 else "w"
            if self._tiles_thing("wagon", wt, wfacing, load=W["wagon_load"]):
                break
        for k in (1, -1, 2, -2):
            t = (my + fy * (n // 2 + 1) + (k if fx else 0)) * tw + mx + fx * (n // 2 + 1) + (0 if fx else k)
            if t not in self.keep and self._tiles_thing("villager", [t], facing, role=W["role"]):
                break

    def _footpath(self, start):
        """A trodden footpath, a tile wide, from a door to the nearest street or path: the
        shortest way over grass (round fields and whatever stands), kept clear."""
        tb, tw, soft = self.tb, self.tw, (self.M["grass"], self.M["flowers"])
        dirt = self.M["dirt"]
        prev, q = {start: None}, deque([start])
        end = None
        while q:
            t = q.popleft()
            if t != start and (t in tb.path or tb.tiles[t] == dirt):
                end = t
                break
            for nb in (t - 1, t + 1, t - tw, t + tw):
                if nb in prev or tb.region[nb] != self.r:
                    continue
                if nb in tb.path or tb.tiles[nb] == dirt or (tb.tiles[nb] in soft and nb not in tb.forbidden
                                                              and nb not in self.taken_by_props):
                    prev[nb] = t
                    q.append(nb)
        if end is None:
            return
        way, t = [], prev[end]
        while t is not None:
            way.append(t)
            t = prev[t]
        self._trodden(way)
        self.keep.update(way)

    def _groves(self):
        """Clumps of trees and bushes on the village's bare grass, the open stretches nothing else
        took: a clump's middle at least `clear` tiles from anything, clumps `apart` tiles apart,
        each thing with all eight tiles round it free, so the way past it stays open, and `off_fair`
        tiles from the fair (nothing to hide a stall)."""
        G = self.R.get("groves")
        if not G:
            return
        tb, tw, rng = self.tb, self.tw, self.rng
        th = len(tb.tiles) // tw
        grass = (self.M["grass"], self.M["flowers"])

        def bare(x, y):
            if not (0 <= x < tw and 0 <= y < th):
                return False
            t = y * tw + x
            return self._open(t) and tb.tiles[t] in grass

        def roomy(x, y, k):
            return all(bare(x + dx, y + dy) for dy in range(-k, k + 1) for dx in range(-k, k + 1))

        cands = [t for t in range(len(tb.tiles)) if tb.region[t] == self.r and roomy(t % tw, t // tw, G["clear"])]
        rng.shuffle(cands)
        centres = []
        for t in cands:
            cx, cy = t % tw, t // tw
            if any(abs(cx - x) < G["apart"] and abs(cy - y) < G["apart"] for x, y in centres):
                continue
            if not roomy(cx, cy, G["clear"]):   # an earlier clump may have taken its room
                continue
            centres.append((cx, cy))
            n = rng.randint(*G["size"])
            for _ in range(n * 6):
                if n <= 0:
                    break
                x, y = cx + rng.randint(-2, 2), cy + rng.randint(-2, 2)
                if any(abs(x - f % tw) <= G["off_fair"] and abs(y - f // tw) <= G["off_fair"] for f in self.fair_tiles):
                    continue   # the fair in sight: no tree or bush before a stall
                if roomy(x, y, 1) and self._tiles_thing(self._draw(G["kind"]), [y * tw + x], rng.choice("nesw")):
                    n -= 1

    def _furnish_all(self):
        rng, M, F = self.rng, self.M, self.R["furnish"]
        done = set()   # the one-in-a-village things that went already
        for rect in self.field_wagons:
            self._field_wagon(*rect)
        for frame, lines, out, shed, inn in self.homes:
            for group in ("inn" if inn else "house", out) + (("shed",) if shed else ()):
                for item in F[group]:
                    self._item(item, frame, lines, done)
        if self.forge:
            lines = {"street": 0, "front": self.R["households"]["setback"]}
            for item in F["smithy"]:
                self._item(item, self.forge, lines, done)
        if self.well is not None:
            W = F["well"]
            tw, t = self.tw, self.well
            wx, wy = t % tw, t // tw
            ring = [(wx + dx, wy + dy) for dx, dy in W["around"]]
            rng.shuffle(ring)
            for kind in W["things"]:
                for (x, y) in ring:
                    if self._tiles_thing(kind, [y * tw + x], W["facing"]):
                        ring.remove((x, y))
                        break
            # two talking a little off the well, face to face
            step = {"e": (1, 0), "w": (-1, 0), "n": (0, -1), "s": (0, 1)}
            back = {"e": "w", "w": "e", "n": "s", "s": "n"}
            first, second = W["pair"]["roles"]
            for dx, dy, look in W["pair"]["at"]:
                x, y = wx + dx, wy + dy
                x2, y2 = x + step[look][0], y + step[look][1]
                if self._open(y * tw + x) and self._open(y2 * tw + x2):
                    self._tiles_thing("villager", [y * tw + x], look, role=first)
                    self._tiles_thing("villager", [y2 * tw + x2], back[look], role=second)
                    break
        if self.well is not None and "fair" in F:
            self._fair(F["fair"])
        # in the gardens and fields, and a few at their doors
        for group in F["scattered"]:
            tiles = [t for t in self.edge if self.tb.tiles[t] == M[group["on"]]]
            rng.shuffle(tiles)
            roles, placed = group["roles"], 0
            for t in tiles:
                if placed >= len(roles):
                    break
                if self._tiles_thing("villager", [t], rng.choice("nesw"), role=roles[placed]):
                    placed += 1
        D = F["at_doors"]
        left = list(D["roles"])
        for frame, lines, *_ in self.homes[1:]:
            if not left or rng.random() > D["chance"]:
                continue
            if any(self._spot("villager", frame, lines, s, LOOKS[D["look"]], role=left[0]) for s in D["spots"]):
                left.pop(0)


def plan_village(tb, r, materials, doors):
    VillagePlanner(tb, r, materials).run(doors)
