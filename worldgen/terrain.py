"""Biome interiors: a tile map (one cell = 2x2 tiles) with guaranteed walkable paths.

  1. Paint every tile from its biome using two smooth noise fields
     (forest -> trees, hills -> rocks, lake -> water ringed by sand ...).
  2. Wall cells become the border material of the nearest region (tree, hedge, rock ...).
  3. Door cells are opened (2x2 tiles); if a door also touches a third region,
     those tiles are sealed so the door leads only where it should.
  4. Inside each region a 2-tile-wide path is carved from a hub to every door,
     item and NPC (Dijkstra, cheap to walk over open ground and earlier paths,
     dearer to cut through trees or to bridge water). Blockers on the path are
     replaced, water becomes boards.
  5. Decoration that blocks (village houses) goes only where nothing is reserved.

Walkability of everything that matters is guaranteed by step 4; tests check it.
"""
import heapq
import random
from collections import deque
from dataclasses import dataclass

from .biomes import oakwood_region
from .regions import WALL
from .places import place_by_hand, residents_by_hand
from .ruins import plan_ruins
from .village import plan_village
from .woodland import plan_woodland
from .fishery import plan_fishery
from .lands import KINDS
from .meadow import plan_meadow


@dataclass(frozen=True)
class Material:
    name: str
    walkable: bool


MATERIALS = [
    Material("grass", True), Material("flowers", True), Material("dirt", True),
    Material("sand", True), Material("floor", True), Material("boards", True),
    Material("mud", True), Material("reeds", True), Material("door", True),
    Material("tower door", True),
    Material("water", False), Material("tree", False), Material("pine", False),
    Material("dead tree", False), Material("bush", False), Material("rock", False),
    Material("stone wall", False), Material("rubble", False), Material("fence", False),
    Material("house", False), Material("tower", False),
    # a fat world's village (village.py)
    Material("garden", True), Material("field", True), Material("well", False), Material("haystack", False),
    Material("barn", False), Material("byre", False), Material("shed", False), Material("smithy", False),
    Material("prop", False),   # a yard's thing, beast or villager stands here (world.props says which)
    Material("oak", False),    # a fat world's oak wood at the village gate (TerrainBuilder._oakwood)
    Material("hayfield", True),   # a meadow's mown ground, haymaking on it (meadow.py)
    # dungeons (dungeons.py): the ground and the rock down there, and the ways down and up,
    # which block and are used like a door (World.stairs)
    Material("cave floor", True), Material("cave wall", False), Material("cave mouth", False),
    Material("hatch", False), Material("ladder", False),
    # the six lands (lands.py, data/lands.json): ground you walk on...
    Material("tall grass", True), Material("dry grass", True), Material("barren", True), Material("peat", True),
    Material("ash", True), Material("gravel", True), Material("scree", True), Material("heather", True),
    Material("fern", True), Material("moss", True),
    # ...and what stands in the way
    Material("fruit tree", False), Material("burnt tree", False), Material("stump", False),
    Material("cliff", False), Material("cut stone", False), Material("palisade", False), Material("tent", False),
    Material("wreck", False), Material("grave", False), Material("standing stone", False), Material("spring", False),
    # more dungeons: a cellar and the vaults under ruins are built (floor and wall); their ways down, and a mine's
    Material("dungeon floor", True), Material("dungeon wall", False), Material("cellar door", False),
    Material("stairs down", False), Material("mine entrance", False),
]
M = {m.name: i for i, m in enumerate(MATERIALS)}
WALKABLE = [m.walkable for m in MATERIALS]

# the oak wood at a fat village's gate (a region of its own, graph.split_oakwood): oaks one in a
# square this many tiles across, none nearer the gate than `gate`, how often a bush, and how deep
# the dark wood's trees reach into it from the far side, how ragged that edge is (tiles)
OAKWOOD = {"ragged": 6, "spacing": 7, "gate": 5, "bushes": 0.015, "thicket": 6}

# a fat world's pockets of walkable ground no path reaches (TerrainBuilder._open_pockets): this
# many tiles or more get a path, smaller ones are grown over (FILL, else the biome's BORDER)
POCKET_MIN = 12
SMALL_LAKE = 600   # tiles of water: fewer, and no boardwalk is laid across it
FILL = {"swamp": "water", "lake": "water", "ruins": "rubble"}

