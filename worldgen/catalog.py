"""A catalog to draw worlds from: ~130 items, what each can do, and where it lies.

Not wired into the generator yet (worldgen/puzzle.py still uses rules.ITEMS); this is
the stock to reuse when puzzles get more variety. Three tables:

  * MESSAGES: what an item can do (the `emits` of rules.py). The first ones already
    have obstacles in rules.OBSTACLES; for the rest the note names an obstacle that
    could handle it.
  * SPOTS: places inside a region where things are found, each with the biomes it
    fits ("boat" on a lake or a swamp, "shed" in a village).
  * ITEMS: name, kind, emits, the spots it may lie in, an optional recipe.

So "where can a rope be?" is `places("rope", "lake")` -> [boat], and "what could
lie around in a swamp?" is `found_in("swamp")`.

The 15 items of rules.ITEMS are here with the same emits (tests/test_catalog.py).
Names for the player are kept in the rows (en = the key, uk = nom|acc|gen, the format
of game.text.UK_ITEMS; a spot has "where" phrases: "in a boat" / "у човні"), so a row
is the whole item. When an item moves into the game its words go to game/text.py.

Keep in mind when wiring it in: some ingredients here also do something on their own
(honey, cheese, lard). The rule "a placed item has one purpose" is the generator's to
keep: an item taken as an ingredient must not be offered as a solution in that world.

    .venv/bin/python -m worldgen.catalog              # by biome and spot, in Ukrainian
    .venv/bin/python -m worldgen.catalog --lang en
    .venv/bin/python -m worldgen.catalog --messages   # by what the items do
"""
from dataclasses import dataclass

from .rules import STATIONS as _STATIONS, ItemType, Recipe

# Biomes an item can be placed in (the tower is the finish: nothing is placed there).
BIOMES = ("village", "meadow", "forest", "swamp", "lake", "hills", "ruins")

STATIONS = {**_STATIONS,
            "forge": frozenset({"village"}),            # the smithy
            "mill": frozenset({"meadow", "hills"})}     # a windmill

# message -> what it is for. Up to GOLD: handled by obstacles in rules.py already.
MESSAGES = {
    "CHOP": "fallen tree", "CUT": "bramble thicket", "FIRE": "bramble thicket, giant cobweb",
    "LIGHT": "dark tunnel", "WATER": "roaring bonfire", "FOOD": "hungry troll", "DIG": "rockfall",
    "CLIMB": "sheer cliff", "MUSIC": "sleeping giant", "GOLD": "greedy guard",
    "HIT": "nothing yet (a weapon in hand)",
    # ideas for new obstacles
    "PRY": "a boarded-up door, a stuck grate",
    "BREAK": "a cracked wall, a boulder",
    "BRIDGE": "a gap in a bridge, a narrow chasm",
    "FLOAT": "a deep ford, a flooded passage",
    "WADE": "a quagmire",
    "WIND": "a bank of poisonous mist",
    "OIL": "a rusted gate, a seized lever",
    "TURN": "a drawbridge with a missing handle, a sluice",
    "WEIGHT": "a pressure plate, a counterweight gate",
    "FETCH": "a key or lever at the bottom of a well or pool",
    "CATCH": "a cloud of stinging midges, a thieving magpie",
    "BIND": "a runaway ox, a swinging gate",
    "MEND": "a leaky ferry, a torn rope bridge",
    "FUEL": "a cold signal brazier, a dead forge",
    "SHOOT": "a drawbridge rope out of reach, a far-off bell",
    "MARK": "a maze of wandering paths",
    "REFLECT": "a basilisk, a beam of light to turn",
    "NOISE": "a sleeping ferryman, a deaf gatekeeper",
    "SCARE": "a flock of crows, angry geese",
    "MEAT": "a guard dog, a wolf",
    "FISH": "a heron, an otter, a watchful cat",
    "SWEET": "a bear",
    "MILK": "a hedgehog, a house spirit",
    "GRAIN": "a flock of pigeons, a stubborn hen-wife",
    "GREENS": "a stubborn donkey, a goat on the bridge",
    "STENCH": "a cloud of bats, a fussy noble",
    "SALT": "a giant slug, icy steps",
    "DRINK": "a thirsty watchman",
    "SLEEP": "a watchful sentry, a hound that never sleeps",
    "HEAL": "a wounded hound, a sick gatekeeper",
    "POISON": "a rats' nest",
    "MOUSER": "a rats' nest, mice in the granary",
    "SMOKE": "a swarm of bees, a wasps' nest",
    "HOLY": "a restless ghost",
    "WARM": "an icy pass, a freezing wind",
    "DISGUISE": "a suspicious sentry",
    "GIFT": "a sad maiden, a vain water nymph",
    "PASS": "a border post, a toll keeper",
    "LORE": "a riddling statue, a door with an inscription",
}


