"""NPC lines in character by a local LLM (Ollama), side by side for several models.

    .venv/bin/python tools/voice.py 42                                   # gemma3:12b, Ukrainian
    .venv/bin/python tools/voice.py 42 --models gemma3:12b hf.co/INSAIT-Institute/MamayLM-Gemma-3-12B-IT-v2.0-GGUF:Q4_K_M
    .venv/bin/python tools/voice.py 42 --npcs 2 --lang en

The rule (design_notes.md §15, CLAUDE.md "Dialogue"): facts are the truth, the LLM is the voice.
Each request gets one persona card (name, kind, home region, gender, a temperament) and one fact
as the game's template sentence, and must rephrase it in character without adding places,
people or items. The answer is JSON by schema ({"line", "names"}) so it can be checked:

- missing: a name the fact needs (obstacle, regions, item, ingredients) that the line lost.
  Ukrainian declines names, so a name counts as present when every word of it matches a word of
  the line by its stem (the word minus its last two letters, at least three; "луг" -> "лу" for
  "лузі"). The speaker's home may go unnamed ("from here").
- invented: a capitalised name the model reported, or a capitalised word inside a sentence, that
  is not among the world's names (regions, items, obstacles, NPC names, kinds).
- extra: a region of this world that the fact doesn't name (the speaker's home only counts in
  a greeting): the model moved something to a real place, which misleads more than an invented
  one ("you'll find the stick here in the meadow" when it lies elsewhere).
These are heuristics: they flag lines for a person to read, they don't judge.

Temperaments aren't world data yet, so each NPC gets one from TEMPERAMENTS by a seeded pick.
Answers are cached in runs/voice/cache.jsonl by (model, seed, npc, fact, lang, prompt version);
the report for reading goes to runs/voice/world_<seed>_<lang>.md. Needs `ollama serve` running.
"""
import argparse
import json
import random
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from game.text import LANGUAGES, UK_KINDS, UK_NAMES  # noqa: E402
from worldgen import generate  # noqa: E402

OLLAMA = "http://localhost:11434/api/chat"
PROMPT_VERSION = 2
OUT = Path("runs/voice")

TEMPERAMENTS = {
    "uk": ["буркотливий, недовірливий до чужинців, говорить коротко",
           "балакучий, любить відступи й місцеві плітки",
           "наляканий, говорить стишено, боїться того, що за перешкодою",
           "побожний, згадує старі звичаї й прикмети",
           "веселий, любить пожартувати",
           "втомлений і сумний, давно не бачив гостей"],
    "en": ["grumpy, wary of strangers, speaks briefly",
           "talkative, loves digressions and local gossip",
           "frightened, speaks in a low voice, afraid of what lies beyond the obstacle",
           "pious, recalls old customs and omens",
           "cheerful, likes a joke",
           "tired and sad, hasn't seen a guest in a long time"],
}

SYSTEM = {
    "uk": ("Ти озвучуєш персонажа фентезійної гри. Тобі дають картку персонажа і один факт. "
           "Перекажи факт словами цього персонажа, як він сказав би це мандрівникові, звертаючись "
           "на «ти»: 1-3 речення. Правила: збережи все, що є у факті (кожну назву місця, предмета "
           "чи перешкоди і що з нею робити); не додавай нових місць, людей, предметів чи способів; "
           "не вигадуй імен; не переноси речі в інші місця. Вдача змінює манеру, а не правду: "
           "персонаж може боятися чи бурчати, але не ставить факт під сумнів і не відмовляє від "
           "нього. Пиши природною літературною українською, без русизмів, кальок і "
           "суржику. Відповідай JSON: line — репліка, names — усі власні назви й назви предметів, "
           "які ти вжив у репліці."),
    "en": ("You voice a character in a fantasy game. You get a character card and one fact. "
           "Retell the fact in this character's words, as they would tell a traveller: 1-3 "
           "sentences. Rules: keep everything the fact says (every place, item or obstacle name "
           "and what to do about it); add no new places, people, items or ways; invent no names; "
           "don't move things elsewhere. Temperament changes the manner, not the truth: the "
           "character may fear or grumble but never doubts the fact or talks the traveller out "
           "of it. "
           "Answer JSON: line is the spoken line, names lists every proper name and item name "
           "you used in it."),
}
GREETING = {"uk": "Привітай мандрівника, який щойно підійшов. Жодних фактів, лише привітання.",
            "en": "Greet a traveller who has just walked up. No facts, only a greeting."}
