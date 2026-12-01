#!/usr/bin/env python3
"""Verify the Phase 20 trio on one stage (B-2003).

The reflection_demo lakeside gets all three effect kits at
once -- planar-reflection water, a shore campfire (flame kit)
and an auto-triggered explosion over the pond -- and one
session checks that each still does its job in the others'
company:

  water     -- the tower's mirror image is in the pond
               (red-dominant pixels in the tower's column
               below the shore line; driver state live),
  flame     -- warm pixels are on screen and the brightness
               of the flame region moves between two late
               frames while the driver phase advances,
  explosion -- a bright flash peaks in the first frames and
               is gone by the end; the driver reports the
               recipe's sfx and finishes inactive.

The stage camera and tower are fixed, so the shore line is
the constant row derived in verify_reflection.py (the direct
tower's lower edge + margin).

Run:  GODOT=<engine binary> python3 verify_combined.py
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

STATE = ["Main/WaterReflection:tier", "Main/WaterReflection:updates",
         "Main/Flame:flicker_value", "Main/Flame:phase",
         "Main/Explosion:active", "Main/Explosion:elapsed",
         "Main/Explosion:last_sfx"]

SHORE_ROW = 160          # below this row is water (fixed stage)
TOWER_COLUMN = (280, 360)  # the tower and its reflection live here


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


def census(path):
    w, h, rgb = visual_check.load_png(path)
    mirror = 0        # red-dominant, in the water, tower column
    warm = 0          # flame-coloured pixels anywhere
    warm_lum = 0.0
    bright = 0        # explosion flash pixels
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 3
            r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
            if (y > SHORE_ROW and TOWER_COLUMN[0] <= x <= TOWER_COLUMN[1]
                    and r - max(g, b) > 40):
                mirror += 1
            if r > 180 and g > 80 and b < 110:
                warm += 1
                warm_lum += (r + g + b) / 3.0
            # The flash census stays on the pond's left half:
            # the campfire's white-hot core (right side) is a
            # legitimate all-channels-bright resident, not flash.
            if x < 320 and r > 200 and g > 200 and b > 200:
                bright += 1
    return {"mirror_red": mirror, "warm": warm,
            "warm_mean_lum": (warm_lum / warm) if warm else 0.0,
            "bright": bright}


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_combined_")
    try:
        project = os.path.join(work, "stage")
        shutil.copytree(HERE, project,
                        ignore=shutil.ignore_patterns("__pycache__"))
        run_uzu(project, ["water", "--scene", "main.tscn",
                          "--position", "0,0,-1", "--size", "14,10",
                          "--reflect", "high"])
        run_uzu(project, ["flame", "--scene", "main.tscn",
                          "--position", "2.6,-0.42,-6.5",
                          "--scale", "2"])
        run_uzu(project, ["explosion", "--scene", "main.tscn",
                          "--position", "-2.5,0.5,-1", "--auto"])
        shots = {}
        states = {}
        with aiplayer.Game(project, render=True) as game:
            states["boom"] = game.step(
                frames=4, state=STATE,
                image=os.path.join(work, "boom.png")).get("state")
            states["mid"] = game.step(
                frames=50, state=STATE,
                image=os.path.join(work, "mid.png")).get("state")
            states["late1"] = game.step(
                frames=80, state=STATE,
                image=os.path.join(work, "late1.png")).get("state")
            states["late2"] = game.step(
                frames=25, state=STATE,
                image=os.path.join(work, "late2.png")).get("state")
        for label in ("boom", "mid", "late1", "late2"):
            shots[label] = census(os.path.join(work, label + ".png"))

        end = states["late1"] or {}
        later = states["late2"] or {}
        flicker_pixels = abs(shots["late1"]["warm_mean_lum"]
                             - shots["late2"]["warm_mean_lum"])
        phase_travel = abs((later.get("Main/Flame:phase") or 0)
                           - (end.get("Main/Flame:phase") or 0))
        checks = {
            "water_mirror": (
                shots["late1"]["mirror_red"] > 100
                and end.get("Main/WaterReflection:tier") == "high"
                and (end.get("Main/WaterReflection:updates") or 0) > 0),
            "flame_present_and_flickering": (
                shots["late1"]["warm"] > 150
                and phase_travel > 0.5
                and flicker_pixels > 1.0),
            "explosion_flash_and_decay": (
                shots["boom"]["bright"] > 800
                and shots["boom"]["bright"]
                > shots["late1"]["bright"] * 2 + 500
                and (states["boom"] or {}).get(
                    "Main/Explosion:active") is True
                and end.get("Main/Explosion:active") is False
                and end.get("Main/Explosion:last_sfx") == "explosion"),
        }
        report = {"shots": shots, "states": states,
                  "flicker_pixels": round(flicker_pixels, 2),
                  "phase_travel": round(phase_travel, 2),
                  "checks": checks, "ok": all(checks.values())}
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
