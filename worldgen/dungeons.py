"""Dungeons under a world (generate(dungeons=True)). Five kinds, each a recipe (KINDS):

  * cave: a mouth in a rock or a tree, a winding passage, a den where a pack lies (a battle,
    see game/encounter.py) and behind it a nook with a chest;
  * crypt: the vaults under ruins, the same shape, built of stone, robbers in it;
  * mine: the same again, its entrance in a quarry's face (or any hill), the pass's men in it;
  * cellar: under a house of the settlement: a short way down, one room, a chest, no one there;
  * tunnel: the smugglers' passage: two hidden hatches in two far regions and a passage between
    them, a stash on the way. It joins only regions the player reaches at the same stage of
    the puzzles (verify.solve's round), so it never skips one.

Which of them a world gets: a cave and a tunnel, or what its land lists (data/lands.json,
"dungeons": the kind, and `pack` to change who holds it).

A dungeon is a region of the same world. Its cells lie in a band of rows added under the map
(World.sheets says which tiles are the surface and which a dungeon), so the region graph, the
fog, the items and the checker work on it as on any region. A way down is a pair of blocking
tiles (a cave mouth, a hatch... above; a ladder or the like below), each with the tile you land
on at the other end (World.stairs); on the surface it replaces a tree, a rock, a wall that
blocked already, so nothing above is cut off or opened. An edge of kind 'stairs' joins the two
regions. Nothing the checker needs is ever put in a dungeon: what lies there is a find.

Runs last, on its own random stream: the world above is what it was, but for those few tiles.
"""
import random
from collections import deque
from dataclasses import dataclass, field

from .lands import LANDS
from .regions import WALL
from .rules import ItemType
from .terrain import M, MATERIALS, WALKABLE
from .verify import solve
from .world import Edge, PlacedSpot

BAND = 12                    # rows of cells added under the map
ROWS = (2, BAND - 3)         # the rows a passage may wander in (a den needs one more each side)
DEN = (4, 3)                 # a den, in cells
GAP = 3                      # cells of rock between two dungeons in the band
DEFAULT = ({"kind": "cave"}, {"kind": "tunnel"})   # a world of no land

# shape: 'den' (passage, den with a pack, nook with a chest), 'room' (a short way and one room),
# 'passage' (two ways down, a stash between). hosts: base biomes the way down likes (any, if the
# world has none of them; 'village' = the settlement only), over: the blockers it may replace,
# mouth / foot: the tiles above and below. name: indices into biomes.NAME_PARTS[kind].
KINDS = {
    "cave": {"shape": "den", "hosts": ("hills", "forest", "swamp"), "mouth": "cave mouth", "foot": "cave mouth",
             "over": ("rock", "cliff", "tree", "pine", "oak", "dead tree", "burnt tree", "bush"),
             "floor": "cave floor", "wall": "cave wall", "pack": ("wolf", "wolf", "wolf"), "loot": ("gem", "pearl")},
    "crypt": {"shape": "den", "hosts": ("ruins",), "mouth": "stairs down", "foot": "ladder",
              "over": ("stone wall", "rubble", "palisade"),
              "floor": "dungeon floor", "wall": "dungeon wall", "pack": ("cutthroat", "bowman"), "loot": ("bead necklace",)},
    "mine": {"shape": "den", "hosts": ("hills",), "prefer": ("quarry",), "mouth": "mine entrance", "foot": "ladder",
             "over": ("cliff", "cut stone", "rock"),
             "floor": "cave floor", "wall": "cave wall", "pack": ("watchman", "watchman"), "loot": ("gold nugget",)},
    "cellar": {"shape": "room", "hosts": ("village",), "mouth": "cellar door", "foot": "ladder", "over": ("house",),
               "floor": "dungeon floor", "wall": "dungeon wall", "loot": ("silver ring",)},
    "tunnel": {"shape": "passage", "hosts": (), "mouth": "hatch", "foot": "ladder",
               "over": ("bush", "tree", "pine", "dead tree", "rock", "rubble", "oak", "stump", "burnt tree"),
               "floor": "cave floor", "wall": "cave wall", "loot": ("old coin",)},
}
PACK_NAME = {"bear": 1}      # a cave is called after who lies in it: NAME_PARTS["cave"][0] (Wolf, Bear)
BIOMES = tuple(KINDS)        # the biome of a dungeon's region is its kind
FEET = {M[k["foot"]] for k in KINDS.values()} | {M["ladder"]}


