#!/usr/bin/env python3
"""Verify the retro-anime look preset on real frames (B-1901).

Copies the anime_demo stage to a temp dir, captures it as-is,
applies `uzu.py look anime --cell Hero* --paint Ground,House,Roof`
(the real agent path), captures again, and measures:

- the cel crop (screen centre, the hero): the count of distinct
  colours must collapse -- continuous lambert shading becomes
  three declared bands plus an outline;
- the paint strip (a ground band): luminance variance must drop
  -- unshaded fixed lighting is flat where the lit ground had a
  gradient;
- the applied JSON must list both hero parts as cel and the
  ground/house/roof as paint.

Usage: GODOT=<editor binary> python3 verify_anime.py
Exit 0 when every gate holds.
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


def crop_stats(path, x0, y0, x1, y1):
    w, h, rgb = visual_check.load_png(path)
    colours = set()
    lums = []
    for y in range(y0, y1):
        for x in range(x0, x1):
            i = (y * w + x) * 3
            colours.add((rgb[i], rgb[i + 1], rgb[i + 2]))
            lums.append(0.2126 * rgb[i] + 0.7152 * rgb[i + 1]
                        + 0.0722 * rgb[i + 2])
    mean = sum(lums) / len(lums)
    var = sum((v - mean) ** 2 for v in lums) / len(lums)
    return {"unique_colours": len(colours), "lum_var": round(var, 2)}


def main():
    work = tempfile.mkdtemp(prefix="uzu_anime_")
    project = os.path.join(work, "anime_demo")
    shutil.copytree(HERE, project)
    out = os.path.join(work, "shots")
    os.makedirs(out)
    before = os.path.join(out, "before.png")
    after = os.path.join(out, "after.png")
    run_uzu(project, "shot", "--out", before, "--frames", "8")
    applied = run_uzu(project, "anime", "--scene", "res://main.tscn",
                      "--cell", "Hero*", "--paint", "Ground,House,Roof")
    run_uzu(project, "shot", "--out", after, "--frames", "8")

    w = 640
    cel_b = crop_stats(before, w // 2 - 90, 90, w // 2 + 90, 300)
    cel_a = crop_stats(after, w // 2 - 90, 90, w // 2 + 90, 300)
    paint_b = crop_stats(before, 40, 320, 300, 355)
    paint_a = crop_stats(after, 40, 320, 300, 355)
    result = {
        "applied": applied,
        "cel_crop": {"before": cel_b, "after": cel_a},
        "paint_strip": {"before": paint_b, "after": paint_a},
        "shots": {"before": before, "after": after},
    }
    cel_names = [os.path.basename(p) for p in applied.get("cel", [])]
    paint_names = [os.path.basename(p)
                   for p in applied.get("paint", [])]
    result["lists_ok"] = set(cel_names) == {"HeroBody", "HeroHead"} \
        and set(paint_names) == {"Ground", "House", "Roof"}
    result["cel_quantized"] = \
        cel_a["unique_colours"] < cel_b["unique_colours"] * 0.7
    result["paint_flat"] = paint_a["lum_var"] < paint_b["lum_var"]
    result["ok"] = bool(applied.get("ok")) and result["lists_ok"] \
        and result["cel_quantized"] and result["paint_flat"]
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
