"""Real-frame check of the B-1905 anime check against the
healthy B-1901 sample: apply the anime preset, shoot the scene,
and run uzu-anime-check/1 over the real frame with the state the
apply actually produced. The cel shading item and the cel
shadow item must pass; stepped/wobble honestly report not_run
(this sample has no stepped nodes -- the synthetic tests in
tests/test_anime_check.py cover those items, including every
deliberate-break detection)."""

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


def main():
    work = tempfile.mkdtemp(prefix="uzu_anime_check_")
    project = os.path.join(work, "anime_demo")
    shutil.copytree(HERE, project,
                    ignore=shutil.ignore_patterns("verify_*.py"))
    applied = run_uzu(project, "anime", "--scene", "res://main.tscn",
                      "--cel", "HeroBody", "HeroHead",
                      "--paint", "Ground", "House", "Roof")
    shot = os.path.join(work, "frame.png")
    run_uzu(project, "shot", "--out", shot, "--frames", "10")
    spec = {
        "frames": [shot],
        "cel_region": [0.30, 0.20, 0.22, 0.50],
        "paint_region": [0.59, 0.17, 0.28, 0.39],
        "camera_moved": False,
        "state": {"cel_cast_shadow": False},
    }
    spec_path = os.path.join(work, "spec.json")
    with open(spec_path, "w", encoding="utf-8") as fh:
        json.dump(spec, fh)
    import anime_check
    report = anime_check.check_file(spec_path)
    checks = report["checks"]
    result = {"applied_ok": bool(applied.get("ok")), "report": report}
    result["shading_pass"] = \
        checks["shading_quantization"]["level"] == "pass"
    result["shadow_pass"] = checks["cel_shadow"]["level"] == "pass"
    result["honest_not_run"] = \
        checks["stepped_motion"]["level"] == "not_run" \
        and checks["wobble"]["level"] == "not_run" \
        and checks["paint_fixed"]["level"] == "not_run"
    result["ok"] = result["applied_ok"] and result["shading_pass"] \
        and result["shadow_pass"] and result["honest_not_run"] \
        and report["verdict"] == "pass"
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
