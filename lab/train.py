"""Teach MaskablePPO a scene and keep the best battle it plays.

    python -m lab.train rogue_wolf                       # one seed, stops at the exact score if known
    python -m lab.train knight_wolves2 --seeds 3 --steps 2000000

A scene is deterministic, so what training is asked for is a battle, not a habit: the best whole
battle of the scene the policy ever played is kept in runs/lab/<scene>/ppo_seed<N>.json with its
actions (and the policy of that moment in ppo_seed<N>.zip, the last one in ppo_seed<N>_last.zip).
That is either a battle played while training, with chance in its choices, or the one it plays
without chance (its likeliest action each time), tried every `--every` steps. The curve is in
ppo_seed<N>.csv: steps, the score without chance, the best so far, the mean score of recent
training battles (from wherever they began), seconds.

`--lesson <log>` begins half of the training battles somewhere along a recorded battle (one a
person won, say): the policy still has to play the scene from its start to be counted, but it
meets the end of a long line before it can find the beginning. Keep such runs apart with `--tag`.

Training stops at `--steps`, or as soon as the policy plays the scene's exact score
(runs/lab/<scene>/exact.json from lab/solve.py, if the scene was solved).
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
from sb3_contrib import MaskablePPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.vec_env import DummyVecEnv, SubprocVecEnv, VecMonitor

from lab import scenes
from lab.env import BattleEnv
from lab.engine import step
from lab.score import EPS, over, result, summary
from lab.solve import RUNS, cached


def greedy_battle(model, env):
    """The battle the policy plays when it always takes its likeliest action."""
    obs, _ = env.reset()
    done = False
    while not done:
        a, _ = model.predict(obs, action_masks=env.action_masks(), deterministic=True)
        obs, _, term, cut, _ = env.step(int(a))
        done = term or cut
    return env.b, list(env.played)


def lesson_positions(name, path):
    """Every position of a recorded battle (a log of the game's battle screen, or a
    runs/lab/<scene>/*.json of ours) where a hero is to act, as far as the battle still plays by
    today's rules on this scene."""
    if not path:
        return []
    scene = scenes.load(name)
    b, out = scene.battle, []
    for a in json.loads(Path(path).read_text(encoding="utf-8"))["actions"]:
        if b.active.spec.script is None and b.active.side == 0:
            out.append(b)
        try:
            b, _ = step(b, tuple(tuple(x) if isinstance(x, list) else x for x in a))
        except ValueError:
            break
        if over(scene, b):
            break
    return out


class Watch(BaseCallback):
    """Keeps the best whole battle of the scene seen so far, from either source: one the policy
    played while training (with chance in its choices; the scene is deterministic, so a battle
    played once can be played again) or the one it plays without chance, every `every` steps."""

    def __init__(self, scene, out, every, target):
        super().__init__()
        self.scene, self.out, self.every, self.target = scene, out, every, target
        self.env = BattleEnv(scene)
        self.best, self.best_at, self.greedy, self.next, self.t0 = -1.0, 0, -1.0, 0, time.time()
        self.rows = ["steps,greedy,best,mean,seconds"]

    def _keep(self, score, played, how):
        self.best, self.best_at = score, self.num_timesteps
        b = self.scene.battle
        for a in played:
            b, _ = step(b, a)
        row = summary(self.scene, b)
        self.model.save(self.out.with_suffix(".zip"))
        self.out.with_suffix(".json").write_text(json.dumps(
            {**row, "how": how, "steps": self.num_timesteps, "seconds": round(time.time() - self.t0),
             "actions": [list(a) for a in played]}, ensure_ascii=False), encoding="utf-8")
        print(f"  {self.num_timesteps:>9} steps  {time.time() - self.t0:5.0f} s  score {row['score']}"
              f"  win {row['win']}  rounds {row['rounds']}  hp {row['hp']}  ({how})", flush=True)

    def _on_step(self):
        for info in self.locals["infos"]:
            if info.get("score", -1.0) > self.best + 1e-9:
                self._keep(info["score"], info["battle"], "while training")
        if self.num_timesteps >= self.next:
            self.next = self.num_timesteps + self.every
            b, played = greedy_battle(self.model, self.env)
            self.greedy = result(self.scene, b)
            if self.greedy > self.best + 1e-9:
                self._keep(self.greedy, played, "without chance")
            recent = [e["r"] for e in self.model.ep_info_buffer]
            mean = float(np.mean(recent)) if recent else 0.0
            self.rows.append(f"{self.num_timesteps},{self.greedy:.4f},{self.best:.4f},{mean:.4f},"
                             f"{time.time() - self.t0:.0f}")
            self.out.with_suffix(".csv").write_text("\n".join(self.rows) + "\n")
        return self.target is None or self.best < self.target - EPS


def train(name, seed=0, steps=1_000_000, envs=8, every=10_000, stop=True, revisit=0.5, lesson=None,
          tag="ppo", shape=0.0, **ppo):
    scene = scenes.load(name)
    exact = cached(name, wait=False) if stop else None
    target = exact["score"] if exact else None
    out = RUNS / name / f"{tag}_seed{seed}"
    out.parent.mkdir(parents=True, exist_ok=True)
    make = [lambda: BattleEnv(scenes.load(name), lesson_positions(name, lesson), revisit, shape=shape)] * envs
    vec = VecMonitor(SubprocVecEnv(make) if envs > 1 else DummyVecEnv(make))
    kw = dict(n_steps=256, batch_size=512, n_epochs=4, gamma=0.995, gae_lambda=0.95, ent_coef=0.3,
              learning_rate=3e-4, policy_kwargs=dict(net_arch=[128, 128]))
    kw.update(ppo)
    model = MaskablePPO("MlpPolicy", vec, seed=seed, device="cpu", verbose=0, **kw)
    print(f"{name} seed {seed}: {len(BattleEnv(scene).actions)} actions, "
          f"exact {target if target is not None else 'unknown'}", flush=True)
    watch = Watch(scene, out, every, target)
    model.learn(steps, callback=watch)
    model.save(out.parent / f"{out.name}_last.zip")
    vec.close()
    return watch.best, watch.best_at


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("scenes", nargs="+")
    p.add_argument("--steps", type=int, default=1_000_000)
    p.add_argument("--seeds", type=int, default=1, help="how many seeds, from --seed up")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--envs", type=int, default=8)
    p.add_argument("--every", type=int, default=10_000, help="steps between the battles it is judged by")
    p.add_argument("--no-stop", action="store_true", help="train all the steps even past the exact score")
    p.add_argument("--revisit", type=float, default=0.5,
                   help="share of training battles begun from a position seen before (lab/env.py)")
    p.add_argument("--lesson", help="a recorded battle: half of the training battles begin somewhere along it")
    p.add_argument("--shape", type=float, default=0.0,
                   help="pay along the way for what the spells already cast promise (lab/env.py), x this")
    p.add_argument("--tag", default="ppo", help="the runs are kept as runs/lab/<scene>/<tag>_seed<N>.*")
    p.add_argument("--ent", type=float, default=0.3, help="entropy bonus: how hard it keeps exploring")
    args = p.parse_args()
    for name in args.scenes:
        for seed in range(args.seed, args.seed + args.seeds):
            best, at = train(name, seed, args.steps, args.envs, args.every, not args.no_stop, args.revisit, args.lesson,
                             args.tag, args.shape, ent_coef=args.ent)
            print(f"{name} seed {seed}: best {best} at {at} steps", flush=True)


if __name__ == "__main__":
    main()
