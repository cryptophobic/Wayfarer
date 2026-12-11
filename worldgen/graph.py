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
