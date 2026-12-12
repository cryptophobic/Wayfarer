"""Tactical skirmish core (design_notes.md §9, RULES_HISTORY.md §1-3). Pure and deterministic.

One shared queue: every round, all living units take one turn each, by Initiative (ties: side 0
first, then id). A turn has movement points, counted in halves (`b.mp`: 2 x the unit's move; a
straight step costs 2, and with `Rules.diagonal` a diagonal step costs 3, never cutting a wall's
corner) and one action: an ability or a dash (the move again). Abilities are data (tactics/data/abilities.json), each a few effects:

- damage N to the target (halved, rounded up, if the target is guarded);
- hits: how many times the damage lands (each blow halved separately by guard);
- requires "unseen": only against a target whose attention (`focus`) is on someone else;
- requires "behind": only from the cell right behind the target (see facing below); if the user
  knows the target's weak spots (`knows` lists unit kinds), also from the two rear diagonals,
  for `weak_spot` x damage (rounded down);
- once: the blow lands on each enemy once a battle (Rhen's backstab: a crit the enemy then
  watches for, `Unit.stabbed`, event `wary`); the user's other blows are not touched;
- heal N (target "ally": a friend in range or the user itself, only one who is hurt): the
  target gets N health back, never above its full; with `once` each of them once a battle
  (Eli's healing; `Unit.healed`, event `healed`; RULES_HISTORY §23);
- turns: the target turns its attention (and its face) to the user;
- guard: the user takes half damage until its next turn;
- calm N: the target loses N x its `fear` spirit (no damage); requires "seen": only on a target
  whose attention is on the user (you have to be looked at to calm someone);
- area R: every unit within R (Chebyshev) of the target's cell is struck, allies and the user
  too; delay: the ability is only cast now, on the cell where the target stands, and lands at the
  start of the user's next turn (who steps out of the area by then is safe); a blow that hurts
  the caster in between breaks the cast. `delay` N > 1 (Kael's storm 2, typhoon 3): it lands at
  the start of the user's N-th turn from now; on the turns in between the caster may walk and
  does nothing else, no dash either (`Unit.cast_left`, event `gathers`; one who holds a ready
  spell for an ally may still dash). The caster may instead tie it to an ally
  (`("use", ability, target, ally)`): then it lands at the end of that ally's first turn after
  the spell is ready (the start of the caster's next turn), so never sooner and often up to a
  round later. While it holds a spell the caster uses no ability and can't let it go; if the ally
  falls, the spell lands at once if it is ready, else at the caster's next turn as usual;
- surge S: damage + S x the battle's `power` (rounded down): the strength of the place (springs,
  living water), which a mage's spells draw on (design_notes.md §9);
- stance "defense" | "attack": for a unit with `stances` (the knight, Gart; the rules in
  game_system/tactics/rules/gart_stances.md). A battle starts with no stance. The block takes the
  defense stance: every blow that lands on the unit is halved (a friend's spell too), for as long
  as it stays there; the shield never breaks and is never mended. A blow from the defense is a
  plain one and leaves the unit with no stance. A blow with no stance is a plain one and takes
  the attack stance at level 1. In attack every blow is 1 + `bonus` x the level strong and raises
  the level by one, up to `levels`. A turn that ends in attack with no blow struck takes one
  level off (from level 1: no stance). The challenge (stance "attack") never touches the level:
  it only takes the attack stance, at level 1, from no stance or the defense, and a turn with a
  challenge loses no level. The block burns the level whole. Opportunity hits: not from the
  defense; a plain blow, which neither raises the level nor saves it;
- cooldown N (the mage's fire wave, 1; RULES_HISTORY §19): for the user's N turns after the
  ability lands it can't be used again, though anything else can. Counted from the landing, not
  the cast, so a spell tied to an ally costs its hold and the rest both; a spell that is broken
  never landed and costs no rest. (`Unit.cooling`, event `cooling`; an ability with no delay
  rests from its use);
- taunt R and exposes: every creature starts open to a challenge (`Unit.taunt_open`). A taunt
  turns the attention (and face) of every open enemy within R to the user, and that enemy is open
  no more. An ability that `exposes` (Gart's sword) opens the one it strikes again;
- rally N (morale; the challenge can carry it, off in the data for now): allies within
  `rally_range` of the user get +N Initiative for the next round's order;
- hold R (Eli's sermon, RULES_HISTORY §17): every enemy within R that hasn't heard one yet
  (`Unit.heard`) sits and listens: turned to the user, it sits out its next turn (no move, no
  blow, no opportunity hits) and goes last in the round after (`dazed`). A blow that hurts it
  gets it up. Once per enemy per battle; with `renew` (off in the data, being tried) a blow of a
  weapon opens it to a sermon again (`Ability.magic` marks spells, which don't; event `stirred`),
  but only a blow after its repentance: from the sermon to the end of the round it goes last in
  (or of the round a blow got it up) nothing does (`Unit.repents`);
- tricks (Rhen; one button on the screen, `group`): a unit has one trick at hand (`Unit.trick`),
  spent by either, back after a melee blow (`mends`). wait: only before anything is done this
  turn, the user goes to the end of this round's queue (back in its place next round). slip: a
  dash (the action, + its move) with no opportunity hits for the rest of the turn.

Numbers are in tens (a sword 24, a wolf's bite 10, a wolf 60 HP), so halves and quarter bonuses
stay whole.

Spirit (design_notes.md §15): a second gauge next to health, full at the unit's HP. It falls by
the unit's `fear` (its temperament: 0 never breaks and fights to the end, 1 as fast as health,
1.5 faster) x: damage taken; +10 for a blow from behind (`BEHIND`); its `grief` (20) when an ally
within 2 cells falls (dies or breaks); as much again when that leaves it alone against two or
more; calm. At 0 the unit
breaks: it yields and leaves the battle, beaten but alive ("yielded" instead of "died"). A side
with no one left standing loses, so a battle can be won without a kill.

Rules that are being compared live in `Rules` so balance runs can switch them:
- opportunity: stepping out of an enemy's melee reach (8 neighbours) lets it hit you once with
  its strongest plain melee ability; one reaction per unit per round, refreshed at its own turn.
- unseen "attention" (as above) or "any" (the requirement is ignored).
- behind "facing" (as above) or "any" (any adjacent cell will do).
- dash: whether dashing is allowed.

A unit attends to whomever it last used an ability on, or who turned it; the attention clears
when that unit dies. Facing (one of 8 directions) follows what a unit does on its own turn: a
step faces the way it went, an ability faces the target, and at the end of its turn it faces whom
it attends to. Between its turns it keeps looking that way, unless something turns it (a
challenge, a blow from behind); a quick opportunity hit doesn't turn it. Units with a `script` are played by tactics/script.py.

`step(b, action)` returns (new battle, events) and never mutates `b`. Actions:
("move", dir), ("dash",), ("use", ability, target_id), ("end",).
"""
import math
from dataclasses import dataclass, replace as _slow_replace  # noqa: F401


