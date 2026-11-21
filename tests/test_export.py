"""The JSON export for other engines agrees with the world it came from."""
import json

from tools.export import dumps, export
from worldgen import generate
from worldgen.terrain import M, MATERIALS


def test_export_round_trips_and_places_everything_on_the_map():
    for seed in (1, 42, 7):
        w = generate(seed)
        d = json.loads(dumps(export(w)))
        tw = d["tileWidth"]
        assert len(d["tiles"]) == tw * d["tileHeight"]
        assert len(d["cellRegion"]) == d["cellWidth"] * d["cellHeight"]
        walk = {m["id"] for m in d["materials"] if m["walkable"]}
        assert [m["name"] for m in d["materials"]] == [m.name for m in MATERIALS]
        for door in d["doors"]:
            x, y = door["x"], door["y"]
            for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
                assert d["tiles"][(y + dy) * tw + x + dx] == M["door"]
            assert door["obstacle"] or door["obstacleUk"] == ""
        for thing in d["items"] + d["npcs"] + [d["spawn"], d["goal"]]:
            assert 0 <= thing["x"] < tw and 0 <= thing["y"] < d["tileHeight"]
        for item in d["items"]:
            assert d["tiles"][item["y"] * tw + item["x"]] in walk
        assert d["regions"][d["startRegion"]]["biome"] == "village"
        assert all(r["nameUk"] and r["nameEn"] for r in d["regions"])
