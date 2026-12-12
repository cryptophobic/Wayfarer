"""The race: what a duel is worth by arithmetic alone, with no tactics and no engine.

    python -m lab.race rogue_wolf knight_wolf                 # the forecast for a scene
    python -m lab.race --grid runs/lab/grid_names.txt             # against the players, on many scenes

Two clocks: how many turns the hero needs to finish the enemy, and the enemy the hero. Whoever
gets there first wins, and what the winner took on the way is the score, on the same scale as
every table of the lab (lab/score.py). Everything comes from the scene's own units and abilities;
there is no number here that was fitted to anything.

The battle is played on a line, turn by turn, by two players who know nothing:
- each round the one with the higher initiative goes first (a tie: the hero);
- the hero has one choice, where to stand: on any turn it may, instead of striking or walking
  up, stop at any distance it can get to (but not step away from a blade next to it), so that
  the enemy spends its own turn on the way and the first blow is the hero's. The forecast takes
  the best of that (`_choices`): it may also shoot on a walk (forward, the shot, back), and go
  round the enemy to the other side when the field behind it runs out; without the choice (`spacing=False`) it is the floor, the `brute` player;
- a unit that can strike this turn does, with the most damage it can do without a condition
  (no blow that needs the back, a stance or a cast): hand to hand if it stands next to the other
  or can walk there this turn, else from afar if in range; otherwise it walks closer;
- an enemy whose script doesn't dash walks only its move; anyone else may dash to close in;
- a unit with stances strikes a plain blow first and each next one a level stronger (it never
  blocks here, and a turn on the way that would cost a level isn't counted);
- an enemy that can break leaves when its spirit is gone, as in the game.

What this deliberately doesn't know: positions (the back, the lure), the shield, tricks, spells
that wait. For plain units (lab/data) it should be the exact answer; for the game's heroes its
distance to the exact answer is what their abilities add in that scene.
"""
import argparse
import math
from dataclasses import dataclass, replace
from multiprocessing import Pool
from statistics import mean

from lab import scenes
from lab.players import row
from lab.solve import RUNS, cached


@dataclass
class Side:
    hp: float
    hp0: float
    spirit: float
    fear: float
    move: int
    initiative: int
    melee: int                           # the best unconditional blow next to the other, per turn
    ranged: int                          # ... from afar
    reach: int                           # how far the ranged one goes
    dashes: bool
    bonus: float = 0.0                   # stances: a blow is 1 + bonus x the level strong
    levels: int = 0
    struck: int = 0                      # the blow level

    def standing(self):
        return min(self.hp, self.spirit) if self.fear else self.hp


def _side(u, hero):
    plain = [a for a in u.spec.abilities
             if a.damage and a.target == "enemy" and not a.requires and not a.delay and not a.area]
    melee = max((a.total for a in plain if a.range == 1), default=0)
    far = max((a for a in plain if a.range > 1), key=lambda a: a.total, default=None)
    return Side(u.hp, u.hp, u.spec.nerve, u.spec.fear, u.spec.move, u.spec.initiative, melee,
                far.total if far else 0, far.range if far else 0,
                hero or u.spec.script != "steady", u.spec.bonus if u.spec.stances else 0.0,
                u.spec.levels if u.spec.stances else 0)


def _blow(side, damage):
    damage = int(damage * (1 + side.bonus * side.struck))
    side.struck = min(side.levels, side.struck + 1)
    return damage


def _far(a, b, diagonal):
    """The walk from cell a to a cell next to b on an open field, in the engine's halves of a
    movement point (2 a straight step, 3 a diagonal one); 0 when they stand side by side."""
    def way(c):
        dx, dy = abs(a[0] - c[0]), abs(a[1] - c[1])
        return 3 * min(dx, dy) + 2 * abs(dx - dy) if diagonal else 2 * (dx + dy)
    return min(way((b[0] + dx, b[1] + dy)) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
               if (dx or dy) and (diagonal or not (dx and dy)))


def _turn(me, other, gap):
    """One unit's turn on the line, with no thought: the gap after it (the walk left to stand
    next to the other, as `_far`)."""
    walk = 2 * me.move
    shot = 2 * (me.reach - 1)                        # the gap its ranged blow goes over
    damage = 0
    if me.melee and gap <= walk:                     # next to it, or a walk away: strike
        gap, damage = 0, _blow(me, me.melee)
    elif me.ranged and gap <= shot:
        damage = _blow(me, me.ranged)
    elif me.ranged and gap - shot <= walk:           # a walk into range, then the shot
        gap, damage = shot, _blow(me, me.ranged)
    else:
        gap = max(0, gap - walk * (2 if me.dashes else 1))
    other.hp -= damage
    other.spirit -= damage * other.fear
    return gap