@dataclass
class Dungeon:
    kind: str                # 'cave' | 'tunnel'
    region: int
    sheet: tuple             # (x, y, w, h) in tiles: what the camera shows down there
    ways: list = field(default_factory=list)   # [(the mouth above, the mouth below)], tiles


@dataclass
class Pack:
    """Foes that hold a place: they stand on `tiles`, and whoever steps on a `trigger` tile
    fights them on the board `box` (x, y, w, h in tiles; one tile = one cell of the battle)."""
    region: int
    kinds: tuple
    tiles: list
    trigger: list
    box: tuple
    retreat: int = 0         # where a party that lost or fled finds itself


def add_dungeons(w):
    rng = random.Random(f"dungeons {w.seed}")
    surface = (0, 0, w.tw, w.th)
    rounds = solve(w).region_round
    free = _free_ground(w)
    top = w.height                                   # the band's first row of cells
    w.owner += [WALL] * (w.width * BAND)
    w.tiles += [M["cave wall"]] * (w.tw * 2 * BAND)
    w.height += BAND
    w.th += 2 * BAND
    w.sheets = [surface]
    taken, at = set(), 1                             # tiles used by ways down; the next free column of the band
    for want in (LANDS[w.land]["dungeons"] if w.land else DEFAULT):
        kind, K = want["kind"], KINDS[want["kind"]]
        pack = tuple(want.get("pack", K.get("pack", ())))
        loot = next((i for i in K["loot"] if i not in w.items), None)
        if loot is None:
            continue
        if K["shape"] == "passage":
            ends = _far_pair(w, rng, rounds, free, taken, kind)
            end = ends and _tunnel(w, rng, top, at, ends, kind, loot)
        else:
            host = _host(w, rng, rounds, free, taken, kind)
            end = host and _dig(w, rng, top, at, host, kind, pack, loot)
        if end:
            at = end + GAP


# --- the surface: where a way down may be -----------------------------------------------------
def _free_ground(w):
    """Walkable surface tiles the player can stand on with nothing on them: reached from the
    spawn (every door open), and no door, item, person or spot there."""
    tw = w.tw
    seen, q = {w.spawn}, deque([w.spawn])
    while q:
        t = q.popleft()
        for n in (t - 1, t + 1, t - tw, t + tw):
            if 0 <= n < len(w.tiles) and n not in seen and WALKABLE[w.tiles[n]]:
                seen.add(n)
                q.append(n)
    busy = {t for ts in w.door_tiles.values() for t in ts} | {w.spawn, w.goal}
    for cell in [c for _, c in w.items.values()] + [n.cell for n in w.npcs] + [s.cell for s in w.spots]:
        x, y = cell % w.width * 2, cell // w.width * 2
        busy |= {(y + dy) * tw + x + dx for dy in (0, 1) for dx in (0, 1)}
    return seen - busy


def _mouths(w, region, kind, free, taken):
    """Blocking tiles of the region a way down may replace: (the tile, the tile you stand on
    before it, to its south)."""
    tw, ok = w.tw, {M[m] for m in KINDS[kind]["over"]}
    out = []
    for cell in w.regions[region]:
        x, y = cell % w.width * 2, cell // w.width * 2
        for t in (y * tw + x, y * tw + x + 1, (y + 1) * tw + x, (y + 1) * tw + x + 1):
            if w.tiles[t] in ok and t + tw in free and t not in taken and t + tw not in taken:
                out.append((t, t + tw))
    return out


def _pick_mouth(w, rng, regions, kind, free, taken):
    options = [(r, m) for r in regions for m in _mouths(w, r, kind, free, taken)]
    if not options:
        return None
    region = rng.choice(sorted({r for r, _ in options}))
    mouth = rng.choice([m for r, m in options if r == region])
    taken.update(mouth)
    return region, mouth


def _host(w, rng, rounds, free, taken, kind):
    """Where a dungeon's way down stands: a region its kind likes (a quarry before any hill,
    hills and woods before the rest), one with no dungeon yet if there is such."""
    K = KINDS[kind]
    in_village = "village" in K["hosts"]
    hosts = [r for r in range(len(rounds)) if r in rounds and r != w.finish and (r == w.start) == in_village]
    used = {e.a for e in w.edges if e.kind == "stairs"}
    tiers = [[r for r in hosts if w.kinds and w.kinds[r] in K.get("prefer", ())],
             [r for r in hosts if w.biomes[r] in K["hosts"]]]
    if not in_village and kind == "cave":
        tiers.append(hosts)                          # a cave may open anywhere, if it must
    for tier in tiers:
        for regions in ([r for r in tier if r not in used], tier):
            mouth = _pick_mouth(w, rng, regions, kind, free, taken)
            if mouth:
                return mouth
    return None


