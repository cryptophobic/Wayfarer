"""Wayfarer, playable.   .venv/bin/python -m game [seed]

  arrows / WASD  walk              Space / Z  talk, use the selected item, open a gate
  (talking)      Up/Down pick a topic, Space ask, Esc leave
  Q / E, 1-9     pick an item      C          craft (some things need water or the oven)
  M              world map         J          journal (what people told you)
  Esc            close / quit      Enter      (after winning) a new world

Regions stay dark until you first step into them, in the game and on the map.

The game speaks Ukrainian by default; --lang en for English (see game/text.py).

Headless screenshot:  .venv/bin/python -m game 42 --shot out.png [--at-lock | --at-npc] [--keys space,down,space]
"""
import os
import random
import sys

if "--shot" in sys.argv:
    os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from worldgen import generate, solve  # noqa: E402
from worldgen.regions import WALL  # noqa: E402

from .sprites import item_icon, npc_sprite, obstacle_sprite, player_frames, spot_icon  # noqa: E402
from .state import GameState  # noqa: E402
from .text import DEFAULT  # noqa: E402
from .tileart import TILE, make_tiles, render_map  # noqa: E402

VIEW = (384, 256)          # the world is drawn at this size, then scaled up (NES-ish)
SCALE = 3
WINDOW = (VIEW[0] * SCALE, VIEW[1] * SCALE)
SPEED = 84                 # px per second
HIT_W, HIT_H = 10, 8       # the player's feet; smaller than a tile so 2-wide paths feel roomy
NUDGE = 6                  # px you get nudged around corners
WHITE, BLACK, YELLOW, GREY = (252, 252, 252), (0, 0, 0), (248, 216, 0), (160, 160, 160)
FOG = (0, 0, 0)            # unexplored regions


