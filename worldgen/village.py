"""A fat world's village (generate(fat=True)), laid out the way a real one grows.

Streets run from the green (the region's hub) out to every gate, and a track to the far fields
where no gate leads. Households line them on both sides, nearest the green first, each a strip
of land back from the street: the house with its door to the street, a
yard behind with the byre (or, every third, a barn with a haystack by it) and often a shed,
and behind the yard the vegetable garden. The green with the well is in the middle, where the
lanes meet (the region's hub); the smithy stands by a gate, away from the thatch; the pond lies
toward the lake, or the lowest corner; the open land farther out becomes strips of field.

Tiles are about a metre, so buildings are their real size (a house 6 x 4). Everything is laid
before the paths to doors, items and people are carved, and nothing goes on a tile those need.
The village has its own random stream: tuning it moves nothing else in the world.

Whatever a find-spot can sit at is recorded in `world.anchors` (kind -> tiles in front of it),
so spots.py puts a barn spot at a barn and a scarecrow in a garden or a field.

Last the village is furnished (`world.props`): benches and barrels by the doors, the inn's table
out front, cows in the byre yards, a horse and a wagon at the barns, crates at the sheds, the
smith's cauldron, buckets at the well, and villagers at their work. Each stands on "prop" tiles,
which no one walks through; the anchors' cells and the paths to the doors stay clear.
"""
import math
import random
from collections import deque

from .regions import WALL

HOUSE = (6, 4)            # along the street x deep, tiles
BYRE = (6, 4)
BARN = (8, 6)
SHED = (3, 3)
SMITHY = (6, 4)
GARDEN_DEEP = 8
YARD = 6                  # between the house's back and the byre or barn: room for a wagon and the beasts
SETBACK = 3               # from the street's middle to a house's front
GREEN = 6                 # tiles round the hub kept open (the green)
MAX_HOUSEHOLDS = 14


