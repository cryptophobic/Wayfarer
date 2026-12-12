"""The search teaches the network, the network guides the search: the loop of AlphaZero, for one
player (the enemies are scripts) on one scene.

    python -m lab.zero kael_rhen_wolves --init runs/lab/kael_rhen_wolves/ppo_seed1_last.zip --hours 6

Every round:
1. several workers play the scene with the guided search (lab/search.py), with noise so the
   battles differ; every position played through is kept with how the search split its visits
   there and how the battle ended;
2. the network learns from the recent rounds: its probabilities towards the search's visits, its
   value towards the battle's score. The best finished battle any search has ever seen is in
   every lesson too (its actions as the answers, its score as the value): the scene is
   deterministic, so a battle seen once is a line that exists;
3. the new network plays the scene once without noise; that battle goes to the curve
   (runs/lab/<scene>/<tag>_seed<N>.csv: round, battles so far, its score, the best seen so far, the
   mean score of the noisy battles, the two losses, seconds).

The best battle so far (played or seen) is kept in runs/lab/<scene>/<tag>_seed<N>.json, like
lab/train.py keeps its own, and the latest network in <tag>_seed<N>.zip. Nothing here uses a
recorded battle of a person's; `--init` only starts from a policy lab/train.py trained.
"""
import argparse
import json
import time
from collections import deque
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import torch
from sb3_contrib import MaskablePPO

from lab import scenes
from lab.engine import step
from lab.env import BattleEnv
from lab.score import over, result, summary
from lab.search import Net, Search
from lab.solve import RUNS


def _work(job):
    """One worker's share of a round: `games` noisy battles (or one plain one to judge by)."""
    name, model, sims, c, games, seed, warm = job
    torch.set_num_threads(1)
    scene = scenes.load(name)
    search = Search(scene, Net(MaskablePPO.load(model, device="cpu"), scene), sims, c)
    rng = np.random.default_rng(seed) if games else None
    samples, scores, played = [], [], None
    for _ in range(max(1, games)):
        record = []
        b, played = search.play(rng=rng, warm=warm, record=record)
        z = result(scene, b)
        scores.append(z)
        samples += [(obs, allowed, share, z) for obs, allowed, share in record]
    return samples, scores, played, search.best, search.best_line


def line_samples(scene, env, actions):
    """A finished battle as a lesson: each position a hero acted in, with the action taken."""
    b, z, out = scene.battle, None, []
    states = []
    for a in actions:
        if b.active.spec.script is None and b.active.side == 0:
            states.append((b, a))
        b, _ = step(b, a)
    z = result(scene, b)
    for s, a in states:
        env.b = s
        i = env.actions.index[env.actions.key(s, a)]
        out.append((env._obs(), np.array([i]), np.ones(1, np.float32), z))
    return out


def learn(policy, optimizer, data, n_actions, epochs=2, batch=512):
    obs = torch.as_tensor(np.stack([d[0] for d in data]))
    target = torch.zeros(len(data), n_actions)
    allowed = torch.zeros(len(data), n_actions, dtype=torch.bool)
    for i, d in enumerate(data):
        target[i, d[1]] = torch.as_tensor(d[2])
        allowed[i, d[1]] = True              # the visited list is the allowed list (or the one answer)
    z = torch.as_tensor(np.array([d[3] for d in data], np.float32))
    policy.set_training_mode(True)
    losses = []
    for _ in range(epochs):
        for idx in torch.randperm(len(data)).split(batch):
            pi, vf = policy.mlp_extractor(policy.extract_features(obs[idx]))
            logits = policy.action_net(pi)
            one = target[idx].max(1).values > 0.999          # a lesson with one answer: among all actions
            logits = torch.where(allowed[idx] | one[:, None], logits, torch.full_like(logits, -1e9))
            lp = -(target[idx] * torch.log_softmax(logits, 1)).sum(1).mean()
            lv = ((policy.value_net(vf)[:, 0] - z[idx]) ** 2).mean()
            optimizer.zero_grad()
            (lp + 4.0 * lv).backward()
            torch.nn.utils.clip_grad_norm_(policy.parameters(), 1.0)
            optimizer.step()
            losses.append((lp.item(), lv.item()))
    policy.set_training_mode(False)
    return np.mean(losses, 0)


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("scene")
    p.add_argument("--init", required=True, help="a policy saved by lab/train.py to start from")
    p.add_argument("--hours", type=float, default=1.0)
    p.add_argument("--workers", type=int, default=6, help="one judges, the rest play to learn")
    p.add_argument("--games", type=int, default=3, help="noisy battles per worker per round")
    p.add_argument("--sims", type=int, default=800)
    p.add_argument("--c", type=float, default=1.5)
    p.add_argument("--warm", type=int, default=40, help="actions drawn by visits before taking the top one")
    p.add_argument("--keep", type=int, default=150_000, help="positions remembered")
    p.add_argument("--lr", type=float, default=5e-4)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--tag", default="zero")
    args = p.parse_args()
    torch.set_num_threads(2)
    scene = scenes.load(args.scene)
    env = BattleEnv(scene)
    out = RUNS / args.scene / f"{args.tag}_seed{args.seed}"
    model = MaskablePPO.load(args.init, device="cpu")
    model.save(out.with_suffix(".zip"))
    optimizer = torch.optim.Adam(model.policy.parameters(), lr=args.lr)
    memory = deque(maxlen=args.keep)
    best, best_line, kept, games, t0 = -1.0, None, -1.0, 0, time.time()
    rows = ["round,battles,judged,best,mean,loss_policy,loss_value,seconds"]
    with Pool(args.workers) as pool:
        r = 0
        while time.time() - t0 < args.hours * 3600:
            r += 1
            jobs = [(args.scene, str(out.with_suffix(".zip")), args.sims, args.c, args.games if w else 0,
                     args.seed * 1_000_003 + r * 1000 + w, args.warm) for w in range(args.workers)]
            results = pool.map(_work, jobs)
            judged, judged_line = results[0][1][0], results[0][2]
            noisy = []
            for w, (samples, scores, played, seen, seen_line) in enumerate(results):
                if w:
                    memory.extend(samples)
                    noisy += scores
                    games += len(scores)
                for score, line in ((seen, seen_line), (scores[-1], played)):
                    if line is not None and score > best:
                        best, best_line = score, line
            if best > kept:
                kept = best
                b = scene.battle
                for a in best_line:
                    b, _ = step(b, a)
                assert over(scene, b)
                row = summary(scene, b)
                out.with_suffix(".json").write_text(json.dumps(
                    {**row, "how": "search", "steps": games, "seconds": round(time.time() - t0),
                     "actions": [list(a) for a in best_line]}, ensure_ascii=False), encoding="utf-8")
                print(f"  round {r}: best {row['score']}  win {row['win']}  rounds {row['rounds']}"
                      f"  standing {row['standing']}  hp {row['hp']}", flush=True)
            lesson = line_samples(scene, env, best_line) if best_line else []
            data = list(memory) + lesson * max(1, len(memory) // (20 * max(1, len(lesson))))
            lp, lv = learn(model.policy, optimizer, data, len(env.actions))
            model.save(out.with_suffix(".zip"))
            rows.append(f"{r},{games},{judged:.4f},{best:.4f},{np.mean(noisy):.4f},{lp:.3f},{lv:.4f},"
                        f"{time.time() - t0:.0f}")
            out.with_suffix(".csv").write_text("\n".join(rows) + "\n")
            print(f"round {r}: judged {judged:.3f}  noisy mean {np.mean(noisy):.3f}  best {best:.3f}"
                  f"  losses {lp:.2f} {lv:.4f}  {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
