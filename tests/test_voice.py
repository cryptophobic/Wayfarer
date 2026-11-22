"""tools/voice.py without Ollama: persona cards, the names a fact needs, and the checks."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

from voice import check, known_names, mentions, messages, needed, persona  # noqa: E402
from worldgen import generate  # noqa: E402

W = generate(42)


def test_names_count_when_declined():
    assert mentions("Перейди з Тихих полів до Кам'яного узгір'я", "Тихі поля")
    assert mentions("Ти знайдеш її в Маковому лузі", "Маковий луг")
    assert mentions("Шукай ключ 1 біля води", "ключ 1") and not mentions("Шукай ключ 2", "ключ 1")
    assert not mentions("Стережися скелі", "Тихі поля")


def test_every_fact_needs_its_names_and_the_template_has_them_all():
    from game.text import Ukrainian
    t = Ukrainian(W)
    known = known_names(W, "uk")
    for n in W.npcs:
        for f in n.facts:
            names = needed(W, f, "uk")
            assert names and not any(check(t.fact(f), names, [], known).values())


def test_invented_names_are_flagged():
    known = known_names(W, "uk")
    f = W.npcs[0].facts[1]                                   # rope in the Lonely Cliffs
    line = "Мотузку бачив у Відлюдних скелях, коло хати старого Мирослава."
    found = check(line, needed(W, f, "uk"), [], known)
    assert found["missing"] == [] and found["invented"] == ["Мирослава"]
    assert check(line, needed(W, f, "uk"), ["Чорний ліс"], known)["invented"][0] == "Чорний ліс"
    assert check(line, needed(W, f, "uk"), ["озеро"], known)["invented"] == ["Мирослава"]


def test_a_real_region_the_fact_doesnt_name_is_flagged_and_home_only_in_a_greeting():
    from game.text import Ukrainian
    t = Ukrainian(W)
    regions = [t.region(r) for r in range(len(W.regions))]
    f = W.npcs[1].facts[1]                                   # bucket of water: any lake or swamp
    line = "Біля кожного озера в Шепітливому гаю знайдеш відро і зачерпнеш води."
    assert check(line, needed(W, f, "uk"), [], known_names(W, "uk"), regions)["extra"] == ["Шепітливий гай"]
    assert check(line, needed(W, f, "uk"), [], known_names(W, "uk"), regions, "Шепітливий гай")["extra"] == [
        "Шепітливий гай"]                                   # home is no excuse to move things
    hello = "Здоров був у Шепітливому гаю!"
    assert not check(hello, [], [], known_names(W, "uk"), regions, "Шепітливий гай", greeting=True)["extra"]


def test_the_persona_is_seeded_and_the_prompt_carries_card_and_fact():
    card = persona(W, 0, "uk")
    assert card == persona(W, 0, "uk") and card["name"] == "Брам" and card["gender"] == "чоловік"
    msgs = messages(card, "Десь у Відлюдних скелях є мотузка.", "uk")
    assert "Брам" in msgs[1]["content"] and "мотузка" in msgs[1]["content"]
    assert "Привітай" in messages(card, None, "uk")[1]["content"]
