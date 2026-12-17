"""Region graph: which regions touch, a random spanning tree of doors, a few shortcuts."""
from .regions import WALL
from .world import Edge


def find_edges(owner, w, h):
    """Every pair of regions separated by a single wall cell you could walk straight through."""
    by_pair = {}
    for i, o in enumerate(owner):
        if o != WALL:
            continue
        x, y = i % w, i // w
        if 0 < x < w - 1 and 0 < y < h - 1:
            for p, q, s1, s2, orient in ((i - 1, i + 1, i - w, i + w, "h"),
                                         (i - w, i + w, i - 1, i + 1, "v")):
                a, b = owner[p], owner[q]
                if a >= 0 and b >= 0 and a != b:
                    # score 2 = the wall continues on both sides: a proper gap in a wall
                    score = (owner[s1] == WALL) + (owner[s2] == WALL)
                    by_pair.setdefault((min(a, b), max(a, b)), []).append((i, orient, score))
    return [Edge(k, a, b, cands) for k, ((a, b), cands) in enumerate(sorted(by_pair.items()))]


def connect(world, rng, shortcut_ratio=0.15):
    """Random spanning tree (every region reachable, exactly one way) + long-range shortcuts.
    Returns False if the regions aren't all connected (caller re-rolls)."""
    n = len(world.regions)
    parent = list(range(n))

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    order = list(world.edges)
    rng.shuffle(order)
    tree = 0
    for e in order:
        ra, rb = root(e.a), root(e.b)
        if ra != rb:
            parent[ra] = rb
            e.kind = "tree"
            tree += 1
    if tree != n - 1:
        return False

    # Shortcuts: prefer pairs that are far apart along the tree (they make the best loops).
    hops = {r: world.hops_from(r) for r in range(n)}
    spare = [e for e in world.edges if e.kind == "closed" and hops[e.a][e.b] >= 4]
    spare.sort(key=lambda e: hops[e.a][e.b] + 2 * rng.random(), reverse=True)
    for e in spare[:round(n * shortcut_ratio)]:
        e.kind = "shortcut"

    used = set()   # one door per wall cell: where 4 regions meet, two edges could pick the same cell
    for e in world.edges:
        if e.kind != "closed":
            free = [c for c in e.candidates if c[0] not in used]
            if not free:
                return False
            best = max(score for _, _, score in free)
            e.door = rng.choice([c for c, _, score in free if score == best])
            used.add(e.door)
    return True


# how much of the wood at a fat village's gate is the oak wood (by the way in from the gate)
OAKWOOD_SHARE = 0.45


