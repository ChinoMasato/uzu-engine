"""Real-frame check of the B-731 standard glass.

Applies `uzu.py look glass` to the sample (a facade window and a
bottle in front of a red wall) and measures the still frame in
two renderers (Compatibility as authored, then a Forward+ copy):

- see-through: at the glass centre the red wall still dominates
  (the glass is not opaque) while the blue channel rises above
  the bare wall (the tint + reflection are present);
- fresnel rim: pixels near the glass silhouette are brighter
  than the centre (the rim catches the edge).

Glass regions are found by their colour signature (red-dominant
with a raised blue channel) on each half of the frame: window on
the left, bottle on the right.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LOOP = os.path.dirname(os.path.dirname(HERE))
UZU = os.path.join(LOOP, "uzu.py")
sys.path.insert(0, LOOP)
import visual_check  # noqa: E402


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


def lum(rgb, i):
    return 0.2126 * rgb[i] + 0.7152 * rgb[i + 1] + 0.0722 * rgb[i + 2]


def is_glass(r, g, b):
    """The measured signature of the preset over the red wall:
    red-dominant but lifted toward pink by the tint + reflection
    (bare wall is (207,52,42), the facade cream's green is far
    higher, the floor's blue exceeds its red)."""
    return 130 <= r <= 235 and 95 <= g <= 165 and 115 <= b <= 180 \
        and r > g and b > g


def measure(path):
    w, h, rgb = visual_check.load_png(path)
    # Bare wall sample: upper right area, away from the bottle.
    wall = []
    for y in range(10, 50):
        for x in range(w - 90, w - 20):
            i = (y * w + x) * 3
            wall.append((rgb[i], rgb[i + 1], rgb[i + 2]))
    wall_b = sorted(p[2] for p in wall)[len(wall) // 2]
    out = {"wall_blue": wall_b}
    for name, x_lo, x_hi in (("window", 0, w // 2),
                             ("bottle", w // 2, w)):
        mask = []
        for y in range(h):
            for x in range(x_lo, x_hi):
                i = (y * w + x) * 3
                if is_glass(rgb[i], rgb[i + 1], rgb[i + 2]):
                    mask.append((x, y, rgb[i], rgb[i + 1], rgb[i + 2]))
        if len(mask) < 60:
            out[name] = {"found": False, "mask_pixels": len(mask)}
            continue
        xs = [m[0] for m in mask]
        ys = [m[1] for m in mask]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        cx = (x0 + x1) / 2.0
        centre = [m for m in mask if abs(m[0] - cx) <= 3]
        edge = [m for m in mask
                if m[0] <= x0 + 3 or m[0] >= x1 - 3]
        med = lambda vals: sorted(vals)[len(vals) // 2]  # noqa: E731
        centre_rgb = [med([m[2] for m in centre]),
                      med([m[3] for m in centre]),
                      med([m[4] for m in centre])]
        edge_lum = sum(lum(m, 2) for m in edge) / len(edge)
        centre_lum = sum(lum(m, 2) for m in centre) / len(centre)
        out[name] = {
            "found": True,
            "mask_pixels": len(mask),
            "centre_rgb": centre_rgb,
            "see_through": centre_rgb[0] > 130
                and centre_rgb[2] > wall_b + 40,
            "edge_lum": round(edge_lum, 2),
            "centre_lum": round(centre_lum, 2),
            "rim": edge_lum > centre_lum + 4,
        }
    return out


def run_case(work, label, forward_plus):
    project = os.path.join(work, label)
    shutil.copytree(HERE, project,
                    ignore=shutil.ignore_patterns("verify_*.py"))
    if forward_plus:
        cfg = os.path.join(project, "project.godot")
        text = open(cfg, encoding="utf-8").read().replace(
            'renderer/rendering_method="gl_compatibility"',
            'renderer/rendering_method="forward_plus"')
        open(cfg, "w", encoding="utf-8").write(text)
    applied = run_uzu(project, "glass", "--scene", "res://main.tscn",
                      "--node", "Window*,Bottle*")
    shot = os.path.join(work, label + ".png")
    run_uzu(project, "shot", "--out", shot, "--frames", "8")
    stats = measure(shot)
    # See-through is required of both; the fresnel rim is judged
    # on the bottle, whose curved silhouette is where the rim
    # actually varies (a flat pane facing the camera is uniform).
    ok = bool(applied.get("ok")) \
        and set(applied.get("glass") or []) == {
            "WindowPane", "BottleBody", "BottleNeck"} \
        and all(stats[k].get("found") and stats[k].get("see_through")
                for k in ("window", "bottle")) \
        and bool(stats["bottle"].get("rim"))
    return {"applied": applied, "stats": stats, "ok": ok}


def main():
    work = tempfile.mkdtemp(prefix="uzu_glass_")
    compat = run_case(work, "compat", False)
    forward = run_case(work, "forward", True)
    result = {"compatibility": compat, "forward_plus": forward,
              "ok": compat["ok"] and forward["ok"]}
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
