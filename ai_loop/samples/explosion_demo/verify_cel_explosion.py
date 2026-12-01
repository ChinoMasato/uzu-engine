#!/usr/bin/env python3
"""Verify the cel explosion (B-2105) on the explosion stage.

A --style cel --auto explosion is placed and checked for
(a) the three flat bands at peak (near-white core, yellow
mid, orange outer -- each present as its own colour, not a
gradient), (b) quantised growth: shell_step (state) holds
and jumps, never slides, covering several steps, and
(c) the B-2002 contract at the end: inactive, elapsed equal
to the recipe duration, last_sfx published, and the bright
pixels gone.

Run:  GODOT=<engine binary> python3 verify_cel_explosion.py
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

STATE = ["Main/Explosion:active", "Main/Explosion:elapsed",
         "Main/Explosion:shell_step", "Main/Explosion:last_sfx",
         "Main/Explosion:shake_amount"]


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


def bands(path):
    w, h, rgb = visual_check.load_png(path)
    white = yellow = orange = bright = 0
    for i in range(0, w * h * 3, 3):
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        if r > 240 and g > 232 and b > 205:
            white += 1
        elif r > 225 and g > 165 and b < 120:
            yellow += 1
        elif r > 205 and 80 < g < 175 and b < 80:
            orange += 1
        if r > 200 and g > 200 and b > 200:
            bright += 1
    return {"white": white, "yellow": yellow,
            "orange": orange, "bright": bright}


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_celexpl_")
    try:
        project = os.path.join(work, "stage")
        shutil.copytree(HERE, project,
                        ignore=shutil.ignore_patterns("__pycache__"))
        run_uzu(project, ["explosion", "--scene", "main.tscn",
                          "--position", "0,0.5,-0.8",
                          "--style", "cel", "--auto"])
        steps = []
        peak = {}
        end_state = {}
        end_bands = {}
        with aiplayer.Game(project, render=True) as game:
            # The band census waits for full growth (frame 26,
            # still phase 0): at the first steps the ball is
            # correctly small and the bands are a few hundred
            # pixels. Step sampling continues from there --
            # shell_step keeps rising through the collapse
            # steps, so holds/distinct/monotone still bite.
            shot = game.step(frames=26, state=STATE,
                             image=os.path.join(work, "peak.png"))
            steps.append((shot.get("state") or {}).get(
                "Main/Explosion:shell_step"))
            peak = bands(os.path.join(work, "peak.png"))
            for _ in range(11):
                shot = game.step(frames=3, state=STATE)
                steps.append((shot.get("state") or {}).get(
                    "Main/Explosion:shell_step"))
            end = game.step(frames=80, state=STATE,
                            image=os.path.join(work, "end.png"))
            end_state = end.get("state") or {}
            end_bands = bands(os.path.join(work, "end.png"))

        growth = [s for s in steps if s is not None]
        distinct = sorted(set(growth))
        holds = sum(1 for a, b in zip(growth, growth[1:]) if a == b)
        monotone = all(b >= a for a, b in zip(growth, growth[1:]))
        report = {"peak_bands": peak, "shell_steps": growth,
                  "distinct_steps": distinct, "holds": holds,
                  "end_state": end_state, "end_bands": end_bands}
        checks = {
            "three_bands": (peak["white"] > 120
                            and peak["yellow"] > 120
                            and peak["orange"] > 120),
            "stepped_growth": (len(distinct) >= 3 and holds >= 2
                               and monotone),
            "contract_and_residue": (
                end_state.get("Main/Explosion:active") is False
                and abs((end_state.get("Main/Explosion:elapsed")
                         or 0) - 1.9333) < 0.01
                and end_state.get("Main/Explosion:last_sfx")
                == "explosion"
                and end_state.get("Main/Explosion:shake_amount") == 0
                and end_bands["bright"] < max(40, peak["bright"] // 20)),
        }
        report["checks"] = checks
        report["ok"] = all(checks.values())
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
