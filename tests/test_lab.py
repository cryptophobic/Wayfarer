"""The lab's own promises (`lab/`); the engine has its tests in test_tactics.py. Skipped when the
lab's extra packages (requirements-lab.txt) are not installed."""
import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("gymnasium")

from lab import scenes
from lab.engine import advance, config, core, legal, step
from lab.env import Actions, BattleEnv
from lab.score import bound, over, promise, result
from lab.solve import play, solve, turns


def test_a_scene_is_a_fixed_position_with_the_games_units():
    s = scenes.load("rogue_wolf")
    assert [u.spec.kind for u in s.battle.units] == ["rogue", "wolf"]
    assert s.battle.rules.diagonal and not s.battle.blocked
    assert repr(s.battle) == repr(scenes.load("rogue_wolf").battle)


def test_a_name_switches_abilities_off_and_overrides_numbers():
    s = scenes.load("rogue_wolf-backstab-slip+wolf.hp=40")
    assert {a.name for a in s.heroes[0].spec.abilities} == {"bow", "dagger", "wait"}
    assert s.battle.units[1].hp == 40
    with pytest.raises(ValueError):
        scenes.load("rogue_wolf-nonsense")
    with pytest.raises(ValueError):
        scenes.load("nowhere")


def test_the_mask_is_exactly_what_the_engine_allows():
    for name in ("rogue_wolf", "knight_wolf", "knight_rogue_wolves2"):    # the wolf moves before Gart
        env = BattleEnv(scenes.load(name))
        rng = np.random.default_rng(0)
        for _ in range(20):
            obs, _ = env.reset()
            done = False
            while not done:
                allowed = np.flatnonzero(env.action_masks())
                assert {env.actions.engine(env.b, i) for i in allowed} == set(legal(env.b))
                assert env.observation_space.contains(obs)
                obs, reward, done, cut, info = env.step(rng.choice(allowed))
                done = done or cut
            assert reward == info["score"] == result(env.scene, env.b)
            b = env.scene.battle                         # the recorded battle is the battle played
            for a in info["battle"]:
                b, _ = step(b, a)
            assert b == env.b


def test_a_cell_ability_is_aimed_relative_to_its_user():
    s = scenes.load("knight_rogue_wolves2")              # no mage here: build the list by hand
    mage = config.spec(config.load(), "mage")
    b = core.new_battle([(mage, 0, (3, 3)), (s.battle.units[2].spec, 1, (10, 3))],
                        s.battle.rules, 12, 7)
    acts = Actions(b)
    b = advance(b, side=0)                               # the wolf goes first
    x, y = b.active.pos
    for a in legal(b):
        assert acts.engine(b, acts.index[acts.key(b, a)]) == a
    assert acts.key(b, ("use", "thunderstorm", (x + 2, y - 1), 0)) == ("use", "thunderstorm", (2, -1), 0)


def test_revisit_begins_battles_where_it_has_been_and_calls_only_whole_ones_battles():
    env = BattleEnv(scenes.load("rogue_wolf"), revisit=1.0)
    rng = np.random.default_rng(1)
    whole = 0
    for episode in range(30):
        env.reset(seed=episode)
        start = env.b
        done = False
        while not done:
            _, _, done, cut, info = env.step(rng.choice(np.flatnonzero(env.action_masks())))
            done = done or cut
        whole += "battle" in info
        assert ("battle" in info) == (start is env.start)
    assert whole == 1 and len(env.seen) > 5              # only the first began at the start


def test_no_position_is_worth_more_than_its_bound():
    s = scenes.load("rogue_wolf")
    rng = np.random.default_rng(2)
    for _ in range(50):
        b, bounds = advance(s.battle, side=0), []
        while not over(s, b):
            bounds.append(bound(s, b))
            acts = legal(b)
            b, _ = step(b, acts[rng.integers(len(acts))])
            b = advance(b, side=0)
        assert all(x >= result(s, b) for x in bounds)
        assert bounds == sorted(bounds, reverse=True)


