#!/usr/bin/env python3
"""Verify the flame kit (B-2001) on real frames.

Places a campfire and a torch on the night stage, then reads
two frames at different times through aiplayer:

  (a) colour ramp -- the flame has a yellow-white core and an
      orange mid-body (warm-pixel census),
  (b) motion -- the flame region differs between the frames
      (it is not a static billboard),
  (c) flicker -- the ground the light falls on changes
      brightness between the frames, and the driver's own
      flicker state advances.

Run:  GODOT=<engine binary> python3 verify_flame.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
AI_LOOP = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, AI_LOOP)

import visual_check  # noqa: E402
import aiplayer  # noqa: E402


def run_uzu(project, args):
    proc = subprocess.run(
        [sys.executable, os.path.join(AI_LOOP, "uzu.py"),
         "look", project] + args,
        capture_output=True, text=True,
        env={**os.environ, "GODOT": os.environ["GODOT"]})
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            return json.loads(line)
    raise RuntimeError("uzu look %s failed: %s%s"
                       % (args[0], proc.stdout, proc.stderr))


def warm(pixel):
    r, g, b = pixel
    return r > 140 and r - b > 70


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_flame_")
    project = os.path.join(work, "flame_demo")
    shutil.copytree(HERE, project,
                    ignore=shutil.ignore_patterns("__pycache__"))
    try:
        fire = run_uzu(project, ["flame", "--scene", "main.tscn",
                                 "--position", "0,0.12,-0.8",
                                 "--name", "Flame"])
        torch = run_uzu(project, ["flame", "--scene", "main.tscn",
                                  "--position", "2.6,1.72,-2.2",
                                  "--scale", "0.45", "--name", "TorchFlame"])
        state = ["Main/Flame:flicker_value", "Main/Flame:phase"]
        with aiplayer.Game(project, render=True) as game:
            game.step(frames=40, state=state,
                      image=os.path.join(work, "a.png"))
            first = game.step(frames=1, state=state)["state"]
            game.step(frames=35, state=state,
                      image=os.path.join(work, "b.png"))
            second = game.step(frames=1, state=state)["state"]
        w, h, rgb_a = visual_check.load_png(os.path.join(work, "a.png"))
        _, _, rgb_b = visual_check.load_png(os.path.join(work, "b.png"))

        def px(rgb, x, y):
            i = (y * w + x) * 3
            return (rgb[i], rgb[i + 1], rgb[i + 2])

        warm_pixels = []
        core = 0
        orange = 0
        for y in range(h):
            for x in range(w):
                pixel = px(rgb_a, x, y)
                if warm(pixel):
                    warm_pixels.append((x, y))
                    if pixel[1] >= 150 and pixel[2] <= 110:
                        core += 1
                    if 60 <= pixel[1] <= 175 and pixel[2] < 90:
                        orange += 1
        report = {"fire_parts": fire.get("parts"),
                  "torch_parts": torch.get("parts"),
                  "warm_count": len(warm_pixels), "core_count": core,
                  "orange_count": orange}
        checks = {"colour_ramp": len(warm_pixels) > 200 and core > 20
                  and orange > 100}
        if warm_pixels:
            xs = [p[0] for p in warm_pixels]
            ys = [p[1] for p in warm_pixels]
            box = (max(0, min(xs) - 6), max(0, min(ys) - 6),
                   min(w - 1, max(xs) + 6), min(h - 1, max(ys) + 6))
            diff = 0.0
            count = 0
            for y in range(box[1], box[3] + 1):
                for x in range(box[0], box[2] + 1):
                    pa = px(rgb_a, x, y)
                    pb = px(rgb_b, x, y)
                    for c in range(3):
                        diff += abs(pa[c] - pb[c])
                    count += 1
            report["flame_mean_diff"] = round(diff / max(1, count * 3), 3)
            checks["motion"] = report["flame_mean_diff"] > 3.0
            # The lit ground: a strip under the flame box, warm
            # pixels excluded, must change brightness (flicker).
            gy0 = min(h - 1, box[3] + 8)
            gy1 = min(h - 1, box[3] + 44)
            la = lb = 0.0
            gcount = 0
            for y in range(gy0, gy1 + 1):
                for x in range(box[0], box[2] + 1):
                    if warm(px(rgb_a, x, y)):
                        continue
                    la += sum(px(rgb_a, x, y)) / 3.0
                    lb += sum(px(rgb_b, x, y)) / 3.0
                    gcount += 1
            report["ground_delta"] = (
                round(abs(la - lb) / max(1, gcount), 3))
            checks["ground_flicker"] = report["ground_delta"] > 1.0
        else:
            checks["motion"] = False
            checks["ground_flicker"] = False
        report["flicker_first"] = first
        report["flicker_second"] = second

        def phase_of(state):
            value = (state or {}).get("Main/Flame:phase")
            while isinstance(value, dict):
                value = value.get("value", value.get("y"))
            return value if isinstance(value, (int, float)) else None

        checks["driver_state"] = (
            phase_of(first) is not None and phase_of(second) is not None
            and phase_of(second) > phase_of(first))
        report["checks"] = checks
        report["ok"] = all(checks.values())
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
