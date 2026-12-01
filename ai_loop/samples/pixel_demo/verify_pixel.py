"""Real-frame check of the B-1212 pixel-art discipline.

One sample project, measured twice with uzu-pixel-check/1 over
the robot sprite's screen area (each source texel is a 16x16
screen block):

- before: the project starts with engine defaults -- the canvas
  texture filter is Linear, so texel edges blend and the
  block-uniformity item must fail;
- after `uzu.py look pixel-preset`: Nearest filtering (plus the
  integer-stretch / snapping settings in project.godot) makes
  every block a single colour and the check passes.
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
import pixel_check  # noqa: E402

CROP = [192, 52, 256, 256]
BASE = [16, 16]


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


def import_project(project):
    """The texture must be imported once (editor --import) or
    the sprite silently draws nothing in a project run."""
    godot = os.environ.get("GODOT")
    if not godot:
        raise RuntimeError("set GODOT to the engine binary")
    proc = subprocess.run(
        [godot, "--headless", "--import", "--path", project],
        capture_output=True, text=True, timeout=600)
    if proc.returncode != 0:
        raise RuntimeError("import failed: %s" % proc.stderr[-400:])


def check_shot(work, project, label):
    shot = os.path.join(work, label + ".png")
    run_uzu(project, "shot", "--out", shot, "--frames", "6")
    spec = {"image": shot, "crop": CROP, "base": BASE}
    spec_path = os.path.join(work, label + "_spec.json")
    with open(spec_path, "w", encoding="utf-8") as fh:
        json.dump(spec, fh)
    return pixel_check.check_file(spec_path)


def main():
    work = tempfile.mkdtemp(prefix="uzu_pixel_")
    project = os.path.join(work, "pixel_demo")
    shutil.copytree(HERE, project,
                    ignore=shutil.ignore_patterns("verify_*.py"))
    import_project(project)
    before = check_shot(work, project, "before")
    applied = run_uzu(project, "pixel-preset", "--base", "640x360")
    after = check_shot(work, project, "after")
    result = {
        "before_verdict": before["verdict"],
        "before_uniformity":
            before["checks"]["block_uniformity"]["score"],
        "applied": applied,
        "after_verdict": after["verdict"],
        "after_uniformity":
            after["checks"]["block_uniformity"]["score"],
    }
    result["ok"] = before["verdict"] == "fail" \
        and bool(applied.get("ok")) \
        and applied.get("settings", {}).get(
            "rendering/textures/canvas_textures/default_texture_filter") == 0 \
        and after["verdict"] == "pass"
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
