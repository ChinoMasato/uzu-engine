#!/usr/bin/env python3
"""Verify planar reflection (B-729) on real frames.

Lays water on the pond stage twice -- once plain, once with
--reflect high -- and compares where the red tower shows up:

  (a) ablation -- red tower pixels inside the water region
      are ~absent without the reflector and plentiful with it,
  (b) mirror geometry -- the reflected red centroid sits
      below the tower's own centroid and within a few dozen
      pixels of its column,
  (c) the driver state reports a posed mirror camera and the
      tier that was requested.

Run:  GODOT=<engine binary> python3 verify_reflection.py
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


def redness(rgb, i):
    """How strongly a pixel reads as the red tower: the direct
    tower scores ~188, sky and water score near or below 0, and
    the measured reflection scores ~75 (a reflection in water
    is dimmer and colour-shifted by nature -- the gate is on
    red dominance and geometry, not on matching the direct
    image's saturation)."""
    return rgb[i] - max(rgb[i + 1], rgb[i + 2])


def red_census(path, threshold=40):
    w, h, rgb = visual_check.load_png(path)
    points = []
    for y in range(h):
        for x in range(w):
            if redness(rgb, (y * w + x) * 3) > threshold:
                points.append((x, y))
    return w, h, points


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_refl_")
    try:
        results = {}
        states = {}
        frame_ms = {}
        for label, extra in (("off", []), ("on", ["--reflect", "high"])):
            project = os.path.join(work, "stage_" + label)
            shutil.copytree(
                HERE, project,
                ignore=shutil.ignore_patterns("__pycache__"))
            placed = run_uzu(project, ["water", "--scene", "main.tscn",
                                       "--position", "0,0,-1",
                                       "--size", "14,10"] + extra)
            state = ["Main/WaterReflection:updates",
                     "Main/WaterReflection:tier"]
            with aiplayer.Game(project, render=True) as game:
                game.step(frames=10)  # warm-up
                import time
                t0 = time.perf_counter()
                shot = game.step(frames=30, state=state,
                                 image=os.path.join(
                                     work, label + ".png"))
                frame_ms[label] = round(
                    (time.perf_counter() - t0) / 30 * 1000, 2)
            results[label] = {"placed": placed.get("reflection"),
                              "shot_state": shot.get("state")}
            states[label] = shot.get("state")
        w, h, off_points = red_census(os.path.join(work, "off.png"))
        _, _, on_points = red_census(os.path.join(work, "on.png"))

        def tower_bottom(points):
            """Lowest row of the direct tower in the OFF frame
            (no reflection there, so every red point is the
            tower itself). The water zone starts below it; a
            percentile split of the ON frame would put the
            boundary inside the reflection itself."""
            if not points:
                return 0
            cx = sum(p[0] for p in points) / len(points)
            column = [p[1] for p in points if abs(p[0] - cx) < 40]
            return max(column) if column else max(
                p[1] for p in points)

        shore = tower_bottom(off_points) + 4

        def split(points):
            direct = [p for p in points if p[1] <= shore]
            in_water = [p for p in points if p[1] > shore]
            return direct, in_water

        off_direct, off_water = split(off_points)
        on_direct, on_water = split(on_points)

        def centroid(points):
            if not points:
                return None
            return (round(sum(p[0] for p in points) / len(points), 1),
                    round(sum(p[1] for p in points) / len(points), 1))

        report = {
            "off": {"direct": len(off_direct), "in_water": len(off_water)},
            "on": {"direct": len(on_direct), "in_water": len(on_water),
                   "direct_centroid": centroid(on_direct),
                   "reflected_centroid": centroid(on_water)},
            "driver_state": states.get("on"),
            # Wall-clock per frame under the software renderer
            # (lavapipe): a reference figure for the extra pass,
            # not a GPU measurement -- the RTX 4050 re-measure
            # stays on the record as the open item.
            "frame_ms_lavapipe_ref": frame_ms,
        }
        dc = report["on"]["direct_centroid"]
        rc = report["on"]["reflected_centroid"]
        checks = {
            "ablation": (len(on_water) > 300
                         and len(on_water) > len(off_water) * 3 + 200),
            "mirror_geometry": (
                dc is not None and rc is not None
                and rc[1] > dc[1] and abs(rc[0] - dc[0]) < 50),
            "driver_state": (
                isinstance(states.get("on"), dict)
                and (states["on"].get("Main/WaterReflection:updates")
                     or 0) > 0
                and states["on"].get("Main/WaterReflection:tier")
                == "high"),
        }
        report["checks"] = checks
        report["ok"] = all(checks.values())
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