@dataclass(frozen=True)
class Spot:
    name: str
    biomes: frozenset
    where: str        # "in a boat"
    uk: str           # "човен"
    uk_where: str     # "у човні"


# Kinds that are given away, eaten or drunk: used up when they clear an obstacle (ItemType.spent).
SPENT_KINDS = frozenset({"food", "drink", "gift", "valuable", "potion", "herb"})


@dataclass(frozen=True)
class Item:
    name: str
    kind: str                     # tool, weapon, light, food, ... (for grouping only)
    emits: frozenset
    found: tuple                  # spot names; empty = only ever made
    recipe: Recipe | None
    uk: tuple                     # (nom, acc, gen)

    @property
    def biomes(self):
        return frozenset().union(*(SPOTS[s].biomes for s in self.found))

    @property
    def spent(self):
        return self.kind in SPENT_KINDS

    def type(self):
        """The same item as rules.py understands it."""
        return ItemType(self.name, self.emits, self.recipe, self.spent)


def _s(name, biomes, where, uk, uk_where):
    return name, Spot(name, frozenset(biomes.split()), where, uk, uk_where)


SPOTS = dict([
    # village
    _s("shed", "village", "in a shed", "сарай", "у сараї"),
    _s("barn", "village meadow", "in a barn", "клуня", "у клуні"),
    _s("smithy", "village", "at the smithy", "кузня", "у кузні"),
    _s("kitchen", "village", "in a kitchen", "кухня", "на кухні"),
    _s("cellar", "village", "in a cellar", "льох", "у льоху"),
    _s("well", "village meadow", "by the well", "криниця", "біля криниці"),
    _s("inn", "village", "at the inn", "корчма", "у корчмі"),
    _s("attic", "village", "in an attic", "горище", "на горищі"),
    _s("garden", "village", "in a vegetable garden", "город", "на городі"),
    _s("market_stall", "village", "at a market stall", "ятка", "в ятці"),
    _s("chicken_coop", "village", "in the chicken coop", "курник", "у курнику"),
    _s("chapel", "village ruins", "in the chapel", "каплиця", "у каплиці"),
    _s("stable", "village", "in the stable", "стайня", "у стайні"),
    _s("workshop", "village", "in the carpenter's workshop", "теслярня", "у теслярні"),
    _s("orchard", "village meadow", "in the orchard", "сад", "у саду"),
    # meadow
    _s("haystack", "meadow", "in a haystack", "копиця сіна", "у копиці сіна"),
    _s("apiary", "meadow forest", "at the apiary", "пасіка", "на пасіці"),
    _s("scarecrow", "meadow village", "on a scarecrow", "опудало", "на опудалі"),
    _s("shepherd_hut", "meadow hills", "in a shepherd's hut", "пастуший курінь", "у пастушому курені"),
    _s("windmill", "meadow hills", "in the windmill", "вітряк", "у вітряку"),
    _s("shrine", "meadow forest hills", "at a roadside shrine", "придорожня капличка",
       "біля придорожньої каплички"),
    _s("field_edge", "meadow", "along the edge of a field", "межа", "на межі"),
    _s("old_cart", "meadow village", "in an old cart", "старий віз", "на старому возі"),
    _s("flower_patch", "meadow", "among the flowers", "квіти", "серед квітів"),
    # forest
    _s("hollow_tree", "forest", "in a hollow tree", "дупло", "у дуплі"),
    _s("stump", "forest", "by an old stump", "старий пень", "біля старого пня"),
    _s("hunter_lodge", "forest hills", "in a hunter's lodge", "мисливська хатина", "у мисливській хатині"),
    _s("woodcutter_camp", "forest", "in the woodcutters' camp", "табір дроворубів", "у таборі дроворубів"),
    _s("charcoal_pit", "forest", "by the charcoal pit", "вугільна яма", "біля вугільної ями"),
    _s("bird_nest", "forest", "in a bird's nest", "пташине гніздо", "у пташиному гнізді"),
    _s("mushroom_ring", "forest swamp", "in a ring of mushrooms", "відьмине коло", "у відьминому колі"),
    _s("fox_den", "forest hills", "in a fox's den", "лисяча нора", "у лисячій норі"),
    _s("old_campfire", "forest hills ruins", "by an old campfire", "старе кострище", "біля старого кострища"),
    _s("berry_bushes", "forest meadow", "in the berry bushes", "ягідник", "в ягіднику"),
    # swamp
    _s("witch_hut", "swamp forest", "in the herb witch's hut", "хатина травниці", "у хатині травниці"),
    _s("sunken_cart", "swamp", "in a cart stuck in the mud", "загрузлий віз", "у загрузлому возі"),
    _s("tussock", "swamp", "on a tussock", "купина", "на купині"),
    _s("rotten_log", "swamp forest", "under a rotten log", "трухлява колода", "під трухлявою колодою"),
    _s("reed_bed", "swamp lake", "in the reeds", "очерет", "в очереті"),
    _s("walkway", "swamp", "on the plank walkway", "кладка", "на кладці"),
    # lake
    _s("boat", "lake swamp", "in a boat", "човен", "у човні"),
    _s("pier", "lake", "on the pier", "причал", "на причалі"),
    _s("fisher_hut", "lake", "in a fisher's hut", "рибальська хатина", "у рибальській хатині"),
    _s("shore", "lake", "on the shore", "берег", "на березі"),
    _s("net_racks", "lake", "on the poles where nets dry", "жердини із сітями", "на жердинах із сітями"),
    _s("shallows", "lake", "in the shallows", "мілина", "на мілині"),
    # hills
    _s("mine", "hills", "in the mine", "копальня", "у копальні"),
    _s("cave", "hills forest", "in a cave", "печера", "у печері"),
    _s("goat_pen", "hills meadow", "in the goat pen", "кошара", "у кошарі"),
    _s("hermit_cell", "hills ruins", "in a hermit's cell", "келія самітника", "у келії самітника"),
    _s("cairn", "hills", "under a cairn", "кам'яна гірка", "під кам'яною гіркою"),
    _s("quarry", "hills", "in the quarry", "каменярня", "у каменярні"),
    _s("eagle_nest", "hills", "in an eagle's nest", "орлине гніздо", "в орлиному гнізді"),
    _s("spring", "hills forest", "by a spring", "джерело", "біля джерела"),
    # ruins
    _s("crypt", "ruins", "in the crypt", "склеп", "у склепі"),
    _s("collapsed_cellar", "ruins", "in a caved-in cellar", "завалений льох", "у заваленому льоху"),
    _s("old_library", "ruins", "in the old library", "стара книгозбірня", "у старій книгозбірні"),
    _s("armory", "ruins", "in the armory", "зброярня", "у зброярні"),
    _s("altar", "ruins", "on the altar", "вівтар", "на вівтарі"),
    _s("dry_well", "ruins hills", "in a dry well", "сухий колодязь", "у сухому колодязі"),
    _s("rubble", "ruins", "in the rubble", "купа уламків", "серед уламків"),
    _s("chest", "ruins", "in an old chest", "стара скриня", "у старій скрині"),
])


