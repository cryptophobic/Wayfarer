"""Tactical combat core (tempo_system.md): team phases, Stamina, Tempo, pending work, Poise.

Pure and deterministic, no pygame: `step(battle, action) -> (battle, events)` returns a new
battle and never changes the old one, so a search agent can try actions on copies.
`legal(battle)` lists every action `step` accepts. No randomness yet (tempo_system.md §12 asks
for deterministic resolution); when it arrives, its state goes inside Battle.

Actions are plain tuples:
  between activations   ("activate", uid)  ("wait", uid)  ("pass", uid), only for the unit
                        whose turn it is (by Initiative); a unit with pending work can only be
                        activated, and the last in line may pass only if someone has gone
  inside an activation  ("move", (dx, dy))  ("attack", name, target uid)
                        ("area", name, (dx, dy) or None)  ("done",)

Timing (tempo_system.md §5):
- What a unit does within its own Tempo resolves at once.
- When an activation ends (Act or Wait), every pending action of the *other* side moves on
  by the actor's full Tempo; the ones that finish resolve right then, in the order they were
  started. Allies never move each other's work on. Time isn't banked: with nothing pending,
  the opponent gets nothing.
- Available Stamina = base Stamina - Tempo spent in this activation. A new action may start
  only if it costs no more than that and some Tempo is left; at most one action (the last)
  goes beyond Tempo and becomes pending.
"""
from dataclasses import dataclass, replace

MOVE_COST = 10
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))          # movement: four directions (§6.1)
DIRS8 = DIRS + ((1, 1), (1, -1), (-1, 1), (-1, -1))   # melee and line attacks: eight


# --- data -----------------------------------------------------------------------------
@dataclass(frozen=True)
class ActionSpec:
    name: str
    work: int                    # Stamina cost = work to execute (proportional for now, §11 q9)
    area: str | None = None      # None: one target in range; else a shape name (SHAPES)
    range: int = 1               # Chebyshev distance, for single-target attacks
    dmg: int = 0
    poise_dmg: int = 0


@dataclass(frozen=True)
class UnitSpec:
    kind: str
    hp: int
    stamina: int
    tempo: int
    poise: int
    weight: int = 1              # unused until pushes arrive
    actions: tuple = ()
    initiative: int | None = None    # turn order in a phase; None means equal to Tempo (§3.6)

    @property
    def init(self):
        return self.tempo if self.initiative is None else self.initiative

    def action(self, name):
        return next(a for a in self.actions if a.name == name)


@dataclass(frozen=True)
class Pending:
    kind: str                    # "move" | "attack" | "area"
    name: str
    left: int                    # work still to do
    seq: int                     # start order: finished actions resolve in this order
    target: object = None        # move: cell; attack: unit id
    cells: tuple = ()            # area: the fixed cells it will hit


@dataclass
class Unit:
    id: int
    side: int
    spec: UnitSpec
    cell: tuple
    hp: int
    poise: int
    pending: Pending | None = None
    done: bool = False           # used its chance in this phase (acted, waited or passed)
    spent: int = 0               # Tempo spent in the current activation
    hit: bool = False            # took damage since its team's last phase began
    staggered: bool = False      # skips its team's next phase, then recovers
    recover: bool = False        # Poise refills at its team's next phase (stagger already paid)

    @property
    def alive(self):
        return self.hp > 0


@dataclass
class Battle:
    width: int
    height: int
    blocked: frozenset
    units: list
    side: int = 0                # whose phase it is
    active: int | None = None    # unit in the middle of an activation
    acted: bool = False          # someone on this side acted or waited this phase (§4.3)
    seq: int = 0
    phase: int = 0               # phases played (for caps in tools and agents)
    winner: int | None = None

    def clone(self):
        return replace(self, units=[replace(u) for u in self.units])

    def unit(self, uid):
        return self.units[uid]

    def at(self, cell):
        return next((u for u in self.units if u.alive and u.cell == cell), None)

    def free(self, cell):
        x, y = cell
        return 0 <= x < self.width and 0 <= y < self.height and cell not in self.blocked \
            and self.at(cell) is None


