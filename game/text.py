"""Everything the player reads, in English, Ukrainian or Russian.

Code keeps English identifiers (item and obstacle names are keys in rules.py);
this module turns them into words. Ukrainian needs grammatical cases, so nouns
are stored with their forms:  nom (хто? що?), acc (кого? що?), gen (кого? чого?),
loc (у кому? у чому?), plus gender for agreement ('m', 'f', 'n', 'pl'). Russian does the same
(plus acc for region names and the preposition each noun takes: в лесу, на лугу).

Add a language: subclass Text and fill in the same methods.
"""
from worldgen.biomes import NAME_PARTS
from worldgen.catalog import SPOTS
from worldgen.lands import KINDS as LAND_KINDS, LANDS, name_key
from worldgen.puzzle import STATION_TEXT, VERBS, _a
from worldgen.rules import Unlockable


def cap(s):
    return s[:1].upper() + s[1:]


VOWELS = "аеєиіїоуюяАЕЄИІЇОУЮЯ"


def z(word):
    """'з' before a word: 'із' before з, с, ц, ч, ш, щ, ж (з Темного лісу, із Золотого лугу)."""
    return ("із " if word[:1].lower() in "зсцчшщж" else "з ") + word


def and_(words):
    """Join with 'і', or 'й' between vowels (з палиці й ганчірки)."""
    out = words[0]
    for w in words[1:]:
        out += (" й " if out[-1] in VOWELS and w[0] not in VOWELS else " і ") + w
    return out


class Text:
    """English (the words the generator already uses)."""
    title = "Wayfarer"
    controls = "Q/E item   C craft   M map   J journal   Space talk/use"
    journal = "Journal"
    journal_empty = "Nothing written yet. Talk to people!"
    journal_updated = "Written down in your journal (J)."
    journal_keys = "Up/Down scroll   J / Esc close"
    new_world = "(Enter: a new world)"
    more = "Space"
    seed = "seed"

    def __init__(self, world):
        self.w = world

    def region(self, r):
        return self.w.names[r]

    def item(self, name):
        return name

    def npc(self, npc):
        return f"{npc.name} the {npc.kind}"

    def intro(self):
        return f"You set out from {self.region(self.w.start)}. Somewhere lies the {self.region(self.w.finish)}."

    def won(self):
        return f"You reached the {self.region(self.w.finish)}! The end."

    def found(self, item):
        return f"You found {_a(item)}!"

    def found_in(self, spot, item):
        return f"{SPOTS[spot.name].where.capitalize()} you find {_a(item)}!"

    def nothing_in(self, spot):
        return f"Nothing {SPOTS[spot.name].where}."

    def searched_already(self, spot):
        return "You've searched here already."

    def spot(self, spot):
        return SPOTS[spot.name].where.split(" ", 1)[1].removeprefix("a ").removeprefix("an ").removeprefix("the ")

    def made(self, item, ingredients):
        return f"You make {_a(item)} from {' and '.join(_a(i) for i in ingredients)}."

    def need_station(self, item, station):
        return f"To make {_a(item)} you need to be {STATION_TEXT[station]}."

    def nothing_to_craft(self):
        return "You have nothing to make anything from."

    def reaction(self, behaviour, obstacle):
        return behaviour.reaction.format(name=obstacle.name)

    def no_effect(self, item, obstacle):
        return f"The {item} does nothing to the {obstacle.name}."

    def nothing_to_use_on(self):
        return "Nothing to use it on."

    def blocks(self, obstacle, have_items=True):
        if have_items:
            return f"A {obstacle.name} blocks the way. (Space: use your selected item)"
        return f"A {obstacle.name} blocks the way. You have nothing to use on it."

    def gate_this_side(self):
        return "A gate, barred from this side. (Space: open it)"

    def gate_other_side(self):
        return "The gate is barred from the other side."

    def gate_opened(self):
        return "You lift the bar. The gate swings open."

    # --- dungeons and the fights in them (worldgen/dungeons.py, game/encounter.py) ------
    def went_down(self):
        return "You climb down into the dark."

    def came_up(self):
        return "You climb back up into the daylight."

    def fight_won(self):
        return "The fight is won. The way is clear."

    def fight_lost(self):
        return "Beaten, you fall back to the way out. They are still there."

    def fight_fled(self):
        return "You fall back to the way out. They are still there."

    def greeting(self, npc):
        return "Hello, traveller! What can I do for you?"

    def fact(self, fact):
        return fact.text            # filled in by the generator (puzzle.fact_text)

    # --- talking: topics and answers ---------------------------------------------------
    COMPASS = ["east", "north-east", "north", "north-west", "west", "south-west", "south", "south-east"]

    def topic_who(self):
        return "Who are you?"

    def topic_way(self):
        return "Where should I go?"

    def topic_bye(self):
        return "Goodbye."

    def topic_fact(self, fact):
        d = fact.data
        if fact.kind == "obstacle":
            return f"About the {self.w.edges[d['edge']].obstacle.name}"
        if fact.kind == "item":
            return f"Where is {_a(d['item'])}?"
        return f"How do I make {_a(d['item'])}?"

    def who(self, npc):
        return f"I'm {_a(npc.kind)}. I live here in {self.region(npc.region)}."

    def way(self, npc, compass, hops, next_region):
        if next_region is None:
            return f"You're already in the {self.region(self.w.finish)}!"
        far = "not far" if hops <= 2 else "far" if hops >= 6 else "some way"
        return (f"The {self.region(self.w.finish)} lies {far} to the {self.COMPASS[compass]}. "
                f"From here, the road goes through {self.region(next_region)}.")


# --- Ukrainian ---------------------------------------------------------------------
# Hard-stem adjectives: stem + ending by gender and case.
ADJ_END = {"nom": {"m": "ий", "f": "а", "n": "е", "pl": "і"},
           "gen": {"m": "ого", "f": "ої", "n": "ого", "pl": "их"},
           "loc": {"m": "ому", "f": "ій", "n": "ому", "pl": "их"}}


def N(nom, gen, loc, g):
    return {"nom": nom, "gen": gen, "loc": loc, "g": g}


# Same order as NAME_PARTS in worldgen/biomes.py (indices must line up).
UK_NAME_PARTS = {
    "meadow": (["Сонячн", "Вітрян", "Золот", "Конюшинов", "Тих", "Маков", "Довг"],
               [N("луг", "лугу", "лузі", "m"), N("поля", "полів", "полях", "pl"),
                N("пасовисько", "пасовиська", "пасовиську", "n"), N("галявина", "галявини", "галявині", "f"),
                N("левада", "левади", "леваді", "f")]),
    "oakwood": (["Жолудев"], [N("гай", "гаю", "гаю", "m")]),
    "forest": (["Шепітлив", "Темн", "Стар", "Мохов", "Сплутан", "Віков", "Совин"],
               [N("ліси", "лісів", "лісах", "pl"), N("ліс", "лісу", "лісі", "m"), N("хащі", "хащів", "хащах", "pl"),
                N("гай", "гаю", "гаю", "m"), N("діброва", "діброви", "діброві", "f")]),
    "swamp": (["Очеретян", "Туманн", "Кисл", "Жаб'яч", "Сір"],
              [N("болото", "болота", "болоті", "n"), N("трясовина", "трясовини", "трясовині", "f"),
               N("драговина", "драговини", "драговині", "f"), N("твань", "твані", "твані", "f")]),
    "lake": (["Склян", "Дзеркальн", "Срібн", "Тих", "Холодн", "Чапляч"],
             [N("озеро", "озера", "озері", "n"), N("плесо", "плеса", "плесі", "n"),
              N("став", "ставу", "ставі", "m"), N("вода", "води", "воді", "f")]),
    "hills": (["Вітрян", "Кам'ян", "Руд", "Сив", "Відлюдн", "Козяч"],
              [N("пагорби", "пагорбів", "пагорбах", "pl"), N("узгір'я", "узгір'я", "узгір'ї", "n"),
               N("горби", "горбів", "горбах", "pl"), N("скелі", "скель", "скелях", "pl"),
               N("висоти", "висот", "висотах", "pl")]),
    "ruins": (["Стар", "Занепал", "Забут", "Зруйнован", "Мовчазн"],
              [N("руїни", "руїн", "руїнах", "pl"), N("твердиня", "твердині", "твердині", "f"),
               N("мури", "мурів", "мурах", "pl"), N("абатство", "абатства", "абатстві", "n")]),
    "tower": (["Зорян", "Місячн", "Затоплен", "Крив"], [N("вежа", "вежі", "вежі", "f")]),
    "cave": (["Вовч", "Ведмеж"], [N("лігво", "лігва", "лігві", "n")]),         # under the ground (worldgen/dungeons.py)
    "tunnel": (["Потайн"], [N("лаз", "лазу", "лазі", "m")]),
    "cellar": (["Стар"], [N("льох", "льоху", "льоху", "m")]),
    "crypt": (["Забут"], [N("підземелля", "підземелля", "підземеллі", "n")]),
    "mine": (["Стар"], [N("шахта", "шахти", "шахті", "f")]),
    # villages: a proper name after the word "село", which is what gets declined
    "village": (["Млинівка", "Ясенівка", "Тернівка", "В'язівка", "Дубівка"], [N("село", "села", "селі", "n")]),
}