def _i(name, kind, emits, found, uk, recipe=None):
    forms = tuple(uk.split("|")) if "|" in uk else tuple(uk.split())
    return name, Item(name, kind, frozenset(emits.split()), tuple(found.split()), recipe, forms)


ITEMS = dict([
    # --- tools and weapons -------------------------------------------------------------
    _i("axe", "tool", "CHOP HIT", "shed woodcutter_camp stump", "сокира сокиру сокири"),
    _i("saw", "tool", "CHOP", "workshop woodcutter_camp shed", "пилка пилку пилки"),
    _i("sword", "weapon", "CUT HIT", "armory crypt smithy", "меч меч меча"),
    _i("knife", "tool", "CUT", "kitchen hunter_lodge fisher_hut", "ніж ніж ножа"),
    _i("scythe", "tool", "CUT", "barn haystack field_edge", "коса косу коси"),
    _i("sickle", "tool", "CUT", "garden witch_hut field_edge", "серп серп серпа"),
    _i("shovel", "tool", "DIG", "shed garden mine crypt", "лопата лопату лопати"),
    _i("hoe", "tool", "DIG", "garden shed orchard", "сапа сапу сапи"),
    _i("pickaxe", "tool", "DIG BREAK", "mine quarry", "кайло кайло кайла"),
    _i("hammer", "tool", "BREAK HIT", "smithy workshop quarry", "молот молот молота"),
    _i("crowbar", "tool", "PRY", "mine sunken_cart rubble", "лом лом лома",
       Recipe(("iron ingot",), "forge")),
    _i("poker", "tool", "PRY", "kitchen inn smithy", "кочерга кочергу кочерги"),
    _i("bow", "weapon", "SHOOT", "hunter_lodge armory", "лук лук лука"),
    _i("sling", "weapon", "SHOOT", "shepherd_hut goat_pen", "праща пращу пращі"),
    # --- getting across ----------------------------------------------------------------
    _i("rope", "tool", "CLIMB", "boat shed well mine", "мотузка мотузку мотузки"),
    _i("ladder", "tool", "CLIMB BRIDGE", "barn orchard quarry", "драбина драбину драбини"),
    _i("grappling hook", "tool", "CLIMB", "armory pier", "гак на линві|гак на линві|гака на линві",
       Recipe(("iron hook", "twine"))),
    _i("plank", "tool", "BRIDGE", "workshop pier walkway old_cart", "дошка дошку дошки"),
    _i("raft", "tool", "FLOAT", "", "пліт пліт плота", Recipe(("log", "twine"), "water", always=True)),
    _i("barrel", "tool", "FLOAT", "cellar inn pier sunken_cart", "бочка бочку бочки"),
    _i("bog shoes", "clothing", "WADE", "witch_hut hunter_lodge walkway",
       "болотоступи болотоступи болотоступів"),
    _i("stilts", "tool", "WADE", "attic barn", "ходулі ходулі ходуль"),
    _i("chalk", "tool", "MARK", "quarry old_library cave", "крейда крейду крейди"),
    _i("ball of yarn", "tool", "MARK", "attic market_stall shepherd_hut", "клубок пряжі|клубок пряжі|клубка пряжі"),
    # --- light and fire ----------------------------------------------------------------
    _i("lantern", "light", "LIGHT", "mine inn pier crypt walkway", "ліхтар ліхтар ліхтаря"),
    _i("torch", "light", "FIRE LIGHT", "cave mine crypt", "смолоскип смолоскип смолоскипа",
       Recipe(("stick", "rag"))),
    _i("candle", "light", "LIGHT", "chapel altar hermit_cell", "свічка свічку свічки",
       Recipe(("beeswax", "twine"))),
    _i("jar of fireflies", "light", "LIGHT", "witch_hut tussock reed_bed",
       "слоїк світляків|слоїк світляків|слоїка світляків"),
    _i("tinderbox", "tool", "FIRE", "kitchen old_campfire hunter_lodge fisher_hut", "кресало кресало кресала"),
    _i("charcoal", "fuel", "FUEL", "charcoal_pit smithy old_campfire",
       "деревне вугілля|деревне вугілля|деревного вугілля"),
    _i("firewood", "fuel", "FUEL", "woodcutter_camp shed", "дрова дрова дров"),
    # --- water, wind, mechanisms -------------------------------------------------------
    _i("bucket", "ingredient", "", "well stable shed dry_well pier", "відро відро відра"),
    _i("bucket of water", "tool", "WATER", "", "відро води|відро води|відра води",
       Recipe(("bucket",), "water", always=True)),
    _i("waterskin", "ingredient", "", "shepherd_hut hunter_lodge old_cart boat", "бурдюк бурдюк бурдюка"),
    _i("full waterskin", "tool", "WATER", "", "повний бурдюк|повний бурдюк|повного бурдюка",
       Recipe(("waterskin",), "water", always=True)),
    _i("bellows", "tool", "WIND", "smithy", "ковальський міх|ковальський міх|ковальського міха"),
    _i("fan", "tool", "WIND", "market_stall attic chest", "віяло віяло віяла"),
    _i("oil flask", "tool", "OIL", "smithy windmill armory", "пляшка олії|пляшку олії|пляшки олії"),
    _i("lard", "food", "OIL", "kitchen cellar", "смалець смалець смальцю"),
    _i("crank handle", "part", "TURN", "windmill mine dry_well", "корба корбу корби"),
    _i("cogwheel", "part", "TURN", "windmill workshop rubble",
       "зубчасте колесо|зубчасте колесо|зубчастого колеса"),
    _i("heavy stone", "part", "WEIGHT", "quarry cairn rubble shore shallows", "важкий камінь|важкий камінь|важкого каменя"),
    _i("iron weight", "part", "WEIGHT", "market_stall windmill smithy", "гиря гирю гирі"),
    _i("lodestone", "tool", "FETCH", "mine cave old_library", "магніт магніт магніту"),
    _i("fishing rod", "tool", "FETCH", "pier fisher_hut boat", "вудка вудку вудки",
       Recipe(("stick", "twine"))),
    _i("boat hook", "tool", "FETCH", "pier boat net_racks", "багор багор багра"),
    _i("fishing net", "tool", "CATCH", "net_racks boat fisher_hut",
       "рибальська сітка|рибальську сітку|рибальської сітки"),
    _i("butterfly net", "tool", "CATCH", "attic garden", "сачок сачок сачка"),
    _i("chain", "tool", "BIND", "smithy dry_well armory sunken_cart", "ланцюг ланцюг ланцюга"),
    _i("halter", "tool", "BIND", "stable old_cart goat_pen sunken_cart", "недоуздок недоуздок недоуздка"),
    _i("pitch", "tool", "MEND", "charcoal_pit pier woodcutter_camp", "смола смолу смоли"),
    _i("needle and thread", "tool", "MEND", "attic market_stall fisher_hut",
       "голка з ниткою|голку з ниткою|голки з ниткою"),
    _i("mirror", "tool", "REFLECT", "attic market_stall witch_hut chest", "дзеркало дзеркало дзеркала"),
    _i("polished shield", "weapon", "REFLECT", "armory crypt", "начищений щит|начищений щит|начищеного щита"),
    # --- sound -------------------------------------------------------------------------
    _i("bell", "instrument", "NOISE", "chapel goat_pen shrine pier", "дзвоник дзвоник дзвоника"),
    _i("hunting horn", "instrument", "NOISE", "hunter_lodge armory",
       "мисливський ріг|мисливський ріг|мисливського рога"),
    _i("drum", "instrument", "NOISE", "inn attic", "бубон бубон бубна"),
    _i("rattle", "instrument", "SCARE", "scarecrow garden chicken_coop", "калатало калатало калатала"),
    _i("scary mask", "clothing", "SCARE", "attic witch_hut altar", "страшна маска|страшну маску|страшної маски"),
    _i("flute", "instrument", "MUSIC", "shepherd_hut haystack attic", "сопілка сопілку сопілки"),
    _i("fiddle", "instrument", "MUSIC", "inn attic", "скрипка скрипку скрипки"),
    _i("kobza", "instrument", "MUSIC", "inn old_library chest", "кобза кобзу кобзи"),
    _i("reed pipe", "instrument", "MUSIC", "shepherd_hut fisher_hut",
       "очеретяна свиріль|очеретяну свиріль|очеретяної свирілі", Recipe(("reed", "beeswax"))),
    # --- food and drink ----------------------------------------------------------------
    _i("bread", "food", "FOOD", "kitchen inn market_stall", "хліб хліб хліба", Recipe(("flour",), "oven")),
    _i("apple", "food", "FOOD", "orchard cellar market_stall", "яблуко яблуко яблука"),
    _i("cheese", "food", "FOOD", "goat_pen shepherd_hut cellar", "сир сир сиру"),
    _i("berries", "food", "FOOD", "berry_bushes tussock", "ягоди ягоди ягід"),
    _i("mushrooms", "food", "FOOD", "mushroom_ring stump rotten_log", "гриби гриби грибів"),
    _i("berry pie", "food", "FOOD", "", "ягідний пиріг|ягідний пиріг|ягідного пирога",
       Recipe(("flour", "berries"), "oven", always=True)),
    _i("meat", "food", "MEAT", "hunter_lodge kitchen cellar", "шмат м'яса|шмат м'яса|шмата м'яса"),
    _i("sausage", "food", "MEAT", "inn cellar market_stall", "ковбаса ковбасу ковбаси"),
    _i("bone", "food", "MEAT", "fox_den cave crypt tussock", "кістка кістку кістки"),
    _i("fish", "food", "FISH", "net_racks fisher_hut boat shallows", "риба рибу риби"),
    _i("crayfish", "food", "FISH", "shallows reed_bed", "рак рака рака"),
    _i("honey", "food", "SWEET", "apiary hollow_tree cellar", "мед мед меду"),
    _i("honey cake", "food", "SWEET", "market_stall inn", "медівник медівник медівника",
       Recipe(("flour", "honey"), "oven")),
    _i("milk jug", "food", "MILK", "goat_pen kitchen cellar", "глечик молока|глечик молока|глечика молока"),
    _i("sour cream", "food", "MILK", "cellar kitchen", "сметана сметану сметани"),
    _i("sack of grain", "food", "GRAIN", "barn windmill old_cart sunken_cart", "мішок зерна|мішок зерна|мішка зерна"),
    _i("sunflower", "food", "GRAIN", "garden field_edge", "соняшник соняшник соняшника"),
    _i("carrot", "food", "GREENS", "garden cellar", "морква моркву моркви"),
    _i("cabbage", "food", "GREENS", "garden market_stall", "капуста капусту капусти"),
    _i("bundle of hay", "food", "GREENS", "haystack barn stable", "оберемок сіна|оберемок сіна|оберемка сіна"),
    _i("rotten egg", "food", "STENCH", "chicken_coop bird_nest rotten_log", "тухле яйце|тухле яйце|тухлого яйця"),
    _i("garlic", "food", "STENCH", "garden kitchen witch_hut", "часник часник часнику"),
    _i("salt", "food", "SALT", "kitchen cellar market_stall mine fisher_hut", "сіль сіль солі"),
    _i("mug of ale", "drink", "DRINK", "inn cellar", "кухоль пива|кухоль пива|кухля пива"),
    _i("bottle of wine", "drink", "DRINK", "cellar collapsed_cellar altar", "пляшка вина|пляшку вина|пляшки вина"),
    _i("mead", "drink", "DRINK", "apiary inn", "медовуха медовуху медовухи"),
    # --- herbs, potions, animals -------------------------------------------------------
    _i("sleeping draught", "potion", "SLEEP", "witch_hut", "сонне зілля|сонне зілля|сонного зілля",
       Recipe(("poppies", "bottle of wine"))),
    _i("sleep-grass", "herb", "SLEEP", "flower_patch mushroom_ring cairn", "сон-трава сон-траву сон-трави"),
    _i("healing herbs", "herb", "HEAL", "witch_hut tussock spring garden", "цілющі трави|цілющі трави|цілющих трав"),
    _i("bandage", "tool", "HEAL", "hermit_cell hunter_lodge", "бинт бинт бинта"),
    _i("healing salve", "potion", "HEAL", "witch_hut hermit_cell", "цілюща мазь|цілющу мазь|цілющої мазі",
       Recipe(("healing herbs", "lard"))),
    _i("poisoned bait", "potion", "POISON", "", "отруєна принада|отруєну принаду|отруєної принади",
       Recipe(("fly agaric", "cheese"), always=True)),
    _i("cat", "animal", "MOUSER", "barn kitchen attic windmill", "кіт кота кота"),
    _i("mousetrap", "tool", "MOUSER", "shed cellar workshop", "мишоловка мишоловку мишоловки"),
    _i("bee smoker", "tool", "SMOKE", "apiary", "пасічницький димар|пасічницький димар|пасічницького димаря"),
    _i("wormwood", "herb", "SMOKE", "field_edge witch_hut shrine", "пучок полину|пучок полину|пучка полину"),
    # --- charms, clothes, valuables, papers ----------------------------------------------
    _i("holy water", "charm", "HOLY", "chapel shrine altar", "свячена вода|свячену воду|свяченої води"),
    _i("incense", "charm", "HOLY", "chapel altar hermit_cell", "ладан ладан ладану"),
    _i("amulet", "charm", "HOLY", "witch_hut crypt chest cairn", "оберіг оберіг оберега"),
    _i("sheepskin coat", "clothing", "WARM", "shepherd_hut hunter_lodge goat_pen", "кожух кожух кожуха"),
    _i("wool blanket", "clothing", "WARM", "attic hermit_cell inn fisher_hut", "вовняна ковдра|вовняну ковдру|вовняної ковдри"),
    _i("hooded cloak", "clothing", "DISGUISE", "inn attic chest", "плащ із каптуром|плащ із каптуром|плаща з каптуром"),
    _i("guard's helmet", "clothing", "DISGUISE", "armory rubble", "шолом вартового|шолом вартового|шолома вартового"),
    _i("purse of gold", "valuable", "GOLD", "chest crypt market_stall sunken_cart",
       "гаманець із золотом|гаманець із золотом|гаманця із золотом"),
    _i("gem", "valuable", "GOLD", "mine cave eagle_nest", "самоцвіт самоцвіт самоцвіту"),
    _i("pearl", "valuable", "GOLD", "shallows shore boat", "перлина перлину перлини"),
    _i("gold nugget", "valuable", "GOLD", "mine spring", "золотий самородок|золотий самородок|золотого самородка"),
    _i("old coin", "valuable", "GOLD", "dry_well rubble collapsed_cellar well shallows", "стара монета|стару монету|старої монети"),
    _i("silver ring", "gift", "GIFT", "bird_nest shallows chest", "срібний перстень|срібний перстень|срібного персня"),
    _i("wildflowers", "gift", "GIFT", "flower_patch garden shrine", "польові квіти|польові квіти|польових квітів"),
    _i("ribbon", "gift", "GIFT", "market_stall attic", "стрічка стрічку стрічки"),
    _i("bead necklace", "gift", "GIFT", "chest market_stall attic", "намисто намисто намиста"),
    _i("sealed letter", "paper", "PASS", "inn old_library hermit_cell",
       "запечатаний лист|запечатаний лист|запечатаного листа"),
    _i("royal seal", "paper", "PASS", "chest crypt armory", "королівська печатка|королівську печатку|королівської печатки"),
    _i("old book", "paper", "LORE", "old_library hermit_cell attic", "стара книга|стару книгу|старої книги"),
    _i("riddle scroll", "paper", "LORE", "old_library altar cairn", "сувій із загадками|сувій із загадками|сувою із загадками"),
    _i("old map", "paper", "LORE", "old_library chest inn", "стара мапа|стару мапу|старої мапи"),
    # --- ingredients -------------------------------------------------------------------
    _i("stick", "ingredient", "HIT", "stump old_campfire berry_bushes woodcutter_camp", "палиця палицю палиці"),
    _i("rag", "ingredient", "", "attic scarecrow shed", "ганчірка ганчірку ганчірки"),
    _i("flour", "ingredient", "", "windmill kitchen", "борошно борошно борошна", Recipe(("sack of grain",), "mill")),
    _i("twine", "ingredient", "", "workshop net_racks shed barn boat", "шпагат шпагат шпагату"),
    _i("iron hook", "ingredient", "", "smithy pier stable", "залізний гак|залізний гак|залізного гака"),
    _i("iron ingot", "ingredient", "", "mine smithy rubble", "залізна болванка|залізну болванку|залізної болванки"),
    _i("beeswax", "ingredient", "", "apiary hollow_tree chapel", "віск віск воску"),
    _i("reed", "ingredient", "", "reed_bed shore", "очеретина очеретину очеретини"),
    _i("log", "ingredient", "", "woodcutter_camp stump shore", "колода колоду колоди"),
    _i("poppies", "ingredient", "", "flower_patch field_edge", "маки маки маків"),
    _i("fly agaric", "ingredient", "", "mushroom_ring rotten_log tussock", "мухомор мухомор мухомора"),
])


