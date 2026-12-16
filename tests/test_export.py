"""The JSON export for other engines agrees with the world it came from."""
import json

from tools.export import dumps, export, write
from worldgen import generate
from worldgen.terrain import M, MATERIALS


def test_export_round_trips_and_places_everything_on_the_map():
    for seed in (1, 42, 7):
        w = generate(seed)
        docs = {k: json.loads(dumps(v)) for k, v in export(w).items()}
        for kind, d in docs.items():
            assert d["format"] == f"wayfarer-{kind}"
            assert d["version"] >= 1 and d["seed"] == seed
        g, e = docs["geometry"], docs["entities"]
        tw = g["tileWidth"]
        assert len(g["tiles"]) == tw * g["tileHeight"]
        assert len(g["cellRegion"]) == g["cellWidth"] * g["cellHeight"]
        walk = {m["id"] for m in g["materials"] if m["walkable"]}
        assert [m["name"] for m in g["materials"]] == [m.name for m in MATERIALS]
        regions = range(len(g["regions"]))
        for door in e["doors"]:
            x, y = door["x"], door["y"]
            for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
                assert g["tiles"][(y + dy) * tw + x + dx] == M["door"]
            assert door["obstacle"] or door["obstacleUk"] == ""
            assert door["a"] in regions and door["b"] in regions
        for thing in e["items"] + e["npcs"] + [e["spawn"], e["goal"]]:
            assert 0 <= thing["x"] < tw and 0 <= thing["y"] < g["tileHeight"]
        for item in e["items"]:
            assert g["tiles"][item["y"] * tw + item["x"]] in walk
            assert item["region"] in regions
        spots = {(s["x"], s["y"]): s for s in e["spots"]}
        assert len(spots) == len(e["spots"])                      # one spot per cell
        for s in e["spots"]:
            assert g["tiles"][s["y"] * tw + s["x"]] in walk and s["region"] in regions
            assert s["nameUk"] and s["whereUk"] and s["whereEn"]
        for item in e["items"]:   # an item hides in a spot on its own cell, and that spot names it
            assert spots[(item["x"], item["y"])]["item"] == item["name"] == spots[(item["x"], item["y"])]["item"]
            assert spots[(item["x"], item["y"])]["name"] == item["spot"]
        assert g["regions"][e["startRegion"]]["biome"] == "village"
        assert all(r["nameUk"] and r["nameEn"] for r in g["regions"])


def test_rules_and_dialogue_are_enough_to_play(worlds):
    """rules.json alone replays the checker's walkthrough (what another engine will do), and every
    line the game says is there in both languages."""
    for w in worlds[:60]:
        docs = export(w)
        r, d, e = docs["rules"], docs["dialogue"], docs["entities"]
        emits = {i["name"]: set(i["emits"]) for i in r["items"]}
        locks = {lk["door"]: lk for lk in r["locks"]}
        recipes = {rc["item"]: rc for rc in r["recipes"]}
        spent = {i["name"] for i in r["items"] if i["spent"]}
        have = set()
        for step in r["walkthrough"]:
            if step["kind"] == "get":
                have.add(step["item"])
            elif step["kind"] == "craft":
                assert set(recipes[step["item"]]["ingredients"]) <= have, w.seed
                have.add(step["item"])
            else:
                lock = locks[step["door"]]
                using = [i for i in step["items"] if i in have]
                assert using, w.seed
                hits = [x for x in lock["reactions"] if set(x["messages"]) & emits[using[0]]]
                assert hits and hits[0]["en"] and hits[0]["uk"], (w.seed, lock["obstacle"])
                have -= spent & {using[0]}
        for door in locks:   # every item either clears a lock or has its "does nothing" line
            for item in emits:
                works = any(set(x["messages"]) & emits[item] for x in locks[door]["reactions"])
                said = any(n["item"] == item and n["door"] == door for n in r["noEffect"])
                assert works != said, (w.seed, item, door)
        assert all(line["en"] and line["uk"] for line in d["lines"])
        assert len(d["npcs"]) == len(e["npcs"]) and len(d["spots"]) == len(e["spots"])
        for npc in d["npcs"]:
            assert npc["whoUk"] and npc["wayUk"] and npc["greetingUk"]
            assert all(f["textUk"] and f["textEn"] and f["topicUk"] for f in npc["facts"])
        for s, line in zip(e["spots"], d["spots"]):
            assert line["emptyUk"] and (bool(line["foundUk"]) == bool(s["item"]))


def test_manifest_lists_every_document_it_writes(tmp_path):
    docs = export(generate(42))
    write(docs, tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    kinds = {f["kind"] for f in manifest["files"]}
    assert kinds == set(docs) - {"manifest"}
    for f in manifest["files"]:
        assert json.loads((tmp_path / f["path"]).read_text(encoding="utf-8"))["format"] == f"wayfarer-{f['kind']}"


def test_items_say_what_they_can_do():
    """Every item in rules.json has a way for each of its messages, in both languages."""
    for seed in range(20):
        r = export(generate(seed))["rules"]
        for it in r["items"]:
            assert len(it["usesUk"]) == len(it["emits"]) == len(it["usesEn"]), (seed, it["name"])
            assert all(u and u.upper() != u for u in it["usesUk"] + it["usesEn"]), (seed, it)


def test_party_export_has_every_hero_and_plain_texts():
    from tools.export_party import PARTY, export as party
    doc = party()
    assert [h["kind"] for h in doc["heroes"]] == [k for k, _ in PARTY]
    for h in doc["heroes"]:
        assert h["nameUk"] and h["roleUk"] and h["hp"] > 0 and h["abilities"]
        for a in h["abilities"]:
            assert a["nameUk"] and a["whatUk"], (h["kind"], a["key"])
            assert "`" not in a["whatUk"] + a["whenUk"] and "**" not in a["whatUk"], (h["kind"], a["key"])