BORDER = {"meadow": "bush", "forest": "tree", "hills": "rock", "swamp": "dead tree",
          "lake": "bush", "ruins": "stone wall", "village": "fence", "tower": "stone wall"}
# path material: (over walkable ground or None = keep it, over blockers, over water)
PATH = {"village": ("dirt", "dirt", "boards"), "meadow": ("dirt", "dirt", "boards"),
        "forest": ("dirt", "dirt", "boards"), "hills": ("dirt", "dirt", "boards"),
        "swamp": (None, "mud", "boards"), "lake": (None, "sand", "boards"),
        "ruins": ("floor", "floor", "boards"), "tower": ("floor", "floor", "boards")}


def paint(biome, n1, n2, r):
    """Material for one interior tile. n1, n2: smooth noise in [0,1]; r: per-tile random."""
    if biome == "forest":
        if n1 > 0.36:
            return "pine" if n2 > 0.55 else "tree"
        return "bush" if r < 0.04 else "grass"
    if biome == "meadow":
        if n1 > 0.72:
            return "tree" if n2 > 0.6 else "bush"
        return "flowers" if n2 > 0.62 and r < 0.35 else "grass"
    if biome == "hills":
        if n1 > 0.58:
            return "rock"
        return "rock" if r < 0.03 else ("dirt" if n2 > 0.65 else "grass")
    if biome == "swamp":
        if n1 > 0.52:
            return "water"
        if n2 > 0.6:
            return "reeds"
        return "dead tree" if r < 0.04 else "mud"
    if biome == "ruins":
        if n1 > 0.62:
            return "stone wall" if n2 > 0.5 else "rubble"
        return "grass" if n2 > 0.6 else "floor"
    if biome == "village":
        return "flowers" if n2 > 0.7 and r < 0.3 else "grass"
    if biome == "village plot":   # a fat world's village: bare ground, to be laid out
        return "grass"
    if biome == "tower":
        return "rubble" if n1 > 0.7 and r < 0.4 else "floor"
    return "grass"   # lake: painted separately by distance from the shore


def paint_kind(rules, n1, n2, r, x, y, rim):
    """Material for one tile of a land's kind of region (lands.py): the first rule that fits.
    rim: how many tiles from the region's edge."""
    for rule in rules:
        if "n1" in rule and not n1 > rule["n1"]:
            continue
        if "n2" in rule and not n2 > rule["n2"]:
            continue
        if "n2<" in rule and not n2 < rule["n2<"]:
            continue
        if "r" in rule and not r < rule["r"]:
            continue
        if "rim" in rule and not rule["rim"][0] <= rim <= rule["rim"][1]:
            continue
        if "grid" in rule and (x % rule["grid"][0] or y % rule["grid"][1]):
            continue
        return rule["is"]
    return "grass"


def value_noise(rng, w, h, scale):
    gw, gh = w // scale + 2, h // scale + 2
    g = [rng.random() for _ in range(gw * gh)]
    out = [0.0] * (w * h)
    for y in range(h):
        fy = y / scale
        y0 = int(fy)
        ty = _smooth(fy - y0)
        for x in range(w):
            fx = x / scale
            x0 = int(fx)
            tx = _smooth(fx - x0)
            i = y0 * gw + x0
            top = g[i] + (g[i + 1] - g[i]) * tx
            bot = g[i + gw] + (g[i + gw + 1] - g[i + gw]) * tx
            out[y * w + x] = top + (bot - top) * ty
    return out


def _smooth(t):
    return t * t * (3 - 2 * t)


