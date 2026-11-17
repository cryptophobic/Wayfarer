"""Tactical skirmish core (design_notes.md §9, RULES_HISTORY.md §1-3). Pure and deterministic.

One shared queue: every round, all living units take one turn each, by Initiative (ties: side 0
first, then id). A turn has movement points (1 per orthogonal step) and one action: an attack, a
dash (the move again), or the knight's guard (defend, or challenge). Rules that are being
compared live in `Rules` so balance runs can switch them:

- opportunity: stepping out of an enemy's melee reach (8 neighbours) lets it hit you once; one
  such reaction per unit per round, refreshed at its own turn.
- backstab "attention": only against a target whose attention (`focus`) is on someone else;
  "any": always. A backstab turns the target's attention to the attacker.
- guard "challenge": the target (within `challenge_range`) turns to the knight and the knight
  takes half damage until its next turn; "defend": half damage only.

`step(b, action)` returns (new battle, events) and never mutates `b`. Actions:
("move", dir), ("dash",), ("attack", name, target_id), ("defend",), ("challenge", target_id),
("end",).
"""
from dataclasses import dataclass, replace

DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


@dataclass(frozen=True)
class Attack:
    name: str
    damage: int
    range: int = 1                       # Chebyshev distance; 1 = melee, 8 directions
    backstab: bool = False


@dataclass(frozen=True)
class UnitSpec:
    kind: str
    hp: int
    move: int
    initiative: int
    attacks: tuple
    guard: bool = False                  # has the knight's defend/challenge action


@dataclass(frozen=True)
class Rules:
    opportunity: bool = True
    backstab: str = "attention"          # "attention" | "any"
    guard: str = "challenge"             # "challenge" | "defend"
    challenge_range: int = 3
    dash: bool = True


@dataclass(frozen=True)
class Unit:
    id: int
    side: int
    spec: UnitSpec
    pos: tuple
    hp: int
    focus: int | None = None             # whom this unit is attending to
    guarded: bool = False                # half damage until its next turn
    reaction: bool = True                # opportunity attack still available this round


@dataclass(frozen=True)
class Battle:
    width: int
    height: int
    blocked: frozenset
    units: tuple
    rules: Rules
    queue: tuple                         # ids still to act this round; queue[0] is acting
    round: int = 1
    mp: int = 0
    acted: bool = False
    winner: int | None = None

    def unit(self, uid):
        return next((u for u in self.units if u.id == uid), None)

    @property
    def active(self):
        return self.unit(self.queue[0]) if self.queue and self.winner is None else None