# --- the six lands (worldgen/lands.py, data/lands.json): a region is called by one of its land's
# adjectives and one of its kind's nouns. Same order as "adjectives" and each kind's "names" there.
UK_LAND_ADJS = {
    "lowlands": ["Сонячн", "Золот", "Тих", "Довг", "Млинов", "Тепл", "Широк", "Медов", "Пшеничн", "Церковн"],
    "kingless": ["Стар", "Занепал", "Забут", "Мовчазн", "Сір", "Втрачен", "Пуст", "Королівськ", "Тернов", "Холодн"],
    "marshes": ["Чорн", "Туманн", "Кисл", "Тих", "Гнил", "Затоплен", "Димн", "Потайн", "Очеретян", "Гірк"],
    "borderland": ["Вітрян", "Вицвіл", "Попеляст", "Тих", "Гол", "Горіл", "Сторожов", "Солом'ян", "Далек", "Гірк"],
    "orepass": ["Залізн", "Іржав", "Кам'ян", "Сив", "Холодн", "Крут", "Димн", "Вузьк", "Мідн", "Глух"],
    "highlands": ["Стар", "Смарагдов", "Чист", "Мохов", "Тих", "Вересов", "Висок", "Холодн", "Потайн", "Світл"],
}
_SELO = N("село", "села", "селі", "n")
UK_BIOME_NOUNS = {
    "meadow": [N("луг", "лугу", "лузі", "m"), N("пасовисько", "пасовиська", "пасовиську", "n"), N("левада", "левади", "леваді", "f")],
    "forest": [N("ліс", "лісу", "лісі", "m"), N("хащі", "хащів", "хащах", "pl"), N("гай", "гаю", "гаю", "m")],
    "hills": [N("пагорби", "пагорбів", "пагорбах", "pl"), N("горби", "горбів", "горбах", "pl")],
    "lake": [N("озеро", "озера", "озері", "n"), N("став", "ставу", "ставі", "m"), N("плесо", "плеса", "плесі", "n")],
    "swamp": [N("болото", "болота", "болоті", "n"), N("трясовина", "трясовини", "трясовині", "f"),
              N("драговина", "драговини", "драговині", "f")],
    "ruins": [N("руїни", "руїн", "руїнах", "pl"), N("абатство", "абатства", "абатстві", "n")],
    "tower": [N("вежа", "вежі", "вежі", "f")],
    "village": [_SELO], "abandoned_village": [_SELO], "burnt_village": [_SELO],
    "market_town": [N("містечко", "містечка", "містечку", "n")],
    "swamp_village": [N("селище", "селища", "селищі", "n")],
    "mining_village": [N("селище", "селища", "селищі", "n")],
    "oakwood": [N("діброва", "діброви", "діброві", "f"), N("дубняк", "дубняку", "дубняку", "m")],
    "farmland": [N("поля", "полів", "полях", "pl"), N("ниви", "нив", "нивах", "pl"), N("лани", "ланів", "ланах", "pl")],
    "orchard": [N("сад", "саду", "саду", "m")],
    "dark_forest": [N("ліс", "лісу", "лісі", "m"), N("хащі", "хащів", "хащах", "pl"), N("пуща", "пущі", "пущі", "f")],
    "rocky_hills": [N("скелі", "скель", "скелях", "pl"), N("кручі", "круч", "кручах", "pl")],
    "overgrown_meadow": [N("луг", "лугу", "лузі", "m"), N("переліг", "перелогу", "перелозі", "m"), N("пустка", "пустки", "пустці", "f")],
    "manor_ruins": [N("маєток", "маєтку", "маєтку", "m")],
    "fortress_ruins": [N("твердиня", "твердині", "твердині", "f"), N("фортеця", "фортеці", "фортеці", "f")],
    "barren_land": [N("пустище", "пустища", "пустищі", "n"), N("пустир", "пустиря", "пустирі", "m")],
    "peat_bog": [N("торфовище", "торфовища", "торфовищі", "n"), N("торф'яник", "торф'яника", "торф'янику", "m")],
    "flooded_forest": [N("вільшаник", "вільшаника", "вільшанику", "m"), N("ліс", "лісу", "лісі", "m")],
    "black_lake": [N("озеро", "озера", "озері", "n"), N("плесо", "плеса", "плесі", "n")],
    "sunken_ruins": [N("руїни", "руїн", "руїнах", "pl"), N("абатство", "абатства", "абатстві", "n")],
    "reedbed": [N("очерети", "очеретів", "очеретах", "pl"), N("плавні", "плавнів", "плавнях", "pl")],
    "grassland": [N("степ", "степу", "степу", "m"), N("рівнина", "рівнини", "рівнині", "f"), N("поле", "поля", "полі", "n")],
    "bare_hills": [N("пагорби", "пагорбів", "пагорбах", "pl"), N("горби", "горбів", "горбах", "pl"), N("висоти", "висот", "висотах", "pl")],
    "burnt_forest": [N("згарище", "згарища", "згарищі", "n"), N("ліс", "лісу", "лісі", "m")],
    "battlefield": [N("побоїще", "побоїща", "побоїщі", "n"), N("січа", "січі", "січі", "f")],
    "fortified_camp": [N("табір", "табору", "таборі", "m")],
    "outpost": [N("застава", "застави", "заставі", "f")],
    "gorge": [N("ущелина", "ущелини", "ущелині", "f"), N("яр", "яру", "яру", "m")],
    "quarry": [N("каменоломня", "каменоломні", "каменоломні", "f"), N("кар'єр", "кар'єру", "кар'єрі", "m")],
    "mountain_pass": [N("перевал", "перевалу", "перевалі", "m"), N("сідловина", "сідловини", "сідловині", "f")],
    "pine_forest": [N("бір", "бору", "бору", "m"), N("сосняк", "сосняку", "сосняку", "m")],
    "old_growth_forest": [N("праліс", "пралісу", "пралісі", "m"), N("пуща", "пущі", "пущі", "f")],
    "heathland": [N("пустище", "пустища", "пустищі", "n"), N("верещатник", "верещатника", "верещатнику", "m")],
    "upland_meadow": [N("полонина", "полонини", "полонині", "f"), N("луг", "лугу", "лузі", "m")],
    "mountain_lake": [N("плесо", "плеса", "плесі", "n"), N("озеро", "озера", "озері", "n")],
    "moss_bog": [N("болото", "болота", "болоті", "n"), N("мочар", "мочару", "мочарі", "m")],
    "spring_valley": [N("долина", "долини", "долині", "f")],
    "sacred_grove": [N("гай", "гаю", "гаю", "m")],
}
for _land in LANDS:
    for _kind, _k in LAND_KINDS.items():
        UK_NAME_PARTS[name_key(_land, _kind)] = (UK_NAME_PARTS["village"][0] if _k.get("settlement") else UK_LAND_ADJS[_land],
                                                UK_BIOME_NOUNS[_kind])
SETTLEMENTS = {"village"} | {name_key(_land, _kind) for _land in LANDS for _kind, _k in LAND_KINDS.items() if _k.get("settlement")}

# item -> (nom, acc, gen)
UK_ITEMS = {
    "axe": ("сокира", "сокиру", "сокири"), "sword": ("меч", "меч", "меча"),
    "torch": ("смолоскип", "смолоскип", "смолоскипа"), "lantern": ("ліхтар", "ліхтар", "ліхтаря"),
    "bucket of water": ("відро води", "відро води", "відра води"), "bread": ("хліб", "хліб", "хліба"),
    "apple": ("яблуко", "яблуко", "яблука"), "shovel": ("лопата", "лопату", "лопати"),
    "rope": ("мотузка", "мотузку", "мотузки"), "flute": ("сопілка", "сопілку", "сопілки"),
    "purse of gold": ("гаманець із золотом", "гаманець із золотом", "гаманця із золотом"),
    "gem": ("самоцвіт", "самоцвіт", "самоцвіту"),                   # finds in the dungeons
    "old coin": ("стара монета", "стару монету", "старої монети"),
    "pearl": ("перлина", "перлину", "перлини"),
    "gold nugget": ("золотий самородок", "золотий самородок", "золотого самородка"),
    "silver ring": ("срібний перстень", "срібний перстень", "срібного персня"),
    "bead necklace": ("намисто", "намисто", "намиста"),
    "stick": ("палиця", "палицю", "палиці"), "rag": ("ганчірка", "ганчірку", "ганчірки"),
    "bucket": ("відро", "відро", "відра"), "flour": ("борошно", "борошно", "борошна"),
}

# obstacle -> (nom, acc, gen, gender)
UK_OBSTACLES = {
    "fallen tree": ("повалене дерево", "повалене дерево", "поваленого дерева", "n"),
    "bramble thicket": ("колючий чагарник", "колючий чагарник", "колючого чагарника", "m"),
    "giant cobweb": ("велетенська павутина", "велетенську павутину", "велетенської павутини", "f"),
    "dark tunnel": ("темний тунель", "темний тунель", "темного тунелю", "m"),
    "roaring bonfire": ("ревуче вогнище", "ревуче вогнище", "ревучого вогнища", "n"),
    "hungry troll": ("голодний троль", "голодного троля", "голодного троля", "m"),
    "rockfall": ("кам'яний завал", "кам'яний завал", "кам'яного завалу", "m"),
    "sheer cliff": ("стрімка скеля", "стрімку скелю", "стрімкої скелі", "f"),
    "sleeping giant": ("сплячий велетень", "сплячого велетня", "сплячого велетня", "m"),
    "greedy guard": ("жадібний вартовий", "жадібного вартового", "жадібного вартового", "m"),
    "locked gate": ("замкнена брама", "замкнену браму", "замкненої брами", "f"),
}

# Present tense, so the verb never has to agree with the obstacle's gender.
UK_REACTIONS = {
    "Choppable": "Ви розрубуєте {acc} й відкочуєте колоди вбік.",
    "Burnable": "{Nom} спалахує й згорає дотла.",
    "Cuttable": "Ви прорубуєте прохід крізь {acc}.",
    "Dark": "Світло показує дорогу крізь {acc}.",
    "Douseable": "{Nom} шипить і гасне.",
    "Hungry": "{Nom} жадібно все з'їдає й задоволено йде геть.",
    "Diggable": "Ви прокопуєте прохід крізь {acc}.",
    "Climbable": "Ви прив'язуєте мотузку й видираєтеся на {acc}.",
    "Sleepy": "{Nom} зітхає під мелодію й, не прокидаючись, відкочується вбік.",
    "Bribable": "{Nom} ховає золото й дивиться в інший бік.",
    "Unlockable": "Ключ повертається. {Nom} відчиняється.",
}

