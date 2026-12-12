"""The race for squads: what a battle of several against several is worth with no tactics.

    python -m lab.team small_ww small_wa small_aa

The duel's race (lab/race.py) with more units and one new question: who hits whom.
- every unit has its own gap to every unit of the other side (the walk left to stand next to it);
- a unit goes for the nearest one standing (a tie: the first listed), as the `brute` script does,
  and keeps to it while it stands; it strikes if it can get there this turn, else walks closer;
- walking up to one unit brings it as much closer to that unit's neighbours as they stand apart.

This is the floor: the squad played by the `brute` script. What the exact answer adds to it in a
squad (lab/grid.py) is the next thing to explain: the exact lines strike one enemy together and
let one hero take the blows.
"""
import argparse

from lab import scenes
from lab.race import _blow, _down, _far, _side


def forecast(scene):
    """{score, win, rounds, standing, hp} for the squad with no tactics."""
    b = scene.battle
    units = sorted(b.units, key=lambda u: (-u.spec.initiative, u.side, u.id))
    side = {u.id: _side(u, u.side == 0) for u in units}
    pos = {u.id: u.pos for u in units}
    foes = {u.id: [v.id for v in b.units if v.side != u.side] for u in units}
    gap = {(u.id, v): _far(u.pos, pos[v], b.rules.diagonal) for u in units for v in foes[u.id]}
    aim = {}
    heroes, enemies = [u.id for u in b.units if u.side == 0], [u.id for u in b.units if u.side != 0]
    foe0 = sum(side[i].standing() for i in enemies)
    up = lambda ids: [i for i in ids if not _down(side[i])]
    rounds = scene.rounds
    for r in range(1, scene.rounds + 1):
        for u in units:
            me = side[u.id]
            if _down(me):
                continue
            there = up(foes[u.id])
            if aim.get(u.id) not in there:
                aim[u.id] = min(there, key=lambda v: gap[u.id, v])
            t = aim[u.id]
            g, walk, shot = gap[u.id, t], 2 * me.move, 2 * (me.reach - 1)
            damage = 0
            if me.melee and g <= walk:
                new, damage = 0, _blow(me, me.melee)
            elif me.ranged and g <= shot:
                new, damage = g, _blow(me, me.ranged)
            elif me.ranged and g - shot <= walk:
                new, damage = shot, _blow(me, me.ranged)
            else:
                new = max(0, g - walk * (2 if me.dashes else 1))
            for v in foes[u.id]:                     # as much closer to the rest as to its aim
                gap[u.id, v] = new if v == t else max(0, gap[u.id, v] - (g - new))
                gap[v, u.id] = gap[u.id, v]
            side[t].hp -= damage
            side[t].spirit -= damage * side[t].fear
            if not up(heroes) or not up(enemies):
                rounds = r
                break
        else:
            continue
        break
    alive = up(heroes)
    hp, hp0 = sum(max(0, side[i].hp) for i in alive), sum(side[i].hp0 for i in heroes)
    if not up(enemies):
        score = 0.5 + 0.3 * len(alive) / len(heroes) + 0.2 * hp / hp0
    else:
        score = 0.3 * (foe0 - sum(max(0.0, side[i].standing()) for i in up(enemies))) / foe0
    return {"score": round(score, 4), "win": not up(enemies), "rounds": rounds,
            "standing": f"{len(alive)}/{len(heroes)}", "hp": f"{int(hp)}/{int(hp0)}"}


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("scenes", nargs="+")
    for name in p.parse_args().scenes:
        f = forecast(scenes.load(name))
        print(f"{name}: score {f['score']}  win {f['win']}  rounds {f['rounds']}  standing {f['standing']}  hp {f['hp']}")


if __name__ == "__main__":
    main()