def _down(side):
    return side.hp <= 0 or (side.fear and side.spirit <= 0)


def _score(h, e, foe0):
    if _down(e):
        return 0.5 + 0.3 + 0.2 * max(0.0, h.hp) / h.hp0
    return 0.3 * (foe0 - max(0.0, e.standing())) / foe0


LANE = 5                                 # the narrowest field with room to pass a unit out of its reach
ROUND = 4                                # going round a unit two cells off: four diagonal steps
                                         # in place of four straight ones, in halves


def _choices(h, gap, back, front, lane):
    """Where the hero may stand at the end of a turn it doesn't spend as `_turn` would:
    (gap, field behind it, field behind the enemy, whether it shot on the way).
    - anywhere on its own side a walk or a dash away, as far back as the field goes;
    - on a walk it may shoot on the way: forward till in range, the shot, then back (so the walk
      there and back must fit in its move);
    - if the field has a lane to pass by the enemy out of its reach (`lane`), it may go round to
      the other side, which gives it the field behind the enemy to back into."""
    walk = 2 * h.move
    shot = 2 * (h.reach - 1) if h.ranged else -1
    out = []
    for g in range(max(2, gap - 2 * walk), gap + min(back, 2 * walk) + 1):
        near = max(0, gap - shot, gap - g)                   # how far forward it has to go
        shoots = shot >= 0 and 2 * near + g - gap <= walk
        out.append((g, back - (g - gap), front, shoots))
    if lane:
        for g in range(2, min(front, 2 * walk - gap - ROUND) + 1):
            out.append((g, front - g, back + gap, shot >= 0 and gap + g + ROUND <= walk))
    return out


def _race(h, e, gap, back, front, lane, rounds, order, foe0, spacing, r=1, i=0, seen=None):
    """(score, rounds, hero hp) from turn `i` of round `r` on. spacing: on its turn the hero may,
    instead of what `_turn` does, take any of `_choices`; the best is taken. The line has two
    ends: `back` is the field behind the hero, `front` the field behind the enemy."""
    if r > rounds:
        return _score(h, e, foe0), rounds, h.hp
    seen = {} if seen is None else seen
    key = (r, i, gap, back, front, h.hp, h.spirit, h.struck, e.hp, e.spirit, e.struck)
    if key in seen:
        return seen[key]
    me, other = order[i]
    nxt = (r, 1) if i == 0 else (r + 1, 0)
    options = [None]
    if me is h and spacing and gap:                  # stepping away from a blade costs a blow: not tried
        options += _choices(h, gap, back, front, lane)
    best = None
    for option in options:
        h2, e2 = replace(h), replace(e)
        me2, other2 = (h2, e2) if me is h else (e2, h2)
        if option is None:
            g2 = _turn(me2, other2, gap)
            back2, front2 = (back + gap - g2, front) if me is h else (back, front + gap - g2)
        else:
            g2, back2, front2, shoots = option
            if shoots:
                damage = _blow(h2, h2.ranged)
                e2.hp -= damage
                e2.spirit -= damage * e2.fear
        order2 = [(h2, e2), (e2, h2)] if order[0][0] is h else [(e2, h2), (h2, e2)]
        if _down(other2):
            out = _score(h2, e2, foe0), r, h2.hp
        else:
            out = _race(h2, e2, g2, back2, front2, lane, rounds, order2, foe0, spacing, *nxt, seen)
        if best is None or out[0] > best[0] + 1e-9:
            best = out
    seen[key] = best
    return best


def forecast(scene, spacing=True):
    """{score, win, rounds, hp} for a scene of one hero against one enemy. spacing=False: the
    hero walks up and hits like the enemy does (the `brute` player)."""
    units = scene.battle.units
    heroes, enemies = [u for u in units if u.side == 0], [u for u in units if u.side != 0]
    if len(heroes) != 1 or len(enemies) != 1:
        raise ValueError(f"{scene.name}: the race knows only duels so far")
    h, e = _side(heroes[0], True), _side(enemies[0], False)
    b = scene.battle
    corners = ((0, 0), (0, b.height - 1), (b.width - 1, 0), (b.width - 1, b.height - 1))
    gap = _far(heroes[0].pos, enemies[0].pos, b.rules.diagonal)
    back = max(0, max(_far(c, enemies[0].pos, b.rules.diagonal) for c in corners) - gap)
    front = max(0, max(_far(c, heroes[0].pos, b.rules.diagonal) for c in corners) - gap)
    lane = min(b.width, b.height) >= LANE
    order = [(h, e), (e, h)] if h.initiative >= e.initiative else [(e, h), (h, e)]
    score, rounds, hp = _race(h, e, gap, back, front, lane, scene.rounds, order, e.standing(), spacing)
    return {"score": round(score, 4), "win": score >= 0.5, "rounds": rounds, "hp": f"{max(0, int(hp))}/{int(h.hp0)}"}