def _far_pair(w, rng, rounds, free, taken, kind):
    """Two regions a passage may join: reached in the same round of the checker, as many
    doors apart as the world has. None if there is no such pair three doors apart."""
    regions = [r for r in sorted(rounds) if r != w.finish and _mouths(w, r, kind, free, taken)]
    best, pairs = 0, []
    for a in regions:
        hops = w.hops_from(a)
        for b in regions:
            if a < b and rounds[a] == rounds[b] and hops.get(b, 0) >= max(best, 3):
                if hops[b] > best:
                    best, pairs = hops[b], []
                pairs.append((a, b))
    if not pairs:
        return None
    a, b = rng.choice(pairs)
    return [_pick_mouth(w, rng, [r], kind, free, taken) for r in (a, b)]


# --- under the ground ---------------------------------------------------------------------------
def _wander(rng, x, y, steps, cells):
    """A passage from (x, y) that goes `steps` cells to the right, wandering up and down."""
    cells.append((x, y))
    went = 0
    while steps:
        turn = rng.choice((-1, 1)) if rng.random() < 0.4 else 0
        if turn and turn != -went and ROWS[0] <= y + turn <= ROWS[1]:
            y, went = y + turn, turn
        else:
            x, went, steps = x + 1, 0, steps - 1
        cells.append((x, y))
    return x, y


def _region(w, top, kind, cells, name=0):
    """The carved cells as a new region of the world; returns its index."""
    from .biomes import NAME_PARTS
    r = len(w.regions)
    floor, wall = M[KINDS[kind]["floor"]], M[KINDS[kind]["wall"]]
    ids = sorted({(top + y) * w.width + x for x, y in cells})
    for c in ids:
        w.owner[c] = r
        x, y = c % w.width * 2, c // w.width * 2
        for t in (y * w.tw + x, y * w.tw + x + 1, (y + 1) * w.tw + x, (y + 1) * w.tw + x + 1):
            w.tiles[t] = floor
    for x, y in {(x + i, y + j) for x, y in cells for i in (-1, 0, 1) for j in (-1, 0, 1)} - set(cells):
        for t in (_tile(w, top, x, y, i, j) for i in (0, 1) for j in (0, 1)):   # the walls round it: its own stone
            if not WALKABLE[w.tiles[t]]:
                w.tiles[t] = wall
    adjs, nouns = NAME_PARTS[kind]
    w.regions.append(ids)
    w.biomes.append(kind)
    if w.land:
        w.kinds.append(kind)
    w.names.append(f"{adjs[name]} {nouns[0]}")
    w.name_parts.append((kind, name, 0))
    return r


def _tile(w, top, x, y, dx=0, dy=0):
    """The top-left tile of band cell (x, y), shifted by (dx, dy) tiles."""
    return ((top + y) * 2 + dy) * w.tw + x * 2 + dx


def _join(w, dungeon, host, above, landing_above, below, landing_below):
    """A way between the surface tile `above` and the dungeon tile `below` (both blocking)."""
    K = KINDS[dungeon.kind]
    w.tiles[above], w.tiles[below] = M[K["mouth"]], M[K["foot"]]
    w.stairs[above], w.stairs[below] = landing_below, landing_above
    dungeon.ways.append((above, below))
    w.edges.append(Edge(len(w.edges), host, dungeon.region, [], kind="stairs"))


def _sheet(w, top, cells):
    xs, ys = [x for x, _ in cells], [y for _, y in cells]
    x0, y0 = min(xs) - 1, min(ys) - 1
    return x0 * 2, (top + y0) * 2, (max(xs) + 2 - x0) * 2, (max(ys) + 2 - y0) * 2


def _hide(w, region, top, x, y, item):
    cell = (top + y) * w.width + x
    w.item_types[item] = ItemType(item)              # a find: it emits nothing, so it opens nothing
    w.items[item] = (region, cell)
    w.spots.append(PlacedSpot("chest", region, cell, item))


def _fits(w, cells):
    return max(x for x, _ in cells) + 2 <= w.width


