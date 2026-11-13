"""Scrollable tile-map viewer.
  arrows / WASD: scroll (Shift = fast)    mouse drag: scroll    M: whole-map overview
  Tab: labels on/off    N: new world    [ / ]: previous / next seed    S: save PNG    P: print hints
Usage: .venv/bin/python tools/explore.py [seed]       (headless full map: --png out.png)"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if "--png" in sys.argv:
    os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from game.tileart import TILE, make_tiles, render_map  # noqa: E402
from worldgen import generate  # noqa: E402

SCREEN = (1024, 720)
SPEED = 360          # px per second
WHITE, RED, YELLOW, PINK, BLACK = (252, 252, 252), (216, 40, 0), (248, 184, 0), (248, 120, 248), (0, 0, 0)


def print_hints(world):
    print(f"\n--- seed {world.seed}: who knows what ---")
    for npc in world.npcs:
        print(f"{npc.name} the {npc.kind}, lives in {world.names[npc.region]}:")
        for fact in npc.facts:
            print(f"   - {fact.text}")


def overlay(world, surf, font):
    """Things that aren't terrain: obstacles, items, people, names. (Entities, not tiles.)"""
    tw = world.tw

    def px(t):
        return t % tw * TILE, t // tw * TILE

    def cell_px(c):
        return c % world.width * 2 * TILE, c // world.width * 2 * TILE

    def label(text, x, y, color=WHITE):
        img = font.render(text, True, color)
        surf.blit(font.render(text, True, BLACK), (x - img.get_width() // 2 + 1, y + 1))
        surf.blit(img, (x - img.get_width() // 2, y))

    for eid, ts in world.door_tiles.items():
        e = world.edges[eid]
        x, y = px(min(ts))
        if e.obstacle:
            pygame.draw.rect(surf, RED, (x, y, 2 * TILE, 2 * TILE), 3)
            label(e.obstacle.name, x + TILE, y - 14, (255, 140, 120))
        elif e.kind == "shortcut":
            pygame.draw.rect(surf, YELLOW, (x, y, 2 * TILE, 2 * TILE), 2)
            label("one-way", x + TILE, y - 14, YELLOW)
    for name, (_, cell) in world.items.items():
        x, y = cell_px(cell)
        pts = [(x + 8, y + 2), (x + 14, y + 8), (x + 8, y + 14), (x + 2, y + 8)]
        pygame.draw.polygon(surf, YELLOW, pts)
        pygame.draw.polygon(surf, BLACK, pts, 1)
        label(name, x + 8, y + 16)
    for npc in world.npcs:
        x, y = cell_px(npc.cell)
        pygame.draw.circle(surf, (248, 200, 160), (x + 8, y + 4), 3)
        surf.fill(PINK, (x + 4, y + 7, 9, 8))
        label(f"{npc.name} the {npc.kind}", x + 8, y + 16, PINK)
    for r, name in enumerate(world.names):
        cx, cy = world.centroid(r)
        label(name, int(cx * 2 * TILE), int(cy * 2 * TILE) - 30, (220, 220, 255))
    gx, gy = px(world.goal)
    label("GOAL", gx + 8, gy - 20, RED)


def build(seed, tiles, font):
    world = generate(seed)
    plain = render_map(world, tiles)
    labelled = plain.copy()
    overlay(world, labelled, font)
    return world, plain, labelled


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    seed = int(args[0]) if args and args[0].isdigit() else random.randrange(10**6)
    pygame.init()
    font = pygame.font.Font(None, 18)

    if "--png" in sys.argv:
        out = sys.argv[sys.argv.index("--png") + 1]
        pygame.display.set_mode((1, 1))
        world, _, labelled = build(seed, make_tiles(), font)
        pygame.image.save(labelled, out)
        print(f"saved {out} ({labelled.get_width()}x{labelled.get_height()})")
        return

    screen = pygame.display.set_mode(SCREEN)
    tiles = make_tiles()
    world, plain, labelled = build(seed, tiles, font)
    cam = pygame.Vector2(world.centroid(world.start)) * 2 * TILE - pygame.Vector2(SCREEN) / 2
    show_labels, overview, clock = True, False, pygame.time.Clock()
    while True:
        dt = clock.tick(60) / 1000
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                pygame.quit()
                return
            if ev.type == pygame.MOUSEMOTION and ev.buttons[0] and not overview:
                cam -= ev.rel
            if ev.type == pygame.MOUSEBUTTONDOWN and overview:   # click the overview to jump there
                k = plain.get_width() / SCREEN[0]
                cam = pygame.Vector2(ev.pos) * k - pygame.Vector2(SCREEN) / 2
                overview = False
            if ev.type != pygame.KEYDOWN:
                continue
            new = None
            if ev.key == pygame.K_TAB:
                show_labels = not show_labels
            elif ev.key == pygame.K_m:
                overview = not overview
            elif ev.key == pygame.K_n:
                new = random.randrange(10**6)
            elif ev.key == pygame.K_RIGHTBRACKET:
                new = seed + 1
            elif ev.key == pygame.K_LEFTBRACKET:
                new = max(0, seed - 1)
            elif ev.key == pygame.K_s:
                os.makedirs("out", exist_ok=True)
                pygame.image.save(labelled if show_labels else plain, f"out/map_{seed}.png")
                print(f"saved out/map_{seed}.png")
            elif ev.key == pygame.K_p:
                print_hints(world)
            if new is not None:
                seed = new
                world, plain, labelled = build(seed, tiles, font)
                cam = pygame.Vector2(world.centroid(world.start)) * 2 * TILE - pygame.Vector2(SCREEN) / 2

        keys = pygame.key.get_pressed()
        move = pygame.Vector2((keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a]),
                              (keys[pygame.K_DOWN] or keys[pygame.K_s]) - (keys[pygame.K_UP] or keys[pygame.K_w]))
        if move.length_squared():
            fast = 3 if keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT] else 1
            cam += move.normalize() * SPEED * fast * dt
        image = labelled if show_labels else plain
        cam.x = max(0, min(cam.x, image.get_width() - SCREEN[0]))
        cam.y = max(0, min(cam.y, image.get_height() - SCREEN[1]))

        screen.fill(BLACK)
        if overview:
            k = SCREEN[0] / image.get_width()
            screen.blit(pygame.transform.smoothscale(image, (SCREEN[0], int(image.get_height() * k))), (0, 0))
        else:
            screen.blit(image, (-round(cam.x), -round(cam.y)))
        pygame.display.set_caption(f"Wayfarer map - seed {seed}")
        pygame.display.flip()


if __name__ == "__main__":
    main()