def replace(obj, **changes):
    """dataclasses.replace for our frozen dataclasses, several times faster: copy the fields and
    override some. No __post_init__ or validation runs, which none of them have."""
    new = object.__new__(obj.__class__)
    new.__dict__.update(obj.__dict__)
    new.__dict__.update(changes)
    return new


DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
DIAGONALS = {"up_left": (-1, -1), "up_right": (1, -1), "down_left": (-1, 1), "down_right": (1, 1)}
STEPS = {**DIRS, **DIAGONALS}
STRAIGHT, SLANT = 2, 3                   # what a step costs, in halves of a movement point
RING = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))   # clockwise


def facing_to(a, b):
    """The one of 8 directions closest to the line from cell a to cell b."""
    if a == b:
        return (0, 1)
    angle = math.atan2(b[1] - a[1], b[0] - a[0])            # y grows downwards
    k = round(angle / (math.pi / 4)) % 8                    # 0 = right, 2 = down
    return RING[(k + 2) % 8]


def rear(target):
    """(cell right behind, the two rear diagonal cells) of a unit, by its facing."""
    i = RING.index(target.facing)
    x, y = target.pos
    cell = lambda d: (x + d[0], y + d[1])
    return cell(RING[(i + 4) % 8]), (cell(RING[(i + 3) % 8]), cell(RING[(i + 5) % 8]))


@dataclass(frozen=True)
class Ability:
    name: str
    damage: int = 0
    hits: int = 1                        # blows per use, each `damage`
    range: int = 1                       # Chebyshev distance; 1 = melee, 8 directions
    target: str = "enemy"                # "enemy" | "self" | "cell" (any cell in range: an area)
                                         # | "ally" (a friend in range or the user itself)
    heal: int = 0                        # gives the target this much health back, up to its full
    requires: str | None = None          # "unseen" | "behind" | "seen"
    weak_spot: float = 0.0               # "behind": damage factor from the rear diagonals if known
    once: bool = False                   # lands on each enemy once a battle (`Unit.stabbed`)
    turns: bool = False
    guard: bool = False
    calm: int = 0                        # spirit taken from the target, x its fear
    fade: int = 0                        # calm: this much less for every earlier calm on the target
                                         # (never below CALM_FLOOR)
    area: int = 0                        # strikes everyone within this of the target's cell
    delay: int = 0                       # cast now, lands at the start of the user's N-th turn
                                         # from now (true = 1: the next one)
    surge: float = 0.0                   # extra damage per point of the battle's power
    stance: str | None = None            # "defense" | "attack": the user takes this stance
    taunt: int = 0                       # enemies within this of the user turn to it
    exposes: bool = False                # a blow opens the target to a challenge again
    rally: int = 0                       # allies within rally_range: + this Initiative next round
    rally_range: int = 2
    wait: bool = False                   # trick: the user gives its place, to the end of this round
    slip: bool = False                   # trick: a dash with no opportunity hits after it
    group: str | None = None             # abilities that share one button on the screen ("trick")
    hold: int = 0                        # sermon: enemies within this sit out their next turn
    cooldown: int = 0                    # the user's turns without it after it lands (or is used)
    magic: bool = False                  # a spell, not a weapon: it doesn't open anyone to a sermon
    renew: int = 0                       # hold: a weapon's blow after the repentance opens to it again

    @property
    def total(self):
        return self.damage * self.hits

    @property
    def plain_melee(self):
        return self.damage > 0 and self.range == 1 and self.target == "enemy" and not self.requires


