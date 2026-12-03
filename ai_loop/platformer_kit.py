#!/usr/bin/env python3
"""2D platformer kit (BACKLOG B-2401): scaffold a 2D platformer skeleton into a project -- a player character body with left/right movement and jump, collectible items with a pickup event and counter, and a clear judge (collect every item -> clear state, clear time, retry) -- then verify it automatically, reachability gate included.

The reusable parts live in ai_loop/kits/platformer2d/ (player.gd,
collectible.gd, platformer_game.gd); their physics numbers are published
as data in ai_loop/presets/game/platformer2d.json and repeated in the
level spec the scaffold writes (platformer_level.json, format
uzu-platformer-level/1). Scaffold copies the parts into
<project>/platformer_kit/, writes a starter main.tscn and level spec,
and immediately runs verify: file presence plus the B-2402 reachability
gate (ai_loop/reach_check.py) over the level spec, so a level the player
cannot physically finish fails at build time, not at play time. Verify
also runs the project once under the engine binary, headless, and fails
on script parse / load errors (B-2403: a kit script shipped with a
Variant type-inference parse error that only a real engine run could
see). When no engine binary is available that step reports "skipped"
with the reason and does not fail the gate.

Usage: ai_loop/uzu.py platformer-kit <project> [scaffold|verify|selftest]
       [--out <report.json>]
       (also exposed as the MCP tool "platformer_kit")
Prints one JSON line (format uzu-platformer-kit/1). Standard library only.
"""

import glob
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import reach_check  # noqa: E402

FORMAT = "uzu-platformer-kit/1"
KIT_DIR = os.path.join(HERE, "kits", "platformer2d")
COMPONENTS = ["player.gd", "collectible.gd", "platformer_game.gd"]

PHYSICS = {"move_speed": 240.0, "jump_velocity": -620.0, "gravity": 1200.0}

PROJECT_GODOT = """; Engine configuration file.
; It's best edited using the editor UI and not directly.

config_version=5

[application]

config/name="Platformer Kit Sample"
run/main_scene="res://main.tscn"

[display]

window/size/viewport_width=1152
window/size/viewport_height=648
"""

MAIN_TSCN = """[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://platformer_kit/platformer_game.gd" id="1_kit"]

[node name="Main" type="Node2D"]
script = ExtResource("1_kit")
"""


def default_level_spec():
    """The starter level: four platforms, five collectibles, every step
    inside the kit physics envelope (max jump height ~160px, flat range
    ~248px at the default physics)."""
    return {
        "format": reach_check.SPEC_FORMAT,
        "physics": dict(PHYSICS),
        "platforms": [
            {"x": 40, "y": 600, "w": 500},
            {"x": 420, "y": 480, "w": 220},
            {"x": 700, "y": 480, "w": 220},
            {"x": 820, "y": 360, "w": 220},
        ],
        "collectibles": [
            {"x": 120, "y": 540},
            {"x": 300, "y": 540},
            {"x": 530, "y": 420},
            {"x": 810, "y": 420},
            {"x": 930, "y": 300},
        ],
        "start_platform": 0,
    }


def scaffold(project):
    """Copy the kit into a project and write its starter files.

    Existing project.godot / platformer_level.json are kept (a tuned
    level is the project's own); everything else is refreshed. Always
    finishes by running verify() and embedding its report.
    """
    os.makedirs(project, exist_ok=True)
    written = []
    kit_out = os.path.join(project, "platformer_kit")
    os.makedirs(kit_out, exist_ok=True)
    for name in COMPONENTS:
        shutil.copyfile(os.path.join(KIT_DIR, name), os.path.join(kit_out, name))
        written.append(f"platformer_kit/{name}")
    if not os.path.exists(os.path.join(project, "project.godot")):
        with open(os.path.join(project, "project.godot"), "w", encoding="utf-8") as f:
            f.write(PROJECT_GODOT)
        written.append("project.godot")
    with open(os.path.join(project, "main.tscn"), "w", encoding="utf-8") as f:
        f.write(MAIN_TSCN)
    written.append("main.tscn")
    spec_path = os.path.join(project, "platformer_level.json")
    if not os.path.exists(spec_path):
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(default_level_spec(), f, ensure_ascii=False, indent=2)
        written.append("platformer_level.json")
    report = verify(project)
    report["action"] = "scaffold"
    report["written"] = written
    return report


def find_engine_binary():
    """The editor binary for the headless run: $GODOT, else the newest
    editor build in the repo's bin/ (same rule as uzu.py find_godot).
    Returns None when no binary is available."""
    if os.environ.get("GODOT"):
        return os.environ["GODOT"]
    system = platform.system()
    if system == "Windows":
        patterns = ["godot.windows.editor*.console.exe", "godot.windows.editor*.exe"]
    elif system == "Darwin":
        patterns = ["godot.macos.editor*"]
    else:
        patterns = ["godot.linuxbsd.editor*"]
    root = os.path.dirname(HERE)
    for pattern in patterns:
        found = [p for p in glob.glob(os.path.join(root, "bin", pattern)) if os.path.isfile(p)]
        if found:
            return max(found, key=os.path.getmtime)
    return None


ENGINE_ERROR_MARKERS = ("SCRIPT ERROR", "Parse Error", "Failed to load script")


