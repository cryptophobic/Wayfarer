"""Backward puzzle placement: from the finish toward the start.

Invariant: whenever an edge gets locked, its solution is placed somewhere
reachable from the start with ALL current locks closed. Later locks may cut
that spot off, but their own solutions are placed under the same rule, so the
player simply opens locks in reverse order of insertion. Solvable by
construction; verify.py double-checks.

Placing an item may lock the branch it sits in (recursion = nested puzzles).
Every lock also places a hint NPC before it, using the same rule, so the
knowledge you need is always reachable in time.
"""
from collections import Counter, deque

from .rules import GATE, ITEMS, OBSTACLES, STATIONS, Obstacle, key_item
from .world import Fact, Npc

MAX_DEPTH = 2          # how deep nested side-puzzles can go
BRANCH_LOCK_P = 0.45   # chance that a placed item gets its own side-puzzle
GATE_P = 0.08          # chance to use a plain locked gate even when others fit

NPC_KINDS = {
    "village": ["baker", "farmer", "old woman", "blacksmith"],
    "meadow": ["shepherd", "farmer", "beekeeper"],
    "forest": ["woodcutter", "hunter", "charcoal burner"],
    "swamp": ["herb witch", "frog catcher"],
    "lake": ["fisher", "ferryman"],
    "hills": ["goatherd", "hermit", "miner"],
    "ruins": ["scholar", "treasure hunter"],
    "tower": ["ghost"],
}
FIRST_NAMES = ["Ada", "Bram", "Cora", "Dunstan", "Edda", "Finn", "Greta", "Hob", "Ivo", "Jory",
               "Kett", "Lise", "Mott", "Nell", "Oswin", "Pip", "Rook", "Sabe", "Tamsin", "Wyn"]