def _dig(w, rng, top, at, host, kind, pack, loot):
    """A dungeon with one way down: a den (with a pack) or a room (no one in it). Returns the
    last column of the band it uses, or None if the band has no room left for it."""
    (host_region, (above, landing_above)) = host
    den_shape = KINDS[kind]["shape"] == "den"
    cells = []
    steps = rng.randint(6, 9) if den_shape else rng.randint(2, 3)
    x, y = _wander(rng, at + 1, rng.randint(ROWS[0] + 1, ROWS[1] - 1), steps, cells)
    passage = list(cells)
    if den_shape:
        for px, py in passage[1:-1]:                 # a few pockets off the passage
            if rng.random() < 0.2:
                cells.append((px, py + rng.choice((-1, 1))))
    cells += [(x + 1, y), (x + 2, y), (x + 3, y)]    # the last straight stretch: the doorway
    door = (x + 3, y)
    dx, dy = x + 4, y - 1                            # the den or the room, its doorway in the middle row
    size = DEN if den_shape else (3, 3)
    den = [(dx + i, dy + j) for i in range(size[0]) for j in range(size[1])]
    cells += den
    if den_shape:
        neck = (dx + size[0], y)
        nook = [(neck[0] + 1 + i, y - 1 + j) for i in (0, 1) for j in (0, 1)]
        cells += [neck] + nook
        chest = (nook[-1][0], nook[0][1])
    else:
        chest = (dx + size[0] - 1, dy)
    if not _fits(w, cells):
        return None
    region = _region(w, top, kind, cells, PACK_NAME.get(pack[0], 0) if pack and kind == "cave" else 0)
    dungeon = Dungeon(kind, region, _sheet(w, top, cells))
    w.dungeons.append(dungeon)
    start = passage[0]
    below, landing_below = _tile(w, top, *start, dx=-1), _tile(w, top, *start)
    _join(w, dungeon, host_region, above, landing_above, below, landing_below)
    if den_shape and pack:
        # two pillars to fight round, the pack at the den's far side, the chest behind them
        inside = [_tile(w, top, cx, cy, i, j) for cx, cy in den for i in (0, 1) for j in (0, 1)]
        left, right = _tile(w, top, dx, dy) % w.tw, _tile(w, top, dx + size[0] - 1, dy, 1) % w.tw
        rows = sorted({t // w.tw for t in inside})
        pillars = [t for t in inside if left + 2 <= t % w.tw <= right - 3 and t // w.tw in (rows[1], rows[-2])]
        for t in rng.sample(pillars, 2):
            w.tiles[t] = M[KINDS[kind]["wall"]]
        lair = [t for t in inside if t % w.tw >= right - 1 and WALKABLE[w.tiles[t]]]
        tiles = sorted(rng.sample(lair, len(pack)))
        last = max(cx for cx, _ in cells)
        bx, by = (x + 1) * 2, (top + dy - 1) * 2
        box = (bx, by, (last + 2) * 2 - bx, (top + dy + size[1] + 1) * 2 - by)
        trigger = [_tile(w, top, *door, i, j) for i in (0, 1) for j in (0, 1)]
        w.foes.append(Pack(region, pack, tiles, trigger, box, retreat=landing_below))
    _hide(w, region, top, *chest, loot)
    return max(cx for cx, _ in cells) + 1


def _tunnel(w, rng, top, at, ends, kind, loot):
    (ra, (above_a, land_a)), (rb, (above_b, land_b)) = ends
    cells = []
    x, y = _wander(rng, at + 1, rng.randint(*ROWS), rng.randint(14, 20), cells)
    passage = list(cells)
    sx, sy = rng.choice(passage[3:-3])               # the stash: a pocket off the middle
    side = -1 if sy - 1 >= 1 and (sx, sy - 1) not in passage else 1
    if (sx, sy + side) in passage:
        side = 0
    cells.append((sx, sy + side))
    if not _fits(w, cells):
        return None
    region = _region(w, top, kind, cells)
    tunnel = Dungeon(kind, region, _sheet(w, top, cells))
    w.dungeons.append(tunnel)
    first, last = passage[0], (x, y)
    _join(w, tunnel, ra, above_a, land_a, _tile(w, top, *first, dx=-1), _tile(w, top, *first))
    _join(w, tunnel, rb, above_b, land_b, _tile(w, top, *last, dx=2), _tile(w, top, *last, dx=1))
    _hide(w, region, top, sx, sy + side, loot)
    return x + 1


def sheet_of(w, t):
    """The sheet (x, y, w, h in tiles) a tile is on: the surface, or one dungeon."""
    if not w.sheets:
        return 0, 0, w.tw, w.th
    x, y = t % w.tw, t // w.tw
    for d in w.dungeons:
        sx, sy, sw, sh = d.sheet
        if sx <= x < sx + sw and sy <= y < sy + sh:
            return d.sheet
    return w.sheets[0]


assert all(not MATERIALS[M[m]].walkable for K in KINDS.values() for m in K["over"] + (K["mouth"], K["foot"]))
