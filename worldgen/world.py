"""World data model."""
from collections import deque
from dataclasses import dataclass, field

from .rules import ITEMS, Obstacle


@dataclass
class Edge:
    """Two regions that touch through a wall. Only 'tree' and 'shortcut' edges get a door."""
    id: int
    a: int
    b: int
    candidates: list            # [(cell, 'h'|'v', score)] wall cells you could punch a door through
    kind: str = "closed"        # 'tree' | 'shortcut' | 'closed'; 'stairs': a way down to a dungeon, no door
    door: int | None = None     # the chosen wall cell
    obstacle: Obstacle | None = None
    opens_from: int | None = None   # shortcuts open only from this (later) side

    def other(self, r):
        return self.b if r == self.a else self.a


@dataclass
class Fact:
    kind: str     # 'obstacle' | 'item' | 'recipe'
    text: str     # plain template sentence (an LLM may rephrase it later)
    data: dict = field(default_factory=dict)


@dataclass
class PlacedSpot:
    """A find-spot in a region (a key of catalog.SPOTS: "boat", "shed"...) on a cell, and the
    item hidden in it ("" = nothing: a spot worth searching only to find it empty)."""
    name: str
    region: int
    cell: int
    item: str = ""


@dataclass
class Npc:
    region: int
    cell: int
    kind: str
    name: str
    facts: list


@dataclass
class World:
    seed: int
    width: int                  # in cells (one cell = 2x2 tiles in the game)
    height: int
    owner: list                 # cell -> region index or WALL
    regions: list               # region -> [cells]
    edges: list
    start: int = 0
    finish: int = 0
    biomes: list = field(default_factory=list)
    names: list = field(default_factory=list)
    name_parts: list = field(default_factory=list)   # (biome, adj index, noun index) per region
    item_types: dict = field(default_factory=lambda: dict(ITEMS))
    items: dict = field(default_factory=dict)      # item name -> (region, cell)
    crafted: dict = field(default_factory=dict)    # item name -> recipe it is made by
    npcs: list = field(default_factory=list)
    lock_order: list = field(default_factory=list)  # edge ids in insertion order
    critical_path: list = field(default_factory=list)  # edge ids start -> finish
    # tile map (terrain.py): tw x th tiles, tiles[t] = material id, t = y * tw + x
    tw: int = 0
    th: int = 0
    tiles: list = field(default_factory=list)
    door_tiles: dict = field(default_factory=dict)  # edge id -> its 4 tiles
    goal: int = 0                                   # tower entrance tile
    spawn: int = 0                                  # where the player starts (village hub)
    spots: list = field(default_factory=list)       # PlacedSpot: where items hide (spots.py)
    # a "fat" world (generate(fat=True)): big regions, the few in `small` of the usual size
    fat: bool = False
    small: set = field(default_factory=set)
    anchors: dict = field(default_factory=dict)     # a fat village: kind -> tiles in front of it (village.py)
    props: list = field(default_factory=list)       # things, beasts and folk: dicts (village.py, places.py)
    buildings: list = field(default_factory=list)   # buildings with the way their fronts look (village.py, places.py)
    oakwood: int | None = None                      # a fat village's oak wood: the region at its gate (graph.split_oakwood)
    darkwood: int | None = None                     # and the dark wood cut off behind it
    # one of the six lands (lands.py, generate(land=...)): what each region really is; biomes keeps the base
    land: str = ""
    kinds: list = field(default_factory=list)
    # dungeons (dungeons.py, generate(dungeons=True)): regions in rows added under the map
    sheets: list = field(default_factory=list)      # [(x, y, w, h) in tiles]: the surface first; [] = one map
    dungeons: list = field(default_factory=list)    # Dungeon: kind, region, sheet, ways
    stairs: dict = field(default_factory=dict)      # a way's blocking tile -> the tile you land on at its other end
    foes: list = field(default_factory=list)        # Pack: foes holding a place, fought when you step in

    def spot_of(self, item):
        """The spot an item is hidden in, or None."""
        return next((s for s in self.spots if s.item == item), None)

    # --- graph helpers --------------------------------------------------------
    def adjacency(self, kinds=("tree",)):
        adj = [[] for _ in self.regions]
        for e in self.edges:
            if e.kind in kinds:
                adj[e.a].append((e.b, e))
                adj[e.b].append((e.a, e))
        return adj

    def tree_path(self, src, dst):
        """Edges along the (unique) tree path src -> dst."""
        adj, prev = self.adjacency(), {src: None}
        q = deque([src])
        while q:
            r = q.popleft()
            for n, e in adj[r]:
                if n not in prev:
                    prev[n] = (r, e)
                    q.append(n)
        path, r = [], dst
        while prev[r] is not None:
            r, e = prev[r]
            path.append(e)
        return path[::-1]

    def hops_from(self, src, kinds=("tree",)):
        adj, dist = self.adjacency(kinds), {src: 0}
        q = deque([src])
        while q:
            r = q.popleft()
            for n, _ in adj[r]:
                if n not in dist:
                    dist[n] = dist[r] + 1
                    q.append(n)
        return dist

    def centroid(self, r):
        cells = self.regions[r]
        return (sum(c % self.width for c in cells) / len(cells),
                sum(c // self.width for c in cells) / len(cells))

    def interior_cells(self, r):
        """Cells of region r not touching any wall: good spots for items and people."""
        w, own = self.width, self.owner
        return [c for c in self.regions[r]
                if own[c - 1] == r and own[c + 1] == r and own[c - w] == r and own[c + w] == r]
