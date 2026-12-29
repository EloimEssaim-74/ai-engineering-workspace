"""Smoke test a single local ManiSkill environment and verify the saved video."""
import argparse
import json
from PIL import Image
import platform
from datetime import datetime
from pathlib import Path

import torch
import gymnasium as gym
import imageio_ffmpeg as ffmpeg
import mani_skill.envs  # register built-in tasks
import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manual", action="store_true", help="Pause after each PNG")
    args = parser.parse_args()
    out = Path("artifacts") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True)
    print(out.resolve(), flush=True)
    video = str(out / "run.mp4")
    env = gym.make("PickCube-v1", num_envs=1, sim_backend="cpu",
                   obs_mode="state", render_backend="cpu", render_mode="rgb_array")
    try:
        initial, _ = env.reset(seed=42)
        initial = initial.clone()
        env.action_space.seed(42)
        frames = []
        for step in range(1, 31):
            action = env.action_space.sample()
            obs, reward, done, timeout, _ = env.step(action)
            if not torch.isfinite(obs).all() or not torch.isfinite(reward).all():
                raise ValueError("non-finite state or reward")
            rgb = env.render()[0].cpu().numpy()
            if rgb.ndim != 3 or rgb.shape[-1] != 3 or rgb.dtype != np.uint8:
                raise ValueError("unexpected RGB format")
            frames.append(rgb.copy())
            row = dict(step=step, action=action.tolist(), reward=reward.item(),
                       delta=(obs - initial).abs().max().item(),
                       done=done.item(), timeout=timeout.item())
            with (out / "steps.jsonl").open("a", encoding="utf8") as log:
                print(json.dumps(row), file=log)
            if args.manual or step in (1, 15, 30):
                Image.fromarray(rgb).save(out / f"{step:02}.png")
            if args.manual:
                print(row)
                key = input("Enter: next / r: run remaining / q: abort > ").strip()
                if key == "q":
                    raise SystemExit(2)
                if key == "r":
                    args.manual = False
            if done.item() or timeout.item():
                break
    finally:
        env.close()
    if torch.equal(obs, initial):
        raise ValueError("unchanged state")
    h, w, _ = frames[0].shape
    if len(frames) < 2 or np.array_equal(frames[0], frames[-1]):
        raise ValueError("no visible motion")
    writer = ffmpeg.write_frames(video, (w, h), fps=20, macro_block_size=1)
    try:
        next(writer)
        for frame in frames:
            writer.send(frame.tobytes())
    finally:
        writer.close()
    reader = ffmpeg.read_frames(video)
    meta = next(reader)
    count = sum(1 for _ in reader)
    if count != len(frames) or meta["size"] != (w, h):
        raise ValueError("video verification failed")
    report = dict(task="PickCube-v1", seed=42, policy="random", sim="cpu", render="cpu",
                  python=platform.python_version(), torch=torch.__version__,
                  frames=count, size=[w, h], fps=meta["fps"])
    (out / "result.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(report)


if __name__ == "__main__":
    main()