def engine_run_check(project):
    """Run the project once under the engine binary, headless, and fail
    on script parse / load errors (B-2403). A missing binary is a skip,
    never a failure: the step reports status "skipped" with the reason
    so the absence is explicit in the report instead of silent."""
    binary = find_engine_binary()
    if not binary or not os.path.isfile(binary):
        return {
            "status": "skipped",
            "ran": False,
            "binary": binary,
            "reason": "engine binary not found (set $GODOT or build target=editor); "
                      "headless run not performed",
            "errors": [],
        }
    cmd = [binary, "--headless", "--quit-after", "60", "--path", project]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
        output = proc.stdout.decode("utf-8", errors="replace")
        exit_code = proc.returncode
    except subprocess.TimeoutExpired:
        return {"status": "fail", "ran": True, "binary": binary,
                "reason": "engine run timed out after 180s", "errors": ["timeout"]}
    errors = [line.strip() for line in output.splitlines()
              if any(marker in line for marker in ENGINE_ERROR_MARKERS)][:5]
    if exit_code != 0:
        errors.append(f"engine exited with code {exit_code}")
    return {
        "status": "fail" if errors else "pass",
        "ran": True,
        "binary": binary,
        "exit_code": exit_code,
        "errors": errors,
    }


def verify(project):
    """The automatic gate for a kit project: parts present, level spec
    present, the B-2402 reachability check passing over that spec, and
    a headless engine run with no script parse / load errors (B-2403;
    that step skips explicitly when no engine binary is available)."""
    missing = []
    for rel in ["project.godot", "main.tscn"] + [f"platformer_kit/{n}" for n in COMPONENTS]:
        if not os.path.isfile(os.path.join(project, rel)):
            missing.append(rel)
    spec_path = os.path.join(project, "platformer_level.json")
    reach = None
    if not os.path.isfile(spec_path):
        missing.append("platformer_level.json")
    else:
        try:
            reach = reach_check.check_level(reach_check.load_spec(spec_path))
        except (OSError, ValueError) as e:
            reach = {"ok": False, "verdict": "fail", "errors": [f"cannot read level spec: {e}"]}
    engine = engine_run_check(project) if not missing else {
        "status": "skipped", "ran": False, "binary": None,
        "reason": "project files missing; headless run not performed", "errors": []}
    ok = (not missing and reach is not None and reach.get("ok", False)
          and engine["status"] != "fail")
    return {
        "ok": ok,
        "format": FORMAT,
        "action": "verify",
        "project": project,
        "missing": missing,
        "reach_check": reach,
        "engine_run": engine,
        "verdict": "pass" if ok else "fail",
    }


def selftest():
    """Scaffold into a temp project (must pass), then break its level the
    way the vanilla-Godot side of the 2026-12-03 comparison experiment
    broke: jump -540 under gravity 1200 tops out at ~121px, under a 124px
    step -- verify must now fail on the reachability gate."""
    tmp = tempfile.mkdtemp(prefix="uzu-platformer-kit-")
    try:
        project = os.path.join(tmp, "proj")
        good = scaffold(project)
        broken_spec = {
            "format": reach_check.SPEC_FORMAT,
            "physics": {"move_speed": 240.0, "jump_velocity": -540.0, "gravity": 1200.0},
            "platforms": [
                {"x": 40, "y": 600, "w": 500},
                {"x": 300, "y": 476, "w": 220},
            ],
            "collectibles": [{"x": 400, "y": 416}],
            "start_platform": 0,
        }
        with open(os.path.join(project, "platformer_level.json"), "w", encoding="utf-8") as f:
            json.dump(broken_spec, f, ensure_ascii=False, indent=2)
        bad = verify(project)
        detected = (not bad["ok"]) and bad["reach_check"] is not None and not bad["reach_check"]["ok"]
        return {
            "ok": bool(good["ok"]) and detected,
            "format": FORMAT,
            "action": "selftest",
            "scaffold_verdict": good["verdict"],
            "engine_run_status": good["engine_run"]["status"],
            "broken_level_detected": detected,
            "broken_reach_verdict": (bad["reach_check"] or {}).get("verdict"),
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


USAGE = ("usage: platformer-kit <project> [scaffold|verify|selftest] [--out PATH]\n"
         "  scaffold copies the kit parts into the project and auto-runs verify\n"
         "  (presence + reachability gate + headless engine run); verify re-runs\n"
         "  the gate on an existing kit project; selftest needs no project.")


def run_cli(project, args):
    """uzu.py platformer-kit entry: [scaffold|verify|selftest] may be a
    positional word or --action; --out also writes the report. Unknown
    options are an error, never silently ignored (B-2403)."""
    action, out = "scaffold", None
    i = 0
    while i < len(args):
        if args[i] in ("scaffold", "verify", "selftest"):
            action = args[i]
            i += 1
        elif args[i] == "--action" and i + 1 < len(args):
            action = args[i + 1]
            i += 2
        elif args[i] == "--out" and i + 1 < len(args):
            out = args[i + 1]
            i += 2
        elif args[i].startswith("-"):
            return {"ok": False, "format": FORMAT,
                    "error": f"unknown option {args[i]!r}\n{USAGE}"}
        else:
            i += 1
    if action == "selftest":
        report = selftest()
    elif action == "verify":
        report = verify(project)
    elif action == "scaffold":
        report = scaffold(project)
    else:
        report = {"ok": False, "format": FORMAT, "error": f"unknown action {action!r} (scaffold|verify|selftest)"}
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main(argv):
    if argv and argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    if not argv or argv[0].startswith("-"):
        # An option in the project slot is a usage error, never a
        # directory name (B-2403: "--help" used to be scaffolded).
        print(json.dumps({"ok": False, "error": f"platformer-kit needs a project directory\n{USAGE}"}))
        return 2
    report = run_cli(os.path.abspath(argv[0]), argv[1:])
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
