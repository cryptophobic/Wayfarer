"""Game rules on top of a generated world. No pygame here, so tests can play it.

Verbs (pick up, craft, use, open, ask) are discrete calls that return a line of
text. Using an item sends its messages to the obstacle (rules.send); whatever
behaviour handles them clears it. Movement and collision only ask `solid(t)`.

Crafting uses up the ingredients, and clearing an obstacle uses up a `spent` item (food,
gold, a key; tools stay). That's safe: the generator gives every placed item exactly one
purpose (an ingredient is never also a tool for a puzzle, an item fits one obstacle).
"""
import math
from dataclasses import dataclass

from worldgen.regions import WALL
from worldgen.rules import STATIONS, send
from worldgen.terrain import WALKABLE

from .text import DEFAULT, LANGUAGES


@dataclass
class Topic:
    key: tuple          # ('who',) ('way',) ('fact', index into npc.facts) ('bye',)
    label: str
    asked: bool = False


class GameState:
    def __init__(self, world, lang=DEFAULT):
        self.w = world
        self.text = LANGUAGES[lang](world)     # every line the player reads comes from here
        self.inventory = []                    # item names, in pickup order
        self.opened = set()                    # edge ids: cleared obstacles, unbarred shortcuts
        self.items_left = {self.cell_tile(c): name for name, (_, c) in world.items.items()}
        self.npc_at = {self.cell_tile(n.cell): n for n in world.npcs}
        self.spot_at = {self.cell_tile(s.cell): s for s in world.spots}   # find-spots, by their tile
        self.searched = set()                  # tiles of the spots you've searched
        self.door_at = {t: world.edges[eid] for eid, ts in world.door_tiles.items() for t in ts}
        self.won = False
        self.asked = set()                     # (npc index, topic key) already asked
        self.journal = []                      # (npc index, fact index) in the order you heard them
        self.made = set()                      # items you've crafted
        self.visited = {world.start}           # regions you've set foot in (the rest is hidden)
        self.heard = set()                     # regions someone has named to you (shown on the map)
        self.beaten = set()                    # indices of world.foes you've won against

    # --- map queries ------------------------------------------------------------
    def cell_tile(self, cell):
        return (cell // self.w.width * 2) * self.w.tw + cell % self.w.width * 2

    def region_at(self, t):
        """Region of a tile, or WALL (door tiles are WALL too)."""
        w = self.w
        return w.owner[(t // w.tw // 2) * w.width + (t % w.tw) // 2]

    def barred(self, e):
        return e.id not in self.opened and (e.obstacle is not None or e.kind == "shortcut")

    # --- dungeons: ways down and the foes that hold a place ---------------------------------
    def stairs(self, t):
        """The tile you land on if you take the way down or up at tile t, or None."""
        return self.w.stairs.get(t)

    def foes(self):
        """{tile: index into world.foes} of the foes still standing."""
        return {t: i for i, p in enumerate(self.w.foes) if i not in self.beaten for t in p.tiles}

    def ambush(self, t):
        """The index of the pack you walk into at tile t (its fight starts), or None."""
        return next((i for i, p in enumerate(self.w.foes) if i not in self.beaten and t in p.trigger), None)

    def beat(self, i):
        self.beaten.add(i)

    def solid(self, t):
        if any(t in p.tiles for i, p in enumerate(self.w.foes) if i not in self.beaten):
            return True
        if not WALKABLE[self.w.tiles[t]] or t in self.npc_at:
            return True
        e = self.door_at.get(t)
        return e is not None and self.barred(e)

    # --- verbs ------------------------------------------------------------------
    def pick_up(self, t):
        """An item lying in the open on tile t. One hidden in a spot is found by searching it."""
        if t in self.spot_at:
            return None
        name = self.items_left.pop(t, None)
        if name is None:
            return None
        self.inventory.append(name)
        return self.text.found(name)

    def search(self, t):
        """Search the find-spot on tile t: take what is hidden there. Returns the text, or None
        if there is no spot."""
        spot = self.spot_at.get(t)
        if spot is None:
            return None
        if t in self.searched:
            return self.text.searched_already(spot)
        self.searched.add(t)
        name = self.items_left.pop(t, None)
        if name is None:
            return self.text.nothing_in(spot)
        self.inventory.append(name)
        return self.text.found_in(spot, name)

    def use(self, item, e):
        """Use an inventory item on the obstacle in door e. Returns (cleared, text). An item
        that is `spent` leaves the inventory, but only when it cleared the obstacle."""
        if not e.obstacle or e.id in self.opened:
            return False, self.text.nothing_to_use_on()
        behaviour = send(e.obstacle, self.w.item_types[item].emits)
        if behaviour is None:
            return False, self.text.no_effect(item, e.obstacle)
        self.opened.add(e.id)
        if self.w.item_types[item].spent and item in self.inventory:
            self.inventory.remove(item)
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
                self.made.add(name)
                return name, self.text.made(name, r.ingredients)
        name, r = options[0]
        return None, self.text.need_station(name, r.station)

    # --- talking: pick a topic, get an answer -------------------------------------------
    def topics(self, npc):
        """What you can ask this NPC now. Questions about the items and recipes they know
        appear once you've asked about the obstacle they're for."""
        i = self.w.npcs.index(npc)
        t = self.text
        heard = any((i, ("fact", k)) in self.asked for k, f in enumerate(npc.facts) if f.kind == "obstacle")
        out = [Topic(("who",), t.topic_who()), Topic(("way",), t.topic_way())]
        out += [Topic(("fact", k), t.topic_fact(f)) for k, f in enumerate(npc.facts)
                if f.kind == "obstacle" or heard]
        out.append(Topic(("bye",), t.topic_bye()))
        for topic in out:
            topic.asked = (i, topic.key) in self.asked
        return out

    def ask(self, npc, key):
        """The NPC's answer: a list of lines (empty for goodbye)."""
        self.asked.add((self.w.npcs.index(npc), key))
        t = self.text
        if key[0] == "who":
            answer = t.who(npc)
        elif key[0] == "way":
            compass, hops, nxt = self.way(npc.region)
            answer = t.way(npc, compass, hops, nxt)
            self.heard |= {self.w.finish} | ({nxt} if nxt is not None else set())
        elif key[0] == "fact":
            answer = t.fact(npc.facts[key[1]])
            d = npc.facts[key[1]].data
            self.heard |= {d[k] for k in ("near", "far", "region") if k in d}
            entry = (self.w.npcs.index(npc), key[1])
            if entry not in self.journal:
                self.journal.append(entry)
        else:
            return []
        return [answer]

    # --- journal and exploration ------------------------------------------------------------
    def journal_entries(self):
        """[(who told you, what they said, done?)]: done once the obstacle is cleared,
        the item picked up, or the thing made."""
        out = []
        for i, k in self.journal:
            npc = self.w.npcs[i]
            fact = npc.facts[k]
            out.append((self.text.npc(npc), self.text.fact(fact), self.fact_done(fact)))
        return out

    def fact_done(self, fact):
        d = fact.data
        if fact.kind == "obstacle":
            return d["edge"] in self.opened
        if fact.kind == "item":
            return d["item"] not in self.items_left.values()
        return d["item"] in self.made

    def visit(self, region):
        """Step into a region. Returns True the first time (it should be revealed)."""
        if region == WALL or region in self.visited:
            return False
        self.visited.add(region)
        return True

    def way(self, region):
        """Directions to the finish: (compass 0-7 counter-clockwise from east, tree hops,
        the next region along the way or None if you're there)."""
        w = self.w
        if region == w.finish:
            return 0, 0, None
        (x0, y0), (x1, y1) = w.centroid(region), w.centroid(w.finish)
        compass = round(math.atan2(y0 - y1, x1 - x0) / (math.pi / 4)) % 8   # y grows downward
        path = w.tree_path(region, w.finish)
        return compass, len(path), path[0].other(region)