def dist(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def new_battle(placements, rules=Rules(), width=15, height=9, blocked=(), focus=None):
    """placements: [(spec, side, (x, y))]. focus: {unit index: target index} to start with."""
    units = tuple(Unit(i, side, spec, pos, spec.hp) for i, (spec, side, pos) in enumerate(placements))
    if focus:
        units = tuple(replace(u, focus=focus.get(u.id)) for u in units)
    b = Battle(width, height, frozenset(blocked), units, rules, queue=())
    return _new_round(b, first=True)


def _order(units):
    return tuple(u.id for u in sorted(units, key=lambda u: (-u.spec.initiative, u.side, u.id)))


def _new_round(b, first=False):
    b = replace(b, queue=_order(b.units), round=b.round if first else b.round + 1)
    return _start_turn(b)


def _start_turn(b):
    u = b.active
    b = _set(b, u.id, guarded=False, reaction=True)
    return replace(b, mp=u.spec.move, acted=False)


def _set(b, uid, **kw):
    return replace(b, units=tuple(replace(u, **kw) if u.id == uid else u for u in b.units))


def free(b, cell):
    x, y = cell
    return (0 <= x < b.width and 0 <= y < b.height and cell not in b.blocked
            and all(u.pos != cell for u in b.units))


def can_backstab(b, attacker, target):
    return b.rules.backstab == "any" or target.focus != attacker.id


def targets(b, u, attack):
    return [t for t in b.units if t.side != u.side and dist(u.pos, t.pos) <= attack.range
            and (not attack.backstab or can_backstab(b, u, t))]


def legal(b):
    u = b.active
    if u is None:
        return []
    out = []
    if b.mp > 0:
        for d, (dx, dy) in DIRS.items():
            if free(b, (u.pos[0] + dx, u.pos[1] + dy)):
                out.append(("move", d))
    if not b.acted:
        if b.rules.dash:
            out.append(("dash",))
        for a in u.spec.attacks:
            out += [("attack", a.name, t.id) for t in targets(b, u, a)]
        if u.spec.guard:
            if b.rules.guard == "defend":
                out.append(("defend",))
            else:
                out += [("challenge", t.id) for t in b.units
                        if t.side != u.side and dist(u.pos, t.pos) <= b.rules.challenge_range]
    out.append(("end",))
    return out


def step(b, action, check=True):
    if check and action not in legal(b):
        raise ValueError(f"illegal action {action}")
    u = b.active
    events = []
    kind = action[0]
    if kind == "move":
        dx, dy = DIRS[action[1]]
        new = (u.pos[0] + dx, u.pos[1] + dy)
        b = replace(_set(b, u.id, pos=new), mp=b.mp - 1)
        events.append(("moved", u.id, new))
        if b.rules.opportunity:
            for e in sorted(b.units, key=lambda e: e.id):
                melee = [a for a in e.spec.attacks if a.range == 1 and not a.backstab]
                if (e.side != u.side and e.reaction and melee and b.unit(u.id)
                        and dist(e.pos, u.pos) == 1 and dist(e.pos, new) > 1):
                    a = max(melee, key=lambda a: a.damage)
                    b = _set(b, e.id, reaction=False)
                    b = _hit(b, e, b.unit(u.id), a, events, "opportunity")
    elif kind == "dash":
        b = replace(b, mp=b.mp + u.spec.move, acted=True)
        events.append(("dashed", u.id))
    elif kind == "attack":
        a = next(a for a in u.spec.attacks if a.name == action[1])
        t = b.unit(action[2])
        b = replace(_set(b, u.id, focus=t.id), acted=True)
        b = _hit(b, b.unit(u.id), t, a, events, "hit")
        if a.backstab and b.unit(t.id):
            b = _set(b, t.id, focus=u.id)
            events.append(("turned", t.id, u.id))
    elif kind == "defend":
        b = replace(_set(b, u.id, guarded=True), acted=True)
        events.append(("defended", u.id))
    elif kind == "challenge":
        b = replace(_set(_set(b, u.id, guarded=True), action[1], focus=u.id), acted=True)
        events.append(("challenged", u.id, action[1]))
    elif kind == "end":
        events.append(("ended", u.id))
    if b.winner is None and (kind == "end" or b.unit(u.id) is None):
        b = _next_turn(b)
    return b, events


def _hit(b, attacker, target, attack, events, how):
    dmg = attack.damage
    if target.guarded:
        dmg -= dmg // 2
    hp = target.hp - dmg
    events.append((how, attacker.id, attack.name, target.id, dmg))
    if hp > 0:
        return _set(b, target.id, hp=hp)
    b = replace(b, units=tuple(replace(x, focus=None) if x.focus == target.id else x
                               for x in b.units if x.id != target.id))
    events.append(("died", target.id))
    if target.id != b.queue[0]:
        b = replace(b, queue=tuple(i for i in b.queue if i != target.id))
    sides = {x.side for x in b.units}
    if len(sides) == 1:
        b = replace(b, winner=sides.pop())
    return b


def _next_turn(b):
    queue = tuple(i for i in b.queue[1:] if b.unit(i))
    b = replace(b, queue=queue)
    return _start_turn(b) if queue else _new_round(b)