def new_battle(placements, width=15, height=9, blocked=(), first=0):
    """placements: [(UnitSpec, side, (x, y))]. Unit ids are list positions."""
    units = [Unit(i, side, spec, cell, spec.hp, spec.poise)
             for i, (spec, side, cell) in enumerate(placements)]
    b = Battle(width, height, frozenset(blocked), units)
    events = []
    _start_phase(b, first, events)
    return b


# --- geometry ---------------------------------------------------------------------------
def distance(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def _around(cell, d):
    x, y = cell
    return tuple((x + i, y + j) for j in (-1, 0, 1) for i in (-1, 0, 1) if i or j)


def _line3(cell, d):
    x, y = cell
    return tuple((x + d[0] * k, y + d[1] * k) for k in (1, 2, 3))


SHAPES = {"around": (_around, False), "line3": (_line3, True)}   # (cells, needs a direction)


def area_cells(b, shape, cell, d):
    cells, _ = SHAPES[shape]
    return tuple(c for c in cells(cell, d) if 0 <= c[0] < b.width and 0 <= c[1] < b.height)


# --- legal actions ------------------------------------------------------------------------
def _can_act(u):
    return u.alive and not u.done and not u.staggered


def in_line(b):
    """Units of the phasing side still to take their turn, most initiative first."""
    return sorted((u for u in b.units if u.side == b.side and _can_act(u)),
                  key=lambda u: (-u.spec.init, u.id))


def legal(b):
    if b.winner is not None:
        return []
    if b.active is None:
        line = in_line(b)
        u = line[0]
        out = [("activate", u.id)]
        if u.pending is None:                            # committed units must carry on (§5.3)
            out.append(("wait", u.id))
            if len(line) > 1 or b.acted:                 # the last may pass only if someone went
                out.append(("pass", u.id))
        return out
    u = b.unit(b.active)
    out = [("done",)]
    if u.pending is not None or u.spent >= u.spec.tempo:
        return out
    avail = u.spec.stamina - u.spent
    if MOVE_COST <= avail:
        out += [("move", d) for d in DIRS if b.free((u.cell[0] + d[0], u.cell[1] + d[1]))]
    for a in u.spec.actions:
        if a.work > avail:
            continue
        if a.area is None:
            out += [("attack", a.name, t.id) for t in b.units
                    if t.alive and t.side != u.side and distance(u.cell, t.cell) <= a.range]
        else:
            out += [("area", a.name, d) for d in (DIRS8 if SHAPES[a.area][1] else (None,))]
    return out


# --- step ---------------------------------------------------------------------------------
def step(b, action, check=True):
    """check=False skips the legality test, for callers that took the action from legal(b)."""
    if check and action not in legal(b):
        raise ValueError(f"illegal action {action!r}")
    b = b.clone()
    ev = []
    kind = action[0]
    if kind == "activate":
        u = b.unit(action[1])
        b.active, u.spent = u.id, 0
        if u.pending is not None:                       # carry on with the pending work first
            _work(b, u, u.pending, ev)
        _maybe_auto_end(b, u, ev)
    elif kind == "wait":
        u = b.unit(action[1])
        u.spent = 0
        _end_activation(b, u, ev)
    elif kind == "pass":
        b.unit(action[1]).done = True
        ev.append(("passed", action[1]))
        _maybe_end_phase(b, ev)
    elif kind == "done":
        _end_activation(b, b.unit(b.active), ev)
    else:
        u = b.unit(b.active)
        _start(b, u, action, ev)
        _maybe_auto_end(b, u, ev)
    return b, ev


def _start(b, u, action, ev):
    kind = action[0]
    if kind == "move":
        d = action[1]
        p = Pending("move", "move", MOVE_COST, b.seq, target=(u.cell[0] + d[0], u.cell[1] + d[1]))
    elif kind == "attack":
        a = u.spec.action(action[1])
        p = Pending("attack", a.name, a.work, b.seq, target=action[2])
    else:
        a = u.spec.action(action[1])
        p = Pending("area", a.name, a.work, b.seq, cells=area_cells(b, a.area, u.cell, action[2]))
    b.seq += 1
    ev.append(("started", u.id, p.name))
    u.pending = p
    _work(b, u, p, ev)


def _work(b, u, p, ev):
    """Spend the unit's own Tempo on its action; resolve it at once if that finishes it."""
    w = min(u.spec.tempo - u.spent, p.left)
    u.spent += w
    p = replace(p, left=p.left - w)
    if p.left == 0:
        u.pending = None
        _resolve(b, u, p, ev)
    else:
        u.pending = p
        ev.append(("pending", u.id, p.name, p.left))


def _maybe_auto_end(b, u, ev):
    if b.winner is None and b.active == u.id and (u.pending is not None or u.spent >= u.spec.tempo):
        _end_activation(b, u, ev)


def _end_activation(b, u, ev):
    """Act or Wait is over: the other side's pending work moves on by the full Tempo."""
    u.done, b.active, b.acted = True, None, True
    ev.append(("activation_end", u.id))
    t = u.spec.tempo
    finished = []
    for o in b.units:
        if o.alive and o.side != u.side and o.pending is not None:
            o.pending = replace(o.pending, left=max(0, o.pending.left - t))
            ev.append(("progressed", o.id, o.pending.name, o.pending.left))
            if o.pending.left == 0:
                finished.append(o)
    for o in sorted(finished, key=lambda o: o.pending.seq):
        if b.winner is not None:
            return
        if o.alive and o.pending is not None and o.pending.left == 0:   # not cancelled meanwhile
            p, o.pending = o.pending, None
            _resolve(b, o, p, ev)
    if b.winner is None:
        _maybe_end_phase(b, ev)


def _resolve(b, u, p, ev):
    if p.kind == "move":
        if b.free(p.target):
            u.cell = p.target
            ev.append(("moved", u.id, p.target))
        else:
            ev.append(("stopped", u.id, p.target))       # someone got there first
    elif p.kind == "attack":
        a = u.spec.action(p.name)
        t = b.unit(p.target)
        if t.alive and distance(u.cell, t.cell) <= a.range:
            _damage(b, u, t, a, ev)
        else:
            ev.append(("missed", u.id, p.name))
    else:
        a = u.spec.action(p.name)
        targets = [t for t in b.units if t.alive and t.id != u.id and t.cell in p.cells]
        if not targets:
            ev.append(("missed", u.id, p.name))
        for t in targets:                              # allies too (tempo_system.md §6.3)
            _damage(b, u, t, a, ev)


def _damage(b, src, t, a, ev):
    t.hp = max(0, t.hp - a.dmg)
    t.poise = max(0, t.poise - a.poise_dmg)
    t.hit = True
    ev.append(("hit", src.id, t.id, a.name, a.dmg, a.poise_dmg))
    if not t.alive:
        t.pending = None
        ev.append(("died", t.id))
        sides = {u.side for u in b.units if u.alive}
        if len(sides) == 1:
            b.winner = sides.pop()
            b.active = None
            ev.append(("won", b.winner))
        return
    if t.poise == 0 and not t.staggered:
        if t.pending is not None:
            ev.append(("interrupted", t.id, t.pending.name))
            t.pending = None
        ev.append(("staggered", t.id))
        if t.side == b.side and not t.done:            # its own phase: it loses this activation
            t.done, t.recover = True, True
        else:
            t.staggered = True


def _maybe_end_phase(b, ev):
    if any(u.side == b.side and _can_act(u) for u in b.units):
        return
    for _ in range(2):                                 # at most: skip one side whose units all reel
        _start_phase(b, 1 - b.side, ev)
        if any(u.side == b.side and _can_act(u) for u in b.units):
            return


def _start_phase(b, side, ev):
    b.side, b.active, b.acted = side, None, False
    b.phase += 1
    ev.append(("phase", side))
    for u in b.units:
        if u.side != side or not u.alive:
            continue
        u.done = False
        if u.staggered:                                # loses this activation, then recovers
            u.staggered, u.done, u.poise = False, True, u.spec.poise
            ev.append(("skipped", u.id))
        elif u.recover or not u.hit:
            u.poise = u.spec.poise
        u.recover = u.hit = False