# --- questions the generator will ask ---------------------------------------------------
def places(item, biome):
    """The spots in a region of this biome where the item may lie."""
    return [SPOTS[s] for s in ITEMS[item].found if biome in SPOTS[s].biomes]


def found_in(biome):
    """Everything that may lie around in this biome: [(item, [spots])], catalog order."""
    return [(it, where) for it in ITEMS.values() if (where := places(it.name, biome))]


def providers(message):
    """The items that emit a message."""
    return [it for it in ITEMS.values() if message in it.emits]


def spots_of(biome):
    return [s for s in SPOTS.values() if biome in s.biomes]


# --- a look at the tables ---------------------------------------------------------------
def _main(argv):
    uk = "en" not in argv
    name = (lambda it: it.uk[0]) if uk else (lambda it: it.name)
    if "--messages" in argv:
        for m, note in MESSAGES.items():
            print(f"{m:9} {', '.join(name(it) for it in providers(m))}\n{'':9} -> {note}")
        return
    for biome in BIOMES:
        items = found_in(biome)
        print(f"\n=== {biome}: {len(items)} items, {len(spots_of(biome))} spots ===")
        for s in spots_of(biome):
            here = [name(it) for it, where in items if s in where]
            print(f"  {(s.uk_where if uk else s.where)}: {', '.join(here)}")
    made = [it for it in ITEMS.values() if it.recipe]
    print(f"\n=== made ({len(made)}) ===")
    for it in made:
        r = it.recipe
        parts = " + ".join(name(ITEMS[i]) for i in r.ingredients)
        print(f"  {name(it)} = {parts}" + (f" @ {r.station}" if r.station else "")
              + ("" if it.found else "  (only made)"))
    print(f"\n{len(ITEMS)} items, {len(SPOTS)} spots, {len(MESSAGES)} messages")


if __name__ == "__main__":
    import sys
    _main(sys.argv[1:])
