#!/usr/bin/env python3
"""Verify environment reflection for water (B-2101).

The lakeside stage three ways -- plain water, --reflect env
(one static probe capture) and --reflect high (the B-729
planar mirror) -- plus a fourth build with the camera moved,
checking:

  (a) the tower's colour shows up in the env water, in the
      tower's column below the shore line,
  (b) the env driver captured exactly once (state),
  (c) the env build's steady frame cost is below the planar
      build's (lavapipe reference figures, not GPU numbers),
  (d) with the camera moved, the env reflection is still
      present in the water (approximate, not broken).

Run:  GODOT=<engine binary> python3 verify_env_reflection.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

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


def redness_points(path, threshold=40):
    w, h, rgb = visual_check.load_png(path)
    points = []
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 3
            if rgb[i] - max(rgb[i + 1], rgb[i + 2]) > threshold:
                points.append((x, y))
    return points


def build_and_shoot(work, label, extra, state, move_camera=False):
    project = os.path.join(work, "stage_" + label)
    shutil.copytree(HERE, project,
                    ignore=shutil.ignore_patterns("__pycache__"))
    if move_camera:
        tscn = os.path.join(project, "main.tscn")
        text = open(tscn, encoding="utf-8").read()
        moved = text.replace("0, 1.6, 6.5", "2.5, 2.4, 8.5")
        assert moved != text, "camera origin not found in stage"
        open(tscn, "w", encoding="utf-8").write(moved)
    run_uzu(project, ["water", "--scene", "main.tscn",
                      "--position", "0,0,-1", "--size", "14,10"] + extra)
    with aiplayer.Game(project, render=True) as game:
        game.step(frames=10)  # warm-up (the probe captures here)
        t0 = time.perf_counter()
        shot = game.step(frames=30, state=state,
                         image=os.path.join(work, label + ".png"))
        ms = round((time.perf_counter() - t0) / 30 * 1000, 2)
    return shot.get("state"), ms


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_envrefl_")
    try:
        state = ["Main/WaterReflection:captures",
                 "Main/WaterReflection:tier"]
        off_state, _ = build_and_shoot(work, "off", [], state)
        env_state, env_ms = build_and_shoot(
            work, "env", ["--reflect", "env"], state)
        _, planar_ms = build_and_shoot(
            work, "planar", ["--reflect", "high"],
            ["Main/WaterReflection:tier"])
        build_and_shoot(work, "moved", ["--reflect", "env"], state,
                        move_camera=True)

        off_points = redness_points(os.path.join(work, "off.png"))
        env_points = redness_points(os.path.join(work, "env.png"))
        moved_points = redness_points(os.path.join(work, "moved.png"))

        def tower_bottom(points):
            if not points:
                return 0
            cx = sum(p[0] for p in points) / len(points)
            column = [p[1] for p in points if abs(p[0] - cx) < 40]
            return max(column) if column else max(
                p[1] for p in points)

        shore = tower_bottom(off_points) + 4
        direct = [p for p in env_points if p[1] <= shore]
        in_water = [p for p in env_points if p[1] > shore]
        moved_water = [p for p in moved_points if p[1] > 180]

        def centroid(points):
            if not points:
                return None
            return (round(sum(p[0] for p in points) / len(points), 1),
                    round(sum(p[1] for p in points) / len(points), 1))

        dc, rc = centroid(direct), centroid(in_water)
        report = {
            "env": {"direct": len(direct), "in_water": len(in_water),
                    "direct_centroid": dc, "reflected_centroid": rc},
            "moved_in_water": len(moved_water),
            "driver_state": env_state,
            "frame_ms_lavapipe_ref": {"env": env_ms,
                                      "planar": planar_ms},
        }
        checks = {
            "reflection_present": (
                len(in_water) > 60 and dc is not None
                and rc is not None and rc[1] > dc[1]
                and abs(rc[0] - dc[0]) < 60),
            "captured_once": (
                isinstance(env_state, dict)
                and env_state.get("Main/WaterReflection:captures") == 1
                and env_state.get("Main/WaterReflection:tier") == "env"),
            "cheaper_than_planar": env_ms < planar_ms,
            "survives_camera_move": len(moved_water) > 40,
        }
        report["checks"] = checks
        report["ok"] = all(checks.values())
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
