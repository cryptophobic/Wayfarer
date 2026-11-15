"""Everything the player reads, in English or Ukrainian.

Code keeps English identifiers (item and obstacle names are keys in rules.py);
this module turns them into words. Ukrainian needs grammatical cases, so nouns
are stored with their forms:  nom (хто? що?), acc (кого? що?), gen (кого? чого?),
loc (у кому? у чому?), plus gender for agreement ('m', 'f', 'n', 'pl').

Add a language: subclass Text and fill in the same methods.
"""
from worldgen.biomes import NAME_PARTS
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
    """English. Events come from tactics.core as tuples; `event` turns one into a log line."""
    teams = ("Blue", "Red")
    kinds = {"hero": "hero", "knight": "knight", "rogue": "rogue", "wolf": "wolf", "fast": "fast one",
             "slow": "slow one", "slow_heavy": "slow brute", "slow_sweep": "slow sweeper"}
    actions = {"jab": "jab", "heavy": "heavy blow", "strike": "strike", "sweep": "sweep",
               "sting": "sting", "bite": "bite", "leap": "leap", "cut": "cut", "crush": "crush",
               "move": "step"}
    hp, poise, tempo, stamina, initiative = "HP", "Poise", "Tempo", "Stamina", "Initiative"
    queue = "Turn order"
    telegraph = "telegraph"
    unavailable = "not now: not enough Stamina or Tempo, or no target"
    cannot_pass_last = "the last in line can pass only if someone has gone"
    must_carry_on = "busy: it must carry on with its action"
    choose_target = "choose a target"
    confirm, cancel = "confirm", "cancel"
    controls = (("dpad", "move", "arrows"), ("square", "attack 1", "A"), ("triangle", "attack 2", "S"),
                ("l1", "pass initiative", "Q"), ("r1", "wait / end", "E"),
                ("cross", "confirm", "Enter"), ("circle", "cancel", "Backspace"))
    new_battle = "Cross / Enter: new battle    Esc: quit"
    thinking = "thinking..."

    def unit(self, side, n):
        return f"{self.teams[side]} {n}"

    def phase(self, side):
        return f"{self.teams[side]}'s phase"

    def kind(self, kind):
        return self.kinds.get(kind, kind)

    def action(self, name):
        return self.actions.get(name, name)

    def cost(self, work, left_now):
        return f"{work}" if left_now >= work else f"{work}: {self.telegraph}, {work - left_now} pending"

    def pending(self, name, left):
        return f"{self.action(name)}: {left} to go"

    def gives_time(self, t):
        return f"Acting gives the enemy +{t} time"

    finishes = "lands"

    def ask_pass(self):
        return "Pass initiative? (no time for the enemy)"

    def ask_wait(self, t):
        return f"Wait? The enemy gets +{t} time."

    def ask_done(self, t):
        return f"End the activation? The enemy gets +{t} time."

    def ask_continue(self, name):
        return f"Carry on with the {self.action(name)}?"

    def ask_attack(self, name, target):
        return f"{self.action(name)} \u00bb {target}"

    def won(self, side):
        return f"{self.teams[side]} win!"

    def event(self, e, who):
        """who(uid) -> unit label. None for events not worth a log line."""
        k = e[0]
        if k == "started" and e[2] != "move":
            return f"{who(e[1])} starts a {self.action(e[2])}"
        if k == "hit":
            return f"{who(e[1])} \u00bb {who(e[2])}: {self.action(e[3])}, -{e[4]} HP"
        if k == "missed":
            return f"{who(e[1])}: {self.action(e[2])} misses"
        if k == "interrupted":
            return f"{who(e[1])}: {self.action(e[2])} interrupted"
        if k == "staggered":
            return f"{who(e[1])} is staggered"
        if k == "died":
            return f"{who(e[1])} falls"
        if k == "stopped":
            return f"{who(e[1])}: the cell is taken, the step is lost"
        if k == "skipped":
            return f"{who(e[1])} reels and loses the turn"
        if k == "passed":
            return f"{who(e[1])} passes initiative"
        if k == "won":
            return self.won(e[1])
        return None


