"""The author's tactic for a hero: how its maker means it to be played, as a list of wishes.

Not a search for the best line (lab/solve.py) and not the same rules for everyone (lab/drill.py):
each hero kind has its own order of wishes, and on its turn the hero takes, of all its whole
turns, the one that serves the first wish best, ties broken by the next, and so on. Only this
turn and the enemies' replies to it are looked at (till the hero moves again; a partner in
between is taken to stand still). If the tactic wins, the battle can be won the
way its author meant; if it loses, that proves nothing (the exact search is for that).

rogue (Rhen): keep away and bite. In order: don't fall; take no blow in reply; do as much harm
as this turn allows (so the bow from afar, and a backstab or the dagger whenever no blow comes
back for it: the enemy has had its turn this round, or the blow fells it); leave room to walk
away next turn with the action still in hand. With a partner standing the second and the third
swap: harm first, for while Rhen keeps himself whole the blows fall on the partner; and an enemy's
back within a walk next turn counts as the backstab's harm already (a shot now is worth less
than the backstab it costs).

knight (Gart): walk up and strike, never run. In order: do as much harm as this turn allows; have
the highest blow level after it (so the challenge on a turn when nothing can be struck, and no
step away from an enemy); if nothing was struck, take no blow in reply (let the enemy spend its
turn on the way); be near the enemy. The block is never asked for.

mage (Kael): find the moment for the wave. In order: don't fall; do as much harm as shows by
his next turn (a thunderstorm cast now on the cell the enemies will walk onto has landed by
then, and a wave that would catch him too counts against itself; the longer waves land later
than he looks, so alone he doesn't cast them); take no blow (one breaks a cast as well); leave
room to walk away.

monk (Eli): never alone, never strikes; he holds, calms and heals. In order: let no hero fall;
the best balance by his next turn of what the enemies have lost to stand on (a calm takes
spirit) and what the heroes have lost in health (a sermon that seats the enemies, a heal, his
own guard all show here); stand near the enemies, for his word reaches only those who look at
him.

A hero with no tactic written yet walks up and hits (the game's `brute` script).
"""
from lab.engine import advance, core, script, step
from lab.race import _far
from lab.drill import _reach, _step
from lab.solve import _asks, canon, turns


def _state(b, side=0):
    """The heroes' health, what the enemies have left to stand on (health, or spirit if that
    is less and can break), the heroes standing."""
    mine = [u for u in b.units if u.side == side]
    return (sum(u.hp for u in mine),
            sum(min(u.hp, u.spirit) if u.spec.fear else u.hp for u in b.units if u.side != side), len(mine))


def _room(b, me):
    """How many cells the hero can walk to on its next turn (no dash: the action is kept for a
    blow) where no enemy can walk up and strike; none with an enemy next to it, for leaving costs
    a blow. An open field's count, rocks not looked at. Then how far the nearest enemy is."""
    u = b.unit(me)
    if u is None:
        return 0, 0
    span = u.spec.move
    enemies = [e for e in b.units if e.side != u.side]
    if not enemies:
        return 0, 0
    near = min(_far(e.pos, u.pos, b.rules.diagonal) for e in enemies)
    if near == 0:
        return 0, 0
    n = 0
    for x in range(max(0, u.pos[0] - span), min(b.width, u.pos[0] + span + 1)):
        for y in range(max(0, u.pos[1] - span), min(b.height, u.pos[1] + span + 1)):
            c = (x, y)
            if (c not in b.blocked and _step(u.pos, c, b.rules.diagonal) <= 2 * span
                    and all(_far(e.pos, c, b.rules.diagonal) > 2 * e.spec.move for e in enemies)):
                n += 1
    return n, near


def _backs(b, me):
    """What the hero's blow `from behind` would do next turn: its damage if the hero can walk
    then to the cell right behind an enemy it would still land on (the action kept for the
    blow), else 0."""
    u = b.unit(me)
    blow = max((a.total for a in u.spec.abilities if a.requires == "behind"), default=0) if u else 0
    if not blow:
        return 0
    cost, _ = _reach(b, u, 2 * u.spec.move)
    return blow if any(not e.stabbed and core.rear(e)[0] in cost for e in b.units if e.side != u.side) else 0


def rogue(before, after, reply, me):
    foes, foes2 = _state(before)[1], _state(reply)[1]
    u = reply.unit(me)
    taken = before.unit(me).hp - (u.hp if u else 0)
    if any(f.side == 0 and f.id != me for f in before.units):    # with a partner: harm first
        return (reply.winner == 0, u is not None, foes - foes2 + _backs(reply, me), -taken, _room(reply, me))
    return (reply.winner == 0, u is not None, -taken, foes - foes2, _room(reply, me))


def knight(before, after, reply, me):
    foes, foes2 = _state(before)[1], _state(reply)[1]
    u = reply.unit(me)
    if u is None:
        return (reply.winner == 0, foes - foes2, 0, 0, 0)
    idle = foes == foes2
    near = min((_far(e.pos, u.pos, reply.rules.diagonal) for e in reply.units if e.side != u.side), default=0)
    return (reply.winner == 0, foes - foes2, u.level, -(before.unit(me).hp - u.hp) if idle else 0, -near)


def _reply(b, me):
    """The position when the hero is to move again (or has fallen, or the battle is over): the
    enemies' answers played, a partner whose turn comes in between standing still, for what it
    will do isn't known."""
    b = advance(b, side=0)
    for _ in range(4 * len(b.units)):
        if b.winner is not None or b.unit(me) is None or b.active.id == me:
            break
        b, _ev = step(b, ("end",), check=False)
        b = advance(b, side=0)
    return b


def mage(before, after, reply, me):
    foes, foes2 = _state(before)[1], _state(reply)[1]
    u = reply.unit(me)
    taken = before.unit(me).hp - (u.hp if u else 0)
    return (reply.winner == 0, u is not None, foes - foes2, -taken, _room(reply, me))


def monk(before, after, reply, me):
    hp, foes, heads = _state(before)
    hp2, foes2, heads2 = _state(reply)
    u = reply.unit(me)
    near = min((_far(e.pos, u.pos, reply.rules.diagonal) for e in reply.units if e.side != 0), default=0) if u else 0
    return (reply.winner == 0, heads2 - heads, (foes - foes2) - (hp - hp2), -near)


WISHES = {"rogue": rogue, "knight": knight, "mage": mage, "monk": monk}


class Author:
    side = 0

    def observe(self, b, action):
        pass

    def choose(self, b):
        wish = WISHES.get(b.active.spec.kind)
        if wish is None:                                 # no tactic written for it yet: walk up and hit
            return [script.SCRIPTS["brute"](b)]
        asks, seen, best = _asks(b), set(), None
        for path, n in turns(b):
            k = canon(n, asks)
            if k in seen:
                continue
            seen.add(k)
            key = wish(b, n, _reply(n, b.active.id), b.active.id)
            if best is None or key > best[0]:
                best = (key, path)
        return list(best[1])
