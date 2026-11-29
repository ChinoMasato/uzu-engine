#!/usr/bin/env python3
"""Verify the B-1903 film extensions on real frames.

For each extension, a fresh copy of the film_demo stage gets the
film chain with every base dial at 0 and only that one effect on,
so the measured difference is the effect alone:

- halation: in the ring around the emissive lamp, the red bias
  (mean R - B) must rise -- the warm bleed around bright areas;
- chromatic aberration: at strong luminance edges, the channel
  disagreement (mean |R - B|) must rise -- the channels separate
  radially, most at the frame's edges;
- masked bloom: the lamp's own core pixels must stay (nearly)
  unchanged while the surround ring's luminance rises -- the
  emissive surface keeps its picture, only its halo blooms.

Usage: GODOT=<editor binary> python3 verify_filmfx.py
Exit 0 when every gate holds.
"""

import json
import math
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
BASE_DIALS = ["--glow", "0", "--grain", "0", "--vignette", "0",
              "--contrast", "0", "--levels", "0"]


def run_uzu(project, *args):
    proc = subprocess.run(
        [sys.executable, UZU, "look", project, *args],
        capture_output=True, text=True, timeout=600)
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            return json.loads(line)
    raise RuntimeError("uzu.py look %s failed: %s %s"
                       % (args[0], proc.stdout[-300:],
                          proc.stderr[-300:]))


def variant_shot(work, name, extra):
    project = os.path.join(work, name)
    shutil.copytree(HERE, project)
    run_uzu(project, "film", "--scene", "res://main.tscn",
            *BASE_DIALS, *extra)
    out = os.path.join(work, name + ".png")
    run_uzu(project, "shot", "--out", out, "--frames", "8")
    return visual_check.load_png(out)


def px(rgb, w, x, y):
    i = (y * w + x) * 3
    return rgb[i], rgb[i + 1], rgb[i + 2]


def lum(r, g, b):
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def find_lamp(w, h, rgb):
    best, bx, by = -1.0, 0, 0
    for y in range(h):
        for x in range(w):
            value = lum(*px(rgb, w, x, y))
            if value > best:
                best, bx, by = value, x, y
    return bx, by


def ring_stats(w, h, rgb, cx, cy, r0, r1):
    red_bias, lums, count = 0.0, 0.0, 0
    for y in range(max(0, cy - r1), min(h, cy + r1)):
        for x in range(max(0, cx - r1), min(w, cx + r1)):
            d = math.hypot(x - cx, y - cy)
            if r0 <= d <= r1:
                r, g, b = px(rgb, w, x, y)
                red_bias += r - b
                lums += lum(r, g, b)
                count += 1
    return {"red_bias": red_bias / max(1, count),
            "lum": lums / max(1, count), "count": count}


def core_stats(w, h, base, other, cx, cy, r):
    """Mean abs diff over the lamp's own surface pixels only --
    those at lamp brightness in the base image. (The headless
    Compatibility background renders black, so a plain disc
    around the lamp would mix in surround pixels, which the
    bloom is *supposed* to change.)"""
    diff, count = 0.0, 0
    for y in range(max(0, cy - r), min(h, cy + r)):
        for x in range(max(0, cx - r), min(w, cx + r)):
            if math.hypot(x - cx, y - cy) <= r:
                a = px(base, w, x, y)
                if lum(*a) < 250:
                    continue
                b = px(other, w, x, y)
                diff += sum(abs(a[k] - b[k]) for k in range(3)) / 3.0
                count += 1
    return diff / max(1, count)


def edge_channel_gap(w, h, rgb):
    total, count = 0.0, 0
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            here = lum(*px(rgb, w, x, y))
            grad = abs(here - lum(*px(rgb, w, x + 1, y))) \
                + abs(here - lum(*px(rgb, w, x, y + 1)))
            if grad > 60:
                r, g, b = px(rgb, w, x, y)
                total += abs(r - b)
                count += 1
    return total / max(1, count), count


def main():
    work = tempfile.mkdtemp(prefix="uzu_filmfx_")
    w, h, base = variant_shot(work, "base", [])
    cx, cy = find_lamp(w, h, base)
    base_ring = ring_stats(w, h, base, cx, cy, 14, 30)

    _, _, halo = variant_shot(work, "halation", ["--halation"])
    halo_ring = ring_stats(w, h, halo, cx, cy, 10, 24)
    base_ring = ring_stats(w, h, base, cx, cy, 10, 24)

    _, _, ca = variant_shot(work, "ca", ["--aberration",
                                         "--aberration-strength",
                                         "0.02"])
    base_gap, edge_px = edge_channel_gap(w, h, base)
    ca_gap, _ = edge_channel_gap(w, h, ca)

    _, _, bloom = variant_shot(work, "bloom", ["--bloom-masked"])
    bloom_ring = ring_stats(w, h, bloom, cx, cy, 14, 30)
    bloom_core_diff = core_stats(w, h, base, bloom, cx, cy, 5)

    result = {
        "lamp_at": [cx, cy],
        "halation_red_bias": {"base": round(base_ring["red_bias"], 2),
                              "halation": round(halo_ring["red_bias"], 2)},
        "ca_edge_gap": {"base": round(base_gap, 2),
                        "ca": round(ca_gap, 2), "edge_pixels": edge_px},
        "masked_bloom": {
            "ring_lum_base": round(base_ring["lum"], 2),
            "ring_lum_bloom": round(bloom_ring["lum"], 2),
            "core_mean_abs_diff": round(bloom_core_diff, 2)},
    }
    result["halation_ok"] = halo_ring["red_bias"] > base_ring["red_bias"] + 1.5
    result["ca_ok"] = ca_gap > base_gap + 1.0
    result["bloom_ok"] = bloom_ring["lum"] > base_ring["lum"] + 1.0 \
        and bloom_core_diff < 2.0
    result["ok"] = result["halation_ok"] and result["ca_ok"] \
        and result["bloom_ok"]
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