def test_the_solver_finds_the_backstab_and_what_it_is_worth():
    s = scenes.load("rogue_wolf")
    score, line, _ = solve(s)
    assert score >= 0.5 + 0.3 + 0.2 * 2 / 3                         # a win at the cost of one bite, or better
    assert result(s, play(s, line)) == score
    assert any(a[:2] == ("use", "backstab") for path in line for a in path)


def test_a_whole_turn_ends_the_units_turn():
    b = advance(scenes.load("rogue_wolf").battle, side=0)
    options = turns(b)
    assert len(options) > 20
    for path, n in options[:40]:
        assert path[-1] == ("end",) or n.active is None or n.active.id != b.active.id or n.round != b.round


def test_a_lesson_adds_places_to_begin_and_only_the_scenes_start_makes_a_battle():
    s = scenes.load("rogue_wolf")
    line = solve(s)[1]
    spots, b = [], advance(s.battle, side=0)
    for path in line:
        spots.append(b)
        for a in path:
            b, _ = step(b, a)
        b = advance(b, side=0)
    env = BattleEnv(s, lesson=spots[1:])
    begun = set()
    for episode in range(40):
        env.reset(seed=episode)
        begun.add(env.b is env.start)
        assert env.whole == (env.b is env.start)
        assert env.b is env.start or any(env.b is x for x in spots[1:])
    assert begun == {True, False}


def test_shaping_pays_for_a_wave_only_once_someone_stands_in_it_and_never_touches_the_score():
    s = scenes.load("kael_rhen_wolves2")
    b = advance(s.battle, side=0)
    while b.active.spec.kind != "mage":                  # Rhen ends his turn where he stands
        b, _ = step(b, ("end",))
        b = advance(b, side=0)
    cells = [a[2] for a in legal(b) if a[:2] == ("use", "thunderstorm") and len(a) == 3]
    near = lambda cell: [u for u in b.units if core.dist(u.pos, cell) <= 1]
    empty, _ = step(b, ("use", "thunderstorm", next(c for c in cells if not near(c))))
    assert promise(s, empty) == 0.0
    one = next(c for c in cells if [u.side for u in near(c)] == [1])
    on, _ = step(b, ("use", "thunderstorm", one))
    assert promise(s, on) == pytest.approx(0.3 * 40 / 100)          # the wave's 40, of 2 x 50
    plain, shaped = BattleEnv(s), BattleEnv(s, shape=1.0)
    rng = np.random.default_rng(3)
    for env in (plain, shaped):
        env.reset()
    done, total = False, 0.0
    while not done:
        i = rng.choice(np.flatnonzero(plain.action_masks()))
        _, r0, done, _, info0 = plain.step(i)
        _, r1, _, _, info1 = shaped.step(i)
        total += r1
    assert info0["score"] == info1["score"] == r0


def test_the_plain_duel_is_the_labs_own_units_and_grid_names_spell_every_combination():
    from lab.grid import names
    scene = scenes.load("duel5+raider.script=steady")
    hero, foe = scene.battle.units
    assert (hero.spec.kind, foe.spec.kind, foe.spec.script) == ("warrior", "raider", "steady")
    assert [a.name for a in hero.spec.abilities] == ["strike"] and hero.spec.fear == 0
    assert names(["duel3", "duel5"], ["warrior.hp=40,60", "raider.move=2"]) == [
        "duel3+warrior.hp=40+raider.move=2", "duel3+warrior.hp=60+raider.move=2",
        "duel5+warrior.hp=40+raider.move=2", "duel5+warrior.hp=60+raider.move=2"]


def test_the_drill_waits_for_the_raider_and_wins_the_even_duel_the_brute_loses():
    from lab.players import row
    scene = scenes.load("duel5")
    assert not row(scene, "brute")["win"]
    assert row(scene, "drill")["score"] == pytest.approx(0.5 + 0.3 + 0.2 * 2 / 6, abs=1e-3)


def test_rhen_played_the_way_its_author_means_beats_the_yardstick_no_plain_player_does():
    from lab.players import row
    scene = scenes.load("yardstick_rhen")
    assert not row(scene, "brute")["win"] and not row(scene, "drill")["win"]
    author = row(scene, "author")
    assert author["win"] and author["hp"] == "10/30"
