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


def test_manifest_lists_every_document_it_writes(tmp_path):
    docs = export(generate(42))
    write(docs, tmp_path)
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    kinds = {f["kind"] for f in manifest["files"]}
    assert kinds == set(docs) - {"manifest"}
    for f in manifest["files"]:
        assert json.loads((tmp_path / f["path"]).read_text())["format"] == f"wayfarer-{f['kind']}"