SCHEMA = {"type": "object",
          "properties": {"line": {"type": "string"}, "names": {"type": "array", "items": {"type": "string"}}},
          "required": ["line", "names"]}


# --- names and checks (pure, tested in tests/test_voice.py) -------------------------------------
WORD = re.compile(r"[\w'ʼ’]+", re.UNICODE)
CAPITAL = re.compile(r"\b[A-ZА-ЯІЇЄҐ][\w'ʼ’]+")
SENTENCE_START = ".!?…«\"“—:-"


def words(text):
    return [w.lower().replace("ʼ", "'").replace("’", "'") for w in WORD.findall(text)]


def stem(word):
    if word.isdigit():
        return word
    return word[:2] if len(word) <= 3 else word[:max(3, len(word) - 2)]


def mentions(line, name):
    """Every word of `name` matches some word of `line` by its stem (declension-tolerant)."""
    have = words(line)
    return all(any(h.startswith(stem(n)) if not n.isdigit() else h == n for h in have)
               for n in words(name))


def persona(w, i, lang):
    n = w.npcs[i]
    t = LANGUAGES[lang](w)
    temperament = random.Random(f"{w.seed}:{i}").choice(TEMPERAMENTS[lang])
    if lang == "uk":
        name, woman = UK_NAMES[n.name]
        return {"name": name, "kind": UK_KINDS[n.kind][woman], "home": t.region(n.region),
                "gender": "жінка" if woman else "чоловік", "temperament": temperament}
    return {"name": n.name, "kind": n.kind, "home": t.region(n.region), "temperament": temperament}


def needed(w, fact, lang):
    """The names a fact can't lose."""
    t = LANGUAGES[lang](w)
    d = fact.data
    if fact.kind == "obstacle":
        o = w.edges[d["edge"]].obstacle
        return [t.obstacle(o) if lang == "uk" else o.name, t.region(d["near"]), t.region(d["far"])]
    if fact.kind == "item":
        return [t.item(d["item"]), t.region(d["region"])]
    return [t.item(d["item"])] + [t.item(i) for i in w.crafted[d["item"]].ingredients]


def known_names(w, lang):
    t = LANGUAGES[lang](w)
    names = [t.region(r) for r in range(len(w.regions))]
    names += [t.item(i) for i in w.items] + [t.item(i) for i in w.crafted]
    for c in w.crafted.values():
        names += [t.item(i) for i in c.ingredients]
    names += [t.obstacle(e.obstacle) if lang == "uk" else e.obstacle.name for e in w.edges if e.obstacle]
    if lang == "uk":
        names += [v[0] for v in UK_NAMES.values()] + [k for pair in UK_KINDS.values() for k in pair]
        names += ["мандрівник", "добродій", "друг"]           # forms of address, often capitalised
    else:
        names += [n.name for n in w.npcs] + [n.kind for n in w.npcs] + ["traveller", "friend"]
    return names


def invented(line, reported, known):
    """Names the model used that the world doesn't have: from its own list, and capitalised
    words that don't open a sentence."""
    stems = {stem(k) for name in known for k in words(name)}
    suspects = [r for r in reported if r[:1].isupper()]     # common nouns ("озеро") aren't names
    for m in CAPITAL.finditer(line):
        before = line[:m.start()].rstrip()
        if before and before[-1] not in SENTENCE_START:
            suspects.append(m.group(0))
    bad = []
    for s in suspects:
        if not all(any(x.startswith(st) or st.startswith(stem(x)) for st in stems) for x in words(s)):
            if s not in bad:
                bad.append(s)
    return bad


def check(line, fact_names, reported, known, regions=(), home=None, greeting=False):
    allowed = set(fact_names) | ({home} if greeting else set())
    return {"missing": [n for n in fact_names if n != home and not mentions(line, n)],
            "invented": invented(line, reported, known),
            "extra": [r for r in regions if r not in allowed and mentions(line, r)]}


# --- asking ---------------------------------------------------------------------------------------
def messages(card, fact_text, lang):
    if lang == "uk":
        who = (f"Персонаж: {card['name']}, {card['kind']} ({card['gender']}), живе: {card['home']}. "
               f"Вдача: {card['temperament']}.")
        task = f"Факт: {fact_text}" if fact_text else GREETING[lang]
    else:
        who = f"Character: {card['name']} the {card['kind']}, lives in {card['home']}. Temperament: {card['temperament']}."
        task = f"Fact: {fact_text}" if fact_text else GREETING[lang]
    return [{"role": "system", "content": SYSTEM[lang]}, {"role": "user", "content": f"{who}\n{task}"}]


