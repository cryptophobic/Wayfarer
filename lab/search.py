"""A trained policy inside a tree search: the network says what is worth trying and what a
position is worth, the search checks it by playing ahead.

    python -m lab.search kael_rhen_wolves --model runs/lab/kael_rhen_wolves/ppo_seed1_last.zip --sims 2000

Each of the two alone has a blind spot. The game's MCTS orders a unit's turns by how the board
looks right after them and scores positions by playing on with a rule of thumb, so a move that
pays two rounds later (a wave cast on an empty cell) is tried last and looks worthless. A policy
alone never looks ahead: one wrong action and the line is gone. Here the tree is over single
engine actions (the same list the policy learned, lab/env.py), and

- which action to try next is PUCT: the mean result so far + c x the policy's probability x
  sqrt(visits of the position) / (1 + visits of the action), so what the policy likes is tried
  first and the rest still gets its turn;
- a new position is scored by the network's value, a finished battle by its real score;
- the enemies answer inside a step, by their scripts, so the tree holds only the heroes' choices.

The scene is deterministic, so the search also remembers the best finished battle it has seen in
any of its look-aheads; the answer is that battle or the one actually played, whichever is better.
Results go to runs/lab/<scene>/search_<model name>.json.
"""
import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
from sb3_contrib import MaskablePPO

from lab import scenes
from lab.engine import advance, step
from lab.env import BattleEnv
from lab.score import over, result, summary
from lab.solve import RUNS


class Net:
    """The policy's two answers for a position: a probability per allowed action, and a value."""

    def __init__(self, model, scene, even=0.1):
        self.policy, self.env, self.even = model.policy, BattleEnv(scene), even
        self.policy.set_training_mode(False)

    def __call__(self, b):
        env = self.env
        env.b = b
        allowed = np.flatnonzero(env.actions.mask(b))
        with torch.no_grad():
            obs = torch.as_tensor(env._obs()[None])
            pi, vf = self.policy.mlp_extractor(self.policy.extract_features(obs))
            logits = self.policy.action_net(pi)[0].numpy()[allowed]
            value = float(self.policy.value_net(vf)[0, 0])
        p = np.exp(logits - logits.max())
        p = (1 - self.even) * p / p.sum() + self.even / len(allowed)     # nothing is left untried for good
        return allowed, p, min(1.0, max(0.0, value))


class Node:
    __slots__ = ("b", "allowed", "prior", "visits", "total", "children", "value")

    def __init__(self, b, allowed, prior, value):
        self.b, self.allowed, self.prior, self.value = b, allowed, prior, value
        self.visits = np.zeros(len(allowed))
        self.total = np.zeros(len(allowed))
        self.children = {}