class UkrainianBattle(BattleText):
    teams = ("Сині", "Червоні")
    team_one = ("Синій", "Червоний")
    kinds = {"hero": "герой", "knight": "лицар", "rogue": "розбійник", "wolf": "вовк",
             "fast": "швидкий", "slow": "повільний", "slow_heavy": "повільний важкий",
             "slow_sweep": "повільний із замахом"}
    actions = {"jab": "укол", "heavy": "важкий удар", "strike": "удар", "sweep": "замах",
               "sting": "жало", "bite": "укус", "leap": "стрибок", "cut": "поріз",
               "crush": "нищівний удар", "move": "крок"}
    hp, poise, tempo, stamina, initiative = "HP", "Рівновага", "Темп", "Витривалість", "Ініціатива"
    queue = "Черга"
    telegraph = "телеграф"
    unavailable = "зараз не можна: бракує Витривалості чи Темпу або немає цілі"
    cannot_pass_last = "останній у черзі передає, лише якщо хтось уже ходив"
    must_carry_on = "зайнятий: мусить продовжити свою дію"
    choose_target = "оберіть ціль"
    confirm, cancel = "підтвердити", "скасувати"
    controls = (("dpad", "рух", "стрілки"), ("square", "атака 1", "A"), ("triangle", "атака 2", "S"),
                ("l1", "передати ініціативу", "Q"), ("r1", "чекати / завершити", "E"),
                ("cross", "підтвердити", "Enter"), ("circle", "скасувати", "Backspace"))
    new_battle = "Хрестик / Enter: новий бій    Esc: вийти"
    thinking = "думає..."

    def unit(self, side, n):
        return f"{self.team_one[side]} {n}"

    def phase(self, side):
        return f"Фаза: {self.teams[side].lower()}"

    def cost(self, work, left_now):
        return f"{work}" if left_now >= work else f"{work}: {self.telegraph}, очікує {work - left_now}"

    def pending(self, name, left):
        return f"{self.action(name)}: лишилось {left}"

    def gives_time(self, t):
        return f"Хід дасть ворогу +{t} часу"

    finishes = "завершиться"

    def ask_pass(self):
        return "Передати ініціативу? (ворог часу не отримає)"

    def ask_wait(self, t):
        return f"Чекати? Ворог отримає +{t} часу."

    def ask_done(self, t):
        return f"Завершити активацію? Ворог отримає +{t} часу."

    def ask_continue(self, name):
        return f"Продовжити: {self.action(name)}?"

    def won(self, side):
        return f"Перемогли {self.teams[side].lower()}!"

    def event(self, e, who):
        k = e[0]
        if k == "started" and e[2] != "move":
            return f"{who(e[1])} починає {self.action(e[2])}"
        if k == "hit":
            return f"{who(e[1])} \u00bb {who(e[2])}: {self.action(e[3])}, -{e[4]} HP"
        if k == "missed":
            return f"{who(e[1])}: {self.action(e[2])} — мимо"
        if k == "interrupted":
            return f"{who(e[1])}: {self.action(e[2])} перервано"
        if k == "staggered":
            return f"{who(e[1])} приголомшений"
        if k == "died":
            return f"{who(e[1])} падає"
        if k == "stopped":
            return f"{who(e[1])}: клітинку зайнято, крок скасовано"
        if k == "skipped":
            return f"{who(e[1])} пропускає хід (приголомшення)"
        if k == "passed":
            return f"{who(e[1])} передає ініціативу"
        if k == "won":
            return self.won(e[1])
        return None


BATTLE_LANGUAGES = {"en": BattleText, "uk": UkrainianBattle}


LANGUAGES = {"en": Text, "uk": Ukrainian}
DEFAULT = "uk"

# Every English word above must have a Ukrainian form (tests check the tables are complete).
assert all(len(UK_NAME_PARTS[b][0]) == len(a) and len(UK_NAME_PARTS[b][1]) == len(n)
           for b, (a, n) in NAME_PARTS.items())
assert set(UK_WAYS) == set(VERBS)