class VillagePlanner:
    def __init__(self, tb, r, materials):
        self.tb, self.w, self.r, self.M = tb, tb.w, r, materials
        self.tw, self.th = tb.tw, tb.th
        self.rng = random.Random(f"village {self.w.seed}")
        self.taken = set()                  # tiles something stands or grows on
        self.anchors = {}                   # kind -> tiles in front of it
        self.edge = self._edge_distance()   # tile -> tiles to the region's edge
        self.keep = set()                   # tiles nothing may stand on: door paths, lanes
        self.homes = []                     # (frame, setback, out kind, d_yard, shed, inn) per household
        self.forge = None                   # the smithy's frame
        self.well = None                    # the well's top-left tile
        self.props = []
        self.taken_by_props = set()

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
                and t not in tb.reserved and t not in tb.forbidden)

    def anchor(self, kind, t):
        self.anchors.setdefault(kind, []).append(t)

    def put(self, tiles, material, block=True):
        for t in tiles:
            self.tb.tiles[t] = self.M[material]
            self.taken.add(t)
            if block:
                self.tb.forbidden.add(t)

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
        self.w.props = self.props

    def _streets(self, doors):
        """From the green out to every gate, nearest gate first; each street laid as the paths
        are (2 wide, dirt) and returned as its tiles from the green outward."""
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
            if len(route) > 8:
                streets.append(route)
        # and a track out to the far fields, where no gate leads
        gates = [t for ts in mine for t in ts]
        def away(t):
            near_gate = min((abs(t % tw - g % tw) + abs(t // tw - g // tw) for g in gates), default=0)
            return min(near_gate, far(t) * 2)
        inner = [t for t, e in self.edge.items() if e >= 8]
        if inner:
            end = max(inner, key=lambda t: (away(t), t))
            if away(end) > 30:
                route = self.tb._dijkstra(self.r, connected, {end})
                route = [t for t in reversed(route) if self.tb.region[t] == self.r]
                for t in route:
                    self.tb._lay(t, "village", self.r)
                connected.update(route)
                streets.append(route)
        return streets

    def _green(self):
        """Keep the middle open, and dig the well at its edge."""
        tw, hub = self.tw, self.w.spawn
        hx, hy = hub % tw, hub // tw
        green = [t for t in self.edge if (t % tw - hx) ** 2 + (t // tw - hy) ** 2 <= GREEN * GREEN]
        spots = sorted(green, key=lambda t: (abs((t % tw - hx) ** 2 + (t // tw - hy) ** 2 - 9), t))
        for t in spots:
            well = [t, t + 1, t + tw, t + tw + 1]
            if self.ring_free(well):
                self.put(well, "well")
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
        for i in list(range(6, min(len(street), 30), 2)):
            x, y, horiz = self._frame(street, i)
            for side in (1, -1):
                foot = self._rect(x, y, horiz, side, -3, 3, SETBACK, SETBACK + SMITHY[1])
                if foot and self.ring_free(foot):
                    self.put(foot, "smithy")
                    self.anchor("smithy", self._front(x, y, horiz, side, 0, SETBACK - 1))
                    self._door_path(x, y, horiz, side, -1, 1, 0, SETBACK)
                    self.forge = (x, y, horiz, side)
                    # the work yard before it, trampled bare
                    self._trodden(self._rect(x, y, horiz, side, -3, 3, 1, SETBACK))
                    return

    def _households(self, streets):
        """Along every street, the nearest the green first: a village grows from its middle."""
        rng, placed = self.rng, 0
        tw, hub = self.tw, self.w.spawn
        spots = [(street, i) for street in streets for i in range(3, len(street) - 3, 2)]
        spots.sort(key=lambda si: abs(si[0][si[1]] % tw - hub % tw) + abs(si[0][si[1]] // tw - hub // tw))
        for street, i in spots:
            for side in ((1, -1) if rng.random() < 0.5 else (-1, 1)):
                if placed >= MAX_HOUSEHOLDS:
                    return
                # the first, nearest the green, is the inn: set back, a table out front
                if self._household(street, i, side, barn=placed % 3 == 1, inn=placed == 0):
                    placed += 1

    def _household(self, street, i, side, barn, inn=False):
        x, y, horiz = self._frame(street, i)
        R = self._rect
        d = SETBACK + (3 if inn else 0)
        house = R(x, y, horiz, side, -3, 3, d, d + HOUSE[1])
        d_yard = d + HOUSE[1] + YARD
        if barn:
            out = R(x, y, horiz, side, -6, 2, d_yard, d_yard + BARN[1])
            hay = R(x, y, horiz, side, 3, 5, d_yard + 1, d_yard + 3)
            shed = None
            back = d_yard + BARN[1] + 1
        else:
            out = R(x, y, horiz, side, -5, 1, d_yard, d_yard + BYRE[1])
            hay = None
            shed = R(x, y, horiz, side, 2, 2 + SHED[0], d_yard, d_yard + SHED[1]) if self.rng.random() < 0.7 else None
            back = d_yard + BYRE[1] + 1
        garden = R(x, y, horiz, side, -6, 6, back, back + GARDEN_DEEP)
        parts = [p for p in (house, out, hay, shed) if p is not None]
        if any(p is None for p in (house, out)) or not all(self.ring_free(p) for p in parts):
            return False
        # all four buildings apart from each other as well as from the rest
        if len({t for p in parts for t in p}) != sum(len(p) for p in parts):
            return False
        self.put(house, "house")
        self.anchor("inn" if inn else "house", self._front(x, y, horiz, side, 0, d - 1))
        self.homes.append(((x, y, horiz, side), d, "barn" if barn else "byre", d_yard, shed is not None, inn))
        self.put(out, "barn" if barn else "byre")
        self.anchor("barn" if barn else "byre", self._front(x, y, horiz, side, -2, d_yard - 1))
        if hay:
            self.put(hay, "haystack")
        if shed:
            self.put(shed, "shed")
            self.anchor("shed", self._front(x, y, horiz, side, 3, d_yard - 1))
        # the yard between house and outbuildings stays open ground, but no one else's
        yard = R(x, y, horiz, side, -6, 6, d + HOUSE[1], d_yard) or []
        self.taken.update(yard)
        # paths: street to the door in the middle of the front, and down the house's side into
        # the yard, which is trodden bare before the byre or barn doors
        self._door_path(x, y, horiz, side, -1, 1, 0, d)
        lane = 3 if self.rng.random() < 0.5 else -5
        self._trodden(R(x, y, horiz, side, lane, lane + 2, 0, d_yard))
        self.keep.update(R(x, y, horiz, side, lane, lane + 2, 0, d_yard) or [])
        self._trodden(R(x, y, horiz, side, -5, 5, d + HOUSE[1], d_yard))
        if garden and all(self.free(t, 1) for t in garden):
            beds = [t for t in garden]
            self.put(beds, "garden", block=False)
            for t in beds[len(beds) // 3::len(beds) // 3 or 1]:
                self.anchor("garden", t)
        return True

    def _pond(self):
        """Toward the lake next door if there is one, else the corner farthest from the green."""
        w, tw, hub = self.w, self.tw, self.w.spawn
        lakes = [m for m, _ in w.adjacency(("tree", "shortcut", "closed"))[self.r] if w.biomes[m] == "lake"]
        if lakes:
            cx, cy = w.centroid(lakes[0])
            goal = (cx * 2, cy * 2)
        else:
            goal = None
        rx, ry = 4 + self.rng.random() * 1.5, 3 + self.rng.random()
        best = None
        for c, e in self.edge.items():
            if e < 3:
                continue
            x, y = c % tw, c // tw
            pond = [(y + dy) * tw + x + dx for dy in range(-4, 5) for dx in range(-6, 7)
                    if (dx / rx) ** 2 + (dy / ry) ** 2 <= 1]
            if goal:
                score = -math.hypot(x - goal[0], y - goal[1])
            else:
                score = math.hypot(x - hub % tw, y - hub // tw)
            if best is not None and score <= best[0]:
                continue
            if not all(self.free(t, 1) for t in pond):
                continue
            # a shore all round: no wall, street or garden within 2 tiles of the water
            near = {t + dx + dy * tw for t in pond for dy in range(-2, 3) for dx in range(-2, 3)}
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
        tw, hub = self.tw, self.w.spawn
        near = set()
        q = deque((t, 0) for t in self.taken | self.tb.path | self.tb.reserved | self.tb.forbidden
                  if self.tb.region[t] == self.r)
        seen = {t for t, _ in q}
        while q:   # within 3 tiles of anything
            t, d = q.popleft()
            near.add(t)
            if d >= 3:
                continue
            for n in (t - 1, t + 1, t - tw, t + tw):
                if n not in seen and self.tb.region[n] == self.r:
                    seen.add(n)
                    q.append((n, d + 1))
        hx, hy = hub % tw, hub // tw
        field = [t for t, e in self.edge.items()
                 if e >= 2 and t not in near and math.hypot(t % tw - hx, t // tw - hy) > 18]
        self.put(field, "field", block=False)
        for t in field[::max(1, len(field) // 12)]:
            self.anchor("field", t)


    # --- the furnishing ---------------------------------------------------------
    def _open(self, t):
        tb = self.tb
        return (tb.region[t] == self.r and self.edge.get(t, -1) >= 1 and t not in self.keep
                and t not in tb.path and t not in tb.forbidden and t not in tb.reserved
                and tb.tiles[t] in self.soft)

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

    def _thing(self, kind, frame, a0, a1, d0, d1, look, **more):
        """A thing over a0 <= along < a1, d0 <= away < d1 of a frame, looking `look` = (da, dd)."""
        x, y, horiz, side = frame
        return self._tiles_thing(kind, self._rect(x, y, horiz, side, a0, a1, d0, d1), self._facing(frame, *look), **more)

    def _any(self, kind, frame, spots, look, **more):
        """The first of several (a0, a1, d0, d1) that is open."""
        return any(self._thing(kind, frame, *s, look, **more) for s in spots)

    def _folk(self, model, role, frame, spots, look):
        return self._any("villager", frame, spots, look, model=model, role=role)

    def _furnish(self):
        rng, M = self.rng, self.M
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
        self._furnish_all()
        for kind in wide:
            if kind in self.anchors:
                self.anchors[kind] = [t for t in self.anchors[kind] if not cell(t) & self.taken_by_props]

    def _furnish_all(self):
        rng, M = self.rng, self.M
        street, back = (0, -1), (0, 1)
        herded = bulled = False   # one cowherd, one bull for the whole village
        for frame, d, out, dy, shed, inn in self.homes:
            yard0 = d + HOUSE[1]   # the yard: yard0 <= away < dy
            if inn:
                self._thing("table", frame, 1, 3, d - 3, d - 2, street, use="inn")
                self._thing("bench", frame, 1, 3, d - 4, d - 3, back)
                self._thing("bench", frame, 1, 3, d - 2, d - 1, street)
                self._thing("barrel", frame, -3, -2, d - 1, d, street)
                # over the door, on the wall: takes no tile (w, h 0), x y is the tile before it
                lamp = self._front(*frame, 1, d - 1)
                self.props.append({"kind": "lantern", "x": lamp % self.tw, "y": lamp // self.tw, "w": 0, "h": 0,
                                   "facing": self._facing(frame, *street)})
                self._folk("new villager", "innkeeper", frame, [(3, 4, d - 3, d - 2), (-3, -2, d - 3, d - 2)], (-1, 0))
            else:
                bench = rng.random() < 0.45
                if bench:
                    self._any("bench", frame, [(1, 3, d - 1, d), (-3, -1, d - 1, d)], street)
                if rng.random() < 0.35:
                    self._any("apple barrel" if rng.random() < 0.5 else "barrel", frame, [(2, 3, d - 1, d), (-3, -2, d - 1, d)], street)
                if rng.random() < 0.2:
                    self._any("bucket", frame, [(-2, -1, d - 1, d), (1, 2, d - 1, d)], street)
            if out == "byre":
                for _ in range(1 + (rng.random() < 0.6)):
                    a = rng.randrange(-5, 4)
                    dd = rng.randrange(yard0 + 1, dy - 1)   # out in the yard, not against a wall
                    look = (1, 0) if rng.random() < 0.5 else (-1, 0)
                    bull = not bulled and rng.random() < 0.3
                    bulled |= bull and self._any("bull", frame, [(a, a + 2, dd, dd + 1), (a - 3, a - 1, dd, dd + 1)], look)
                    if bull:
                        continue
                    self._any("cow", frame, [(a, a + 2, dd, dd + 1), (a - 3, a - 1, dd, dd + 1)], look)
                if rng.random() < 0.6:
                    self._any("bucket", frame, [(1, 2, dy - 1, dy), (-5, -4, dy - 1, dy)], street)
                if not herded and self._folk("shepherd", "cowherd", frame, [(4, 5, yard0, yard0 + 1), (-6, -5, yard0, yard0 + 1)], (0, 1)):
                    herded = True
                    self._any("dog", frame, [(5, 6, yard0, yard0 + 1), (4, 5, yard0 + 1, yard0 + 2), (-5, -4, yard0, yard0 + 1)], (-1, 0),
                              breed="husky" if rng.random() < 0.5 else "shiba")
            else:
                self._any("wagon", frame, [(a, a + 4, dd, dd + 2) for dd in (yard0 + 2, yard0 + 1, yard0 + 3) for a in (-5, 1, -6, 2)], (1, 0))
                self._any("horse" if rng.random() < 0.7 else "donkey", frame,
                          [(a, a + 2, dd, dd + 1) for a in (1, 3, -4, -6) for dd in (yard0 + 1, dy - 2, yard0 + 2)], (-1, 0))
                self._any("crate", frame, [(1, 2, dy - 1, dy), (-6, -5, dy - 1, dy)], street)
            if shed:
                self._any("crate" if rng.random() < 0.5 else "carrot crate", frame, [(2, 3, dy - 1, dy), (4, 5, dy - 1, dy)], street)
                if rng.random() < 0.6:
                    self._any("barrel", frame, [(4, 5, dy - 1, dy), (5, 6, dy - 1, dy)], street)
                if rng.random() < 0.5:
                    self._any("sack" if rng.random() < 0.5 else "apple crate", frame, [(5, 6, dy - 1, dy), (2, 3, dy - 2, dy - 1)], street)
        if self.forge:
            f = self.forge
            self._thing("cauldron", f, 2, 3, SETBACK - 1, SETBACK, street)
            self._thing("table", f, -3, -1, SETBACK - 1, SETBACK, street, use="smithy")
            self._any("barrel", f, [(-3, -2, SETBACK - 2, SETBACK - 1), (2, 3, SETBACK - 2, SETBACK - 1)], street)
            self._folk("new villager", "smith", f, [(1, 2, SETBACK - 1, SETBACK), (1, 2, SETBACK - 2, SETBACK - 1)], (1, 0))
        if self.well is not None:
            tw, t = self.tw, self.well
            wx, wy = t % tw, t // tw
            ring = [(wx - 1, wy - 1), (wx + 2, wy - 1), (wx - 1, wy + 2), (wx + 2, wy + 2), (wx + 2, wy), (wx - 1, wy + 1)]
            rng.shuffle(ring)
            for kind in ("bucket", "bucket", "barrel"):
                for (x, y) in ring:
                    if self._tiles_thing(kind, [y * tw + x], "s"):
                        ring.remove((x, y))
                        break
            # two women talking a little off the well, face to face
            step = {"e": (1, 0), "w": (-1, 0), "n": (0, -1), "s": (0, 1)}
            back = {"e": "w", "w": "e", "n": "s", "s": "n"}
            for (x, y), look in (((wx - 4, wy + 1), "e"), ((wx - 4, wy), "e"), ((wx + 3, wy), "e"), ((wx, wy + 3), "s"), ((wx + 1, wy - 3), "n")):
                x2, y2 = x + step[look][0], y + step[look][1]
                if self._open(y * tw + x) and self._open(y2 * tw + x2):
                    self._tiles_thing("villager", [y * tw + x], look, model="new villager f", role="woman at the well")
                    self._tiles_thing("villager", [y2 * tw + x2], back[look], model="new villager f", role="girl with a bucket")
                    break
        # in the gardens and fields, and a few at their doors
        tw = self.tw
        def scatter(material, n, who):
            tiles = [t for t, e in self.edge.items() if self.tb.tiles[t] == M[material]]
            rng.shuffle(tiles)
            placed = 0
            for t in tiles:
                if placed >= n:
                    break
                model, role = who[placed]
                if self._tiles_thing("villager", [t], rng.choice("nesw"), model=model, role=role):
                    placed += 1
        scatter("garden", 3, [("new villager f", "old woman weeding"), ("new villager", "gardener"), ("new villager f", "gardener's wife")])
        scatter("field", 3, [("farmer", "ploughman"), ("farmer", "reaper"), ("farmer", "reaper")])
        at_doors = [("new villager f", "grandmother"), ("new villager", "grandfather"), ("new villager f", "housewife")]
        for frame, d, *_ in self.homes[1:]:
            if not at_doors or rng.random() > 0.35:
                continue
            model, role = at_doors[0]
            if self._folk(model, role, frame, [(-3, -2, d - 1, d), (2, 3, d - 1, d), (1, 2, d - 1, d)], street):
                at_doors.pop(0)


def plan_village(tb, r, materials, doors):
    VillagePlanner(tb, r, materials).run(doors)
