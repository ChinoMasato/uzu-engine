#!/usr/bin/env python3
"""Verify the Kuwahara prototype flattens like paint (B-1904).

Copies the kuwahara_demo stage (Forward+) to a temp dir,
captures it, applies the filter, captures again, and measures the
painterly signature. By default the filter is applied with the
catalogued command `uzu.py look <project> kuwahara` (fragment
shader, radius 3); `--method compute` applies the CompositorEffect
version through kuwahara_tool.gd instead, for comparison:

- the painterly signature: moderate-gradient pixels (smooth
  shading) become fewer and the subject crop's distinct colours
  collapse -- regions turn into flat washes separated by steps
  (the mean gradient of the *remaining* moderate pixels does not
  drop; the steps sharpen, which is the look);
- strong edges must mostly survive (count of high-gradient
  pixels stays within 60%..140%) -- the filter flattens regions,
  it does not blur the drawing away.

The frame cost is NOT measured here (it needs the local GPU and
V-Sync off); the RTX 4050 1080p values are declared in
look_presets.py (radius 3: +1.38 ms, budget 2 ms).

Usage: GODOT=<editor binary> python3 verify_kuwahara.py [--method look|compute] [--radius 3]
Exit 0 when the flattening signature holds.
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


def run_kuwahara_tool(project):
    """Apply the compute version through its standalone tool script
    (kept for comparison with the catalogued look command)."""
    godot = os.environ["GODOT"]
    tool = os.path.join(LOOP, "kuwahara_tool.gd")
    proc = subprocess.run(
        [godot, "--headless", "--path", project, "--script", tool,
         "--", "--scene", "res://main.tscn"],
        capture_output=True, text=True, timeout=600)
    for line in proc.stdout.splitlines():
        if line.startswith("UZU_RESULT "):
            return json.loads(line[len("UZU_RESULT "):])
    raise RuntimeError("kuwahara_tool failed: %s %s"
                       % (proc.stdout[-400:], proc.stderr[-400:]))


def stats(path):
    w, h, rgb = visual_check.load_png(path)

    def lum(x, y):
        i = (y * w + x) * 3
        return 0.2126 * rgb[i] + 0.7152 * rgb[i + 1] \
            + 0.0722 * rgb[i + 2]

    moderate, strong = 0, 0
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            grad = abs(lum(x + 1, y) - lum(x - 1, y)) \
                + abs(lum(x, y + 1) - lum(x, y - 1))
            if 2 < grad <= 40:
                moderate += 1
            elif grad > 80:
                strong += 1
    colours = set()
    for y in range(60, 220):
        for x in range(270, 380):
            i = (y * w + x) * 3
            colours.add((rgb[i], rgb[i + 1], rgb[i + 2]))
    return {"moderate_gradient_pixels": moderate,
            "strong_edge_pixels": strong,
            "subject_unique_colours": len(colours)}


def main():
    method = "compute" if "--method" in sys.argv and \
        sys.argv[sys.argv.index("--method") + 1] == "compute" else "look"
    radius = sys.argv[sys.argv.index("--radius") + 1] \
        if "--radius" in sys.argv else "3"
    work = tempfile.mkdtemp(prefix="uzu_kuwahara_")
    project = os.path.join(work, "kuwahara_demo")
    shutil.copytree(HERE, project)
    before = os.path.join(work, "before.png")
    after = os.path.join(work, "after.png")
    run_uzu(project, "shot", "--out", before, "--frames", "8")
    if method == "compute":
        applied = run_kuwahara_tool(project)
    else:
        applied = run_uzu(project, "kuwahara", "--scene",
                          "res://main.tscn", "--radius", radius)
    run_uzu(project, "shot", "--out", after, "--frames", "8")
    b, a = stats(before), stats(after)
    result = {"method": method, "applied": applied, "before": b, "after": a,
              "shots": {"before": before, "after": after}}
    result["flattened"] = \
        a["moderate_gradient_pixels"] < b["moderate_gradient_pixels"] * 0.92 \
        and a["subject_unique_colours"] < b["subject_unique_colours"] * 0.85
    result["edges_kept"] = 0.6 * b["strong_edge_pixels"] \
        < a["strong_edge_pixels"] < 1.4 * b["strong_edge_pixels"]
    result["ok"] = bool(applied.get("ok")) and result["flattened"] \
        and result["edges_kept"]
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
