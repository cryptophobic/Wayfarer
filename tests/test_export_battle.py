"""The battle export for other engines tells the same battle as the log it came from."""
import json
from pathlib import Path

from tactics import replay
from tools.export_battle import export

LOGS = sorted((Path(__file__).resolve().parent.parent / "tactics" / "demo" / "logs").glob("*.json"))


def test_every_demo_log_exports_and_ends_where_the_log_ends():
    assert LOGS
    for path in LOGS:
        doc = json.loads(json.dumps(export(path), ensure_ascii=False))
        assert doc["format"] == "wayfarer-battle" and doc["version"] >= 1
        end = replay.play(path)
        last = doc["steps"][-1]["state"]
        alive = {u["id"]: u for u in last["units"] if u["alive"]}
        assert set(alive) == {u.id for u in end.units}, path.name
        for u in end.units:
            s = alive[u.id]
            assert ((s["x"], s["y"]), s["hp"], s["level"]) == (u.pos, u.hp, u.level), path.name
        assert doc["result"]["winner"] == end.winner and doc["result"]["round"] == end.round


def test_every_step_names_its_actor_and_moves_are_one_cell():
    doc = export(LOGS[0])
    ids = {u["id"] for u in doc["units"]}
    before = {u["id"]: u for u in doc["start"]["units"]}
    for s in doc["steps"]:
        assert s["actor"] in ids
        for e in s["events"]:
            assert e["type"]
            if e["type"] == "moved":
                p = before[e["unit"]]
                assert max(abs(e["x"] - p["x"]), abs(e["y"] - p["y"])) == 1
        before = {u["id"]: u for u in s["state"]["units"]}


def test_the_queue_starts_with_the_active_unit_and_names_only_the_living():
    for path in LOGS:
        doc = export(path)
        for st in [doc["start"]] + [x["state"] for x in doc["steps"]]:
            alive = {u["id"] for u in st["units"] if u["alive"]}
            if st["winner"] >= 0:
                assert st["queue"] == [] and st["next"] == []
                continue
            assert st["queue"] and st["queue"][0] == st["active"], path.name
            assert set(st["queue"]) <= alive and sorted(st["next"]) == sorted(alive), path.name
