#!/usr/bin/env python3
"""Verify the flipbook flame (B-2103) on the flame stage.

A --style flipbook flame is placed at the campfire spot and
checked for the flipbook signature:

  (a) the atlas file was left in the project and the driver
      reports atlas_source == "file",
  (b) frame_index (state) holds for several frames, then
      steps by one -- sampled every 3 frames it must repeat
      and still cover several distinct frames,
  (c) on pixels, consecutive-shot differences alternate
      small (inside a hold: only light flicker and embers
      move) and large (a step changes the flame's shape),
  (d) the flame gradient reads like B-2001's: a bright
      near-white core inside warm orange.

Run:  GODOT=<engine binary> python3 verify_flipbook_flame.py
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

STATE = ["Main/Flame:frame_index", "Main/Flame:atlas_source",
         "Main/Flame:flicker_value"]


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


def warm_stats(path):
    w, h, rgb = visual_check.load_png(path)
    warm = 0
    core = 0
    pixels = []
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 3
            r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
            pixels.append((r, g, b))
            if r > 180 and g > 80 and b < 110:
                warm += 1
            if r > 240 and g > 210 and b > 140:
                core += 1
    return warm, core, (w, h, pixels)


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_flipflame_")
    try:
        project = os.path.join(work, "stage")
        shutil.copytree(HERE, project,
                        ignore=shutil.ignore_patterns("__pycache__"))
        placed = run_uzu(project, ["flame", "--scene", "main.tscn",
                                   "--position", "0,0.12,-0.8",
                                   "--style", "flipbook"])
        atlas_file = os.path.join(project, "uzu", "flame_atlas.png")
        atlas_exists = os.path.isfile(atlas_file)

        indices = []
        shots = []
        last_state = {}
        with aiplayer.Game(project, render=True) as game:
            for k in range(12):
                shot = game.step(
                    frames=3, state=STATE,
                    image=os.path.join(work, "s%02d.png" % k))
                last_state = shot.get("state") or {}
                indices.append(last_state.get("Main/Flame:frame_index"))
                shots.append(os.path.join(work, "s%02d.png" % k))
        warm, core, first = warm_stats(shots[0])
        _, _, _ = warm, core, first
        warm_last, core_last, _ = warm_stats(shots[-1])

        # Pairwise mean diffs between consecutive shots.
        loaded = [warm_stats(s)[2] for s in shots]
        w, h, _ = loaded[0]
        diffs = []
        for a, b in zip(loaded, loaded[1:]):
            total = 0.0
            for i in range(w * h):
                pa, pb = a[2][i], b[2][i]
                total += (abs(pa[0] - pb[0]) + abs(pa[1] - pb[1])
                          + abs(pa[2] - pb[2])) / 3.0
            diffs.append(round(total / (w * h), 3))

        distinct = sorted(set(i for i in indices if i is not None))
        holds = sum(1 for a, b in zip(indices, indices[1:]) if a == b)
        steps_ok = all(
            (b - a) % 8 in (0, 1)
            for a, b in zip(indices, indices[1:])
            if a is not None and b is not None)
        report = {
            "placed": placed,
            "atlas_file_exists": atlas_exists,
            "atlas_source": last_state.get("Main/Flame:atlas_source"),
            "frame_indices": indices,
            "distinct_frames": distinct,
            "holds": holds,
            "pair_diffs": diffs,
            "warm": warm_last, "core": core_last,
        }
        checks = {
            "atlas_left_in_project": (
                atlas_exists and report["atlas_source"] == "file"),
            "stepped_playback": (
                len(distinct) >= 4 and holds >= 3 and steps_ok),
            "pixel_signature": (
                len(diffs) >= 4 and min(diffs) < 0.45 * max(diffs)
                and max(diffs) > 0.8),
            "gradient": warm_last > 150 and core_last > 40,
        }
        report["checks"] = checks
        report["ok"] = all(checks.values())
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