class PuzzleBuilder:
    def __init__(self, world, rng):
        self.w, self.rng = world, rng
        self.locks = []
        self.used_emits, self.used_handles = set(), set()
        self.keys = 0
        self.critical = set(world.critical_path)
        self.hops = world.hops_from(world.start)
        self.degree = Counter()
        for e in world.edges:
            if e.kind == "tree":
                self.degree[e.a] += 1
                self.degree[e.b] += 1
        self.load = Counter()          # things placed per region
        self.used_cells = set()
        self.edge = {e.id: e for e in world.edges}
        self.hints = []                # (edge, facts): NPCs are placed once all locks exist

    # ------------------------------------------------------------------------
    def build(self, n_main):
        path = [self.edge[i] for i in self.w.critical_path]
        picks = sorted(self.rng.sample(range(len(path)), min(n_main, len(path))), reverse=True)
        for i in picks:                    # finish side first
            self.lock(path[i], 0)
        self.w.lock_order = list(self.locks)

    def reachable(self):
        locked, adj = set(self.locks), self.w.adjacency()
        seen, q = {self.w.start}, deque([self.w.start])
        while q:
            r = q.popleft()
            for n, e in adj[r]:
                if n not in seen and e.id not in locked:
                    seen.add(n)
                    q.append(n)
        return seen

    def lock(self, e, depth):
        self.locks.append(e.id)
        R = self.reachable()
        near = e.a if e.a in R else e.b
        far = e.other(near)
        otype, provider = self._choose_obstacle(self.w.biomes[far], R)
        if otype is GATE:
            self.keys += 1
            key = key_item(self.keys)
            self.w.item_types[key.name] = key
            obstacle, provider = Obstacle(GATE, key.emits), key.name
        else:
            obstacle = Obstacle(otype)
        e.obstacle = obstacle
        self.used_handles |= obstacle.handles
        facts = [Fact("obstacle", "", {"edge": e.id, "near": near, "far": far})]
        facts += self.give(provider, R, depth)
        self.hints.append((e, facts))

    def give(self, name, R, depth):
        it = self.w.item_types[name]
        self.used_emits |= it.emits
        recipe = it.recipe
        taken = set(self.w.items) | set(self.w.crafted)
        can_craft = recipe and not any(i in taken for i in recipe.ingredients)
        if can_craft and (recipe.always or self.rng.random() < 0.5):
            self.w.crafted[name] = recipe
            if recipe.station:
                self._ensure_station(recipe.station, R)
            facts = [Fact("recipe", "", {"item": name})]
            for ing in recipe.ingredients:
                facts += self.give(ing, R, depth)
            return facts
        region = self._choose_region(R)
        self.w.items[name] = (region, self._choose_cell(region))
        facts = [Fact("item", "", {"item": name, "region": region})]
        if depth < MAX_DEPTH and self.rng.random() < BRANCH_LOCK_P:
            branch = [b for b in self.w.tree_path(self.w.start, region)
                      if b.id not in self.locks and b.id not in self.critical]
            if branch:
                self.lock(branch[-1], depth + 1)
        return facts

    # ------------------------------------------------------------------------
    def _choose_obstacle(self, biome, R):
        blocked = self.used_handles | self.used_emits
        options = []
        for o in OBSTACLES:
            if o.biomes and biome not in o.biomes or o.handles & blocked:
                continue
            providers = self._providers(o.handles, R)
            if providers:
                options.append((o, providers))
        if not options or self.rng.random() < GATE_P:
            return GATE, None
        o, providers = self.rng.choices(options, [o.weight for o, _ in options])[0]
        return o, self.rng.choice(providers)

    def _providers(self, handles, R):
        """Unused items that clear `handles` without also clearing an existing obstacle."""
        taken = set(self.w.items) | set(self.w.crafted)
        out = []
        for name, it in ITEMS.items():
            if not it.emits & handles or name in taken or it.emits & self.used_handles:
                continue
            r = it.recipe
            if r and r.always:
                if any(i in taken or ITEMS[i].emits & (self.used_handles | handles) for i in r.ingredients):
                    continue
                if r.station and not self._station_possible(r.station, R):
                    continue
            out.append(name)
        return out

    def _station_possible(self, station, R):
        return any(self.w.biomes[r] in STATIONS[station] for r in R) or \
            any(r not in (self.w.start, self.w.finish) for r in R)

    def _ensure_station(self, station, R):
        if any(self.w.biomes[r] in STATIONS[station] for r in R):
            return
        spots = [r for r in sorted(R) if r not in (self.w.start, self.w.finish)]
        if spots:
            r = self.rng.choice(spots)
            self.w.biomes[r] = sorted(STATIONS[station])[0]   # e.g. turn it into a lake

    def _choose_region(self, R):
        regions = sorted(r for r in R if r != self.w.finish)
        weights = [(0.3 if r == self.w.start else 1 + self.hops[r])
                   * (2 if self.degree[r] == 1 else 1) / (1 + self.load[r]) for r in regions]
        r = self.rng.choices(regions, weights)[0]
        self.load[r] += 1
        return r

    def _choose_cell(self, region):
        cells = [c for c in self.w.interior_cells(region) if c not in self.used_cells] or \
                [c for c in self.w.regions[region] if c not in self.used_cells]
        c = self.rng.choice(cells)
        self.used_cells.add(c)
        return c

    def place_hints(self, progress):
        """One hint-giver per puzzle, somewhere you can be BEFORE that puzzle opens.
        Must run after all locks exist: a later lock could wall off an earlier spot."""
        for e, facts in self.hints:
            near = min(e.a, e.b, key=lambda r: progress[r])
            ready = progress[e.other(near)] - 1      # last round before the far side opens
            options = sorted(r for r, p in progress.items() if p <= ready and r != self.w.finish)
            region = near if self.rng.random() < 0.6 or not options else self.rng.choice(options)
            for f in facts:
                if f.kind == "obstacle":
                    f.data.update(near=near, far=e.other(near))
            self._place_npc(region, facts)

    def _place_npc(self, region, facts):
        kind = self.rng.choice(NPC_KINDS[self.w.biomes[region]])
        self.load[region] += 1
        self.w.npcs.append(Npc(region, self._choose_cell(region), kind,
                               self.rng.choice(FIRST_NAMES), facts))


# --- Facts as plain sentences (what an LLM would later rephrase in character) --
VERBS = {"FIRE": "burned", "CUT": "cut through", "CHOP": "chopped up", "LIGHT": "lit up",
         "WATER": "put out with water", "FOOD": "fed", "DIG": "dug away",
         "CLIMB": "climbed with a rope", "MUSIC": "lulled with music", "GOLD": "bribed"}
STATION_TEXT = {"water": "at any lake or marsh", "oven": "in the village oven"}


def _a(name):
    if name.startswith("key "):
        return "the " + name
    if name in ("bread", "flour"):
        return "some " + name
    return ("an " if name[0] in "aeiou" else "a ") + name


def fact_text(world, fact):
    d, names = fact.data, world.names
    if fact.kind == "obstacle":
        e = next(x for x in world.edges if x.id == d["edge"])
        ways = [VERBS[m] for m in sorted(e.obstacle.handles) if m in VERBS] or ["unlocked with the right key"]
        return (f"A {e.obstacle.name} blocks the way from {names[d['near']]} to {names[d['far']]}. "
                f"It could be {' or '.join(ways)}.")
    if fact.kind == "item":
        spot = world.spot_of(d["item"])
        if spot is not None:
            from .catalog import SPOTS
            return f"There is {_a(d['item'])} {SPOTS[spot.name].where} in {names[d['region']]}."
        return f"There is {_a(d['item'])} somewhere in {names[d['region']]}."
    r = world.crafted[d["item"]]
    parts = " and ".join(_a(i) for i in r.ingredients)
    where = f" {STATION_TEXT[r.station]}" if r.station else ""
    return f"You can make {_a(d['item'])} from {parts}{where}."