class Game:
    def __init__(self, seed, lang=DEFAULT):
        self.seed, self.lang = seed, lang
        self.world = generate(seed)
        self.state = GameState(self.world, lang)
        self.text = self.state.text
        tiles = make_tiles()
        self.map = render_map(self.world, tiles)    # the whole world, drawn once
        w = self.world
        self.fog_map = pygame.Surface(self.map.get_size())   # what you've seen: starts black,
        self.fog_map.fill(FOG)                                # regions are copied in on first visit
        self.seen = set()                                     # tiles revealed so far
        self.region_tiles = self.tiles_by_region()
        self.overview = None
        sx, sy = w.spawn % w.tw * TILE, w.spawn // w.tw * TILE
        self.pos = pygame.Vector2(sx + (TILE - HIT_W) / 2, sy + TILE - HIT_H)
        self.facing = (0, 1)
        self.cam = self.target_cam()
        self.selected = 0
        self.dialog = []                 # lines waiting for Space
        self.talking, self.menu = None, 0   # the NPC you're talking to, the highlighted topic
        self.toast, self.toast_t = "", 0.0
        self.region, self.banner_t = w.start, 2.5
        self.bumped = None
        self.poofs = []                  # (x, y, time left) when something clears
        self.show_map = False
        self.show_journal, self.journal_scroll = False, 0
        self.journal_before_talk = 0
        self.frames = player_frames()
        self.icons = {name: item_icon(name) for name in w.item_types}
        self.spot_icons = (spot_icon(False), spot_icon(True))
        self.obstacles = {}
        self.npc_sprites = {id(n): npc_sprite(n) for n in w.npcs}
        self.reveal(w.start)
        self.say(self.text.intro())

    # --- fog of war ------------------------------------------------------------------
    def tiles_by_region(self):
        """Region -> its tiles, plus the wall and door tiles around it (seen along with it)."""
        w, st = self.world, self.state
        out = {r: [] for r in range(len(w.regions))}
        for t in range(w.tw * w.th):
            r = st.region_at(t)
            if r != WALL:
                out[r].append(t)
                continue
            c = (t // w.tw // 2) * w.width + (t % w.tw) // 2
            near = {w.owner[n] for n in (c - 1, c + 1, c - w.width, c + w.width,
                                         c - w.width - 1, c - w.width + 1, c + w.width - 1, c + w.width + 1)
                    if 0 <= n < len(w.owner)}
            for r in near - {WALL}:
                out[r].append(t)
        return out

    def reveal(self, region):
        tw = self.world.tw
        for t in self.region_tiles[region]:
            if t not in self.seen:
                area = (t % tw * TILE, t // tw * TILE, TILE, TILE)
                self.fog_map.blit(self.map, area[:2], area)
                self.seen.add(t)
        self.overview = None

    def enter(self, region):
        """The player is now in `region`: name banner, and reveal it the first time."""
        self.region, self.banner_t = region, 2.5
        if self.state.visit(region):
            self.reveal(region)

    # --- helpers -------------------------------------------------------------------
    def say(self, text):
        self.toast, self.toast_t = text, 4.0

    def tile_at(self, x, y):
        return int(y) // TILE * self.world.tw + int(x) // TILE

    def blocked(self, x, y):
        """Does a player box at (x, y) overlap anything solid? Returns the tile, or None."""
        for ty in range(int(y) // TILE, int(y + HIT_H - 0.01) // TILE + 1):
            for tx in range(int(x) // TILE, int(x + HIT_W - 0.01) // TILE + 1):
                t = ty * self.world.tw + tx
                if self.state.solid(t):
                    return t
        return None

    def center(self):
        return self.pos.x + HIT_W / 2, self.pos.y + HIT_H / 2

    def target_cam(self):
        cx, cy = self.center()
        w, h = self.map.get_size()
        return pygame.Vector2(max(0, min(cx - VIEW[0] / 2, w - VIEW[0])),
                              max(0, min(cy - VIEW[1] / 2 - 8, h - VIEW[1])))

    # --- input ---------------------------------------------------------------------
    def key(self, k):
        if self.state.won:
            if k == pygame.K_RETURN:
                self.__init__(random.randrange(10**6), self.lang)
            return
        if self.dialog:
            if k in (pygame.K_SPACE, pygame.K_z, pygame.K_RETURN):
                self.dialog.pop(0)
            return
        if self.talking:
            self.talk_key(k)
            return
        if self.show_journal:
            if k in (pygame.K_UP, pygame.K_w):
                self.journal_scroll = max(0, self.journal_scroll - 1)
            elif k in (pygame.K_DOWN, pygame.K_s):
                self.journal_scroll += 1
            elif k in (pygame.K_j, pygame.K_ESCAPE):
                self.show_journal = False
            return
        if k == pygame.K_ESCAPE:
            self.show_map = False
            return
        inv = self.state.inventory
        if k in (pygame.K_SPACE, pygame.K_z):
            self.interact()
        elif k == pygame.K_q and inv:
            self.selected = (self.selected - 1) % len(inv)
        elif k in (pygame.K_e, pygame.K_TAB) and inv:
            self.selected = (self.selected + 1) % len(inv)
        elif pygame.K_1 <= k <= pygame.K_9 and k - pygame.K_1 < len(inv):
            self.selected = k - pygame.K_1
        elif k == pygame.K_c:
            made, text = self.state.craft(self.region)
            if made:
                self.selected = self.state.inventory.index(made)
            self.say(text)
        elif k == pygame.K_m:
            self.show_map = not self.show_map
        elif k == pygame.K_j:
            self.show_journal, self.show_map = True, False
            self.journal_scroll = max(0, len(self.state.journal) - 6)    # newest at the bottom

    def interact(self):
        cx, cy = self.center()
        fx, fy = self.facing
        t = self.tile_at(cx + fx * (HIT_W / 2 + 6), cy + fy * (HIT_H / 2 + 6))
        st = self.state
        if t in st.npc_at:
            self.talking, self.menu = st.npc_at[t], 0
            self.journal_before_talk = len(st.journal)
            return
        here = self.tile_at(cx, cy)
        for spot_tile in (t, here):   # the spot you face, or the one you stand on
            text = st.search(spot_tile)
            if text is not None:
                if st.inventory and spot_tile not in st.items_left:
                    self.selected = len(st.inventory) - 1
                self.say(text)
                return
        e = st.door_at.get(t)
        if e is None or not st.barred(e):
            return
        if e.obstacle is None:
            ok, text = st.open_shortcut(e, self.region)
        elif not st.inventory:
            ok, text = False, self.text.blocks(e.obstacle, have_items=False)
        else:
            item = st.inventory[self.selected % len(st.inventory)]
            ok, text = st.use(item, e)
        if ok:
            x, y = self.door_px(e)
            self.poofs.append([x + TILE, y + TILE, 0.5])
        self.say(text)

    def talk_key(self, k):
        topics = self.state.topics(self.talking)
        if k in (pygame.K_UP, pygame.K_w):
            self.menu = (self.menu - 1) % len(topics)
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.menu = (self.menu + 1) % len(topics)
        elif k == pygame.K_ESCAPE:
            self.stop_talking()
        elif k in (pygame.K_SPACE, pygame.K_z, pygame.K_RETURN):
            topic = topics[self.menu % len(topics)]
            self.dialog = self.state.ask(self.talking, topic.key)
            if not self.dialog:                       # goodbye
                self.stop_talking()

    def stop_talking(self):
        self.talking = None
        if len(self.state.journal) > self.journal_before_talk:
            self.say(self.text.journal_updated)

    def wants_escape(self):
        """Esc closes whatever is open; it quits the game only when nothing is."""
        return bool(self.talking or self.dialog or self.show_journal or self.show_map)

    def warp_to_npc(self):
        """Debug: stand next to the NPC who knows about the first puzzle, facing them."""
        w, st, tw = self.world, self.state, self.world.tw
        first = w.lock_order[-1]
        npc = next(n for n in w.npcs if any(f.data.get("edge") == first for f in n.facts))
        t = st.cell_tile(npc.cell)
        for n, f in ((t + tw, (0, -1)), (t - tw, (0, 1)), (t - 1, (1, 0)), (t + 1, (-1, 0))):
            if not st.solid(n):
                self.pos.update(n % tw * TILE + (TILE - HIT_W) / 2, n // tw * TILE + (TILE - HIT_H) / 2)
                self.facing = f
                self.enter(npc.region)
                self.cam = self.target_cam()
                return

    def warp_to_first_lock(self):
        """Debug: stand in front of the first puzzle, facing it."""
        w, st, tw = self.world, self.state, self.world.tw
        e = w.edges[w.lock_order[-1]]
        progress = solve(w).region_round
        near = min(e.a, e.b, key=lambda r: progress.get(r, 99))
        for t in sorted(w.door_tiles[e.id]):
            for n, f in ((t - 1, (1, 0)), (t + 1, (-1, 0)), (t - tw, (0, 1)), (t + tw, (0, -1))):
                if st.region_at(n) == near and not st.solid(n):
                    self.pos.update(n % tw * TILE + (TILE - HIT_W) / 2, n // tw * TILE + (TILE - HIT_H) / 2)
                    self.facing = f
                    self.enter(near)
                    self.cam = self.target_cam()
                    return

    def door_px(self, e):
        t = min(self.world.door_tiles[e.id])
        return t % self.world.tw * TILE, t // self.world.tw * TILE

    # --- update --------------------------------------------------------------------
    def update(self, dt, keys):
        self.toast_t -= dt
        self.banner_t -= dt
        self.poofs = [[x, y, t - dt] for x, y, t in self.poofs if t > dt]
        if self.dialog or self.talking or self.state.won or self.show_map or self.show_journal:
            return
        dx = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a])
        dy = (keys[pygame.K_DOWN] or keys[pygame.K_s]) - (keys[pygame.K_UP] or keys[pygame.K_w])
        if dx or dy:
            self.facing = (dx, 0) if dx and not dy else (0, dy) if dy and not dx else self.facing
            if dx and dy and self.facing not in ((dx, 0), (0, dy)):
                self.facing = (0, dy)
            step = SPEED * dt * (0.7071 if dx and dy else 1)
            self.move(dx * step, 0)
            self.move(0, dy * step)
        st, w = self.state, self.world
        t = self.tile_at(*self.center())
        found = st.pick_up(t)
        if found:
            self.selected = len(st.inventory) - 1
            self.say(found)
        r = st.region_at(t)
        if r != WALL and r != self.region:
            self.enter(r)
        if t == w.goal:
            st.won = True
        self.cam += (self.target_cam() - self.cam) * min(1.0, dt * 8)

    def move(self, dx, dy):
        if not dx and not dy:
            return
        nx, ny = self.pos.x + dx, self.pos.y + dy
        hit = self.blocked(nx, ny)
        if hit is None:
            self.pos.update(nx, ny)
            self.bumped = None
            return
        # bumping into a puzzle or a barred gate tells you what it is (once)
        e = self.state.door_at.get(hit)
        if e is not None and self.bumped != e.id:
            self.bumped = e.id
            if e.obstacle:
                self.say(self.text.blocks(e.obstacle))
            elif e.opens_from == self.region:
                self.say(self.text.gate_this_side())
            else:
                self.say(self.text.gate_other_side())
        # corner nudge: slide sideways if a small shift lets you through
        for d in range(1, NUDGE + 1):
            for s in (-1, 1):
                ox, oy = (0, s * d) if dx else (s * d, 0)
                if self.blocked(self.pos.x + ox, self.pos.y + oy) is None and \
                        self.blocked(nx + ox, ny + oy) is None:
                    if dx:
                        self.pos.y += s * min(1, abs(dx))
                    else:
                        self.pos.x += s * min(1, abs(dy))
                    return

    # --- draw ----------------------------------------------------------------------
    def draw(self, screen, fonts):
        view = pygame.Surface(VIEW)
        cam = pygame.Vector2(round(self.cam.x), round(self.cam.y))
        view.blit(self.fog_map, (0, 0), (cam.x, cam.y, *VIEW))
        st, w, tw = self.state, self.world, self.world.tw

        def at(t):
            return t % tw * TILE - cam.x, t // tw * TILE - cam.y

        for e_id, _ in w.door_tiles.items():
            e = w.edges[e_id]
            if st.barred(e) and w.door_tiles[e_id][0] in self.seen:
                name = e.obstacle.name if e.obstacle else "barred gate"
                if name not in self.obstacles:
                    self.obstacles[name] = obstacle_sprite(name)
                x, y = self.door_px(e)
                view.blit(self.obstacles[name], (x - cam.x, y - cam.y))
        for t, name in st.items_left.items():
            if t in self.seen and t not in st.spot_at:
                view.blit(self.icons[name], at(t))
        for t in st.spot_at:
            if t in self.seen:
                view.blit(self.spot_icons[t in st.searched], at(t))
        for t, npc in st.npc_at.items():
            if t in self.seen:
                view.blit(self.npc_sprites[id(npc)], at(t))
        px, py = self.pos.x - (TILE - HIT_W) / 2 - cam.x, self.pos.y + HIT_H - TILE - cam.y
        view.blit(self.frames[self.facing], (px, py))
        for x, y, t in self.poofs:
            pygame.draw.circle(view, WHITE, (x - cam.x, y - cam.y), int(18 * (1 - t / 0.5)) + 2, 2)

        screen.blit(pygame.transform.scale(view, WINDOW), (0, 0))
        if self.show_map:
            self.draw_map(screen, fonts)
        if self.show_journal:
            self.draw_journal(screen, fonts)
            return
        self.draw_hud(screen, fonts)

    def draw_map(self, screen, fonts):
        if self.overview is None:
            k = min((WINDOW[0] - 40) / self.map.get_width(), (WINDOW[1] - 120) / self.map.get_height())
            self.overview = pygame.transform.smoothscale(
                self.fog_map, (int(self.map.get_width() * k), int(self.map.get_height() * k)))
        ov = self.overview
        ox, oy = (WINDOW[0] - ov.get_width()) // 2, 30
        screen.fill(BLACK)
        screen.blit(ov, (ox, oy))
        k = ov.get_width() / self.map.get_width()
        st = self.state
        for r in sorted(st.visited | st.heard):        # places you've been (white) or heard of (grey)
            cx, cy = self.world.centroid(r)
            _text(screen, fonts[1], self.text.region(r), (ox + cx * 2 * TILE * k, oy + cy * 2 * TILE * k - 20),
                  center=True, color=WHITE if r in st.visited else GREY)
        cx, cy = self.center()
        pygame.draw.circle(screen, (248, 56, 0), (ox + cx * k, oy + cy * k), 5)
        pygame.draw.circle(screen, WHITE, (ox + cx * k, oy + cy * k), 5, 1)

    def draw_journal(self, screen, fonts):
        """What people told you, oldest first; done things are greyed out."""
        big, small = fonts
        tx, (W, H) = self.text, WINDOW
        screen.fill((24, 16, 8))
        _text(screen, big, tx.journal, (W // 2, 24), center=True, color=YELLOW)
        _text(screen, small, tx.journal_keys, (W // 2, H - 34), center=True, color=GREY)
        entries = self.state.journal_entries()
        if not entries:
            _text(screen, small, tx.journal_empty, (W // 2, H // 2), center=True)
            return
        rows = []                                       # (text, colour), wrapped
        last = None
        for who, said, done in entries:
            if who != last:                             # the name once per person
                rows += [("", WHITE)] * (last is not None) + [(who, (248, 120, 248))]
                last = who
            rows += [(line, GREY if done else WHITE) for line in _wrap(small, said, W - 120)]
        per_page = (H - 120) // 24
        self.journal_scroll = min(self.journal_scroll, max(0, len(rows) - per_page))
        for i, (line, color) in enumerate(rows[self.journal_scroll:self.journal_scroll + per_page]):
            _text(screen, small, line, (60, 70 + i * 24), color=color)

    def draw_hud(self, screen, fonts):
        big, small = fonts
        st, tx = self.state, self.text
        W, H = WINDOW
        # region name banner, then a small label
        if self.banner_t > 0 and not self.show_map:
            _text(screen, big, tx.region(self.region), (W // 2, 40), center=True)
        else:
            _text(screen, small, tx.region(self.region), (12, 8))
        # inventory bar
        bar = pygame.Rect(0, H - 56, W, 56)
        screen.fill((16, 16, 16), bar)
        for i, name in enumerate(st.inventory):
            x = 12 + i * 44
            if i == self.selected % max(1, len(st.inventory)):
                pygame.draw.rect(screen, YELLOW, (x - 3, H - 51, 38, 38), 2)
            screen.blit(pygame.transform.scale(self.icons[name], (32, 32)), (x, H - 48))
        if st.inventory:
            sel = st.inventory[self.selected % len(st.inventory)]
            _text(screen, small, tx.item(sel), (W - 12, H - 40), right=True, color=YELLOW)
        else:
            _text(screen, small, tx.controls, (W - 12, H - 40), right=True, color=GREY)
        if self.talking:
            self.draw_talk(screen, fonts)
            return
        # message box: a dialogue line (waits for Space) or a short toast
        text = self.dialog[0] if self.dialog else self.toast if self.toast_t > 0 else ""
        if self.state.won:
            text = f"{tx.won()}   {tx.new_world}"
        if text:
            box = pygame.Rect(40, H - 56 - 96, W - 80, 84)
            screen.fill(BLACK, box)
            pygame.draw.rect(screen, WHITE, box, 2)
            for i, line in enumerate(_wrap(small, text, box.w - 28)):
                _text(screen, small, line, (box.x + 14, box.y + 12 + i * 22))
            if self.dialog:
                _text(screen, small, tx.more, (box.right - 10, box.bottom - 22), right=True, color=GREY)


    def draw_talk(self, screen, fonts):
        """The talk popup: who you're talking to, then an answer (Space) or the topic menu."""
        _, small = fonts
        tx, W, H = self.text, *WINDOW
        npc = self.talking
        width = W - 80
        if self.dialog:
            body = [(line, WHITE) for line in _wrap(small, self.dialog[0], width - 28)]
        else:
            body = [(line, WHITE) for line in _wrap(small, tx.greeting(npc), width - 28)] + [("", WHITE)]
            for i, topic in enumerate(self.state.topics(npc)):
                chosen = i == self.menu % len(self.state.topics(npc))
                color = YELLOW if chosen else GREY if topic.asked else WHITE
                body.append((("> " if chosen else "   ") + topic.label, color))
        box = pygame.Rect(40, 0, width, 24 + 24 * (len(body) + 1))
        box.bottom = H - 56 - 12
        screen.fill(BLACK, box)
        pygame.draw.rect(screen, WHITE, box, 2)
        _text(screen, small, tx.npc(npc), (box.x + 14, box.y + 12), color=(248, 120, 248))
        for i, (line, color) in enumerate(body):
            _text(screen, small, line, (box.x + 14, box.y + 40 + i * 24), color=color)
        if self.dialog:
            _text(screen, small, tx.more, (box.right - 10, box.bottom - 22), right=True, color=GREY)


def _wrap(font, text, width):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if font.size(trial)[0] > width and cur:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    return lines + [cur] if cur else lines


def _text(screen, font, text, pos, color=WHITE, center=False, right=False):
    img = font.render(text, True, color)
    x, y = pos
    if center:
        x -= img.get_width() // 2
    if right:
        x -= img.get_width()
    screen.blit(font.render(text, True, BLACK), (x + 2, y + 2))
    screen.blit(img, (x, y))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    seed = int(args[0]) if args and args[0].isdigit() else random.randrange(10**6)
    pygame.init()
    screen = pygame.display.set_mode(WINDOW)
    fonts = (pygame.font.Font(None, 44), pygame.font.Font(None, 26))
    lang = sys.argv[sys.argv.index("--lang") + 1] if "--lang" in sys.argv else DEFAULT
    args = [a for a in args if a != lang]
    seed = int(args[0]) if args and args[0].isdigit() else seed
    game = Game(seed, lang)

    if "--shot" in sys.argv:          # headless screenshot, optionally standing at the first puzzle
        if "--at-lock" in sys.argv:
            game.warp_to_first_lock()
            game.key(pygame.K_SPACE)
        if "--at-npc" in sys.argv:
            game.warp_to_npc()
        if "--keys" in sys.argv:
            for name in sys.argv[sys.argv.index("--keys") + 1].split(","):
                game.key(pygame.key.key_code(name))
        game.update(0.016, pygame.key.get_pressed())
        game.draw(screen, fonts)
        pygame.image.save(screen, sys.argv[sys.argv.index("--shot") + 1])
        return

    clock = pygame.time.Clock()
    while True:
        dt = min(clock.tick(60) / 1000, 0.05)
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT or ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE \
                    and not game.wants_escape():
                pygame.quit()
                return
            if ev.type == pygame.KEYDOWN:
                game.key(ev.key)
        game.update(dt, pygame.key.get_pressed())
        game.draw(screen, fonts)
        pygame.display.set_caption(f"{game.text.title} - {game.text.seed} {game.seed}")
        pygame.display.flip()


if __name__ == "__main__":
    main()
