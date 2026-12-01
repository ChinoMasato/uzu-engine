#!/usr/bin/env python3
"""Verify cel water (B-2102) on the lakeside stage.

The pond is laid with --style cel and two frames are taken,
checking (a) the water region's colours sit on the 3-colour
palette (two tones + foam) instead of a gradient, (b) both
tones are actually present, and (c) the surface moves --
frame difference in the water region and the driver's
scroll_phase advancing.

Run:  GODOT=<engine binary> python3 verify_cel_water.py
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

# The palette as rendered (measured on this renderer; the
# shader's source colours are lifted slightly on display).
PALETTE = [(15, 79, 147), (49, 167, 202), (249, 253, 255)]
REGION = (120, 520, 190, 320)  # x0, x1, y0, y1 -- inside the pond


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


def region_pixels(path):
    w, h, rgb = visual_check.load_png(path)
    x0, x1, y0, y1 = REGION
    out = []
    for y in range(y0, min(y1, h)):
        for x in range(x0, min(x1, w)):
            i = (y * w + x) * 3
            out.append((rgb[i], rgb[i + 1], rgb[i + 2]))
    return out


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_celwater_")
    try:
        project = os.path.join(work, "stage")
        shutil.copytree(HERE, project,
                        ignore=shutil.ignore_patterns("__pycache__"))
        placed = run_uzu(project, ["water", "--scene", "main.tscn",
                                   "--position", "0,0,-1",
                                   "--size", "14,10",
                                   "--style", "cel"])
        state = ["Main/WaterCel:scroll_phase"]
        with aiplayer.Game(project, render=True) as game:
            game.step(frames=20, image=os.path.join(work, "a.png"))
            shot = game.step(frames=25, state=state,
                             image=os.path.join(work, "b.png"))
        end_state = shot.get("state") or {}
        a = region_pixels(os.path.join(work, "a.png"))
        b = region_pixels(os.path.join(work, "b.png"))

        def nearest(px):
            best, best_d = None, None
            for idx, c in enumerate(PALETTE):
                d = sum((px[k] - c[k]) ** 2 for k in range(3))
                if best_d is None or d < best_d:
                    best, best_d = idx, d
            return best, best_d

        counts = [0, 0, 0]
        on_palette = 0
        for px in b:
            idx, d = nearest(px)
            if d <= 48 ** 2:
                on_palette += 1
                counts[idx] += 1
        total = len(b)
        diff = (sum(abs(a[i][k] - b[i][k])
                    for i in range(total) for k in range(3))
                / (total * 3))
        report = {
            "placed_style": placed.get("style"),
            "palette_share": round(on_palette / total, 3),
            "tone_counts": counts,
            "frame_diff": round(diff, 2),
            "scroll_phase": end_state.get("Main/WaterCel:scroll_phase"),
        }
        checks = {
            "quantised": report["palette_share"] > 0.72,
            "both_tones": (counts[0] > total * 0.10
                           and counts[1] > total * 0.10),
            "moving": (diff > 1.2
                       and (report["scroll_phase"] or 0) > 0.5),
        }
        report["checks"] = checks
        report["ok"] = all(checks.values())
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
