"""Everything the player reads, in English or Ukrainian.

Code keeps English identifiers (item and obstacle names are keys in rules.py);
this module turns them into words. Ukrainian needs grammatical cases, so nouns
are stored with their forms:  nom (хто? що?), acc (кого? що?), gen (кого? чого?),
loc (у кому? у чому?), plus gender for agreement ('m', 'f', 'n', 'pl').

Add a language: subclass Text and fill in the same methods.
"""
from worldgen.biomes import NAME_PARTS
from worldgen.catalog import SPOTS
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
    # villages: a proper name after the word "село", which is what gets declined
    "village": (["Млинівка", "Ясенівка", "Тернівка", "В'язівка", "Дубівка"], [N("село", "села", "селі", "n")]),
}

# item -> (nom, acc, gen)
UK_ITEMS = {
    "axe": ("сокира", "сокиру", "сокири"), "sword": ("меч", "меч", "меча"),
    "torch": ("смолоскип", "смолоскип", "смолоскипа"), "lantern": ("ліхтар", "ліхтар", "ліхтаря"),
    "bucket of water": ("відро води", "відро води", "відра води"), "bread": ("хліб", "хліб", "хліба"),
    "apple": ("яблуко", "яблуко", "яблука"), "shovel": ("лопата", "лопату", "лопати"),
    "rope": ("мотузка", "мотузку", "мотузки"), "flute": ("сопілка", "сопілку", "сопілки"),
    "purse of gold": ("гаманець із золотом", "гаманець із золотом", "гаманця із золотом"),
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
        if biome == "village":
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
    casting = "casting: {}"
    cast_ready, cast_after = "as soon as ready (L1/R1: when)", "after {}"
    under, nobody = "hits {}", "nobody"
    shield = "Shield"
    stances = {None: "no stance", "defense": "defense stance", "attack": "attack stance"}
    power = "strength of the place: {}"
    thinking = "planning..."
    your_turn = "your turn"
    replay_note, paused = "log {}/{}", " · paused"
    groups = {"trick": "trick"}
    group_notes = {"trick": "one at hand; a melee blow gives it back"}
    trick_ready, trick_spent = "a trick at hand", "no trick"
    winded, braced = "catching his breath: no blows", "behind the shield: a heavy blow is ready"
    cooling = "{} rests"
    menu_title = "Battle: what to play"
    menu_help = "Up/Down a row · Left/Right change · L1/R1 a page · Triangle the numbers back · Cross start"
    menu_keys = "Keyboard: arrows, Q / E a page, S the numbers back, Enter start, Esc quit. In a battle Esc (Share) comes back here."
    menu_pair, menu_foe, menu_other, menu_plays = "Pair", "Against", "Or another preset", "The heroes are played by"
    menu_and, menu_none, menu_you, menu_agent = " and ", "-", "you", "the agent"
    menu_foes = {"wolves": "three wolves", "wolves_open": "four wolves, open field", "wolves_five": "five wolves",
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
            bits.append("lands at your next turn or after an ally, a blow on you breaks it")
        if a.range > 1:
            bits.append(f"range {a.range}")
        if a.target == "self" and not a.group and not a.hold:
            bits.append("on yourself")
        if a.requires == "braced":
            bits.append("only from behind the shield (your last turn ended in defense), full from any stance"
                        if a.any_stance else "only from behind the shield (your last turn ended in defense)")
        if a.tires:
            bits.append("then a turn with no blows (block and challenge allowed)")
        if a.cooldown:
            bits.append("after it lands, a turn without it" if a.cooldown == 1
                        else f"after it lands, {a.cooldown} turns without it")
        if a.requires == "unseen":
            bits.append("only if it looks away")
        if a.requires == "behind":
            bits.append("only from right behind")
            if a.weak_spot:
                bits.append(f"knowing weak spots also from the rear diagonals, x{a.weak_spot:g}")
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
            bits.append("defense stance: the shield soaks up damage till it breaks; a melee blow mends it")
        if a.stance == "attack":
            bits.append("attack stance: full blows and blows as they leave")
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
        if k == "winded":
            return f"{who(e[1])} catches his breath: no blows next turn"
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
        if k == "calmed":
            return f"{who(e[1])} calms {who(e[2])}"
        if k == "yielded":
            return f"{who(e[1])} gives up the fight"
        if k == "cast":
            return f"{who(e[1])} begins {word(e[2])}" + (f", to land after {who(e[4])}" if len(e) > 4 else "")
        if k == "landed":
            return f"{who(e[1])}: {word(e[2])} lands"
        if k == "interrupted":
            return f"{who(e[1])} is hit and loses the spell"
        if k == "stance":
            return f"{who(e[1])}: {self.stances[e[2]]}"
        if k == "blocked":
            return f"{who(e[1])}: the shield takes {e[2]}"
        if k == "broken":
            return f"{who(e[1])}: the shield breaks"
        return None


class UkrainianBattle(BattleText):
    lang = "uk"
    round = "Раунд {}"
    queue = "Черга:"
    hp, moves, spirit = "Здоров'я", "Рух", "Дух"
    action_used, action_free = "дію використано", "дія доступна"
    guarded = "у захисті"
    casting = "кастує: {}"
    cast_ready, cast_after = "щойно готове (L1/R1: коли)", "після: {}"
    under, nobody = "під ударом {}", "нікого"
    shield = "Щит"
    stances = {None: "без стійки", "defense": "оборонна стійка", "attack": "атакуюча стійка"}
    power = "сила місця: {}"
    thinking = "думає..."
    your_turn = "твій хід"
    replay_note, paused = "лог {}/{}", " · пауза"
    groups = {"trick": "хитрість"}
    group_notes = {"trick": "одна; повертає удар зблизька"}
    trick_ready, trick_spent = "хитрість є", "хитрості нема"
    winded, braced = "переводить дух: без ударів", "з-за щита: важкий удар готовий"
    cooling = "{} відновлюється"
    menu_title = "Бій: що граємо"
    menu_help = "вгору/вниз — рядок · вліво/вправо — змінити · L1/R1 — сторінка · Трикутник — числа як були · Хрестик — почати"
    menu_keys = "Клавіатура: стрілки, Q / E — сторінка, S — числа як були, Enter — почати, Esc — вийти. У бою Esc (Share) повертає сюди."
    menu_pair, menu_foe, menu_other, menu_plays = "Пара", "Проти кого", "Або інший пресет", "За героїв грає"
    menu_and, menu_none, menu_you, menu_agent = " і ", "—", "ти", "агент"
    menu_foes = {"wolves": "троє вовків", "wolves_open": "четверо вовків у полі", "wolves_five": "п'ятеро вовків",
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
            bits.append("спрацює на твоєму наступному ході або після супутника, удар по тобі збиває")
        if a.range > 1:
            bits.append(f"дальність {a.range}")
        if a.target == "self" and not a.group and not a.hold:
            bits.append("на себе")
        if a.requires == "unseen":
            bits.append("коли не дивиться на тебе")
        if a.requires == "braced":
            bits.append("лише з-за щита (минулий хід закінчив в обороні), на повну з будь-якої стійки"
                        if a.any_stance else "лише з-за щита (минулий хід закінчив в обороні)")
        if a.tires:
            bits.append("потім хід без ударів (блок і виклик можна)")
        if a.cooldown:
            bits.append("після падіння хід без нього" if a.cooldown == 1
                        else f"після падіння ходів без нього: {a.cooldown}")
        if a.requires == "behind":
            bits.append("лише прямо зі спини")
            if a.weak_spot:
                bits.append(f"знаючи вразливості, і з задніх діагоналей, ×{a.weak_spot:g}")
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
            bits.append("оборонна стійка: щит тримає шкоду, доки не проб'ють; лагодить його удар зблизька")
        if a.stance == "attack":
            bits.append("атакуюча стійка: повні удари й навздогін")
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
        if k == "winded":
            return f"{who(e[1])} переводить дух: наступний хід без ударів"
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
        if k == "calmed":
            return f"{who(e[1])} заспокоює: {who(e[2])}"
        if k == "yielded":
            return f"{who(e[1])} здається й виходить з бою"
        if k == "cast":
            return f"{who(e[1])} починає: {word(e[2])}" + (f", спрацює після: {who(e[4])}" if len(e) > 4 else "")
        if k == "landed":
            return f"{who(e[1])}: {word(e[2])} спрацьовує"
        if k == "interrupted":
            return f"{who(e[1])}: удар збиває закляття"
        if k == "stance":
            return f"{who(e[1])}: {self.stances[e[2]]}"
        if k == "blocked":
            return f"{who(e[1])}: щит тримає {e[2]}"
        if k == "broken":
            return f"{who(e[1])}: щит пробито"
        return None


BATTLE_LANGUAGES = {"en": BattleText, "uk": UkrainianBattle}


LANGUAGES = {"en": Text, "uk": Ukrainian}
DEFAULT = "uk"

# Every English word above must have a Ukrainian form (tests check the tables are complete).
assert all(len(UK_NAME_PARTS[b][0]) == len(a) and len(UK_NAME_PARTS[b][1]) == len(n)
           for b, (a, n) in NAME_PARTS.items())
assert set(UK_WAYS) == set(VERBS)