@dataclass(frozen=True, eq=False)
class UnitSpec:
    # compared and hashed by identity: specs are shared and never change, and hashing every
    # ability on every state comparison made search several times slower
    kind: str
    hp: int
    move: int
    initiative: int
    abilities: tuple
    script: str | None = None            # None: played by a person or a planner
    knows: tuple = ()                    # unit kinds whose weak spots it knows
    fear: float = 0.0                    # how fast its spirit falls; 0 = never breaks
    stances: bool = False                # the unit has stances (defense, attack) and blow levels
    levels: int = 3                      # stances: how high the blow level goes in attack
    bonus: float = 0.25                  # stances: a blow in attack is 1 + bonus x the level strong
    grief: float = 20.0                  # spirit (x fear) lost when an ally within 2 falls, and
                                         # again when that leaves it alone against two or more
    grief_once: bool = False             # only the first ally to fall nearby shakes it
    spirit: float = 0.0                  # the spirit it starts with; 0 = as much as its HP (a big
                                         # beast has less spirit than body, so words can reach it)

    @property
    def nerve(self):
        """The spirit it starts a battle with."""
        return float(self.spirit or self.hp)

    def ability(self, name):
        return next(a for a in self.abilities if a.name == name)


@dataclass(frozen=True)
class Rules:
    opportunity: bool = True
    unseen: str = "attention"            # "attention" | "any"
    behind: str = "facing"               # "facing" | "any"
    dash: bool = True
    diagonal: bool = False               # diagonal steps (1.5 a step, no cutting a wall's corner)
    line_of_sight: bool = False          # a blocked cell between stops a shot or a spell (clear_line)


@dataclass(frozen=True)
class Unit:
    id: int
    side: int
    spec: UnitSpec
    pos: tuple
    hp: int
    focus: int | None = None             # whom this unit is attending to
    facing: tuple = (0, 1)               # one of RING
    guarded: bool = False                # half damage until its next turn
    reaction: bool = True                # opportunity attack still available this round
    spirit: float = 0.0                  # breaks (yields) at 0; starts at its HP (or `spec.spirit`)
    casting: tuple | None = None         # (ability name, cell): lands at its next turn
    cast_after: int | None = None        # ... or at the end of this ally's turn, once ready
    cast_left: int = 0                   # its turns still to begin before the spell is ready
    cast_ready: bool = False             # the caster's next turn has begun: a tied spell is ready
    stance: str | None = None            # "defense" | "attack" | None (units with stances)
    level: int = 0                       # the blow level in the attack stance, 1..spec.levels
    struck: bool = False                 # struck a blow or challenged this turn: the level holds
    trick: bool = True                   # a trick (wait, slip) at hand; back after a melee blow
    taunt_open: bool = True              # falls for a challenge; a challenge closes it, a blow
                                         # of an ability that `exposes` (the sword) opens it again
    rallied: int = 0                     # extra Initiative for the next round's order
    stabbed: bool = False                # has taken a blow that lands `once`: no second one
    healed: bool = False                 # has been healed by an ability that works `once`
    heard: int = 0                       # has heard a sermon and won't sit for another (2: until a
                                         # weapon's blow after its repentance, `renew`)
    repents: int = 0                     # 2 from the sermon, 1 in the round it goes last (or was
                                         # got up in), 0 once that round is over
    held: bool = False                   # sits and listens: its next turn is skipped
    dazed: bool = False                  # sat out a turn: last in the next round's order
    grieved: bool = False                # has seen an ally fall nearby (for grief_once)
    calmed: int = 0                      # how many times it has been calmed (for fade)
    cooling: int = 0                     # > 0: its abilities with a cooldown rest (till its turn ends)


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
    dead: tuple = ()                     # the side of every unit that died (not yielded)
    power: int = 0                       # the strength of the place, for abilities with surge
    slip: bool = False                   # the active unit has slipped this turn

    def unit(self, uid):
        return next((u for u in self.units if u.id == uid), None)

    @property
    def active(self):
        return self.unit(self.queue[0]) if self.queue and self.winner is None else None


