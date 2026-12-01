#!/usr/bin/env python3
"""Verify the flipbook explosion (B-2106) on the explosion
stage.

A --style flipbook --auto explosion is placed and checked
for (a) the atlas file left in the project and loaded at
runtime (atlas_source == "file"), (b) stepped playback:
frame_index holds and jumps through several frames, and
the pixel differences alternate small (hold) and large
(step), and (c) the B-2002 contract: a bright peak that
decays, and at the end inactive with elapsed equal to the
recipe duration and last_sfx published.

Run:  GODOT=<engine binary> python3 verify_flipbook_explosion.py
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
         "Main/Explosion:frame_index", "Main/Explosion:last_sfx",
         "Main/Explosion:atlas_source"]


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


def load_pixels(path):
    return visual_check.load_png(path)


def burst_count(pixels):
    # Warm burst colours (white-yellow core through orange
    # rim). An all-channels-bright census would miss the
    # burst: its yellow and orange bands are not bright in
    # blue, and the stage's crate occludes the white core.
    w, h, rgb = pixels
    return sum(1 for i in range(0, w * h * 3, 3)
               if rgb[i] > 200 and rgb[i + 1] > 90
               and rgb[i + 2] < 110)


def mean_diff(a, b):
    w, h, ra = a
    _, _, rb = b
    total = 0.0
    for i in range(w * h):
        j = i * 3
        total += (abs(ra[j] - rb[j]) + abs(ra[j + 1] - rb[j + 1])
                  + abs(ra[j + 2] - rb[j + 2])) / 3.0
    return total / (w * h)


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_flipexpl_")
    try:
        project = os.path.join(work, "stage")
        shutil.copytree(HERE, project,
                        ignore=shutil.ignore_patterns("__pycache__"))
        run_uzu(project, ["explosion", "--scene", "main.tscn",
                          "--position", "0,0.5,-0.8",
                          "--style", "flipbook", "--auto"])
        atlas_exists = os.path.isfile(
            os.path.join(project, "uzu", "explosion_atlas.png"))

        indices = []
        shots = []
        states = []
        with aiplayer.Game(project, render=True) as game:
            for k in range(14):
                shot = game.step(
                    frames=3, state=STATE,
                    image=os.path.join(work, "s%02d.png" % k))
                states.append(shot.get("state") or {})
                indices.append(
                    states[-1].get("Main/Explosion:frame_index"))
                shots.append(load_pixels(
                    os.path.join(work, "s%02d.png" % k)))
            end = game.step(frames=80, state=STATE,
                            image=os.path.join(work, "end.png"))
            end_state = end.get("state") or {}
            end_pixels = load_pixels(os.path.join(work, "end.png"))

        diffs = [round(mean_diff(a, b), 3)
                 for a, b in zip(shots, shots[1:])]
        distinct = sorted(set(i for i in indices if i is not None))
        holds = sum(1 for a, b in zip(indices, indices[1:]) if a == b)
        peak_burst = max(burst_count(s) for s in shots)
        end_burst = burst_count(end_pixels)
        report = {
            "atlas_file_exists": atlas_exists,
            "atlas_source": states[-1].get(
                "Main/Explosion:atlas_source"),
            "frame_indices": indices,
            "distinct_frames": distinct, "holds": holds,
            "pair_diffs": diffs,
            "peak_burst": peak_burst, "end_burst": end_burst,
            "end_state": end_state,
        }
        checks = {
            "atlas_left_in_project": (
                atlas_exists
                and report["atlas_source"] == "file"),
            "stepped_playback": (
                len(distinct) >= 5 and holds >= 3
                and min(diffs) < 0.45 * max(diffs)),
            "peak_decay_and_contract": (
                peak_burst > 800
                and end_burst < max(40, peak_burst // 20)
                and end_state.get("Main/Explosion:active") is False
                and abs((end_state.get("Main/Explosion:elapsed")
                         or 0) - 1.9333) < 0.01
                and end_state.get("Main/Explosion:last_sfx")
                == "explosion"),
        }
        report["checks"] = checks
        report["ok"] = all(checks.values())
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
