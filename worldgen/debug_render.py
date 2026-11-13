"""Debug picture of a world: regions by biome, doors, puzzles, items, people, walkthrough."""
import pygame

from .regions import WALL
from .rules import STATIONS
from .verify import solve

CELL = 8          # px per cell (a cell is 2x2 game tiles)
PANEL_W = 430

BIOME_COLORS = {
    "village": (228, 196, 148), "meadow": (128, 208, 16), "forest": (0, 128, 0),
    "swamp": (96, 120, 40), "lake": (64, 140, 236), "hills": (172, 124, 0),
    "ruins": (140, 140, 140), "tower": (152, 120, 248),
}
WALL_C, BG = (24, 24, 24), (0, 0, 0)
WHITE, RED, YELLOW, PINK, CYAN = (252, 252, 252), (216, 40, 0), (248, 184, 0), (248, 120, 248), (0, 232, 216)


def walkthrough(world, sol):
    names, edges = world.names, {e.id: e for e in world.edges}
    lines, last = [], None
    for ev in sol.events:
        rnd, kind = ev[0], ev[1]
        if rnd != last:
            lines.append(("head", f"Round {rnd + 1}"))
            last = rnd
        if kind == "get":
            lines.append(("get", f"get {ev[2]}  ({names[ev[3]]})"))
        elif kind == "craft":
            r = ev[3]
            where = f" at {'water' if r.station == 'water' else r.station}" if r.station else ""
            lines.append(("craft", f"make {ev[2]} from {' + '.join(r.ingredients)}{where}"))
        else:
            e = edges[ev[2]]
            lines.append(("open", f"{' / '.join(ev[3])} -> {e.obstacle.name}"))
            lines.append(("open2", f"    {names[e.a]} | {names[e.b]}"))
    return lines


def render(world, font, small):
    w, h = world.width, world.height
    sol = solve(world)
    surf = pygame.Surface((w * CELL + PANEL_W, max(h * CELL, 560)))
    surf.fill(BG)

    for i, o in enumerate(world.owner):
        x, y = i % w * CELL, i // w * CELL
        color = WALL_C if o == WALL else BIOME_COLORS[world.biomes[o]]
        surf.fill(color, (x, y, CELL, CELL))

    def cxy(cell):
        return cell % w * CELL + CELL // 2, cell // w * CELL + CELL // 2

    # critical path through door centres
    pts = [tuple(c * CELL for c in world.centroid(world.start))]
    edges = {e.id: e for e in world.edges}
    pts += [cxy(edges[i].door) for i in world.critical_path]
    pts.append(tuple(c * CELL for c in world.centroid(world.finish)))
    pygame.draw.lines(surf, WHITE, False, pts, 1)

    open_order = {ev[2]: k + 1 for k, ev in enumerate(e for e in sol.events if e[1] == "open")}
    for e in world.edges:
        if e.door is None:
            continue
        x, y = e.door % w * CELL, e.door // w * CELL
        if e.obstacle:
            surf.fill(RED, (x - 1, y - 1, CELL + 2, CELL + 2))
            _label(surf, small, str(open_order.get(e.id, "?")), (x + 1, y - 1), WHITE)
        elif e.kind == "shortcut":
            surf.fill(YELLOW, (x, y, CELL, CELL))
            ox, oy = (c * CELL for c in world.centroid(e.opens_from))
            pygame.draw.line(surf, YELLOW, cxy(e.door), (ox, oy), 1)
        else:
            surf.fill(WHITE, (x + 1, y + 1, CELL - 2, CELL - 2))

    for r in range(len(world.regions)):
        cx, cy = world.centroid(r)
        _label(surf, small, world.names[r], (cx * CELL - small.size(world.names[r])[0] // 2, cy * CELL + 6),
               (20, 20, 20), shadow=None)
        if any(world.biomes[r] in b for b in STATIONS.values()):
            pass

    for name, (region, cell) in world.items.items():
        x, y = cxy(cell)
        surf.fill(WHITE, (x - 3, y - 3, 6, 6))
        surf.fill(BG, (x - 2, y - 2, 4, 4))
        _label(surf, small, name, (x + 5, y - 7), WHITE)
    for npc in world.npcs:
        x, y = cxy(npc.cell)
        pygame.draw.circle(surf, PINK, (x, y), 4)
        pygame.draw.circle(surf, BG, (x, y), 4, 1)
    for r, mark, col in ((world.start, "S", (0, 168, 0)), (world.finish, "F", RED)):
        cx, cy = (c * CELL for c in world.centroid(r))
        pygame.draw.circle(surf, col, (cx, cy), 9)
        pygame.draw.circle(surf, WHITE, (cx, cy), 9, 2)
        _label(surf, font, mark, (cx - font.size(mark)[0] // 2, cy - font.get_height() // 2), WHITE, shadow=None)

    # side panel
    px, py = w * CELL + 14, 10
    n_short = sum(e.kind == "shortcut" for e in world.edges)
    status = "SOLVABLE" if sol.solvable else "NOT SOLVABLE"
    for text, col in ((f"seed {world.seed}   {status}", WHITE if sol.solvable else RED),
                      (f"{len(world.regions)} regions, {n_short} shortcuts, "
                       f"{len(world.lock_order)} puzzles, {sol.rounds} rounds", CYAN),
                      ("red = puzzle (opening order), yellow = shortcut", (150, 150, 150)),
                      ("white squares = items, pink = people with hints", (150, 150, 150))):
        _label(surf, small, text, (px, py), col)
        py += 16
    py += 6
    colors = {"head": YELLOW, "get": WHITE, "craft": CYAN, "open": (255, 120, 90), "open2": (160, 160, 160)}
    for kind, text in walkthrough(world, sol):
        if py > surf.get_height() - 16:
            _label(surf, small, "...", (px, py), WHITE)
            break
        if kind == "head":
            py += 4
        _label(surf, small, text, (px, py), colors[kind])
        py += 15
    return surf


def _label(surf, font, text, pos, color, shadow=(0, 0, 0)):
    if shadow:
        surf.blit(font.render(text, True, shadow), (pos[0] + 1, pos[1] + 1))
    surf.blit(font.render(text, True, color), pos)