def dist(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


BEHIND = 10                              # spirit a blow from behind takes on top of its damage
CALM_FLOOR = 10                          # a calm never fades below this


def mends(ability):
    """A melee blow: it gives the striker's trick back (RULES_HISTORY.md §14): what a hero
    spends, fighting gives back."""
    return bool(ability.damage) and ability.range == 1 and not ability.area and not ability.delay


def _mend(b, uid, ability):
    u = b.unit(uid)
    if u is not None and mends(ability) and not u.trick:
        b = _set(b, uid, trick=True)
    return b


def heeds(enemy):
    """Whether `enemy` falls for a challenge (RULES_HISTORY.md §14)."""
    return enemy.taunt_open


def stance_factor(user, ability):
    """How strong a blow of a unit with stances is: plain from the defense and with no
    stance, 1 + bonus x the level from the attack stance."""
    if not user.spec.stances or not ability.damage:
        return 1.0
    return 1.0 + user.spec.bonus * user.level if user.stance == "attack" else 1.0


def _after_blow(b, u, events):
    """The stance and the level of a unit with stances once it has struck: from the defense no
    stance, from no stance the attack at level 1, in attack one level up."""
    if u.stance == "defense":
        stance, level = None, 0
    elif u.stance is None:
        stance, level = "attack", 1
    else:
        stance, level = "attack", min(u.spec.levels, u.level + 1)
    return _stand(b, u, stance, level, events)


def _stand(b, u, stance, level, events, struck=True):
    b = _set(b, u.id, stance=stance, level=level, struck=struck)
    if stance != u.stance:
        events.append(("stance", u.id, stance))
    if level != u.level:
        events.append(("level", u.id, level))
    return b


def strength(b, ability):
    """Damage of one blow before facing and guard: the base plus the place's power."""
    return int(ability.damage + ability.surge * b.power)


def new_battle(placements, rules=Rules(), width=15, height=9, blocked=(), focus=None, power=0):
    """placements: [(spec, side, (x, y))]. focus: {unit index: target index} to start with.
    power: the strength of the place (abilities with `surge` grow with it)."""
    units = tuple(Unit(i, side, spec, tuple(pos), spec.hp, spirit=spec.nerve)
                  for i, (spec, side, pos) in enumerate(placements))
    if focus:
        units = tuple(replace(u, focus=focus.get(u.id)) for u in units)
    by_id = {u.id: u for u in units}

    def look(u):                         # at whom it attends, else at the nearest enemy
        t = by_id.get(u.focus)
        if t is None:
            enemies = [e for e in units if e.side != u.side]
            t = min(enemies, key=lambda e: (dist(u.pos, e.pos), e.id)) if enemies else None
        return replace(u, facing=facing_to(u.pos, t.pos)) if t else u
    units = tuple(look(u) for u in units)
    b = Battle(width, height, frozenset(map(tuple, blocked)), units, rules, queue=(), power=power)
    return _new_round(b, first=True)


def _order(units):
    return tuple(u.id for u in sorted(units, key=lambda u: (u.dazed, -u.spec.initiative - u.rallied,
                                                            u.side, u.id)))


def _new_round(b, first=False, events=None):
    b = replace(b, queue=_order(b.units), round=b.round if first else b.round + 1)
    if any(u.rallied or u.dazed or u.repents == 1 for u in b.units):
        # a rally or a daze lasts one round's order; the repentance ends with the round it went last in
        b = replace(b, units=tuple(
            replace(u, rallied=0, dazed=False, repents=1 if u.dazed else 0 if u.repents == 1 else u.repents)
            if u.rallied or u.dazed or u.repents == 1 else u for u in b.units))
    return _start_turn(b, events)


def _start_turn(b, events=None):
    u = b.active
    b = _set(b, u.id, guarded=False, reaction=True, struck=False)
    b = replace(b, mp=full_move(u), acted=False, slip=False)
    if u.casting and u.cast_left > 1:                    # a long spell: one more turn of gathering
        b = _set(b, u.id, cast_left=u.cast_left - 1)
        if events is not None:
            events.append(("gathers", u.id, u.casting[0], u.cast_left - 1))
    elif u.casting and u.cast_after is not None and not u.cast_ready:
        b = _set(b, u.id, cast_ready=True)               # tied to an ally: held until its turn ends
    elif u.casting:
        b = _land(b, u, [] if events is None else events)
        if b.winner is None and b.unit(u.id) is None:
            return _next_turn(b, events)
    if b.winner is None and b.unit(u.id) is not None and b.unit(u.id).held:   # sits and listens
        b = _set(b, u.id, held=False, dazed=True)
        if events is not None:
            events.append(("sat", u.id))
        return _next_turn(b, events)
    return b


def sees(unit, cell):
    """Whether cell is in front of the unit: the way it faces or either diagonal next to it (the
    mirror of its back, `rear`)."""
    if cell == unit.pos:
        return False
    i = RING.index(unit.facing)
    return facing_to(unit.pos, cell) in (RING[i], RING[(i + 1) % 8], RING[(i - 1) % 8])


def _land(b, u, events):
    """A delayed area ability lands at the start of its caster's turn, on the cell it was cast on."""
    name, cell = u.casting
    a = u.spec.ability(name)
    b = _set(b, u.id, casting=None, cast_after=None, cast_left=0, cast_ready=False, cooling=a.cooldown)
    events.append(("landed", u.id, name, cell))
    if a.cooldown:
        events.append(("cooling", u.id, name))
    for t in sorted((x for x in b.units if dist(x.pos, cell) <= a.area), key=lambda x: x.id):
        b = _strike(b, u.id, t.id, a, events, "hit")
    return b


def range_dist(b, a, c):
    """How far c is from a for an ability's range: Chebyshev, or with Rules.diagonal the steps a
    walk would cost, rounded down (every second diagonal counts twice, as at 1.5 a step), so a
    neighbour is still 1 and a square area stays a square."""
    dx, dy = abs(a[0] - c[0]), abs(a[1] - c[1])
    return max(dx, dy) + (min(dx, dy) // 2 if b.rules.diagonal else 0)


def full_move(u):
    """A turn's movement, in halves."""
    return STRAIGHT * u.spec.move


def ways(b, cell):
    """(direction, next cell, cost) of every step from cell the board allows: inside it, off the
    walls, and diagonally only with Rules.diagonal and only if neither side of the corner is a
    wall. Units in the way are the caller's business."""
    out = []
    x, y = cell
    for name, (dx, dy) in STEPS.items():
        n = (x + dx, y + dy)
        if not (0 <= n[0] < b.width and 0 <= n[1] < b.height) or n in b.blocked:
            continue
        if dx and dy:
            if not b.rules.diagonal or (x + dx, y) in b.blocked or (x, y + dy) in b.blocked:
                continue
            out.append((name, n, SLANT))
        else:
            out.append((name, n, STRAIGHT))
    return out


def _set(b, uid, **kw):
    return replace(b, units=tuple(replace(u, **kw) if u.id == uid else u for u in b.units))


def free(b, cell):
    x, y = cell
    return (0 <= x < b.width and 0 <= y < b.height and cell not in b.blocked
            and all(u.pos != cell for u in b.units))


def clear_line(b, a, c):
    """Nothing blocked between cells a and c: the line from centre to centre crosses no blocked
    cell. Grazing a blocked cell's corner is fine (the line must pass inside it, a little in from
    its edges); a and c themselves don't count."""
    (ax, ay), (cx, cy) = a, c
    lo_x, hi_x, lo_y, hi_y = min(ax, cx), max(ax, cx), min(ay, cy), max(ay, cy)
    dx, dy = cx - ax, cy - ay
    inner = 0.45                         # half a cell, less a sliver: corners don't block
    for bx, by in b.blocked:
        if not (lo_x <= bx <= hi_x and lo_y <= by <= hi_y) or (bx, by) in (a, c):
            continue
        # the segment against the square round (bx, by): slab clipping
        t0, t1 = 0.0, 1.0
        for p, d, m in ((ax, dx, bx), (ay, dy, by)):
            if d == 0:
                if abs(p - m) > inner:
                    break
                continue
            e0, e1 = (m - inner - p) / d, (m + inner - p) / d
            t0, t1 = max(t0, min(e0, e1)), min(t1, max(e0, e1))
        else:
            if t0 <= t1:
                return False
    return True


def aim(ability, unit):
    """What an action names as the target when it means this unit: its cell for a cell ability."""
    return unit.pos if ability.target == "cell" else unit.id


def can_use(b, user, ability, target):
    """target: a unit, or for a cell ability a cell (or a unit, meaning the cell it stands on)."""
    if user.casting:                     # gathering a spell, or holding one tied to an ally
        return False
    if user.cooling and ability.cooldown:    # resting after it landed
        return False
    if ability.target == "cell":
        x, y = target if isinstance(target, tuple) else target.pos
        return (0 <= x < b.width and 0 <= y < b.height and range_dist(b, user.pos, (x, y)) <= ability.range
                and (not b.rules.line_of_sight or clear_line(b, user.pos, (x, y))))
    if ability.wait or ability.slip:     # a trick: one at hand, back after a melee blow
        if target.id != user.id or not user.trick or b.acted:
            return False
        if ability.wait:                 # only before anything is done, never as the last
            return b.mp == full_move(user) and len(b.queue) > 1
        return b.rules.dash
    if ability.stance == "defense" and user.stance == "defense":
        return False                     # already raised
    if ability.hold:                     # a sermon needs someone to hear it
        return target.id == user.id and any(e.side != user.side and not e.heard
                                             and range_dist(b, e.pos, user.pos) <= ability.hold
                                             for e in b.units)
    if ability.target == "self":
        return target.id == user.id
    if ability.target == "ally":         # a friend in reach (or the user) who is hurt
        return (target.side == user.side and range_dist(b, user.pos, target.pos) <= ability.range
                and target.hp < target.spec.hp and not (ability.once and target.healed))
    if target.side == user.side or range_dist(b, user.pos, target.pos) > ability.range:
        return False
    if b.rules.line_of_sight and ability.range > 1 and not clear_line(b, user.pos, target.pos):
        return False                     # a tree or a wall between: no shot
    if ability.once and target.stabbed:  # it has had this blow once and watches for it now
        return False
    if ability.requires == "behind":
        return damage_factor(b, user, ability, target) > 0
    if ability.requires == "seen":       # the target looks at the user: the user is in front of it
        return sees(target, user.pos)
    return not (ability.requires == "unseen" and b.rules.unseen == "attention"
                and target.focus == user.id)


def damage_factor(b, user, ability, target):
    """How much of the ability's damage lands: 1, the weak-spot share from a rear diagonal, or 0
    where a blow from behind isn't possible."""
    if ability.requires != "behind":
        return 1.0
    if dist(user.pos, target.pos) != 1:
        return 0.0
    if b.rules.behind == "any":
        return 1.0
    back, diagonals = rear(target)
    if user.pos == back:
        return 1.0
    if user.pos in diagonals and target.spec.kind in user.spec.knows:
        return ability.weak_spot
    return 0.0


def targets(b, user, ability):
    """Units the ability can be used on, or for a cell ability every cell in range."""
    if ability.target == "cell":
        r, (ux, uy) = ability.range, user.pos
        return [(x, y) for x in range(ux - r, ux + r + 1) for y in range(uy - r, uy + r + 1)
                if can_use(b, user, ability, (x, y))]
    return [t for t in b.units if can_use(b, user, ability, t)]


def legal(b):
    u = b.active
    if u is None:
        return []
    out = []
    for d, n, cost in ways(b, u.pos):
        if cost <= b.mp and free(b, n):
            out.append(("move", d))
    if not b.acted:
        if b.rules.dash and (not u.casting or u.cast_ready):   # gathering a spell: only walking
            out.append(("dash",))
        allies = [x.id for x in b.units if x.side == u.side and x.id != u.id]
        for a in u.spec.abilities:
            for t in targets(b, u, a):
                t = t if a.target == "cell" else t.id
                out.append(("use", a.name, t))
                if a.delay:                          # or tied to an ally's turn
                    out += [("use", a.name, t, x) for x in allies]
    out.append(("end",))
    return out


def step(b, action, check=True):
    if check and action not in legal(b):
        raise ValueError(f"illegal action {action}")
    u = b.active
    events = []
    kind = action[0]
    if kind == "move":
        dx, dy = STEPS[action[1]]
        old, new = u.pos, (u.pos[0] + dx, u.pos[1] + dy)
        cost = SLANT if dx and dy else STRAIGHT
        b = replace(_set(b, u.id, pos=new, facing=(dx, dy)), mp=b.mp - cost)
        events.append(("moved", u.id, new))
        if b.rules.opportunity and not b.slip:
            for e in sorted(b.units, key=lambda e: e.id):
                melee = [a for a in e.spec.abilities if a.plain_melee]
                if e.spec.stances and e.stance == "defense":
                    melee = []                  # not from behind the shield
                if (e.side != u.side and e.reaction and melee and b.unit(u.id) and not e.held
                        and dist(e.pos, old) == 1 and dist(e.pos, new) > 1):
                    a = max(melee, key=lambda a: a.total)
                    b = _set(b, e.id, reaction=False)
                    b = _strike(b, e.id, u.id, a, events, "opportunity")   # plain: no level
                    b = _mend(b, e.id, a)
    elif kind == "dash":
        b = replace(b, mp=b.mp + full_move(u), acted=True)
        events.append(("dashed", u.id))
    elif kind == "use":
        a = u.spec.ability(action[1])
        if a.target == "cell":                      # a cell: nobody is aimed at, nobody turns
            return _use_on_cell(b, u, a, action, events)
        t = b.unit(action[2])
        if a.wait:                                  # to the end of the queue; the turn starts later
            events.append(("used", u.id, a.name, u.id))
            b = replace(_set(b, u.id, trick=False), queue=b.queue[1:] + (u.id,))
            return _start_turn(b, events), events
        if a.slip:                                  # a dash, and nobody hits him as he goes
            events.append(("used", u.id, a.name, u.id))
            b = replace(_set(b, u.id, trick=False), mp=b.mp + full_move(u), acted=True, slip=True)
            return b, events
        if a.target == "ally":                      # healing: nobody's attention moves
            b = replace(b, acted=True)
            events.append(("used", u.id, a.name, t.id))
            if t.id != u.id:
                b = _set(b, u.id, facing=facing_to(u.pos, t.pos))
            amount = min(a.heal, t.spec.hp - t.hp)
            b = _set(b, t.id, hp=t.hp + amount, healed=t.healed or a.once)
            events.append(("healed", u.id, t.id, amount))
            return b, events
        factor = damage_factor(b, u, a, t) * stance_factor(u, a)
        b = replace(b, acted=True)
        events.append(("used", u.id, a.name, t.id))
        if t.id != u.id:
            b = _set(b, u.id, focus=t.id, facing=facing_to(u.pos, t.pos))
        if a.guard:
            b = _set(b, u.id, guarded=True)
            events.append(("guarded", u.id))
        if a.stance == "defense":                # the block burns the level
            b = _stand(b, u, "defense", 0, events, struck=False)
        elif a.stance == "attack":               # the challenge: the level as it was
            b = _stand(b, u, "attack", u.level if u.stance == "attack" else 1, events)
        elif u.spec.stances and a.damage:
            b = _after_blow(b, u, events)
        if a.cooldown and not a.delay:           # this turn's end takes one off
            b = _set(b, u.id, cooling=a.cooldown + 1)
            events.append(("cooling", u.id, a.name))
        if t.side != u.side:
            b = _mend(b, u.id, a)
        if a.taunt:
            for e in sorted(b.units, key=lambda e: e.id):
                if e.side != u.side and dist(e.pos, u.pos) <= a.taunt:
                    if not heeds(e):
                        events.append(("unmoved", e.id, u.id))
                        continue
                    b = _set(b, e.id, focus=u.id, facing=facing_to(e.pos, u.pos), taunt_open=False)
                    events.append(("turned", e.id, u.id))
        if a.hold:
            for e in sorted(b.units, key=lambda e: e.id):
                if e.side != u.side and range_dist(b, e.pos, u.pos) <= a.hold and not e.heard:
                    b = _set(b, e.id, held=True, heard=2 if a.renew else 1, repents=2, focus=u.id,
                             facing=facing_to(e.pos, u.pos))
                    events.append(("held", e.id, u.id))
        if a.rally:
            for x in sorted(b.units, key=lambda x: x.id):
                if x.side == u.side and x.id != u.id and dist(x.pos, u.pos) <= a.rally_range:
                    b = _set(b, x.id, rallied=max(x.rallied, a.rally))
                    events.append(("rallied", x.id, u.id, a.rally))
        if a.delay:
            after = action[3] if len(action) > 3 else None
            b = _set(b, u.id, casting=(a.name, t.pos), cast_after=after, cast_left=int(a.delay), cast_ready=False)
            events.append(("cast", u.id, a.name, t.pos) + ((after,) if after is not None else ()))
        elif a.area:
            for x in sorted((x for x in b.units if dist(x.pos, t.pos) <= a.area), key=lambda x: x.id):
                b = _strike(b, u.id, x.id, a, events, "hit")
        elif a.damage:
            b = _strike(b, u.id, t.id, a, events, "hit", factor)
            if a.once and b.unit(t.id) and b.winner is None:
                b = _set(b, t.id, stabbed=True)
                events.append(("wary", t.id))
        if a.calm and b.unit(t.id) and b.winner is None:
            n = b.unit(t.id).calmed
            amount = max(CALM_FLOOR, a.calm - a.fade * n) if a.fade else a.calm
            b = _set(b, t.id, calmed=n + 1)
            events.append(("calmed", u.id, t.id))
            b = _shake(b, t.id, amount, events)
        if a.turns and b.unit(t.id) and b.winner is None:
            b = _set(b, t.id, focus=u.id, facing=facing_to(t.pos, u.pos))
            events.append(("turned", t.id, u.id))
    elif kind == "end":
        t = b.unit(u.focus) if u.focus is not None else None
        if t is not None:
            b = _set(b, u.id, facing=facing_to(u.pos, t.pos))
        if u.cooling:
            b = _set(b, u.id, cooling=u.cooling - 1)
        if u.stance == "attack" and not u.struck:   # a turn with no blow: one level off
            b = _stand(b, u, "attack" if u.level > 1 else None, max(0, u.level - 1), events, struck=False)
        events.append(("ended", u.id))
    if b.winner is None and (kind == "end" or b.unit(u.id) is None):
        b = _next_turn(b, events)
    return b, events


def _use_on_cell(b, u, a, action, events):
    cell = action[2]
    b = replace(b, acted=True)
    events.append(("used", u.id, a.name, cell))
    if cell != u.pos:
        b = _set(b, u.id, facing=facing_to(u.pos, cell))
    if a.delay:
        after = action[3] if len(action) > 3 else None
        b = _set(b, u.id, casting=(a.name, cell), cast_after=after, cast_left=int(a.delay), cast_ready=False)
        events.append(("cast", u.id, a.name, cell) + ((after,) if after is not None else ()))
    else:
        for x in sorted((x for x in b.units if dist(x.pos, cell) <= a.area), key=lambda x: x.id):
            b = _strike(b, u.id, x.id, a, events, "hit")
    if b.winner is None and b.unit(u.id) is None:
        b = _next_turn(b, events)
    return b, events


def _strike(b, attacker_id, target_id, ability, events, how, factor=1.0):
    """All the blows of one use, while the target still stands."""
    t = b.unit(target_id)
    if t is not None and ability.exposes and not t.taunt_open:   # the sword: open to a challenge
        b = _set(b, target_id, taunt_open=True)
    for _ in range(ability.hits):
        t = b.unit(target_id)
        if t is None or b.winner is not None:
            break
        b = _hit(b, attacker_id, t, ability, events, how, factor)
    return b


def _hit(b, attacker_id, target, ability, events, how, factor=1.0):
    dmg = int(strength(b, ability) * factor)
    if target.guarded:
        dmg -= dmg // 2
    if target.stance == "defense" and dmg > 1:      # behind the shield: half
        soaked = dmg // 2
        dmg -= soaked
        events.append(("blocked", target.id, soaked))
    hp = target.hp - dmg
    events.append((how, attacker_id, ability.name, target.id, dmg))
    if hp > 0:
        b = _set(b, target.id, hp=hp)
        if target.held and dmg > 0:                  # a blow gets a listener up
            b = _set(b, target.id, held=False, repents=1)
            events.append(("woke", target.id))
        elif target.heard == 2 and not target.repents and dmg > 0 and not ability.magic:
            b = _set(b, target.id, heard=0)          # a weapon's blow after the repentance
            events.append(("stirred", target.id))
        if target.casting and dmg > 0:
            b = _set(b, target.id, casting=None, cast_after=None, cast_left=0, cast_ready=False)
            events.append(("interrupted", target.id))
        return _shake(b, target.id, dmg + BEHIND * (ability.requires == "behind"), events)
    return _remove(b, target, "died", events)


def _shake(b, uid, amount, events):
    """The unit loses amount x its fear of spirit; at 0 it breaks and yields."""
    u = b.unit(uid)
    if u is None or not u.spec.fear or b.winner is not None:
        return b
    spirit = u.spirit - amount * u.spec.fear
    if spirit > 0:
        return _set(b, uid, spirit=spirit)
    return _remove(b, replace(u, spirit=0.0), "yielded", events)


def _remove(b, gone, why, events):
    """A unit leaves the battle (dies or yields); its allies nearby are shaken."""
    b = replace(b, units=tuple(replace(x, focus=None) if x.focus == gone.id else x
                               for x in b.units if x.id != gone.id))
    events.append((why, gone.id))
    if why == "died":
        b = replace(b, dead=b.dead + (gone.side,))
    if gone.id != b.queue[0]:
        b = replace(b, queue=tuple(i for i in b.queue if i != gone.id))
    sides = {x.side for x in b.units}
    if len(sides) == 1:
        return replace(b, winner=sides.pop())
    allies = [x for x in b.units if x.side == gone.side]
    foes = len(b.units) - len(allies)
    for x in allies:
        near, alone = dist(x.pos, gone.pos) <= 2, len(allies) == 1 and foes >= 2
        if near and x.spec.grief_once and x.grieved:       # it has mourned one already
            near = False
        elif near:
            b = _set(b, x.id, grieved=True)
        loss = x.spec.grief * (near + alone)
        if loss and x.spec.fear and b.winner is None:      # said aloud, so the log explains a rout
            events.append(("shaken", x.id, gone.id, loss * x.spec.fear, "alone" if alone and not near
                           else "near" if not alone else "both"))
        if loss:
            b = _shake(b, x.id, loss, events)
    for c in sorted(b.units, key=lambda c: c.id):          # a spell tied to the one who is gone
        c = b.unit(c.id)
        if c is None or b.winner is not None or not c.casting or c.cast_after != gone.id:
            continue
        b = _land(b, c, events) if c.cast_ready else _set(b, c.id, cast_after=None)
    return b


def _next_turn(b, events=None):
    done = b.queue[0]                                       # spells tied to this turn land now
    for c in sorted(b.units, key=lambda c: c.id):
        c = b.unit(c.id)
        if c is not None and b.winner is None and c.casting and c.cast_ready and c.cast_after == done:
            b = _land(b, c, [] if events is None else events)
    if b.winner is not None:
        return b
    queue = tuple(i for i in b.queue[1:] if b.unit(i))
    b = replace(b, queue=queue)
    return _start_turn(b, events) if queue else _new_round(b, events=events)
