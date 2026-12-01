"""tools/serve.py: a battle played through the line protocol ends as the same battle played
directly, and a bad request gets an error without killing the server."""
import json
import subprocess
import sys
from pathlib import Path

from tactics import replay
from tools.serve import serve

ROOT = Path(__file__).resolve().parent.parent


def talk(requests):
    out = []
    serve((json.dumps(r) for r in requests), out.append)
    return [json.loads(o) for o in out]


def test_hello_and_errors():
    a, b, c = talk([{"id": 1, "cmd": "hello"}, {"id": 2, "cmd": "act", "action": {"kind": "end"}},
                    {"id": 3, "cmd": "nonsense"}])
    assert a == {"id": 1, "ok": True, "format": "wayfarer-serve", "version": 1}
    assert b["id"] == 2 and not b["ok"] and "start" in b["error"]
    assert c["id"] == 3 and not c["ok"]


def test_auto_battle_to_the_end_and_its_log_plays_back(tmp_path):
    from tools.serve import Session, handle
    session, start = handle(None, {"cmd": "start", "scenario": "knight_rogue_vs_troll", "seed": 3})
    doc = start["battle"]
    assert doc["format"] == "wayfarer-battle" and start["legal"]
    steps = list(doc["steps"])
    for _ in range(400):
        session, out = handle(session, {"cmd": "auto"})
        steps += out["steps"]
        if out["result"]["winner"] >= 0:
            break
    assert out["result"]["winner"] >= 0 and out["legal"] == []
    # every state the steps carry ends where the session is
    assert steps[-1]["state"]["winner"] == session.b.winner
    session, saved = handle(session, {"cmd": "save", "path": str(tmp_path / "live.json")})
    assert replay.play(saved["path"]).winner == session.b.winner


def test_act_takes_a_legal_action_and_refuses_another():
    from tools.serve import handle
    session, start = handle(None, {"cmd": "start", "scenario": "knight_vs_troll", "seed": 1})
    end = next(a for a in start["legal"] if a["kind"] == "end")
    session, out = handle(session, {"cmd": "act", "action": end})
    assert out["steps"][0]["action"]["kind"] == "end"
    try:
        handle(session, {"cmd": "act", "action": {"kind": "move", "dir": "nowhere"}})
        assert False, "an illegal action was taken"
    except ValueError:
        pass


def test_the_process_answers_a_line_per_request():
    p = subprocess.run([sys.executable, str(ROOT / "tools" / "serve.py")], cwd=ROOT,
                       input='{"id": 7, "cmd": "hello"}\n{"id": 8, "cmd": "start", "scenario": "knight_vs_troll"}\n',
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    lines = p.stdout.strip().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["id"] == 7 and json.loads(lines[1])["ok"]


def test_reach_lists_the_cells_a_walk_gets_to():
    from tools.serve import handle
    session, start = handle(None, {"cmd": "start", "scenario": "knight_rogue_vs_troll", "seed": 2})
    reach = start["reach"]
    assert reach, "a hero at the start can walk somewhere"
    hero = session.b.active.id
    far = max(reach, key=lambda r: len(r["path"]))
    session, out = handle(session, {"cmd": "path", "dirs": far["path"]})
    if session.b.active is not None and session.b.active.id == hero:   # still its turn: it stands there
        assert session.b.unit(hero).pos == (far["x"], far["y"])
    assert all(s["action"]["kind"] == "move" for s in out["steps"][:len(far["path"])])


def test_an_encounter_put_together_on_the_spot():
    from tools.serve import handle
    session, start = handle(None, {"cmd": "start", "seed": 4, "heroes": ["knight", "rogue"],
                                   "enemies": ["wolf", "wolf", "wolf"], "biome": "forest"})
    doc = start["battle"]
    assert [u["kind"] for u in doc["units"]] == ["knight", "rogue", "wolf", "wolf", "wolf"]
    assert doc["board"]["biome"] == "forest"
    for _ in range(400):
        if start["result"]["winner"] >= 0:
            break
        session, start = handle(session, {"cmd": "auto"})
    assert start["result"]["winner"] >= 0