class TerrainBuilder:
    def __init__(self, world, rng):
        self.w, self.rng = world, rng
        self.tw, self.th = world.width * 2, world.height * 2
        n = self.tw * self.th
        self.region = [world.owner[(t // self.tw // 2) * world.width + (t % self.tw) // 2] for t in range(n)]
        self.tiles = [M["rock"]] * n
        self.forbidden = set()   # tiles a path must never cut (tower, sealed door sides)
        self.reserved = set()    # tiles decoration must leave alone
        self.path = set()
        self.clear = set()       # tiles left alone by hand (places.py): nothing is put there
        # each region's recipe, if the world is one of the six lands (lands.py): how it is painted
        self.recipe = [KINDS[k] for k in world.kinds] if world.land else [{}] * len(world.regions)
        self.crops = {M["garden"], M["field"], M["hayfield"]}   # walkable, but a path goes round them

    def cell_tiles(self, c):
        x, y = c % self.w.width * 2, c // self.w.width * 2
        t = y * self.tw + x
        return [t, t + 1, t + self.tw, t + self.tw + 1]

    def cell_tile(self, c):
        return self.cell_tiles(c)[0]

    # ------------------------------------------------------------------------
    def run(self):
        w = self.w
        self._paint()
        self._borders()
        hubs = {r: self._hub(r) for r in range(len(w.regions))}
        w.goal = self._tower(w.finish)
        hubs[w.finish] = w.goal
        w.spawn = hubs[w.start]
        doors = self._doors()
        residents_by_hand(w)
        targets = {r: [] for r in range(len(w.regions))}
        for eid, ts in doors.items():
            e = w.edges[eid]
            targets[e.a].append(ts)
            targets[e.b].append(ts)
        for region, cell in w.items.values():
            targets[region].append([self.cell_tile(cell)])
        for npc in w.npcs:
            targets[npc.region].append([self.cell_tile(npc.cell)])
        for ts in targets.values():
            for group in ts:
                self.reserved.update(group)
        place_by_hand(self, M)
        if w.fat:
            plan_village(self, w.start, M, doors)
            for r, biome in enumerate(w.biomes):
                if biome == "ruins" and not self.recipe[r].get("bare"):
                    plan_ruins(self, r, M, hubs[r])
            plan_woodland(self, M, hubs, targets)
            plan_fishery(self, M, hubs, targets)
            plan_meadow(self, M, hubs, targets)
        for r in range(len(w.regions)):
            self._carve_region(r, hubs[r], targets[r])
        self._houses()
        if w.fat:
            self._open_pockets(hubs)
        w.tw, w.th, w.tiles, w.door_tiles = self.tw, self.th, self.tiles, doors

    def _paint(self):
        tw, th, rng = self.tw, self.th, self.rng
        a, b = value_noise(rng, tw, th, 9), value_noise(rng, tw, th, 4)
        n1 = [0.7 * x + 0.3 * y for x, y in zip(a, b)]
        n2 = value_noise(rng, tw, th, 6)
        self.n2 = n2
        biomes = self.w.biomes
        rules = [self.recipe[r].get("paint") if biomes[r] != "village" else None for r in range(len(biomes))]
        rim = self._rim() if any(rule and any("rim" in x for x in rule) for rule in rules) else None
        for t, r in enumerate(self.region):
            if r != WALL:
                if rules[r]:                 # a land's own kind of region (lands.py)
                    self.tiles[t] = M[paint_kind(rules[r], n1[t], n2[t], rng.random(), t % tw, t // tw,
                                                 rim[t] if rim else 0)]
                    continue
                biome = "village plot" if biomes[r] == "village" and self.w.fat else biomes[r]
                self.tiles[t] = M[paint(biome, n1[t], n2[t], rng.random())]
        for r, biome in enumerate(biomes):
            if biome == "lake":
                self._lake(r, n1)
        self._oakwood(n1)

    def _oakwood(self, n1):
        """A fat world's oak wood at the village gate, where the village's swine fatten on acorns:
        broad oaks far apart over grass, now and then a hazel bush; at its far side the dark wood's
        trees reach into it. Its own random draws."""
        w, O = self.w, OAKWOOD
        if not w.fat:
            return
        r = oakwood_region(w)
        if r is None:
            return
        gate = min((e for e in w.edges if e.door is not None and {e.a, e.b} == {w.start, r}), key=lambda e: e.id)
        tw, reg = self.tw, self.region
        dist, q = {}, deque()
        for t in self.cell_tiles(gate.door):
            for n in (t - 1, t + 1, t - tw, t + tw):
                if reg[n] == r and n not in dist:
                    dist[n] = 0
                    q.append(n)
        while q:
            t = q.popleft()
            for n in (t - 1, t + 1, t - tw, t + tw):
                if 0 <= n < len(reg) and reg[n] == r and n not in dist:
                    dist[n] = dist[t] + 1
                    q.append(n)
        if not dist:
            return
        far = max(dist.values())
        depth = {t: d + (n1[t] - 0.5) * O["ragged"] for t, d in dist.items()}
        zone = sorted(dist)
        reach = far
        rng = random.Random(w.seed * 7919 + r)
        trees = (M["tree"], M["pine"])
        for t in zone:
            if depth[t] > reach - O["thicket"] and self.tiles[t] in trees and rng.random() < 0.5:
                continue
            self.tiles[t] = M["bush"] if rng.random() < O["bushes"] else M["flowers"] if n1[t] > 0.7 and rng.random() < 0.2 else M["grass"]
        S, inside = O["spacing"], set(zone)
        blocks = sorted({(t % tw // S, t // tw // S) for t in zone})
        for bx, by in blocks:
            x, y = bx * S + rng.randrange(S), by * S + rng.randrange(S)
            t = y * tw + x
            if t not in inside or dist[t] < O["gate"]:
                continue
            if all(n in dist for n in (t - 1, t + 1, t - tw, t + tw)):   # not against the wood's edge
                self.tiles[t] = M["oak"]

    def _lake(self, r, n1):
        """Water in the middle, sand along the shore, a grass rim (a land's lake: its own shore)."""
        deep, shore, edge = (M[m] for m in self.recipe[r].get("shore", ("water", "sand", "grass")))
        dist = self._shore_distance(r)
        for t, d in dist.items():
            depth = d + (n1[t] - 0.5) * 5
            self.tiles[t] = deep if depth >= 4 else shore if depth >= 2.5 else edge

    def _rim(self):
        """Every tile's distance (in tiles) from the edge of its own region."""
        tw, reg = self.tw, self.region
        dist, q = [0] * len(reg), deque()
        seen = [False] * len(reg)
        for t, r in enumerate(reg):
            if r != WALL and any(reg[n] != r for n in (t - 1, t + 1, t - tw, t + tw)):
                seen[t] = True
                q.append(t)
        while q:
            t = q.popleft()
            for n in (t - 1, t + 1, t - tw, t + tw):
                if reg[n] == reg[t] and not seen[n]:
                    seen[n], dist[n] = True, dist[t] + 1
                    q.append(n)
        return dist

    def _border(self, r):
        """What the wall on region r's side is made of."""
        return M[self.recipe[r].get("border") or BORDER[self.w.biomes[r]]]

    def _shore_distance(self, r):
        tw, reg = self.tw, self.region
        dist, q = {}, deque()
        for t in range(len(reg)):
            if reg[t] == r and any(reg[n] != r for n in (t - 1, t + 1, t - tw, t + tw)):
                dist[t] = 0
                q.append(t)
        while q:
            t = q.popleft()
            for n in (t - 1, t + 1, t - tw, t + tw):
                if reg[n] == r and n not in dist:
                    dist[n] = dist[t] + 1
                    q.append(n)
        return dist

    def _borders(self):
        """Each wall tile takes the border material of the region on its side of the cell; a fat
        world's village is fenced all round: a wall tile beside any of its tiles is fence (else the
        fence broke off where the border steps, the gaps filled with the neighbour's bushes)."""
        cw, own, biomes = self.w.width, self.w.owner, self.w.biomes
        tw, reg = self.tw, self.region
        for t, r in enumerate(self.region):
            if r != WALL:
                continue
            tx, ty = t % self.tw, t // self.tw
            if self.w.fat and any(0 <= n < len(reg) and reg[n] != WALL and biomes[reg[n]] == "village"
                                for n in ((t - 1) if tx > 0 else -1, (t + 1) if tx < tw - 1 else -1, t - tw, t + tw)):
                self.tiles[t] = M["fence"]
                continue
            c = ty // 2 * cw + tx // 2
            dx, dy = (1 if tx % 2 else -1), (1 if ty % 2 else -1)
            near = []
            for n in (c + dx, c + dy * cw, c + dx + dy * cw, c - dx, c - dy * cw):
                if 0 <= n < len(own) and own[n] != WALL:
                    near.append(own[n])
            self.tiles[t] = self._border(near[0]) if near else M["rock"]

    def _small_lake(self, r):
        """A fat world's lake too small for a boardwalk across it."""
        return (self.w.fat and not self.w.land and self.w.biomes[r] == "lake"
                and sum(1 for t, m in enumerate(self.tiles) if m == M["water"] and self.region[t] == r) < SMALL_LAKE)

    def _hub(self, r):
        cx, cy = self.w.centroid(r)
        cells = self.w.interior_cells(r) or self.w.regions[r]
        if self._small_lake(r):   # where its ways meet: on the shore, not out on the water
            cells = [c for c in cells if all(self.tiles[t] != M["water"] for t in self.cell_tiles(c))] or cells
        cw = self.w.width
        c = min(cells, key=lambda c: ((c % cw - cx) ** 2 + (c // cw - cy) ** 2, c))
        return self.cell_tile(c)

    def _tower(self, r):
        """A 4x4 tower near the middle of the finish region; returns its entrance tile."""
        w, cw = self.w, self.w.width
        own = w.owner

        def fits(c):   # 2x2 cells, plus a ring of region cells around it
            return all(0 <= c + dx + dy * cw < len(own) and own[c + dx + dy * cw] == r
                       for dx in range(-1, 3) for dy in range(-1, 4))
        cx, cy = w.centroid(r)
        spots = [c for c in w.regions[r] if fits(c)]
        if not spots:
            return self._hub(r)
        c = min(spots, key=lambda c: ((c % cw + 1 - cx) ** 2 + (c // cw + 1 - cy) ** 2, c))
        tiles = self.cell_tiles(c) + self.cell_tiles(c + 1) + self.cell_tiles(c + cw) + self.cell_tiles(c + cw + 1)
        for t in tiles:
            self.tiles[t] = M["tower"]
        self.forbidden.update(tiles)
        entrance = max(tiles) - 1         # bottom row, second from the right
        self.tiles[entrance] = M["tower door"]
        self.forbidden.discard(entrance)
        return entrance

    def _doors(self):
        w, tw, reg = self.w, self.tw, self.region
        doors = {}
        for e in w.edges:
            if e.door is None:
                continue
            ts = self.cell_tiles(e.door)
            for t in ts:
                self.tiles[t] = M["door"]
            for t in ts:                   # seal any side that opens into a third region
                for n in (t - 1, t + 1, t - tw, t + tw):
                    if reg[n] not in (WALL, e.a, e.b):
                        self.tiles[n] = self._border(reg[n])
                        self.forbidden.add(n)
            doors[e.id] = ts
        return doors

    # ------------------------------------------------------------------------
    def _open_pockets(self, hubs):
        """A fat world: walkable ground the paths never reached (mud behind water, a glade behind
        trees) is either joined to its region's ways by a path of its own, when it is big enough
        to be worth a walk, or grown over with the region's own blocker. The village and the
        tower are laid out by hand and left alone."""
        w, tw, reg, tiles = self.w, self.tw, self.region, self.tiles
        for r, biome in enumerate(w.biomes):
            if biome in ("village", "tower"):
                continue
            ground = {t for t in range(len(reg)) if reg[t] == r and WALKABLE[tiles[t]]}
            reached = self._flood(hubs[r], ground)
            while True:
                left = ground - reached
                if not left:
                    break
                pocket = self._flood(min(left), left)
                route = None
                if len(pocket) >= POCKET_MIN and not pocket & self.clear:
                    try:
                        route = self._dijkstra(r, reached, pocket)
                    except RuntimeError:
                        route = None
                if route is not None:
                    for t in route:
                        self._lay(t, biome, r)
                    ground = {t for t in range(len(reg)) if reg[t] == r and WALKABLE[tiles[t]]}
                    reached = self._flood(hubs[r], ground)
                    continue
                fill = M[FILL[biome]] if biome in FILL else self._border(r)
                for t in pocket:
                    if t not in self.clear and t not in self.reserved:
                        tiles[t] = fill
                ground -= pocket

    def _flood(self, start, ground):
        tw = self.tw
        if start not in ground:
            return set()
        seen, q = {start}, [start]
        for t in q:
            for n in (t - 1, t + 1, t - tw, t + tw):
                if n in ground and n not in seen:
                    seen.add(n)
                    q.append(n)
        return seen

    def from_door(self, edge, r):
        """Every tile of region r by its walking distance (any ground) from the door `edge`."""
        tw, reg = self.tw, self.region
        dist, q = {}, deque()
        for t in self.cell_tiles(edge.door):
            for n in (t - 1, t + 1, t - tw, t + tw):
                if reg[n] == r and n not in dist:
                    dist[n] = 0
                    q.append(n)
        while q:
            t = q.popleft()
            for n in (t - 1, t + 1, t - tw, t + tw):
                if 0 <= n < len(reg) and reg[n] == r and n not in dist:
                    dist[n] = dist[t] + 1
                    q.append(n)
        return dist

    def _carve_region(self, r, hub, targets):
        biome = self.w.biomes[r]
        connected = {hub}
        self._lay(hub, biome, r)
        order = sorted(targets, key=lambda g: (self._far(hub, g[0]), g[0]))
        for group in order:
            goal = set(group)
            if goal & connected:
                continue
            route = self._dijkstra(r, connected, goal)
            for t in route:
                self._lay(t, biome, r)
            # door tiles end a route but never start one: a path through a door's cell could
            # pop out into another bit of this region, which is cut off while the door is barred
            connected.update(t for t in route if self.region[t] == r)
            connected.update(t for t in group if self.region[t] == r)

    def _far(self, a, b):
        return abs(a % self.tw - b % self.tw) + abs(a // self.tw - b // self.tw)

    def _dijkstra(self, r, sources, goal):
        tw, reg, tiles, forbidden = self.tw, self.region, self.tiles, self.forbidden
        dist = dict.fromkeys(sources, 0.0)
        prev = {}
        heap = [(0.0, t) for t in sorted(sources)]
        heapq.heapify(heap)
        water = M["water"]
        # a small lake's ways go round its shore, not over it on boards that cut it in two
        wade = 14.0 if self._small_lake(r) else 3.0
        while heap:
            d, t = heapq.heappop(heap)
            if t in goal:
                route = [t]
                while route[-1] in prev:
                    route.append(prev[route[-1]])
                return route
            if d > dist[t]:
                continue
            for n in (t - 1, t + 1, t - tw, t + tw):
                if n not in goal and (reg[n] != r or n in forbidden):
                    continue
                m = tiles[n]
                step = (3.0 if m in self.crops else 1.0) if WALKABLE[m] else wade if m == water else 5.0
                nd = d + step + self.n2[n]
                if nd < dist.get(n, 1e18):
                    dist[n] = nd
                    prev[n] = t
                    heapq.heappush(heap, (nd, n))
        raise RuntimeError(f"region {r}: no route to {sorted(goal)}")

    def _lay(self, t, biome, r):
        """Pave a 2x2 patch (the player is one tile; two-wide paths are easy to walk)."""
        tw = self.tw
        for n in (t, t + 1, t + tw, t + tw + 1):
            if self.region[n] != r or n in self.forbidden:
                continue
            m = self.tiles[n]
            land, blocked, water = self.recipe[r].get("path") or PATH[biome]
            if m == M["water"]:
                self.tiles[n] = M[water]
            elif not WALKABLE[m]:
                self.tiles[n] = M[blocked]
            elif land and m not in (M["door"], M["tower door"]) and m not in self.crops:
                self.tiles[n] = M[land]
            self.path.add(n)

    def _houses(self):
        """A few 3x2 houses in each village, off the paths and away from people and doors."""
        tw = self.tw
        for r, biome in enumerate(self.w.biomes):
            if biome != "village" or self.w.fat:   # a fat world's village is laid out by hand
                continue
            spots = [self.cell_tile(c) for c in self.w.interior_cells(r)]
            self.rng.shuffle(spots)
            placed = 0
            for t in spots:
                if placed >= 6:
                    break
                foot = [t + dx + dy * tw for dx in range(3) for dy in range(2)]
                ring = [t + dx + dy * tw for dx in range(-1, 4) for dy in range(-1, 3)]
                if any(self.region[n] != r or n in self.reserved or n in self.forbidden for n in ring):
                    continue
                if any(n in self.path or not WALKABLE[self.tiles[n]] for n in ring):
                    continue
                for n in foot:
                    self.tiles[n] = M["house"]
                placed += 1


def build_terrain(world, rng):
    TerrainBuilder(world, rng).run()