# message -> infinitive ("it can be ...")
UK_WAYS = {"FIRE": "спалити", "CUT": "прорубати", "CHOP": "порубати", "LIGHT": "освітити",
           "WATER": "залити водою", "FOOD": "нагодувати", "DIG": "розкопати",
           "CLIMB": "здолати з мотузкою", "MUSIC": "приспати музикою", "GOLD": "підкупити"}
UK_STATIONS = {"water": "біля будь-якого озера чи болота", "oven": "біля сільської печі"}

# job -> (for a man, for a woman)
UK_KINDS = {
    "baker": ("пекар", "пекарка"), "farmer": ("селянин", "селянка"), "old woman": ("старий", "стара"),
    "blacksmith": ("коваль", "ковалиха"), "shepherd": ("пастух", "пастушка"),
    "beekeeper": ("пасічник", "пасічниця"), "woodcutter": ("дроворуб", "дроворубка"),
    "hunter": ("мисливець", "мисливиця"), "charcoal burner": ("вугляр", "вуглярка"),
    "herb witch": ("травник", "травниця"), "frog catcher": ("жаболов", "жаболовка"),
    "fisher": ("рибалка", "рибалка"), "ferryman": ("перевізник", "перевізниця"),
    "goatherd": ("козопас", "козопаска"), "hermit": ("самітник", "самітниця"),
    "miner": ("рудокоп", "рудокопка"), "scholar": ("учений", "учена"),
    "treasure hunter": ("шукач скарбів", "шукачка скарбів"), "ghost": ("привид", "привид"),
}
# first name -> (Ukrainian spelling, is a woman)
UK_NAMES = {
    "Ada": ("Ада", True), "Bram": ("Брам", False), "Cora": ("Кора", True), "Dunstan": ("Данстан", False),
    "Edda": ("Едда", True), "Finn": ("Фін", False), "Greta": ("Ґрета", True), "Hob": ("Гоб", False),
    "Ivo": ("Іво", False), "Jory": ("Джорі", False), "Kett": ("Кетт", True), "Lise": ("Ліза", True),
    "Mott": ("Мотт", False), "Nell": ("Нелл", True), "Oswin": ("Освін", False), "Pip": ("Піп", False),
    "Rook": ("Рук", False), "Sabe": ("Сейба", True), "Tamsin": ("Темсін", True), "Wyn": ("Вінн", True),
}


class Ukrainian(Text):
    title = "Мандрівник"
    controls = "Q/E предмет   C зробити   M мапа   J щоденник   Space говорити/діяти"
    journal = "Щоденник"
    journal_empty = "Поки що тут порожньо. Поговоріть з людьми!"
    journal_updated = "Записано в щоденник (J)."
    journal_keys = "Up/Down гортати   J / Esc закрити"
    new_world = "(Enter: новий світ)"
    more = "Space"
    seed = "світ"

    # --- names, declined -----------------------------------------------------------
    def region(self, r, case="nom"):
        biome, a, n = self.w.name_parts[r]
        adjs, nouns = UK_NAME_PARTS[biome]
        noun = nouns[n]
        if biome in SETTLEMENTS:
            return f"{noun[case]} {adjs[a]}"                 # "у селі Дубівка"
        return f"{adjs[a]}{ADJ_END[case][noun['g']]} {noun[case]}"

    def item(self, name, case=0):
        if name.startswith("key "):
            return ("ключ", "ключ", "ключа")[case] + " " + name[4:]      # the font has no "№"
        return UK_ITEMS[name][case]

    def obstacle(self, obstacle, case=0):
        return UK_OBSTACLES[obstacle.name][case]

    def npc(self, npc):
        name, woman = UK_NAMES[npc.name]
        return f"{name}, {UK_KINDS[npc.kind][woman]}"

    # --- lines --------------------------------------------------------------------------
    def intro(self):
        return f"Ви вирушаєте {z(self.region(self.w.start, 'gen'))}. Десь попереду — {self.region(self.w.finish)}."

    def won(self):
        return f"Ви дісталися до {self.region(self.w.finish, 'gen')}! Кінець."

    def found(self, item):
        return f"Ви знайшли {self.item(item, 1)}!"

    def found_in(self, spot, item):
        return f"{cap(SPOTS[spot.name].uk_where)} ви знаходите {self.item(item, 1)}!"

    def nothing_in(self, spot):
        return f"{cap(SPOTS[spot.name].uk_where)} нічого немає."

    def searched_already(self, spot):
        return "Тут ви вже шукали."

    def spot(self, spot):
        return SPOTS[spot.name].uk

    def made(self, item, ingredients):
        parts = and_([self.item(i, 2) for i in ingredients])
        return f"Ви зробили {self.item(item, 1)} {z(parts)}."

    def need_station(self, item, station):
        return f"Щоб зробити {self.item(item, 1)}, треба бути {UK_STATIONS[station]}."

    def nothing_to_craft(self):
        return "Вам нема з чого щось зробити."

    def reaction(self, behaviour, obstacle):
        return UK_REACTIONS[behaviour.__name__].format(
            Nom=cap(self.obstacle(obstacle)), acc=self.obstacle(obstacle, 1))

    def no_effect(self, item, obstacle):
        return f"{cap(self.item(item))} не допомагає проти {self.obstacle(obstacle, 2)}."

    def nothing_to_use_on(self):
        return "Тут нема на чому це застосувати."

    def blocks(self, obstacle, have_items=True):
        if have_items:
            return f"{cap(self.obstacle(obstacle))} перегороджує шлях. (Space: застосувати вибраний предмет)"
        return f"{cap(self.obstacle(obstacle))} перегороджує шлях. Поки що вам нічим тут зарадити."

    def gate_this_side(self):
        return "Брама, засунута на засув з цього боку. (Space: відчинити)"

    def gate_other_side(self):
        return "Брама засунута з іншого боку."

    def gate_opened(self):
        return "Ви відсуваєте засув. Брама відчиняється."

    def went_down(self):
        return "Ви спускаєтесь у темряву."

    def came_up(self):
        return "Ви вибираєтесь нагору, на світло."

    def fight_won(self):
        return "Бій виграно. Шлях вільний."

    def fight_lost(self):
        return "Вас побито, ви відступаєте до виходу. Вони досі там."

    def fight_fled(self):
        return "Ви відступаєте до виходу. Вони досі там."

    def greeting(self, npc):
        return "Добридень! Чим можу допомогти?"

    def fact(self, fact):
        d = fact.data
        if fact.kind == "obstacle":
            o = self.w.edges[d["edge"]].obstacle
            ways = [UK_WAYS[m] for m in sorted(o.handles) if m in UK_WAYS] or ["відімкнути потрібним ключем"]
            it = "Її" if UK_OBSTACLES[o.name][3] == "f" else "Його"
            return (f"{cap(self.obstacle(o))} перегороджує шлях {z(self.region(d['near'], 'gen'))} "
                    f"до {self.region(d['far'], 'gen')}. {it} можна {' або '.join(ways)}.")
        if fact.kind == "item":
            spot = self.w.spot_of(d["item"])
            if spot is not None:
                return f"У {self.region(d['region'], 'loc')} {self.item(d['item'])} лежить {SPOTS[spot.name].uk_where}."
            return f"Десь у {self.region(d['region'], 'loc')} є {self.item(d['item'])}."
        r = self.w.crafted[d["item"]]
        parts = and_([self.item(i, 2) for i in r.ingredients])
        where = f" {UK_STATIONS[r.station]}" if r.station else ""
        return f"{cap(self.item(d['item']))} можна зробити {z(parts)}{where}."


    # --- talking ---------------------------------------------------------------------------
    COMPASS = ["на сході", "на північному сході", "на півночі", "на північному заході",
               "на заході", "на південному заході", "на півдні", "на південному сході"]

    def topic_who(self):
        return "Хто ти?"

    def topic_way(self):
        return "Куди мені йти?"

    def topic_bye(self):
        return "Бувай."

    def topic_fact(self, fact):
        d = fact.data
        if fact.kind == "obstacle":
            return f"Про {self.obstacle(self.w.edges[d['edge']].obstacle, 1)}"
        if fact.kind == "item":
            return f"Де знайти {self.item(d['item'], 1)}?"
        return f"Як зробити {self.item(d['item'], 1)}?"

    def who(self, npc):
        name, woman = UK_NAMES[npc.name]
        return f"Я {UK_KINDS[npc.kind][woman]}, живу тут, у {self.region(npc.region, 'loc')}."

    def way(self, npc, compass, hops, next_region):
        if next_region is None:
            return f"Ти вже тут — це {self.region(self.w.finish)}!"
        far = "зовсім недалеко" if hops <= 2 else "далеко" if hops >= 6 else "не так і далеко"
        return (f"{cap(self.region(self.w.finish))} — {far}, {self.COMPASS[compass]} звідси. "
                f"Дорога туди веде до {self.region(next_region, 'gen')}.")


# --- Russian ---------------------------------------------------------------------------
# An adjective is (stem, type); the type picks its endings. "hard" старый, "hard_o" золотой
# (stressed), "velar" тихий (after г, к, х), "velar_o" глухой, "sib" рыжий / шепчущий (after
# ж, ш, ч, щ), "poss" козий / лягушачий (with ь). Cases: nom, acc, gen, loc; acc differs from
# nom only for the feminine (every region noun is a thing, never a living being).
RU_ADJ_END = {
    "hard": {"nom": ("ый", "ая", "ое", "ые"), "acc": ("ый", "ую", "ое", "ые"),
             "gen": ("ого", "ой", "ого", "ых"), "loc": ("ом", "ой", "ом", "ых")},
    "velar": {"nom": ("ий", "ая", "ое", "ие"), "acc": ("ий", "ую", "ое", "ие"),
              "gen": ("ого", "ой", "ого", "их"), "loc": ("ом", "ой", "ом", "их")},
    "sib": {"nom": ("ий", "ая", "ее", "ие"), "acc": ("ий", "ую", "ее", "ие"),
            "gen": ("его", "ей", "его", "их"), "loc": ("ем", "ей", "ем", "их")},
    "poss": {"nom": ("ий", "ья", "ье", "ьи"), "acc": ("ий", "ью", "ье", "ьи"),
             "gen": ("ьего", "ьей", "ьего", "ьих"), "loc": ("ьем", "ьей", "ьем", "ьих")},
}
RU_GENDERS = ("m", "f", "n", "pl")


