"""The rulebook: behaviours, obstacles, items, recipes.

One table drives everything:
  * an ITEM emits messages (a torch emits FIRE and LIGHT),
  * an OBSTACLE is made of behaviours, each handling messages (Burnable handles FIRE),
  * using an item on an obstacle = sending its messages; any handled one clears it.
The generator asks "which items could clear this?" and the checker simulates
"what can the player clear now?" using exactly the same data, so they can't
disagree, and unintended solutions are seen by both.

Design rule: nothing is wasted, so the player can't softlock. A tool is never used up; an
item that `spent` marks (food, gold, a key) goes only when it clears an obstacle, and an item
fits at most one obstacle in a world; sources are unlimited (a bucket refills at any water).
"""
from dataclasses import dataclass, field


# --- Behaviours -------------------------------------------------------------
class Behaviour:
    handles: frozenset = frozenset()
    reaction: str = "The {name} gives way."   # said when it handles a message


class Unlockable(Behaviour):
    """A locked gate's lock. Gates get their message (UNLOCK_n) per world, see Obstacle."""
    reaction = "The key turns. The {name} swings open."


def send(obstacle, messages):
    """Deliver an item's messages to an obstacle. Returns the behaviour that handled them
    (the obstacle is cleared), or None (nothing happens). Its `reaction` is the English text."""
    for b in obstacle.type.behaviours:
        if b.handles & messages:
            return b
    if obstacle.extra_handles & messages:
        return Unlockable
    return None


class Choppable(Behaviour):
    handles = frozenset({"CHOP"})
    reaction = "You chop the {name} into logs and roll them aside."


class Burnable(Behaviour):
    handles = frozenset({"FIRE"})
    reaction = "The {name} catches fire and burns away."


class Cuttable(Behaviour):
    handles = frozenset({"CUT"})
    reaction = "You hack a way through the {name}."


class Dark(Behaviour):
    handles = frozenset({"LIGHT"})
    reaction = "Your light shows the way through the {name}."


class Douseable(Behaviour):
    handles = frozenset({"WATER"})
    reaction = "The {name} hisses and goes out."


class Hungry(Behaviour):
    handles = frozenset({"FOOD"})
    reaction = "The {name} gobbles it up and lumbers off, happy."


class Diggable(Behaviour):
    handles = frozenset({"DIG"})
    reaction = "You dig a way through the {name}."


class Climbable(Behaviour):
    handles = frozenset({"CLIMB"})
    reaction = "You tie the rope and climb the {name}."


class Sleepy(Behaviour):
    handles = frozenset({"MUSIC"})
    reaction = "The {name} sighs at the tune and rolls aside, still asleep."


class Bribable(Behaviour):
    handles = frozenset({"GOLD"})
    reaction = "The {name} pockets the gold and looks the other way."


# --- Obstacles --------------------------------------------------------------
@dataclass(frozen=True)
class ObstacleType:
    name: str
    behaviours: tuple
    biomes: frozenset | None = None   # where it fits; None = anywhere
    weight: float = 1.0

    @property
    def handles(self):
        return frozenset().union(*(b.handles for b in self.behaviours))


@dataclass(frozen=True)
class Obstacle:
    """A placed obstacle. Locked gates get a per-world unique message (UNLOCK_n)."""
    type: ObstacleType
    extra_handles: frozenset = frozenset()

    @property
    def name(self):
        return self.type.name

    @property
    def handles(self):
        return self.type.handles | self.extra_handles


OBSTACLES = [
    ObstacleType("fallen tree", (Choppable,), frozenset({"forest", "meadow"})),
    ObstacleType("bramble thicket", (Burnable, Cuttable), frozenset({"forest", "meadow", "hills"})),
    ObstacleType("giant cobweb", (Burnable,), frozenset({"ruins", "forest", "swamp", "tower"})),
    ObstacleType("dark tunnel", (Dark,), frozenset({"hills", "ruins", "tower"})),
    ObstacleType("roaring bonfire", (Douseable,)),
    ObstacleType("hungry troll", (Hungry,)),
    ObstacleType("rockfall", (Diggable,), frozenset({"hills", "ruins"})),
    ObstacleType("sheer cliff", (Climbable,), frozenset({"hills"})),
    ObstacleType("sleeping giant", (Sleepy,), frozenset({"meadow", "hills", "forest"})),
    ObstacleType("greedy guard", (Bribable,), frozenset({"village", "ruins", "meadow", "tower"})),
]
GATE = ObstacleType("locked gate", ())


# --- Items & recipes ----------------------------------------------------------
@dataclass(frozen=True)
class Recipe:
    ingredients: tuple
    station: str | None = None   # where it's made (see STATIONS); None = anywhere
    always: bool = False         # True: never lying around, must be made


@dataclass(frozen=True)
class ItemType:
    name: str
    emits: frozenset = field(default_factory=frozenset)
    recipe: Recipe | None = None
    spent: bool = False          # used up when it clears an obstacle (never by a wrong use)


def _item(name, *emits, recipe=None, spent=False):
    return name, ItemType(name, frozenset(emits), recipe, spent)


ITEMS = dict([
    _item("axe", "CHOP", "HIT"),
    _item("sword", "CUT", "HIT"),
    _item("torch", "FIRE", "LIGHT", recipe=Recipe(("stick", "rag"))),
    _item("lantern", "LIGHT"),
    _item("bucket of water", "WATER", recipe=Recipe(("bucket",), "water", always=True)),
    _item("bread", "FOOD", recipe=Recipe(("flour",), "oven"), spent=True),
    _item("apple", "FOOD", spent=True),
    _item("shovel", "DIG"),
    _item("rope", "CLIMB"),
    _item("flute", "MUSIC"),
    _item("purse of gold", "GOLD", spent=True),
    # ingredients
    _item("stick", "HIT"),
    _item("rag"),
    _item("bucket"),
    _item("flour"),
])

# Station -> biomes that offer it (any region of that biome works, unlimited).
STATIONS = {
    "water": frozenset({"lake", "swamp"}),
    "oven": frozenset({"village"}),
}


def key_item(n):
    return ItemType(f"key {n}", frozenset({f"UNLOCK_{n}"}), spent=True)