# --- against the players ----------------------------------------------------------------------
def _ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    out, i = [0.0] * len(xs), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2
        i = j + 1
    return out


def rank_correlation(xs, ys):
    """Spearman: 1 when the forecast puts the scenes in the same order as the result."""
    a, b = _ranks(xs), _ranks(ys)
    ma, mb = mean(a), mean(b)
    va, vb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb) if va and vb else float("nan")


def _played(name):
    scene = scenes.load(name)
    return name, row(scene, "brute"), row(scene, "greedy")


def against(names, workers=3):
    """[(scene, floor, forecast, brute, greedy, exact)]: the two players are played now, exact
    comes from runs/lab/. floor is the forecast with no choice of distance."""
    with Pool(workers) as pool:
        played = {n: (b, g) for n, b, g in pool.map(_played, names)}
    return [(n, forecast(scenes.load(n), False), forecast(scenes.load(n)), *played[n], cached(n, wait=False))
            for n in names]


def report(rows):
    """rows: (scene, floor, forecast, brute, greedy, exact), as `against` gives them."""
    lines = []
    for what, who, f, k in (("with no choice (the floor)", "a hero with no tactics (the `brute` script: should agree)", 1, 3),
                            ("with no choice (the floor)", "the exact answer", 1, 5),
                            ("with the choice of distance", "the greedy planner (one turn of tactics)", 2, 4),
                            ("with the choice of distance", "the exact answer (should agree for plain units)", 2, 5)):
        have = [r for r in rows if r[k]]
        if not have:
            continue
        x, t = [r[f]["score"] for r in have], [r[k]["score"] for r in have]
        same = sum(r[f]["win"] == r[k]["win"] for r in have)
        errors = [a - b for a, b in zip(x, t)]
        lines += [f"## The forecast {what} against {who}", "",
                  f"- scenes: {len(have)}",
                  f"- the winner called right: {same}/{len(have)}",
                  f"- mean error of the score: {mean(abs(e) for e in errors):.3f}"
                  f" (the forecast is on average {mean(errors):+.3f} off)",
                  f"- the score exactly right: {sum(abs(e) < 1e-3 for e in errors)}/{len(have)}",
                  f"- the forecast above the result: {sum(e > 1e-3 for e in errors)}/{len(have)}",
                  f"- the scenes in the same order (rank correlation): {rank_correlation(x, t):.2f}", ""]
        worst = [r for r in sorted(have, key=lambda r: -abs(r[f]["score"] - r[k]["score"]))[:10]
                 if abs(r[f]["score"] - r[k]["score"]) > 1e-3]
        if worst:
            lines += ["The worst:", "", "| scene | forecast | result | off |", "|---|---|---|---|"]
            lines += [f"| {r[0]} | {r[f]['score']:.3f} | {r[k]['score']:.3f} | {r[f]['score'] - r[k]['score']:+.3f} |"
                      for r in worst] + [""]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("scenes", nargs="*")
    p.add_argument("--grid", help="a file of scene names, one a line: the forecast against the players")
    p.add_argument("--out", default=str(RUNS / "race_report.md"))
    p.add_argument("--workers", type=int, default=3)
    args = p.parse_args()
    for name in args.scenes:
        f = forecast(scenes.load(name))
        print(f"{name}: score {f['score']}  win {f['win']}  rounds {f['rounds']}  hp {f['hp']}")
    if args.grid:
        names = [line.strip() for line in open(args.grid, encoding="utf-8") if line.strip()]
        rows = against(names, args.workers)
        text = report(rows)
        table = ["| scene | floor | forecast | brute | greedy | exact |", "|---|---|---|---|---|---|"] + [
            f"| {n} | {fl['score']:.3f} | {f['score']:.3f} | {b['score']:.3f} | {g['score']:.3f} | {e['score'] if e else ''} |"
            for n, fl, f, b, g, e in rows]
        open(args.out, "w", encoding="utf-8").write(text + "\n## Every scene\n\n" + "\n".join(table) + "\n")
        print(text)


if __name__ == "__main__":
    main()