def ru_adj(adj, case, g):
    stem, kind = adj
    base = kind.removesuffix("_o")
    end = RU_ADJ_END[base][case][RU_GENDERS.index(g)]
    if kind.endswith("_o") and g == "m" and case in ("nom", "acc"):
        end = "ой"                                            # золотой, глухой, седой
    return stem + end


def RN(nom, gen, loc, g, prep="в", acc=None):
    """A noun with its forms; prep is the one it takes for "in" (в лесу, на лугу)."""
    return {"nom": nom, "acc": acc or nom, "gen": gen, "loc": loc, "g": g, "prep": prep}


H, HO, V, VO, SB, P = "hard", "hard_o", "velar", "velar_o", "sib", "poss"
# Same order as NAME_PARTS in worldgen/biomes.py (indices must line up).
RU_NAME_PARTS = {
    "meadow": ([("Солнечн", H), ("Ветрен", H), ("Золот", HO), ("Клеверн", H), ("Тих", V), ("Маков", H), ("Долг", V)],
               [RN("луг", "луга", "лугу", "m", "на"), RN("поля", "полей", "полях", "pl", "в"),
                RN("пастбище", "пастбища", "пастбище", "n", "на"),
                RN("поляна", "поляны", "поляне", "f", "на", "поляну"), RN("выгон", "выгона", "выгоне", "m", "на")]),
    "oakwood": ([("Желудёв", H)], [RN("роща", "рощи", "роще", "f", "в", "рощу")]),
    "forest": ([("Шепчущ", SB), ("Тёмн", H), ("Стар", H), ("Мшист", H), ("Спутанн", H), ("Веков", HO), ("Совин", H)],
               [RN("леса", "лесов", "лесах", "pl"), RN("лес", "леса", "лесу", "m"), RN("чаща", "чащи", "чаще", "f", "в", "чащу"),
                RN("роща", "рощи", "роще", "f", "в", "рощу"), RN("дубрава", "дубравы", "дубраве", "f", "в", "дубраву")]),
    "swamp": ([("Камышов", H), ("Туманн", H), ("Кисл", H), ("Лягушач", P), ("Сер", H)],
              [RN("болото", "болота", "болоте", "n", "на"), RN("трясина", "трясины", "трясине", "f", "в", "трясину"),
               RN("топь", "топи", "топи", "f"), RN("мшара", "мшары", "мшаре", "f", "на", "мшару")]),
    "lake": ([("Стеклянн", H), ("Зеркальн", H), ("Серебрян", H), ("Тих", V), ("Холодн", H), ("Журавлин", H)],
             [RN("озеро", "озера", "озере", "n", "на"), RN("плёс", "плёса", "плёсе", "m", "на"),
              RN("пруд", "пруда", "пруду", "m", "на"), RN("заводь", "заводи", "заводи", "f")]),
    "hills": ([("Ветрен", H), ("Каменн", H), ("Рыж", SB), ("Сед", HO), ("Глух", VO), ("Коз", P)],
              [RN("холмы", "холмов", "холмах", "pl", "на"), RN("взгорье", "взгорья", "взгорье", "n", "на"),
               RN("бугры", "бугров", "буграх", "pl", "на"), RN("скалы", "скал", "скалах", "pl"),
               RN("высоты", "высот", "высотах", "pl", "на")]),
    "ruins": ([("Стар", H), ("Павш", SB), ("Забыт", H), ("Разрушенн", H), ("Безмолвн", H)],
              [RN("руины", "руин", "руинах", "pl"), RN("твердыня", "твердыни", "твердыне", "f", "в", "твердыню"),
               RN("стены", "стен", "стенах", "pl"), RN("аббатство", "аббатства", "аббатстве", "n")]),
    "tower": ([("Звёздн", H), ("Лунн", H), ("Затопленн", H), ("Крив", H)],
              [RN("башня", "башни", "башне", "f", "в", "башню")]),
    "cave": ([("Волч", P), ("Медвеж", P)], [RN("логово", "логова", "логове", "n")]),
    "tunnel": ([("Потайн", HO)], [RN("лаз", "лаза", "лазе", "m")]),
    "cellar": ([("Стар", H)], [RN("погреб", "погреба", "погребе", "m")]),
    "crypt": ([("Забыт", H)], [RN("подземелье", "подземелья", "подземелье", "n")]),
    "mine": ([("Стар", H)], [RN("шахта", "шахты", "шахте", "f", "в", "шахту")]),
    # villages: a proper name after the word "село", which is what gets declined
    "village": (["Мельниковка", "Ясеновка", "Терновка", "Вязовка", "Дубовка"], [RN("село", "села", "селе", "n")]),
}

# item -> (nom, acc, gen)
# --- the six lands: as UK_LAND_ADJS / UK_BIOME_NOUNS above
RU_LAND_ADJS = {
    "lowlands": [("Солнечн", H), ("Золот", HO), ("Тих", V), ("Долг", V), ("Мельничн", H), ("Тёпл", H), ("Широк", V),
                 ("Медов", H), ("Пшеничн", H), ("Церковн", H)],
    "kingless": [("Стар", H), ("Павш", SB), ("Забыт", H), ("Безмолвн", H), ("Сер", H), ("Потерянн", H), ("Пуст", HO),
                 ("Королевск", V), ("Тернов", H), ("Холодн", H)],
    "marshes": [("Чёрн", H), ("Туманн", H), ("Кисл", H), ("Тих", V), ("Гнил", HO), ("Затопленн", H), ("Дымн", H),
                ("Потайн", HO), ("Камышов", H), ("Горьк", V)],
    "borderland": [("Ветрен", H), ("Выцветш", SB), ("Пепельн", H), ("Тих", V), ("Гол", H), ("Горел", H), ("Сторожев", HO),
                   ("Соломенн", H), ("Далёк", V), ("Горьк", V)],
    "orepass": [("Железн", H), ("Ржав", H), ("Каменн", H), ("Сед", HO), ("Холодн", H), ("Крут", HO), ("Дымн", H),
                ("Узк", V), ("Медн", H), ("Глух", VO)],
    "highlands": [("Стар", H), ("Изумрудн", H), ("Чист", H), ("Мохов", HO), ("Тих", V), ("Вересков", H), ("Высок", V),
                  ("Холодн", H), ("Потайн", HO), ("Светл", H)],
}
_RU_SELO = RN("село", "села", "селе", "n")
_RU_LES = RN("лес", "леса", "лесу", "m")
RU_BIOME_NOUNS = {
    "meadow": [RN("луг", "луга", "лугу", "m", "на"), RN("пастбище", "пастбища", "пастбище", "n", "на"), RN("выгон", "выгона", "выгоне", "m", "на")],
    "forest": [_RU_LES, RN("чаща", "чащи", "чаще", "f", "в", "чащу"), RN("роща", "рощи", "роще", "f", "в", "рощу")],
    "hills": [RN("холмы", "холмов", "холмах", "pl", "на"), RN("бугры", "бугров", "буграх", "pl", "на")],
    "lake": [RN("озеро", "озера", "озере", "n", "на"), RN("пруд", "пруда", "пруду", "m", "на"), RN("плёс", "плёса", "плёсе", "m", "на")],
    "swamp": [RN("болото", "болота", "болоте", "n", "на"), RN("трясина", "трясины", "трясине", "f", "в", "трясину"), RN("топь", "топи", "топи", "f")],
    "ruins": [RN("руины", "руин", "руинах", "pl"), RN("аббатство", "аббатства", "аббатстве", "n")],
    "tower": [RN("башня", "башни", "башне", "f", "в", "башню")],
    "village": [_RU_SELO], "abandoned_village": [_RU_SELO], "burnt_village": [_RU_SELO],
    "market_town": [RN("городок", "городка", "городке", "m")],
    "swamp_village": [RN("посёлок", "посёлка", "посёлке", "m")],
    "mining_village": [RN("посёлок", "посёлка", "посёлке", "m")],
    "oakwood": [RN("дубрава", "дубравы", "дубраве", "f", "в", "дубраву"), RN("дубняк", "дубняка", "дубняке", "m")],
    "farmland": [RN("поля", "полей", "полях", "pl", "в"), RN("нивы", "нив", "нивах", "pl", "на"), RN("пашни", "пашен", "пашнях", "pl", "на")],
    "orchard": [RN("сад", "сада", "саду", "m")],
    "dark_forest": [_RU_LES, RN("чаща", "чащи", "чаще", "f", "в", "чащу"), RN("пуща", "пущи", "пуще", "f", "в", "пущу")],
    "rocky_hills": [RN("скалы", "скал", "скалах", "pl"), RN("кручи", "круч", "кручах", "pl", "на")],
    "overgrown_meadow": [RN("луг", "луга", "лугу", "m", "на"), RN("залежь", "залежи", "залежи", "f", "на"), RN("заросли", "зарослей", "зарослях", "pl")],
    "manor_ruins": [RN("усадьба", "усадьбы", "усадьбе", "f", "в", "усадьбу")],
    "fortress_ruins": [RN("твердыня", "твердыни", "твердыне", "f", "в", "твердыню"), RN("крепость", "крепости", "крепости", "f")],
    "barren_land": [RN("пустошь", "пустоши", "пустоши", "f", "на"), RN("пустырь", "пустыря", "пустыре", "m", "на")],
    "peat_bog": [RN("торфяник", "торфяника", "торфянике", "m", "на"), RN("мочажина", "мочажины", "мочажине", "f", "в", "мочажину")],
    "flooded_forest": [RN("ольшаник", "ольшаника", "ольшанике", "m"), _RU_LES],
    "black_lake": [RN("озеро", "озера", "озере", "n", "на"), RN("омут", "омута", "омуте", "m")],
    "sunken_ruins": [RN("руины", "руин", "руинах", "pl"), RN("аббатство", "аббатства", "аббатстве", "n")],
    "reedbed": [RN("камыши", "камышей", "камышах", "pl"), RN("плавни", "плавней", "плавнях", "pl")],
    "grassland": [RN("степь", "степи", "степи", "f"), RN("равнина", "равнины", "равнине", "f", "на", "равнину"), RN("поле", "поля", "поле", "n", "на")],
    "bare_hills": [RN("холмы", "холмов", "холмах", "pl", "на"), RN("бугры", "бугров", "буграх", "pl", "на"), RN("высоты", "высот", "высотах", "pl", "на")],
    "burnt_forest": [RN("гарь", "гари", "гари", "f", "на"), _RU_LES],
    "battlefield": [RN("побоище", "побоища", "побоище", "n", "на"), RN("сеча", "сечи", "сече", "f", "на", "сечу")],
    "fortified_camp": [RN("лагерь", "лагеря", "лагере", "m")],
    "outpost": [RN("застава", "заставы", "заставе", "f", "на", "заставу")],
    "gorge": [RN("ущелье", "ущелья", "ущелье", "n"), RN("теснина", "теснины", "теснине", "f", "в", "теснину")],
    "quarry": [RN("каменоломня", "каменоломни", "каменоломне", "f", "в", "каменоломню"), RN("карьер", "карьера", "карьере", "m")],
    "mountain_pass": [RN("перевал", "перевала", "перевале", "m", "на"), RN("седловина", "седловины", "седловине", "f", "на", "седловину")],
    "pine_forest": [RN("бор", "бора", "бору", "m"), RN("сосняк", "сосняка", "сосняке", "m")],
    "old_growth_forest": [RN("пуща", "пущи", "пуще", "f", "в", "пущу"), _RU_LES],
    "heathland": [RN("пустошь", "пустоши", "пустоши", "f", "на"), RN("верещатник", "верещатника", "верещатнике", "m", "на")],
    "upland_meadow": [RN("поляна", "поляны", "поляне", "f", "на", "поляну"), RN("луг", "луга", "лугу", "m", "на")],
    "mountain_lake": [RN("плёс", "плёса", "плёсе", "m", "на"), RN("озеро", "озера", "озере", "n", "на")],
    "moss_bog": [RN("болото", "болота", "болоте", "n", "на"), RN("мшара", "мшары", "мшаре", "f", "на", "мшару")],
    "spring_valley": [RN("долина", "долины", "долине", "f", "в", "долину")],
    "sacred_grove": [RN("роща", "рощи", "роще", "f", "в", "рощу")],
}
for _land in LANDS:
    for _kind, _k in LAND_KINDS.items():
        RU_NAME_PARTS[name_key(_land, _kind)] = (RU_NAME_PARTS["village"][0] if _k.get("settlement") else RU_LAND_ADJS[_land],
                                                RU_BIOME_NOUNS[_kind])