def split_oakwood(world, rng):
    """A fat world: the wood next to the village through a door is cut in two, a region of its
    own nearer the gate (the oak wood, terrain._oakwood) and the dark wood behind it, with a wall
    between them and a door in it. The tree of doors stays a tree: the wood's doors go to
    whichever half they open into, and the new door joins the halves. Returns False if the cut
    goes wrong (a door left with nothing behind it, no wall to put a door in): the caller re-rolls.
    No such wood: nothing changes."""
    w = world.width
    gates = sorted((e for e in world.edges if e.kind == "tree" and world.start in (e.a, e.b)
                    and world.biomes[e.other(world.start)] == "forest"), key=lambda e: e.id)
    if not gates:
        return True
    gate = gates[0]
    r = gate.other(world.start)
    cells = set(world.regions[r])

    def nbrs(c):
        return (c - 1, c + 1, c - w, c + w)

    def parts(group):
        group, out = set(group), []
        while group:
            first = min(group)
            seen, q = {first}, [first]
            for c in q:
                for n in nbrs(c):
                    if n in group and n not in seen:
                        seen.add(n)
                        q.append(n)
            group -= seen
            out.append(seen)
        return sorted(out, key=lambda p: (-len(p), min(p)))

    dist = {c: 0 for c in nbrs(gate.door) if c in cells}
    q = list(dist)
    for c in q:
        for n in nbrs(c):
            if n in cells and n not in dist:
                dist[n] = dist[c] + 1
                q.append(n)
    order = sorted(cells, key=lambda c: (dist.get(c, 1 << 30), c))
    near = set(order[:int(len(order) * OAKWOOD_SHARE)])
    far_parts = parts(cells - near)
    far = far_parts[0]
    for p in far_parts[1:]:     # bits of the far side cut off from the rest: the oak wood's
        near |= p
    # the wall between them: the dark wood's edge against the oaks
    wall = {c for c in far if any(n in near for n in nbrs(c))}
    far -= wall
    far_parts = parts(far)
    far = far_parts[0]
    lost = wall.union(*far_parts[1:])
    near_parts = parts(near)
    near = near_parts[0]
    lost = lost.union(*near_parts[1:])
    if len(far) < 0.25 * len(cells):
        return False
    owner = world.owner
    for c in lost:
        owner[c] = WALL
    n = len(world.regions)
    for c in far:
        owner[c] = n
    world.regions[r] = sorted(near)
    world.regions.append(sorted(far))
    world.biomes.append("forest")
    # every door to keep: the regions either side of it now
    keep = []
    for e in world.edges:
        if e.kind == "closed":
            continue
        orient = next(o for c, o, _ in e.candidates if c == e.door)
        a, b = (owner[e.door - 1], owner[e.door + 1]) if orient == "h" else (owner[e.door - w], owner[e.door + w])
        if a == WALL or b == WALL or a == b:
            return False
        keep.append((min(a, b), max(a, b), e.kind, e.door))
    edges = find_edges(owner, w, world.height)
    by_pair = {(e.a, e.b): e for e in edges}
    used = set()
    for a, b, kind, door in keep:
        e = by_pair.get((a, b))
        if e is None or e.kind != "closed":
            return False
        e.kind, e.door = kind, door
        used.add(door)
    split = by_pair.get((r, n))
    if split is None:
        return False
    free = [c for c in split.candidates if c[0] not in used]
    if not free:
        return False
    best = max(score for _, _, score in free)
    split.kind, split.door = "tree", rng.choice([c for c, _, score in free if score == best])
    world.edges = edges
    world.oakwood, world.darkwood = r, n
    world.critical_path = [e.id for e in world.tree_path(world.start, world.finish)]
    return True


def pick_start_finish_fat(world, rng):
    """A fat world: the tower in one of the small regions, the village in a big one, the two
    (nearly) as far apart through the tree as they can be: of those two hops short of the
    farthest or farther, the roundest (a village needs room every way, not a long strip)."""
    big = [r for r in range(len(world.regions)) if r not in world.small]
    best = None
    for s in sorted(world.small):
        d = world.hops_from(s)
        far = max(d[r] for r in big)
        for r in big:
            key = (min(d[r], far - 2), _depth(world, r), len(world.regions[r]), rng.random())
            if best is None or key > best[0]:
                best = (key, s, r)
    _, world.finish, world.start = best
    world.critical_path = [e.id for e in world.tree_path(world.start, world.finish)]


def _depth(world, r):
    """How far (in cells) the region's most inward cell is from its edge."""
    w, own = world.width, world.owner
    cells = set(world.regions[r])
    dist = {c: 0 for c in cells
            if any(n not in cells for n in (c - 1, c + 1, c - w, c + w))}
    q = list(dist)
    for c in q:
        for n in (c - 1, c + 1, c - w, c + w):
            if n in cells and n not in dist:
                dist[n] = dist[c] + 1
                q.append(n)
    return max(dist.values(), default=0)


def pick_start_finish(world, rng):
    """Double sweep: the two ends of (roughly) the longest walk through the tree."""
    def farthest(src):
        d = world.hops_from(src)
        top = max(d.values())
        return rng.choice(sorted(r for r, v in d.items() if v == top))

    world.finish = farthest(rng.randrange(len(world.regions)))
    world.start = farthest(world.finish)
    world.critical_path = [e.id for e in world.tree_path(world.start, world.finish)]
