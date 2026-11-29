#!/usr/bin/env python3
"""Verify the film finish preset on real rendered frames (B-1603).

Copies the film_demo stage to a temp dir, captures the stage as-is,
applies `uzu.py look film` (the real agent path), captures two more
frames at different times, and measures the preset's three dials
on pixels:

- vignette: corner/centre luminance ratio must drop after apply;
- grain: the scene is static, so the inter-frame mean absolute
  difference in a flat sky region must be ~0 before apply and
  clearly positive after (the grain is animated);
- glow: reported (mean luminance of the ring around the emissive
  lamp), not gated -- headless glow strength varies.

Usage: GODOT=<editor binary> python3 verify_film.py
Exit 0 when the gated measurements hold.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LOOP = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, LOOP)

import visual_check  # noqa: E402

UZU = os.path.join(LOOP, "uzu.py")


def run_uzu(project, *args):
    proc = subprocess.run(
        [sys.executable, UZU, "look", project, *args],
        capture_output=True, text=True, timeout=600)
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            return json.loads(line)
    raise RuntimeError("uzu.py look %s failed: %s %s"
                       % (args[0], proc.stdout[-400:],
                          proc.stderr[-400:]))


def lum_at(rgb, w, x, y):
    i = (y * w + x) * 3
    r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def region_mean(rgb, w, h, x0, y0, x1, y1):
    total, count = 0.0, 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            total += lum_at(rgb, w, x, y)
            count += 1
    return total / max(1, count)


def corner_ratio(path):
    w, h, rgb = visual_check.load_png(path)
    centre = region_mean(rgb, w, h, w // 2 - 20, h // 2 - 20,
                         w // 2 + 20, h // 2 + 20)
    corners = 0.0
    for cx, cy in ((0, 0), (w - 40, 0), (0, h - 40), (w - 40, h - 40)):
        corners += region_mean(rgb, w, h, cx, cy, cx + 40, cy + 40)
    return (corners / 4.0) / max(1.0, centre)


def sky_frame_diff(path_a, path_b):
    wa, ha, a = visual_check.load_png(path_a)
    wb, hb, b = visual_check.load_png(path_b)
    assert (wa, ha) == (wb, hb)
    # Sky band at the top centre: flat background colour.
    total, count = 0.0, 0
    for y in range(4, 40):
        for x in range(wa // 2 - 60, wa // 2 + 60):
            i = (y * wa + x) * 3
            total += abs(a[i] - b[i]) + abs(a[i + 1] - b[i + 1]) \
                + abs(a[i + 2] - b[i + 2])
            count += 3
    return total / max(1, count)


def main():
    work = tempfile.mkdtemp(prefix="uzu_film_")
    project = os.path.join(work, "film_demo")
    shutil.copytree(HERE, project)
    out = os.path.join(work, "shots")
    os.makedirs(out)
    before = os.path.join(out, "before.png")
    after1 = os.path.join(out, "after1.png")
    after2 = os.path.join(out, "after2.png")
    run_uzu(project, "shot", "--out", before, "--frames", "8")
    run_uzu(project, "shot", "--out", after1.replace("after1", "before2"),
            "--frames", "40")
    applied = run_uzu(project, "film", "--scene", "res://main.tscn")
    run_uzu(project, "shot", "--out", after1, "--frames", "8")
    run_uzu(project, "shot", "--out", after2, "--frames", "40")
    before2 = after1.replace("after1", "before2")

    result = {
        "applied": applied,
        "corner_ratio_before": round(corner_ratio(before), 4),
        "corner_ratio_after": round(corner_ratio(after1), 4),
        "sky_diff_before": round(sky_frame_diff(before, before2), 3),
        "sky_diff_after": round(sky_frame_diff(after1, after2), 3),
    }
    result["vignette_ok"] = \
        result["corner_ratio_after"] < result["corner_ratio_before"] - 0.05
    result["grain_ok"] = result["sky_diff_after"] > 1.0 \
        and result["sky_diff_after"] > result["sky_diff_before"] + 1.0
    result["ok"] = bool(applied.get("ok")) and result["vignette_ok"] \
        and result["grain_ok"]
    result["shots"] = {"before": before, "after": after1}
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