RU_ITEMS = {
    "axe": ("топор", "топор", "топора"), "sword": ("меч", "меч", "меча"),
    "torch": ("факел", "факел", "факела"), "lantern": ("фонарь", "фонарь", "фонаря"),
    "bucket of water": ("ведро воды", "ведро воды", "ведра воды"), "bread": ("хлеб", "хлеб", "хлеба"),
    "apple": ("яблоко", "яблоко", "яблока"), "shovel": ("лопата", "лопату", "лопаты"),
    "rope": ("верёвка", "верёвку", "верёвки"), "flute": ("дудочка", "дудочку", "дудочки"),
    "purse of gold": ("кошель с золотом", "кошель с золотом", "кошеля с золотом"),
    "gem": ("самоцвет", "самоцвет", "самоцвета"),
    "old coin": ("старая монета", "старую монету", "старой монеты"),
    "pearl": ("жемчужина", "жемчужину", "жемчужины"),
    "gold nugget": ("золотой самородок", "золотой самородок", "золотого самородка"),
    "silver ring": ("серебряный перстень", "серебряный перстень", "серебряного перстня"),
    "bead necklace": ("бусы", "бусы", "бус"),
    "stick": ("палка", "палку", "палки"), "rag": ("тряпка", "тряпку", "тряпки"),
    "bucket": ("ведро", "ведро", "ведра"), "flour": ("мука", "муку", "муки"),
}

# obstacle -> (nom, acc, gen, gender)
RU_OBSTACLES = {
    "fallen tree": ("поваленное дерево", "поваленное дерево", "поваленного дерева", "n"),
    "bramble thicket": ("колючий кустарник", "колючий кустарник", "колючего кустарника", "m"),
    "giant cobweb": ("огромная паутина", "огромную паутину", "огромной паутины", "f"),
    "dark tunnel": ("тёмный туннель", "тёмный туннель", "тёмного туннеля", "m"),
    "roaring bonfire": ("ревущий костёр", "ревущий костёр", "ревущего костра", "m"),
    "hungry troll": ("голодный тролль", "голодного тролля", "голодного тролля", "m"),
    "rockfall": ("каменный завал", "каменный завал", "каменного завала", "m"),
    "sheer cliff": ("отвесная скала", "отвесную скалу", "отвесной скалы", "f"),
    "sleeping giant": ("спящий великан", "спящего великана", "спящего великана", "m"),
    "greedy guard": ("жадный стражник", "жадного стражника", "жадного стражника", "m"),
    "locked gate": ("запертые ворота", "запертые ворота", "запертых ворот", "pl"),
}

# Present tense, so the verb agrees only in number; the obstacle is the object wherever it
# may be plural (the gate only unlocks).
RU_REACTIONS = {
    "Choppable": "Вы разрубаете {acc} и откатываете брёвна в сторону.",
    "Burnable": "Вы поджигаете {acc}, и огонь съедает всё дотла.",
    "Cuttable": "Вы прорубаете проход сквозь {acc}.",
    "Dark": "Свет показывает дорогу сквозь {acc}.",
    "Douseable": "Вы заливаете {acc} водой: шипение, пар, и огня больше нет.",
    "Hungry": "{Nom} жадно всё съедает и, довольно урча, уходит прочь.",
    "Diggable": "Вы прокапываете проход сквозь {acc}.",
    "Climbable": "Вы привязываете верёвку и взбираетесь на {acc}.",
    "Sleepy": "{Nom} вздыхает под мелодию и, не просыпаясь, откатывается в сторону.",
    "Bribable": "{Nom} прячет золото и смотрит в другую сторону.",
    "Unlockable": "Ключ поворачивается в замке, и путь свободен.",
}

# message -> infinitive ("it can be ...")
RU_WAYS = {"FIRE": "сжечь", "CUT": "прорубить", "CHOP": "изрубить", "LIGHT": "осветить",
           "WATER": "залить водой", "FOOD": "накормить", "DIG": "раскопать",
           "CLIMB": "одолеть с верёвкой", "MUSIC": "усыпить музыкой", "GOLD": "подкупить"}
RU_STATIONS = {"water": "у любого озера или болота", "oven": "у деревенской печи"}

# job -> (for a man, for a woman)
RU_KINDS = {
    "baker": ("пекарь", "пекарша"), "farmer": ("крестьянин", "крестьянка"), "old woman": ("старик", "старуха"),
    "blacksmith": ("кузнец", "кузнечиха"), "shepherd": ("пастух", "пастушка"),
    "beekeeper": ("пасечник", "пасечница"), "woodcutter": ("дровосек", "дровосечка"),
    "hunter": ("охотник", "охотница"), "charcoal burner": ("угольщик", "угольщица"),
    "herb witch": ("травник", "травница"), "frog catcher": ("лягушатник", "лягушатница"),
    "fisher": ("рыбак", "рыбачка"), "ferryman": ("перевозчик", "перевозчица"),
    "goatherd": ("козопас", "козопаска"), "hermit": ("отшельник", "отшельница"),
    "miner": ("рудокоп", "рудокопка"), "scholar": ("учёный", "учёная"),
    "treasure hunter": ("искатель сокровищ", "искательница сокровищ"), "ghost": ("призрак", "призрак"),
}
# first name -> Russian spelling (whether it is a woman: UK_NAMES)
RU_NAMES = {
    "Ada": "Ада", "Bram": "Брам", "Cora": "Кора", "Dunstan": "Данстан", "Edda": "Эдда", "Finn": "Финн",
    "Greta": "Грета", "Hob": "Хоб", "Ivo": "Иво", "Jory": "Джори", "Kett": "Кетт", "Lise": "Лиза",
    "Mott": "Мотт", "Nell": "Нелл", "Oswin": "Освин", "Pip": "Пип", "Rook": "Рук", "Sabe": "Сейба",
    "Tamsin": "Тамсин", "Wyn": "Винн",
}