class Search:
    def __init__(self, scene, net, sims=1000, c=1.5):
        self.scene, self.net, self.sims, self.c = scene, net, sims, c
        self.actions = net.env.actions
        self.best, self.best_line = -1.0, None           # the best finished battle seen anywhere

    def _node(self, b):
        return Node(b, *self.net(b))

    def _pick(self, node):
        n = node.visits.sum()
        mean = np.where(node.visits > 0, node.total / np.maximum(node.visits, 1), node.value)
        return int(np.argmax(mean + self.c * node.prior * math.sqrt(n + 1) / (1 + node.visits)))

    def _simulate(self, root, played):
        node, trail, line = root, [], list(played)
        while True:
            k = self._pick(node)
            trail.append((node, k))
            child = node.children.get(k)
            if child is None:
                a = self.actions.engine(node.b, int(node.allowed[k]))
                line.append(a)
                b, _ = step(node.b, a, check=False)
                b = advance(b, side=0, actions=line)
                if over(self.scene, b):
                    value = result(self.scene, b)
                    node.children[k] = (value, a)
                    if value > self.best:
                        self.best, self.best_line = value, line
                else:
                    child = node.children[k] = (self._node(b), a)
                    value = child[0].value
                break
            if not isinstance(child[0], Node):           # a finished battle, seen before
                value = child[0]
                break
            line.append(child[1])
            advance_into = []
            b, _ = step(node.b, child[1], check=False)
            advance(b, side=0, actions=advance_into)     # the enemies' replies, for the record only
            line += advance_into
            node = child[0]
        for n, k in trail:
            n.visits[k] += 1
            n.total[k] += value

    def play(self, log=None, rng=None, warm=0, noise=0.25, record=None):
        """Play the scene: `sims` look-aheads before every action, then the most visited one.
        Returns (final position, every action of the battle played).
        rng: play to learn from rather than to win: the root's priors are mixed with noise
        (Dirichlet, `noise` of the weight) so every battle looks somewhere new, and the first
        `warm` actions are drawn in proportion to their visits instead of taking the top one.
        record: a list that gets (observation, allowed actions, their share of the visits) for
        every position played through."""
        played = []
        b = advance(self.scene.battle, side=0, actions=played)
        root = self._node(b)
        count = 0
        while True:
            if rng is not None and len(root.allowed) > 1:
                root.prior = (1 - noise) * root.prior + noise * rng.dirichlet([0.3] * len(root.allowed))
            for _ in range(self.sims - int(root.visits.sum())):
                self._simulate(root, played)
            share = root.visits / root.visits.sum()
            if record is not None:
                self.net.env.b = root.b
                record.append((self.net.env._obs(), root.allowed, share.astype(np.float32)))
            k = int(rng.choice(len(share), p=share)) if rng is not None and count < warm else int(np.argmax(share))
            count += 1
            a = self.actions.engine(root.b, int(root.allowed[k]))
            played.append(a)
            b, _ = step(root.b, a)
            b = advance(b, side=0, actions=played)
            if log:
                log(root, k, a)
            if over(self.scene, b):
                return b, played
            child = root.children.get(k)
            root = child[0] if child and isinstance(child[0], Node) else self._node(b)


def replay(scene, actions):
    b = scene.battle
    for a in actions:
        b, _ = step(b, a)
    return b


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("scene")
    p.add_argument("--model", required=True, help="a policy saved by lab/train.py (.zip)")
    p.add_argument("--sims", type=int, default=1000, help="look-aheads before every action")
    p.add_argument("--c", type=float, default=1.5, help="how much the policy's opinion weighs")
    p.add_argument("--quiet", action="store_true")
    args = p.parse_args()
    torch.set_num_threads(1)
    scene = scenes.load(args.scene)
    search = Search(scene, Net(MaskablePPO.load(args.model, device="cpu"), scene), args.sims, args.c)
    t = time.time()

    def log(root, k, a):
        if not args.quiet and a[0] in ("use", "end"):
            n = root.visits[k]
            print(f"  r{root.b.round} {root.b.active.spec.kind}: {a}  visits {int(n)}  mean {root.total[k] / max(n, 1):.3f}"
                  f"  net {root.value:.3f}  best seen {search.best:.3f}", flush=True)
    b, played = search.play(log)
    rows = {"played": (summary(scene, b), played)}
    if search.best_line is not None:
        rows["best seen"] = (summary(scene, replay(scene, search.best_line)), search.best_line)
    name = max(rows, key=lambda k: rows[k][0]["score"])
    for k, (row, _) in rows.items():
        print(f"{args.scene} {k}: score {row['score']}  win {row['win']}  rounds {row['rounds']}"
              f"  standing {row['standing']}  hp {row['hp']}")
    out = RUNS / args.scene / f"search_{Path(args.model).stem}_{args.sims}.json"
    out.write_text(json.dumps({**rows[name][0], "how": name, "played": rows["played"][0], "sims": args.sims,
                               "model": args.model, "seconds": round(time.time() - t),
                               "actions": [list(a) for a in rows[name][1]]}, ensure_ascii=False), encoding="utf-8")
    print(f"{round(time.time() - t)} s -> {out}")


if __name__ == "__main__":
    main()