def ask(model, msgs, seed):
    body = json.dumps({"model": model, "messages": msgs, "format": SCHEMA, "stream": False,
                       "options": {"temperature": 0.7, "seed": seed}}).encode()
    req = urllib.request.Request(OLLAMA, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        reply = json.loads(r.read())
    try:
        out = json.loads(reply["message"]["content"])
    except json.JSONDecodeError:
        out = {"line": reply["message"]["content"], "names": []}
    return {"line": str(out.get("line", "")).strip(), "names": [str(n) for n in out.get("names", [])]}


class Cache:
    def __init__(self, path):
        self.path = path
        self.data = {}
        if path.exists():
            for row in path.read_text(encoding="utf-8").splitlines():
                r = json.loads(row)
                self.data[r["key"]] = r
        path.parent.mkdir(parents=True, exist_ok=True)

    def get(self, key):
        return self.data.get(json.dumps(key))

    def put(self, key, value):
        r = {"key": json.dumps(key), **value}
        self.data[r["key"]] = r
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int, nargs="?", default=42)
    ap.add_argument("--models", nargs="+", default=["gemma3:12b"])
    ap.add_argument("--lang", default="uk", choices=("uk", "en"))
    ap.add_argument("--npcs", type=int, default=0, help="only the first N NPCs (0 = all)")
    args = ap.parse_args()

    w = generate(args.seed)
    t = LANGUAGES[args.lang](w)
    known = known_names(w, args.lang)
    regions = [t.region(r) for r in range(len(w.regions))]
    cache = Cache(OUT / "cache.jsonl")
    npcs = range(len(w.npcs))[:args.npcs or None]
    lines = [f"# Голоси NPC: світ {args.seed}, {args.lang}", "",
             "Моделі: " + ", ".join(f"`{m}`" for m in args.models) + ". "
             "⚠ — втрачена назва з факту або вигадана назва (евристика, перевірте очима).", ""]
    stats = {m: {"n": 0, "flagged": 0, "time": 0.0} for m in args.models}
    for i in npcs:
        card = persona(w, i, args.lang)
        lines += [f"## {t.npc(w.npcs[i])} — {card['home']}", "", f"*Вдача: {card['temperament']}*", ""]
        jobs = [("greeting", None, [])] + [(j, f, needed(w, f, args.lang)) for j, f in enumerate(w.npcs[i].facts)]
        for j, fact, fact_names in jobs:
            text = t.fact(fact) if fact else None
            lines.append(f"**Шаблон:** {text}" if text else "**Привітання**")
            lines.append("")
            for m in args.models:
                key = [m, args.seed, i, j, args.lang, PROMPT_VERSION]
                r = cache.get(key)
                if r is None:
                    start = time.time()
                    try:
                        out = ask(m, messages(card, text, args.lang), seed=args.seed * 1000 + i)
                    except OSError as e:
                        sys.exit(f"Ollama at {OLLAMA} didn't answer ({e}). Is `ollama serve` running "
                                 f"and is `{m}` pulled?")
                    r = cache.put(key, {**out, "seconds": round(time.time() - start, 1)})
                    print(f"{m}: npc {i} {j}: {r['seconds']} s", flush=True)
                found = check(r["line"], fact_names, r["names"], known, regions, card["home"],
                              greeting=fact is None)
                flag = "; ".join(f"{k}: {', '.join(v)}" for k, v in found.items() if v)
                s = stats[m]
                s["n"] += 1
                s["flagged"] += bool(flag)
                s["time"] += r["seconds"]
                lines.append(f"- `{m.split('/')[-1]}` ({r['seconds']} с): {r['line']}"
                             + (f"  \n  ⚠ {flag}" if flag else ""))
            lines.append("")
    lines += ["## Підсумок", "", "| модель | реплік | з ⚠ | с на репліку |", "|---|---|---|---|"]
    for m, s in stats.items():
        lines.append(f"| `{m}` | {s['n']} | {s['flagged']} | {s['time'] / max(1, s['n']):.1f} |")
    out = OUT / f"world_{args.seed}_{args.lang}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"report: {out}")


if __name__ == "__main__":
    main()