# spot -> (what it is, where: "в лодке")
RU_SPOTS = {
    "shed": ("сарай", "в сарае"), "barn": ("амбар", "в амбаре"), "smithy": ("кузница", "в кузнице"),
    "kitchen": ("кухня", "на кухне"), "cellar": ("погреб", "в погребе"), "well": ("колодец", "у колодца"),
    "inn": ("трактир", "в трактире"), "attic": ("чердак", "на чердаке"), "garden": ("огород", "в огороде"),
    "market_stall": ("лавка", "в лавке"), "chicken_coop": ("курятник", "в курятнике"),
    "chapel": ("часовня", "в часовне"), "stable": ("конюшня", "в конюшне"),
    "workshop": ("плотницкая мастерская", "в плотницкой мастерской"), "orchard": ("сад", "в саду"),
    "haystack": ("стог сена", "в стоге сена"), "apiary": ("пасека", "на пасеке"),
    "scarecrow": ("пугало", "на пугале"), "shepherd_hut": ("пастуший шалаш", "в пастушьем шалаше"),
    "windmill": ("мельница", "на мельнице"),
    "shrine": ("придорожная часовенка", "у придорожной часовенки"), "field_edge": ("межа", "на меже"),
    "old_cart": ("старая телега", "на старой телеге"), "flower_patch": ("цветы", "среди цветов"),
    "hollow_tree": ("дупло", "в дупле"), "stump": ("старый пень", "у старого пня"),
    "hunter_lodge": ("охотничья избушка", "в охотничьей избушке"),
    "woodcutter_camp": ("лагерь лесорубов", "в лагере лесорубов"),
    "charcoal_pit": ("угольная яма", "у угольной ямы"), "bird_nest": ("птичье гнездо", "в птичьем гнезде"),
    "mushroom_ring": ("ведьмин круг", "в ведьмином круге"), "fox_den": ("лисья нора", "в лисьей норе"),
    "old_campfire": ("старое кострище", "у старого кострища"), "berry_bushes": ("ягодник", "в ягоднике"),
    "witch_hut": ("избушка травницы", "в избушке травницы"),
    "sunken_cart": ("увязшая телега", "в увязшей телеге"), "tussock": ("кочка", "на кочке"),
    "rotten_log": ("трухлявое бревно", "под трухлявым бревном"), "reed_bed": ("камыши", "в камышах"),
    "walkway": ("мостки", "на мостках"), "boat": ("лодка", "в лодке"), "pier": ("причал", "на причале"),
    "fisher_hut": ("рыбацкая хижина", "в рыбацкой хижине"), "shore": ("берег", "на берегу"),
    "net_racks": ("шесты с сетями", "на шестах с сетями"), "shallows": ("отмель", "на отмели"),
    "mine": ("рудник", "в руднике"), "cave": ("пещера", "в пещере"), "goat_pen": ("козий загон", "в козьем загоне"),
    "hermit_cell": ("келья отшельника", "в келье отшельника"), "cairn": ("каменная горка", "под каменной горкой"),
    "quarry": ("каменоломня", "в каменоломне"), "eagle_nest": ("орлиное гнездо", "в орлином гнезде"),
    "spring": ("родник", "у родника"), "crypt": ("склеп", "в склепе"),
    "collapsed_cellar": ("заваленный погреб", "в заваленном погребе"),
    "old_library": ("старая библиотека", "в старой библиотеке"), "armory": ("оружейная", "в оружейной"),
    "altar": ("алтарь", "на алтаре"), "dry_well": ("сухой колодец", "в сухом колодце"),
    "rubble": ("груда обломков", "среди обломков"), "chest": ("старый сундук", "в старом сундуке"),
}


def in_(prep, word):
    """"в" before a word, "во" before в / ф plus a consonant (во Вторых...); "на" as is."""
    if prep == "в" and len(word) > 1 and word[0].lower() in "вф" and word[1].lower() not in "аеёиоуыэюя":
        prep = "во"
    return f"{prep} {word}"


class Russian(Text):
    title = "Странник"
    controls = "Q/E предмет   C сделать   M карта   J дневник   Space говорить/действовать"
    journal = "Дневник"
    journal_empty = "Пока здесь пусто. Поговорите с людьми!"
    journal_updated = "Записано в дневник (J)."
    journal_keys = "Up/Down листать   J / Esc закрыть"
    new_world = "(Enter: новый мир)"
    more = "Space"
    seed = "мир"

    # --- names, declined -----------------------------------------------------------
    def region(self, r, case="nom"):
        biome, a, n = self.w.name_parts[r]
        adjs, nouns = RU_NAME_PARTS[biome]
        noun = nouns[n]
        if biome in SETTLEMENTS:
            return f"{noun[case]} {adjs[a]}"                 # "в селе Дубовка"
        return f"{ru_adj(adjs[a], case, noun['g'])} {noun[case]}"

    def in_region(self, r):
        """"на Золотом лугу", "в Тёмном лесу", "в селе Дубовка"."""
        biome, a, n = self.w.name_parts[r]
        return in_(RU_NAME_PARTS[biome][1][n]["prep"], self.region(r, "loc"))

    def item(self, name, case=0):
        if name.startswith("key "):
            return ("ключ", "ключ", "ключа")[case] + " " + name[4:]      # the font has no "№"
        return RU_ITEMS[name][case]

    def obstacle(self, obstacle, case=0):
        return RU_OBSTACLES[obstacle.name][case]

    def _verb(self, obstacle, one, many):
        return many if RU_OBSTACLES[obstacle.name][3] == "pl" else one

    def npc(self, npc):
        woman = UK_NAMES[npc.name][1]
        return f"{RU_NAMES[npc.name]}, {RU_KINDS[npc.kind][woman]}"

    # --- lines --------------------------------------------------------------------------
    def intro(self):
        return f"Вы выходите в путь из {self.region(self.w.start, 'gen')}. Где-то впереди — {self.region(self.w.finish)}."

    def won(self):
        return f"Вы добрались до {self.region(self.w.finish, 'gen')}! Конец."

    def found(self, item):
        return f"Вы нашли {self.item(item, 1)}!"

    def found_in(self, spot, item):
        return f"{cap(RU_SPOTS[spot.name][1])} вы находите {self.item(item, 1)}!"

    def nothing_in(self, spot):
        return f"{cap(RU_SPOTS[spot.name][1])} ничего нет."

    def searched_already(self, spot):
        return "Здесь вы уже искали."

    def spot(self, spot):
        return RU_SPOTS[spot.name][0]

    def made(self, item, ingredients):
        parts = " и ".join(self.item(i, 2) for i in ingredients)
        return f"Вы сделали {self.item(item, 1)} из {parts}."

    def need_station(self, item, station):
        return f"Чтобы сделать {self.item(item, 1)}, нужно быть {RU_STATIONS[station]}."

    def nothing_to_craft(self):
        return "Вам не из чего что-нибудь сделать."

    def reaction(self, behaviour, obstacle):
        return RU_REACTIONS[behaviour.__name__].format(
            Nom=cap(self.obstacle(obstacle)), acc=self.obstacle(obstacle, 1))

    def no_effect(self, item, obstacle):
        return f"{cap(self.item(item))} не помогает против {self.obstacle(obstacle, 2)}."

    def nothing_to_use_on(self):
        return "Здесь не на чем это применить."

    def blocks(self, obstacle, have_items=True):
        head = f"{cap(self.obstacle(obstacle))} {self._verb(obstacle, 'преграждает', 'преграждают')} путь."
        if have_items:
            return f"{head} (Space: применить выбранный предмет)"
        return f"{head} Пока вам нечем тут помочь."

    def gate_this_side(self):
        return "Ворота, запертые на засов с этой стороны. (Space: открыть)"

    def gate_other_side(self):
        return "Ворота заперты с другой стороны."

    def gate_opened(self):
        return "Вы отодвигаете засов. Ворота открываются."

    def went_down(self):
        return "Вы спускаетесь в темноту."

    def came_up(self):
        return "Вы выбираетесь наверх, на свет."

    def fight_won(self):
        return "Бой выигран. Путь свободен."

    def fight_lost(self):
        return "Вас побили, вы отступаете к выходу. Они всё ещё там."

    def fight_fled(self):
        return "Вы отступаете к выходу. Они всё ещё там."

    def greeting(self, npc):
        return "Добрый день! Чем могу помочь?"

    def fact(self, fact):
        d = fact.data
        if fact.kind == "obstacle":
            o = self.w.edges[d["edge"]].obstacle
            ways = [RU_WAYS[m] for m in sorted(o.handles) if m in RU_WAYS] or ["отпереть нужным ключом"]
            it = {"f": "Её", "pl": "Их"}.get(RU_OBSTACLES[o.name][3], "Его")
            return (f"{cap(self.obstacle(o))} {self._verb(o, 'преграждает', 'преграждают')} путь "
                    f"из {self.region(d['near'], 'gen')} до {self.region(d['far'], 'gen')}. "
                    f"{it} можно {' или '.join(ways)}.")
        if fact.kind == "item":
            spot = self.w.spot_of(d["item"])
            if spot is not None:
                return f"{cap(self.in_region(d['region']))} {self.item(d['item'])} лежит {RU_SPOTS[spot.name][1]}."
            return f"Где-то {self.in_region(d['region'])} есть {self.item(d['item'])}."
        r = self.w.crafted[d["item"]]
        parts = " и ".join(self.item(i, 2) for i in r.ingredients)
        where = f" {RU_STATIONS[r.station]}" if r.station else ""
        return f"{cap(self.item(d['item']))} можно сделать из {parts}{where}."

    # --- talking ---------------------------------------------------------------------------
    COMPASS = ["на востоке", "на северо-востоке", "на севере", "на северо-западе",
               "на западе", "на юго-западе", "на юге", "на юго-востоке"]

    def topic_who(self):
        return "Кто ты?"

    def topic_way(self):
        return "Куда мне идти?"

    def topic_bye(self):
        return "Прощай."

    def topic_fact(self, fact):
        d = fact.data
        if fact.kind == "obstacle":
            return f"Про {self.obstacle(self.w.edges[d['edge']].obstacle, 1)}"
        if fact.kind == "item":
            return f"Где найти {self.item(d['item'], 1)}?"
        return f"Как сделать {self.item(d['item'], 1)}?"

    def who(self, npc):
        woman = UK_NAMES[npc.name][1]
        return f"Я {RU_KINDS[npc.kind][woman]}, живу здесь, {self.in_region(npc.region)}."

    def way(self, npc, compass, hops, next_region):
        if next_region is None:
            return f"Ты уже здесь — это {self.region(self.w.finish)}!"
        far = "совсем недалеко" if hops <= 2 else "далеко" if hops >= 6 else "не так уж далеко"
        return (f"{cap(self.region(self.w.finish))} — {far}, {self.COMPASS[compass]} отсюда. "
                f"Дорога туда идёт через {self.region(next_region, 'acc')}.")


