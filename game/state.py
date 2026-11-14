"""Game rules on top of a generated world. No pygame here, so tests can play it.

Verbs (pick up, craft, use, open, talk) are discrete calls that return a line of
text. Using an item sends its messages to the obstacle (rules.send); whatever
behaviour handles them clears it. Movement and collision only ask `solid(t)`.

Crafting uses up the ingredients. That's safe: the generator gives every placed
item exactly one purpose (an ingredient is never also a tool for a puzzle).
"""
from worldgen.regions import WALL
from worldgen.rules import STATIONS, send
from worldgen.terrain import WALKABLE

from .text import DEFAULT, LANGUAGES


class GameState:
    def __init__(self, world, lang=DEFAULT):
        self.w = world
        self.text = LANGUAGES[lang](world)     # every line the player reads comes from here
        self.inventory = []                    # item names, in pickup order
        self.opened = set()                    # edge ids: cleared obstacles, unbarred shortcuts
        self.items_left = {self.cell_tile(c): name for name, (_, c) in world.items.items()}
        self.npc_at = {self.cell_tile(n.cell): n for n in world.npcs}
        self.door_at = {t: world.edges[eid] for eid, ts in world.door_tiles.items() for t in ts}
        self.won = False

    # --- map queries ------------------------------------------------------------
    def cell_tile(self, cell):
        return (cell // self.w.width * 2) * self.w.tw + cell % self.w.width * 2

    def region_at(self, t):
        """Region of a tile, or WALL (door tiles are WALL too)."""
        w = self.w
        return w.owner[(t // w.tw // 2) * w.width + (t % w.tw) // 2]

    def barred(self, e):
        return e.id not in self.opened and (e.obstacle is not None or e.kind == "shortcut")

    def solid(self, t):
        if not WALKABLE[self.w.tiles[t]] or t in self.npc_at:
            return True
        e = self.door_at.get(t)
        return e is not None and self.barred(e)

    # --- verbs ------------------------------------------------------------------
    def pick_up(self, t):
        name = self.items_left.pop(t, None)
        if name is None:
            return None
        self.inventory.append(name)
        return self.text.found(name)

    def use(self, item, e):
        """Use an inventory item on the obstacle in door e. Returns (cleared, text)."""
        if not e.obstacle or e.id in self.opened:
            return False, self.text.nothing_to_use_on()
        behaviour = send(e.obstacle, self.w.item_types[item].emits)
        if behaviour is None:
            return False, self.text.no_effect(item, e.obstacle)
        self.opened.add(e.id)
        return True, self.text.reaction(behaviour, e.obstacle)

    def open_shortcut(self, e, region):
        """A shortcut is barred from one side: it opens only from `e.opens_from`."""
        if e.id in self.opened:
            return False, ""
        if region != e.opens_from:
            return False, self.text.gate_other_side()
        self.opened.add(e.id)
        return True, self.text.gate_opened()

    def craftable(self):
        """Recipes whose ingredients you are carrying."""
        return [(name, r) for name, r in self.w.crafted.items()
                if name not in self.inventory and all(i in self.inventory for i in r.ingredients)]

    def craft(self, region):
        """Make the first thing you can. Returns (made item or None, text)."""
        options = self.craftable()
        if not options:
            return None, self.text.nothing_to_craft()
        for name, r in options:
            if r.station is None or region != WALL and self.w.biomes[region] in STATIONS[r.station]:
                for i in r.ingredients:
                    self.inventory.remove(i)
                self.inventory.append(name)
                return name, self.text.made(name, r.ingredients)
        name, r = options[0]
        return None, self.text.need_station(name, r.station)

    def talk(self, npc):
        """Lines an NPC says. (Step 4 turns this into a topic popup.)"""
        return [self.text.greeting(npc)] + [self.text.says(npc, self.text.fact(f)) for f in npc.facts]
