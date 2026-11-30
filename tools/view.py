"""World viewer.   N / Enter: new world   <- / ->: previous / next seed   S: save PNG   P: print hints
Usage: .venv/bin/python tools/view.py [seed]          (headless: --png out.png)"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if "--png" in sys.argv:
    os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from worldgen import generate  # noqa: E402
from worldgen.debug_render import render  # noqa: E402


def print_hints(world):
    print(f"\n--- seed {world.seed}: who knows what ---")
    for npc in world.npcs:
        print(f"{npc.name} the {npc.kind}, lives in {world.names[npc.region]}:")
        for fact in npc.facts:
            print(f"   - {fact.text}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    seed = int(args[0]) if args and args[0].isdigit() else random.randrange(10**6)
    size = (90, 66)                                # --size 180x132: four times the usual world
    if "--size" in sys.argv:
        size = tuple(map(int, sys.argv[sys.argv.index("--size") + 1].split("x")))
    pygame.init()
    font = pygame.font.Font(None, 22)
    small = pygame.font.Font(None, 17)

    if "--png" in sys.argv:
        out = sys.argv[sys.argv.index("--png") + 1]
        pygame.display.set_mode((1, 1))
        world = generate(seed, *size)
        pygame.image.save(render(world, font, small), out)
        print_hints(world)
        return

    world = generate(seed, *size)
    image = render(world, font, small)
    screen = pygame.display.set_mode(image.get_size())
    while True:
        pygame.display.set_caption(f"Wayfarer world - seed {seed}")
        screen.blit(image, (0, 0))
        pygame.display.flip()
        ev = pygame.event.wait()
        if ev.type == pygame.QUIT or ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
            break
        if ev.type != pygame.KEYDOWN:
            continue
        new = None
        if ev.key in (pygame.K_n, pygame.K_RETURN):
            new = random.randrange(10**6)
        elif ev.key == pygame.K_RIGHT:
            new = seed + 1
        elif ev.key == pygame.K_LEFT:
            new = max(0, seed - 1)
        elif ev.key == pygame.K_s:
            os.makedirs("out", exist_ok=True)
            pygame.image.save(image, f"out/world_{seed}.png")
            print(f"saved out/world_{seed}.png")
        elif ev.key == pygame.K_p:
            print_hints(world)
        if new is not None:
            seed = new
            world = generate(seed, *size)
            image = render(world, font, small)
    pygame.quit()


if __name__ == "__main__":
    main()