# --- tactical battles (game/battle.py) -------------------------------------------------------
class BattleText:
    """English. Unit and ability names come from tactics/data/*.json (`name: {uk, en}`); events
    come from tactics.core as tuples and `event` turns one into a log line (None: not logged)."""
    lang = "en"
    round = "Round {}"
    queue = "Queue:"
    hp, moves, spirit = "Health", "Moves", "Spirit"
    action_used, action_free = "action used", "action ready"
    guarded = "guarded"
    casting, cast_left = "casting: {}", "({} more turns)"
    cast_ready, cast_after = "as soon as ready (L1/R1: when)", "after {}"
    under, nobody = "hits {}", "nobody"
    level = "Level"
    stances = {None: "no stance", "defense": "defense stance", "attack": "attack stance"}
    power = "strength of the place: {}"
    thinking = "planning..."
    your_turn = "your turn"
    replay_note, paused = "log {}/{}", " · paused"
    groups = {"trick": "trick"}
    group_notes = {"trick": "one at hand; a melee blow gives it back"}
    trick_ready, trick_spent = "a trick at hand", "no trick"
    cooling = "{} rests"
    menu_title = "Battle: what to play"
    menu_help = "Up/Down a row · Left/Right change · L1/R1 a page · Triangle the numbers back · Cross start"
    menu_keys = "Keyboard: arrows, Q / E a page, S the numbers back, Enter start, Esc quit. In a battle Esc (Share) comes back here."
    menu_pair, menu_foe, menu_other, menu_plays = "Pair", "Against", "Or another preset", "The heroes are played by"
    menu_and, menu_none, menu_you, menu_agent = " and ", "-", "you", "the agent"
    menu_foes = {"wolves": "three wolves", "wolves_four": "four wolves", "wolves_split": "four wolves, two run ahead", "yardstick": "two fearless watchmen, 100 HP", "wolves_open": "four wolves, open field", "wolves_five": "five wolves",
                 "wolves_bear": "three wolves and a bear",
                 "guards": "two watchmen", "robbers": "two robbers (knife and bow)", "brigands": "two brigands"}
    menu_was, menu_place = "(was {})", "the place"
    menu_more = "rows {}-{} of {}"
    menu_unit = "HP {} · move {} · initiative {}"
    menu_command = "The same battle without the menu:"
    replay_help = "Log: Cross step · Circle pause · Up/Down speed · R1 to round's end · L1 take over"
    replay_speed = "Speed: {:.0f} actions a second"
    playlist_help = " · L2/R2 log before/next · Triangle list"
    playlist_end = "Cross: again   R1: next   L1: the one before   Triangle: list"
    pick_title = "Logs ({}/{}): Up/Down, Left/Right a page, Cross open, Circle close"
    log_result, log_open = "{}, round {}", "not finished"
    log_unreadable = "{} can't be read: {}"
    took_over = "You play from here"
    tape_end = "The log ends here: you play on"
    tape_broken = "Action {}/{} no longer fits the rules: you play on from here"
    confirm, cancel = "confirm", "cancel"
    unavailable = "Nothing to use it on"
    no_action = "The action is already used this turn"
    won = ("Heroes win", "Enemies win")
    new_battle = "Cross / Enter: next battle    Options / R: reload data"
    back_to_world = "Cross / Enter: back to the world"
    party_title = "A fight: who goes in?"
    party_against = "Against you: {}"
    party_help = "Up/Down choose the pair · Cross / Enter fight · Circle / Esc fall back"
    reloaded = "Data reloaded from tactics/data/"
    rules_line = "opportunity: {o} · backstab: {u} · dash: {d}"
    yes, no = "on", "off"
    diagonal_rule = "diagonals: 1.5"
    behind_rule = {"facing": "from behind", "any": "any side"}
    knows = "knows weak spots of"
    controls = (("dpad", "move (two: diagonal)", "arrows"), ("square", "ability 1-4", "A S D F"),
                ("l1", "dash", "Q"), ("r1", "end turn", "E"),
                ("cross", "confirm", "Enter"), ("circle", "cancel", "Backspace"),
                ("start", "reload data", "R"))

    def ask_end(self):
        return "End the turn?"

    def ask_dash(self, move):
        return f"Dash: +{move} moves instead of an action?"

    def ask_provoke(self, hits):
        return "Leave reach? " + ", ".join(f"{w} hits you for {d}" for w, d in hits)

    def describe(self, a, power=0):
        bits = []
        if a.damage:
            dmg = int(a.damage + a.surge * power)
            bits.append(f"damage {dmg}" + (f" x{a.hits}" if a.hits > 1 else ""))
        if a.surge:
            bits.append(f"grows with the place: +{a.surge:g} per strength")
        if a.area:
            bits.append(f"a {2 * a.area + 1}x{2 * a.area + 1} square anywhere, allies too" if a.target == "cell"
                        else f"everyone within {a.area} of the target, allies too")
        if a.delay:
            bits.append(("lands at your next turn" if a.delay == 1 else
                         f"lands at your turn {int(a.delay)} from now, till then you only walk")
                        + " or after an ally, a blow on you breaks it")
        if a.range > 1:
            bits.append(f"range {a.range}")
        if a.heal:
            bits.append(f"gives back {a.heal} health to a hurt friend next to you or to yourself"
                        + (", each once a battle" if a.once else ""))
        if a.target == "self" and not a.group and not a.hold:
            bits.append("on yourself")
        if a.cooldown:
            bits.append("after it lands, a turn without it" if a.cooldown == 1
                        else f"after it lands, {a.cooldown} turns without it")
        if a.requires == "unseen":
            bits.append("only if it looks away")
        if a.requires == "behind":
            bits.append("only from right behind")
            if a.weak_spot:
                bits.append(f"knowing weak spots also from the rear diagonals, x{a.weak_spot:g}")
        if a.once and not a.heal:
            bits.append("once per enemy")
        if a.turns:
            bits.append("it turns to you")
        if a.guard:
            bits.append("half damage till your turn")
        if a.calm:
            bits.append(f"spirit -{a.calm} x its fear, only if it looks at you (you are in front of it)"
                        + (f"; {a.fade} less each time on the same one" if a.fade else ""))
        if a.hold:
            bits.append(f"every enemy within {a.hold} who hasn't heard one sits out its next turn, "
                        "then goes last; a blow gets it up")
            if a.renew:
                bits.append("after the repentance a weapon's blow (not a spell) opens it to a sermon again")
        if a.stance == "defense":
            bits.append("defense stance: half damage to you, burns your blow level")
        if a.stance == "attack":
            bits.append("attack stance, your blow level stays")
        if a.taunt:
            bits.append(f"every open enemy within {a.taunt} turns to you, and is open no more")
        if a.exposes:
            bits.append("opens the one you strike to a challenge")
        if a.rally:
            bits.append(f"allies within {a.rally_range} act earlier next round (+{a.rally})")
        if a.wait:
            bits.append("to the end of the round, before doing anything")
        if a.slip:
            bits.append("a dash with no blows as you leave")
        return ", ".join(bits)

    def event(self, e, who, word):
        k = e[0]
        if k == "hit":
            return f"{who(e[1])}: {word(e[2])} » {who(e[3])}  -{e[4]}"
        if k == "opportunity":
            return f"{who(e[1])}: hits {who(e[3])} as it leaves  -{e[4]}"
        if k == "used" and e[1] == e[3]:
            return f"{who(e[1])}: {word(e[2])}"
        if k == "turned":
            return f"{who(e[1])} now looks at {who(e[2])}"
        if k == "dashed":
            return f"{who(e[1])}: dash"
        if k == "unmoved":
            return f"{who(e[1])} doesn't fall for the challenge"
        if k == "wary":
            return f"{who(e[1])} now watches its back"
        if k == "cooling":
            return f"{who(e[1])}: {word(e[2])} rests a turn"
        if k == "held":
            return f"{who(e[1])} sits down to listen to {who(e[2])}"
        if k == "sat":
            return f"{who(e[1])} sits and listens"
        if k == "woke":
            return f"{who(e[1])} jumps up at the blow"
        if k == "stirred":
            return f"{who(e[1])} is angry again: a sermon will work once more"
        if k == "rallied":
            return f"{who(e[1])} takes heart: +{e[3]} Initiative next round"
        if k == "shaken":
            why = {"near": f"{who(e[2])} is out of the fight next to it", "alone": "left alone against many",
                   "both": f"{who(e[2])} is out and it is alone"}[e[4]]
            return f"{who(e[1])} wavers: {why} (spirit -{e[3]:g})"
        if k == "died":
            return f"{who(e[1])} falls"
        if k == "healed":
            return f"{who(e[1])} heals {who(e[2])}: +{e[3]}"
        if k == "calmed":
            return f"{who(e[1])} calms {who(e[2])}"
        if k == "yielded":
            return f"{who(e[1])} gives up the fight"
        if k == "cast":
            return f"{who(e[1])} begins {word(e[2])}" + (f", to land after {who(e[4])}" if len(e) > 4 else "")
        if k == "gathers":
            return f"{who(e[1])} gathers {word(e[2])}: {e[3]} more"
        if k == "landed":
            return f"{who(e[1])}: {word(e[2])} lands"
        if k == "interrupted":
            return f"{who(e[1])} is hit and loses the spell"
        if k == "stance":
            return f"{who(e[1])}: {self.stances[e[2]]}"
        if k == "blocked":
            return f"{who(e[1])}: the shield takes {e[2]}"
        if k == "level":
            return f"{who(e[1])}: blow level {e[2]}"
        return None


