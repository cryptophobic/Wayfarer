"""Two-conqueror recursive division (a clean rewrite of adventure/maze/better_recursive_division).

Two conquerors grow from seeds far apart inside a region. Each step a conqueror
claims one frontier cell, sampled by weight. A claimed cell splits its weight
("budget") equally between its empty neighbours, so cells touched by several
claimed cells get likelier: growth thickens instead of snaking. A cell that
would touch the other conqueror's land becomes WALL, so the frontier between
them turns into an organic 1-cell wall. Recurse into both halves until they're
small. Doors are NOT made here: graph.py picks them later from the wall cells
that separate two regions, which lets us choose a spanning tree plus loops.
"""
from collections import deque

WALL = -1


class _Frontier:
    """Weighted bag of cell indices with O(log n) sampling (a Fenwick tree)."""

    def __init__(self, size):
        self.n = size
        self.tree = [0.0] * (size + 1)
        self.weight = {}
        self.total = 0.0

    def __bool__(self):
        return bool(self.weight)

    def _add(self, i, v):
        self.total += v
        i += 1
        while i <= self.n:
            self.tree[i] += v
            i += i & -i

    def push(self, i, w):
        self.weight[i] = self.weight.get(i, 0.0) + w
        self._add(i, w)

    def pop(self, rng):
        if not self.weight:
            return None
        if self.total < 1e-9:      # budgets leaked away: renormalise
            self._rebuild()
        x = rng.random() * self.total
        pos, bit = 0, 1 << self.n.bit_length()
        while bit:
            nxt = pos + bit
            if nxt <= self.n and self.tree[nxt] <= x:
                x -= self.tree[nxt]
                pos = nxt
            bit >>= 1
        if pos not in self.weight:  # float drift; any cell will do
            pos = next(iter(self.weight))
        w = self.weight.pop(pos)
        self._add(pos, -w)
        return pos, w

    def _rebuild(self):
        weights = self.weight
        s = sum(weights.values()) or 1.0
        self.tree = [0.0] * (self.n + 1)
        self.total = 0.0
        self.weight = {}
        for i, w in weights.items():
            self.push(i, w / s if s > 0 else 1.0)


class Partitioner:
    """small: how many of the finished regions to divide once more down to small_min..small_max
    cells (a "fat" world: big regions, plus a few of the usual size for the tower, ruins and
    swamp). Their indices end up in `self.small`. small=0 draws nothing extra from rng."""

    def __init__(self, width, height, rng, leaf_min=180, leaf_max=420, small=0, small_min=180, small_max=420):
        self.w, self.h, self.rng = width, height, rng
        self.leaf_min, self.leaf_max = leaf_min, leaf_max
        self.small_count, self.small_min, self.small_max = small, small_min, small_max
        self.small = set()
        n = width * height
        self.owner = [0] * n
        self.nbrs = []
        for i in range(n):
            x, y = i % width, i // width
            if x in (0, width - 1) or y in (0, height - 1):
                self.owner[i] = WALL  # world border
            self.nbrs.append([j for j, ok in ((i - 1, x > 0), (i + 1, x < width - 1),
                                              (i - width, y > 0), (i + width, y < height - 1)) if ok])
        self.next_id = 1

    def run(self):
        """Returns (owner grid with region index or WALL, list of region cell lists)."""
        cells = [i for i, o in enumerate(self.owner) if o == 0]
        leaves = self._divide([(0, cells)], self.leaf_min, self.leaf_max)
        small = []
        if self.small_count:
            # a few of the big regions, cut again into usual-sized ones
            members = {}
            for i, o in enumerate(self.owner):
                if o != WALL:
                    members.setdefault(o, []).append(i)
            picked = self.rng.sample(sorted(leaves), min(self.small_count, len(leaves)))
            for rid in picked:
                leaves.remove(rid)
                small += self._divide([(rid, members[rid])], self.small_min, self.small_max)
            leaves += small
        index = {rid: k for k, rid in enumerate(leaves)}
        self.small = {index[rid] for rid in small}
        regions = [[] for _ in leaves]
        for i, o in enumerate(self.owner):
            if o != WALL:
                self.owner[i] = index[o]
                regions[index[o]].append(i)
        return self.owner, regions

    def _divide(self, stack, leaf_min, leaf_max):
        leaves = []
        while stack:
            rid, cells = stack.pop()
            if len(cells) <= self.rng.randint(leaf_min, leaf_max):
                leaves.append(rid)
                continue
            parts = self._split(rid, cells)
            if parts is None:
                leaves.append(rid)
            else:
                stack.extend(parts)
        return leaves

    # ------------------------------------------------------------------------
    def _split(self, rid, cells):
        owner, best = self.owner, None
        for _ in range(8):
            a, b = self.next_id, self.next_id + 1
            self.next_id += 2
            ca, cb = self._grow(rid, cells, a, b)
            balance = min(len(ca), len(cb)) / len(cells)
            if best is None or balance > best[0]:
                best = (balance, a, b, ca, cb, [owner[c] for c in cells])
            if balance >= 0.3:
                break
            for c in cells:
                owner[c] = rid
        balance, a, b, ca, cb, snapshot = best
        for c, v in zip(cells, snapshot):
            owner[c] = v
        if balance < 0.12:
            for c in cells:
                owner[c] = rid
            return None
        return [(a, ca), (b, cb)]

    def _grow(self, rid, cells, a, b):
        owner, nbrs, rng = self.owner, self.nbrs, self.rng
        sa = self._far(rng.choice(cells), rid)
        sb = self._far(sa, rid)
        fa, fb = _Frontier(len(owner)), _Frontier(len(owner))
        fa.push(sa, 1.0)
        fb.push(sb, 1.0)
        ca, cb = [], []
        sides = ((a, b, fa, ca), (b, a, fb, cb))
        while fa or fb:
            for me, other, frontier, mine in sides:
                got = frontier.pop(rng)
                if got is None:
                    continue
                i, budget = got
                if owner[i] != rid:
                    continue
                if any(owner[n] == other for n in nbrs[i]):
                    owner[i] = WALL       # contested: the border between kingdoms
                    continue
                owner[i] = me
                mine.append(i)
                empty = [n for n in nbrs[i] if owner[n] == rid]
                for n in empty:
                    frontier.push(n, budget / len(empty))
        for c in cells:                   # pockets nobody reached become rock
            if owner[c] == rid:
                owner[c] = WALL
        return ca, cb

    def _far(self, src, rid):
        """A random cell among the farthest quarter (by walking distance) from src."""
        dist, q = {src: 0}, deque([src])
        while q:
            i = q.popleft()
            for n in self.nbrs[i]:
                if n not in dist and self.owner[n] == rid:
                    dist[n] = dist[i] + 1
                    q.append(n)
        far = max(dist.values())
        return self.rng.choice([c for c, d in dist.items() if d >= 0.75 * far])
