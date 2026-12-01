#!/usr/bin/env python3
"""Verify the particle flame (B-2104) on the flame stage.

A --style particles flame is placed at the campfire spot and
checked for (a) the flame gradient (warm body, bright core),
(b) the light flicker landing on the ground -- the mean
brightness of the ground patch in front of the fire moves
across shots while the driver state (phase / flicker_value)
advances -- and (c) the oblique view: a second build with
the camera moved to a low side angle still reads as a flame
(billboards face the camera; the crossed quads of the other
methods are at their worst here). The oblique shot is kept
next to this script as oblique_particles.png.

Run:  GODOT=<engine binary> python3 verify_particles_flame.py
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

STATE = ["Main/Flame:flicker_value", "Main/Flame:phase"]
GROUND = (200, 440, 300, 350)  # x0, x1, y0, y1 in front of the fire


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
    warm = 0
    core = 0
    ground_total = 0.0
    ground_n = 0
    x0, x1, y0, y1 = GROUND
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 3
            r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
            if r > 180 and g > 80 and b < 110:
                warm += 1
            if r > 240 and g > 210 and b > 140:
                core += 1
            if x0 <= x <= x1 and y0 <= y <= y1:
                ground_total += (r + g + b) / 3.0
                ground_n += 1
    return {"warm": warm, "core": core,
            "ground_mean": ground_total / max(ground_n, 1)}


def build(work, label, move_camera=False):
    project = os.path.join(work, "stage_" + label)
    shutil.copytree(HERE, project,
                    ignore=shutil.ignore_patterns(
                        "__pycache__", "oblique_particles.png"))
    if move_camera:
        # A low side camera, re-aimed at the fire (basis
        # computed to look at (0, 0.7, -0.8) from (-2.6, 1.1,
        # 1.2)); moving the origin alone would look past it.
        tscn = os.path.join(project, "main.tscn")
        text = open(tscn, encoding="utf-8").read()
        original = ("Transform3D(1, 0, 0, 0, 0.921, 0.391, 0, "
                    "-0.391, 0.921, 0.8, 1.6, 3.4)")
        # tscn stores the basis row-major: the listing is
        # (x.x, y.x, z.x, x.y, y.y, z.y, x.z, y.z, z.z) of
        # the look-at axes, not axis-by-axis.
        oblique = ("Transform3D(0.610, 0.096, -0.787, 0.000, "
                   "0.993, 0.121, 0.793, -0.074, 0.605, "
                   "-2.600, 1.100, 1.200)")
        moved = text.replace(original, oblique)
        assert moved != text, "camera transform not found in stage"
        open(tscn, "w", encoding="utf-8").write(moved)
    run_uzu(project, ["flame", "--scene", "main.tscn",
                      "--position", "0,0.12,-0.8",
                      "--style", "particles"])
    return project


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_partflame_")
    try:
        project = build(work, "front")
        shots = []
        states = []
        with aiplayer.Game(project, render=True) as game:
            for k in range(6):
                shot = game.step(
                    frames=15, state=STATE,
                    image=os.path.join(work, "f%02d.png" % k))
                states.append(shot.get("state") or {})
                shots.append(census(os.path.join(work, "f%02d.png" % k)))
        oblique_project = build(work, "oblique", move_camera=True)
        oblique_path = os.path.join(work, "oblique.png")
        with aiplayer.Game(oblique_project, render=True) as game:
            game.step(frames=30, image=oblique_path)
        oblique = census(oblique_path)
        shutil.copyfile(oblique_path,
                        os.path.join(HERE, "oblique_particles.png"))

        ground_series = [round(s["ground_mean"], 2) for s in shots]
        phases = [s.get("Main/Flame:phase") for s in states]
        flickers = [s.get("Main/Flame:flicker_value") for s in states]
        report = {
            "front": shots[-1],
            "ground_series": ground_series,
            "phase_first_last": [phases[0], phases[-1]],
            "flicker_range": (round(min(flickers), 3),
                              round(max(flickers), 3)),
            "oblique": oblique,
        }
        checks = {
            "gradient": (shots[-1]["warm"] > 150
                         and shots[-1]["core"] > 40),
            "ground_flicker": (
                max(ground_series) - min(ground_series) > 2.0
                and (phases[-1] or 0) - (phases[0] or 0) > 3.0
                and max(flickers) - min(flickers) > 0.15),
            "oblique_reads": oblique["warm"] > 150,
        }
        report["checks"] = checks
        report["ok"] = all(checks.values())
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