class UkrainianBattle(BattleText):
    lang = "uk"
    round = "Раунд {}"
    queue = "Черга:"
    hp, moves, spirit = "Здоров'я", "Рух", "Дух"
    action_used, action_free = "дію використано", "дія доступна"
    guarded = "у захисті"
    casting, cast_left = "кастує: {}", "(ще ходів: {})"
    cast_ready, cast_after = "щойно готове (L1/R1: коли)", "після: {}"
    under, nobody = "під ударом {}", "нікого"
    level = "Рівень"
    stances = {None: "без стійки", "defense": "оборонна стійка", "attack": "атакуюча стійка"}
    power = "сила місця: {}"
    thinking = "думає..."
    your_turn = "твій хід"
    replay_note, paused = "лог {}/{}", " · пауза"
    groups = {"trick": "хитрість"}
    group_notes = {"trick": "одна; повертає удар зблизька"}
    trick_ready, trick_spent = "хитрість є", "хитрості нема"
    cooling = "{} відновлюється"
    menu_title = "Бій: що граємо"
    menu_help = "вгору/вниз — рядок · вліво/вправо — змінити · L1/R1 — сторінка · Трикутник — числа як були · Хрестик — почати"
    menu_keys = "Клавіатура: стрілки, Q / E — сторінка, S — числа як були, Enter — почати, Esc — вийти. У бою Esc (Share) повертає сюди."
    menu_pair, menu_foe, menu_other, menu_plays = "Пара", "Проти кого", "Або інший пресет", "За героїв грає"
    menu_and, menu_none, menu_you, menu_agent = " і ", "—", "ти", "агент"
    menu_foes = {"wolves": "троє вовків", "wolves_four": "четверо вовків", "wolves_split": "четверо вовків, двоє біжать уперед", "yardstick": "двоє безстрашних вартових по 100", "wolves_open": "четверо вовків у полі", "wolves_five": "п'ятеро вовків",
                 "wolves_bear": "троє вовків і ведмідь",
                 "guards": "двоє вартових", "robbers": "двоє розбійників (ніж і лук)", "brigands": "двоє грабіжників"}
    menu_was, menu_place = "(було {})", "місце"
    menu_more = "рядки {}–{} із {}"
    menu_unit = "HP {} · рух {} · ініціатива {}"
    menu_command = "Той самий бій без меню:"
    replay_help = "Лог: Хрестик — крок · Коло — пауза · вгору/вниз — швидкість · R1 — до кінця раунду · L1 — перехопити"
    replay_speed = "Швидкість: {:.0f} дій за секунду"
    playlist_help = " · L2/R2 — попередній/наступний лог · Трикутник — список"
    playlist_end = "Хрестик: ще раз   R1: наступний   L1: попередній   Трикутник: список"
    pick_title = "Логи ({}/{}): вгору/вниз, вліво/вправо — сторінка, Хрестик — відкрити, Коло — закрити"
    log_result, log_open = "{}, раунд {}", "не закінчено"
    log_unreadable = "{} не читається: {}"
    took_over = "Далі граєш ти"
    tape_end = "Лог скінчився: далі граєш ти"
    tape_broken = "Дія {}/{} вже не за правилами: далі граєш ти"
    confirm, cancel = "так", "скасувати"
    unavailable = "Нема на кого"
    no_action = "Дію в цьому ході вже використано"
    won = ("Герої перемогли", "Вороги перемогли")
    new_battle = "Хрестик / Enter: наступний бій    Options / R: перечитати дані"
    back_to_world = "Хрестик / Enter: назад у світ"
    party_title = "Бій: хто йде?"
    party_against = "Проти вас: {}"
    party_help = "вгору/вниз — обрати пару · Хрестик / Enter — у бій · Коло / Esc — відступити"
    reloaded = "Дані перечитано з tactics/data/"
    rules_line = "навздогін: {o} · у спину: {u} · ривок: {d}"
    yes, no = "так", "ні"
    diagonal_rule = "діагоналі: 1,5"
    behind_rule = {"facing": "лише ззаду", "any": "з будь-якого боку"}
    knows = "знає вразливості"
    controls = (("dpad", "рух (дві: навскіс)", "стрілки"), ("square", "уміння 1-4", "A S D F"),
                ("l1", "ривок", "Q"), ("r1", "кінець ходу", "E"),
                ("cross", "так", "Enter"), ("circle", "скасувати", "Backspace"),
                ("start", "перечитати дані", "R"))

    def ask_end(self):
        return "Закінчити хід?"

    def ask_dash(self, move):
        return f"Ривок: +{move} руху замість дії?"

    def ask_provoke(self, hits):
        return "Вийти з досяжності? " + ", ".join(f"{w} вдарить на {d}" for w, d in hits)

    def describe(self, a, power=0):
        bits = []
        if a.damage:
            dmg = int(a.damage + a.surge * power)
            bits.append(f"шкода {dmg}" + (f" ×{a.hits} удари" if a.hits > 1 else ""))
        if a.surge:
            bits.append(f"росте з місцем: +{a.surge:g} за кожну силу")
        if a.area:
            bits.append(f"квадрат {2 * a.area + 1}x{2 * a.area + 1} будь-де, і своїм теж" if a.target == "cell"
                        else f"усім у межах {a.area} від цілі, і своїм теж")
        if a.delay:
            bits.append(("спрацює на твоєму наступному ході" if a.delay == 1 else
                         f"спрацює через {int(a.delay)} твої ходи, доти тільки ходиш")
                        + " або після супутника, удар по тобі збиває")
        if a.range > 1:
            bits.append(f"дальність {a.range}")
        if a.heal:
            bits.append(f"повертає {a.heal} здоров'я пораненому супутникові поруч або собі"
                        + (", кожному раз за бій" if a.once else ""))
        if a.target == "self" and not a.group and not a.hold:
            bits.append("на себе")
        if a.requires == "unseen":
            bits.append("коли не дивиться на тебе")
        if a.cooldown:
            bits.append("після падіння хід без нього" if a.cooldown == 1
                        else f"після падіння ходів без нього: {a.cooldown}")
        if a.requires == "behind":
            bits.append("лише прямо зі спини")
            if a.weak_spot:
                bits.append(f"знаючи вразливості, і з задніх діагоналей, ×{a.weak_spot:g}")
        if a.once and not a.heal:
            bits.append("раз на ворога")
        if a.turns:
            bits.append("повертає до тебе")
        if a.guard:
            bits.append("пів шкоди до свого ходу")
        if a.calm:
            bits.append(f"дух -{a.calm} × його страх, лише коли дивиться на тебе (ти перед ним)"
                        + (f"; щоразу на того самого на {a.fade} менше" if a.fade else ""))
        if a.hold:
            bits.append(f"вороги в межах {a.hold}, що ще не чули, сідають слухати: пропускають хід, "
                        "потім ходять останніми; удар піднімає")
            if a.renew:
                bits.append("після покаяння удар зброєю (не закляття) знову відкриває для проповіді")
        if a.stance == "defense":
            bits.append("оборонна стійка: шкода по тобі вдвічі менша, рівень удару згорає")
        if a.stance == "attack":
            bits.append("атакуюча стійка, рівень удару не чіпає")
        if a.taunt:
            bits.append(f"усі вразливі вороги в межах {a.taunt} повертаються до тебе "
                        "й перестають бути вразливими")
        if a.exposes:
            bits.append("робить ціль вразливою до виклику")
        if a.rally:
            bits.append(f"союзники в межах {a.rally_range} наступного раунду ходять раніше (+{a.rally})")
        if a.wait:
            bits.append("у кінець раунду, поки нічого не зробив")
        if a.slip:
            bits.append("ривок без ударів навздогін")
        return ", ".join(bits)

    def event(self, e, who, word):
        k = e[0]
        if k == "hit":
            return f"{who(e[1])}: {word(e[2])} » {who(e[3])}  -{e[4]}"
        if k == "opportunity":
            return f"{who(e[1])}: навздогін » {who(e[3])}  -{e[4]}"
        if k == "used" and e[1] == e[3]:
            return f"{who(e[1])}: {word(e[2])}"
        if k == "turned":
            return f"{who(e[1])}: увага » {who(e[2])}"
        if k == "dashed":
            return f"{who(e[1])}: ривок"
        if k == "unmoved":
            return f"{who(e[1])} не ведеться на виклик"
        if k == "wary":
            return f"{who(e[1])} тепер береже спину"
        if k == "cooling":
            return f"{who(e[1])}: {word(e[2])} відновлюється хід"
        if k == "held":
            return f"{who(e[1])} сідає слухати: {who(e[2])}"
        if k == "sat":
            return f"{who(e[1])} сидить і слухає"
        if k == "woke":
            return f"{who(e[1])} схоплюється від удару"
        if k == "stirred":
            return f"{who(e[1])} знову лютий: проповідь подіє ще раз"
        if k == "rallied":
            return f"{who(e[1])}: бойовий дух, +{e[3]} до ініціативи наступного раунду"
        if k == "shaken":
            why = {"near": f"поруч вибув {who(e[2])}", "alone": "лишився сам проти кількох",
                   "both": f"поруч вибув {who(e[2])}, і лишився сам"}[e[4]]
            return f"{who(e[1])} тремтить: {why} (дух -{e[3]:g})"
        if k == "died":
            return f"{who(e[1])} падає"
        if k == "healed":
            return f"{who(e[1])} зцілює: {who(e[2])}, +{e[3]}"
        if k == "calmed":
            return f"{who(e[1])} заспокоює: {who(e[2])}"
        if k == "yielded":
            return f"{who(e[1])} здається й виходить з бою"
        if k == "cast":
            return f"{who(e[1])} починає: {word(e[2])}" + (f", спрацює після: {who(e[4])}" if len(e) > 4 else "")
        if k == "gathers":
            return f"{who(e[1])} збирає: {word(e[2])}, ще ходів: {e[3]}"
        if k == "landed":
            return f"{who(e[1])}: {word(e[2])} спрацьовує"
        if k == "interrupted":
            return f"{who(e[1])}: удар збиває закляття"
        if k == "stance":
            return f"{who(e[1])}: {self.stances[e[2]]}"
        if k == "blocked":
            return f"{who(e[1])}: щит тримає {e[2]}"
        if k == "level":
            return f"{who(e[1])}: рівень удару {e[2]}"
        return None


BATTLE_LANGUAGES = {"en": BattleText, "uk": UkrainianBattle}


LANGUAGES = {"en": Text, "uk": Ukrainian, "ru": Russian}
DEFAULT = "uk"

# Every English word above must have a Ukrainian form (tests check the tables are complete).
assert all(len(UK_NAME_PARTS[b][0]) == len(a) and len(UK_NAME_PARTS[b][1]) == len(n)
           for b, (a, n) in NAME_PARTS.items())
assert set(UK_WAYS) == set(VERBS)
assert all(len(RU_NAME_PARTS[b][0]) == len(a) and len(RU_NAME_PARTS[b][1]) == len(n)
           for b, (a, n) in NAME_PARTS.items())
assert set(RU_WAYS) == set(VERBS)
