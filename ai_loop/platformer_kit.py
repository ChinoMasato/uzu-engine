#!/usr/bin/env python3
"""2D platformer kit (BACKLOG B-2401): scaffold a 2D platformer skeleton into a project -- a player character body with left/right movement and jump, collectible items with a pickup event and counter, and a clear judge (collect every item -> clear state, clear time, retry) -- then verify it automatically, reachability gate included.

The reusable parts live in ai_loop/kits/platformer2d/ (player.gd,
collectible.gd, platformer_game.gd, playtest.gd); their physics numbers are published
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

Verify's third step is the B-2404 real-play check: the kit's
playtest.gd driver plays the scaffolded game with simulated key input
through the real physics and must collect everything and clear. The
2026-12-04 quality evaluation found an experiment game that was
physically impossible to finish (130px step vs ~113px jump) passing a
teleport-collect verify, so collection by position writes is banned
here: the reachability gate judges the level on paper, the playtest
proves it on the engine. The game script also ships presentation
defaults (gradient background from the spec's "background" colours,
a large outlined HUD counter, the clear message as a centred overlay)
and picks a start spot with clear headroom.

B-2405 puts a named look and pickup feedback on that same path: the
level spec carries a "look" section (ai_loop/kits/platformer2d/ parts
read it, presets/game/platformer2d.json publishes the numbers) that
fixes the platform colours, the player's body / belly / eye colours,
the collectibles' glowing pulse, and the clear accent, and collecting
an item fires a code-drawn pickup effect (expanding ring, flash and
sparks, kits/platformer2d/pickup_effect.gd) plus a squash pop on the
player and the HUD counter -- no extra call for the game author to
remember, and no physics or collection-shape change. The fork's
UZUJuice singleton is deliberately not used: the kit parts stay plain
GDScript that also parses on stock Godot, which the 2026-12-04
quality evaluation counted as a robustness point.

Verify reports also carry a machine legend review (B-2302,
ai_loop/kit_review.py): findings derived deterministically from the
verify's own measurements (reachability margin, UI text size, the
look being set, real-play coverage), shaped as agreements / splits
/ the one first fix in the legend-perspective-review procedure's
style. It is advice only -- it never changes the gate's verdict --
and --no-review leaves it off.

Usage: ai_loop/uzu.py platformer-kit <project> [scaffold|verify|selftest]
       [--out <report.json>] [--no-review]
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
COMPONENTS = ["player.gd", "collectible.gd", "platformer_game.gd", "playtest.gd",
              "pickup_effect.gd"]

PHYSICS = {"move_speed": 240.0, "jump_velocity": -620.0, "gravity": 1200.0}

# Presentation default (B-2404): vertical-gradient background colours,
# written into the level spec and mirrored in presets/game/platformer2d.json.
BACKGROUND = {"top": "#1b2a4a", "bottom": "#3f6d9e"}

# Named look (B-2405): the palette the kit parts paint with unless the
# level spec's "look" section overrides it -- warm platforms against
# the dusk-blue background, a bright player with dark eyes, gold
# collectibles, and the same gold as the clear accent. Written into
# the level spec and mirrored in presets/game/platformer2d.json.
LOOK = {
    "name": "hikari",
    "platform": "#6b4f35",
    "platform_top": "#c99a5b",
    "player": "#57c8ff",
    "player_belly": "#d8f4ff",
    "player_eye": "#12242f",
    "collectible_core": "#fff3b0",
    "collectible_glow": "#ffd94d",
    "clear_accent": "#ffd94d",
}

# Look animation numbers (B-2405), same mirroring: the collectible
# pulse / sway live in collectible.gd, the pickup effect's lifetime in
# pickup_effect.gd, and presets/game/platformer2d.json publishes all
# of them as data.
LOOK_ANIM = {
    "collectible_pulse_scale": 0.16,
    "collectible_pulse_period": 1.1,
    "collectible_sway_px": 3.0,
    "pickup_effect_seconds": 0.45,
}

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
        "background": dict(BACKGROUND),
        "look": dict(LOOK),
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


def scaffold(project, review=True):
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
    report = verify(project, review=review)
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


def playtest_check(project):
    """Real-play verification (B-2404): run the kit's playtest.gd driver
    under the engine binary; it plays the game with simulated key input
    through the real physics and must collect everything and clear.
    PASS requires the driver's PLAYTEST PASS line and exit code 0. A
    missing binary (or a missing driver, which verify's presence check
    already fails on) is a skip with the reason, never a silent pass."""
    driver = os.path.join(project, "platformer_kit", "playtest.gd")
    if not os.path.isfile(driver):
        return {"status": "skipped", "ran": False, "binary": None,
                "reason": "playtest driver not found in the project "
                          "(platformer_kit/playtest.gd); real-play check not performed",
                "failures": []}
    binary = find_engine_binary()
    if not binary or not os.path.isfile(binary):
        return {"status": "skipped", "ran": False, "binary": binary,
                "reason": "engine binary not found (set $GODOT or build target=editor); "
                          "real-play check not performed",
                "failures": []}
    cmd = [binary, "--headless", "--path", project, "-s", driver]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        output = proc.stdout.decode("utf-8", errors="replace")
        exit_code = proc.returncode
    except subprocess.TimeoutExpired:
        return {"status": "fail", "ran": True, "binary": binary,
                "reason": "playtest timed out after 600s", "failures": ["timeout"]}
    failures = [line.strip() for line in output.splitlines() if "PLAYTEST FAIL" in line][:5]
    errors = [line.strip() for line in output.splitlines()
              if any(marker in line for marker in ENGINE_ERROR_MARKERS)][:5]
    passed = exit_code == 0 and "PLAYTEST PASS" in output and not failures and not errors
    if not passed and not failures:
        failures = errors or [f"playtest exited with code {exit_code} without a PLAYTEST PASS"]
    return {
        "status": "pass" if passed else "fail",
        "ran": True,
        "binary": binary,
        "exit_code": exit_code,
        "failures": [] if passed else failures,
    }


def verify(project, review=True):
    """The automatic gate for a kit project: parts present, level spec
    present, the B-2402 reachability check passing over that spec, a
    headless engine run with no script parse / load errors (B-2403), and
    the B-2404 real-play check clearing the level with simulated input
    (the engine-dependent steps skip explicitly when no engine binary
    is available).

    With review=True (the default) the report also carries a
    "legend_review" block (B-2302, ai_loop/kit_review.py): a machine
    legend review derived from this verify's own measurements --
    agreements / splits / the one first fix. It is advice only and
    never changes ok / verdict; --no-review turns the attachment off.
    """
    missing = []
    for rel in ["project.godot", "main.tscn"] + [f"platformer_kit/{n}" for n in COMPONENTS]:
        if not os.path.isfile(os.path.join(project, rel)):
            missing.append(rel)
    spec_path = os.path.join(project, "platformer_level.json")
    reach = None
    spec = None
    if not os.path.isfile(spec_path):
        missing.append("platformer_level.json")
    else:
        try:
            spec = reach_check.load_spec(spec_path)
            reach = reach_check.check_level(spec)
        except (OSError, ValueError) as e:
            reach = {"ok": False, "verdict": "fail", "errors": [f"cannot read level spec: {e}"]}
    engine = engine_run_check(project) if not missing else {
        "status": "skipped", "ran": False, "binary": None,
        "reason": "project files missing; headless run not performed", "errors": []}
    playtest = playtest_check(project) if not missing else {
        "status": "skipped", "ran": False, "binary": None,
        "reason": "project files missing; real-play check not performed", "failures": []}
    ok = (not missing and reach is not None and reach.get("ok", False)
          and engine["status"] != "fail" and playtest["status"] != "fail")
    report = {
        "ok": ok,
        "format": FORMAT,
        "action": "verify",
        "project": project,
        "missing": missing,
        "reach_check": reach,
        "engine_run": engine,
        "playtest": playtest,
        "verdict": "pass" if ok else "fail",
    }
    if review:
        import kit_review
        report["legend_review"] = kit_review.build_kit_review("2d", project, spec, report)
    return report


def selftest():
    """Scaffold into a temp project (must pass, real-play included),
    then break its level the
    way the vanilla-Godot side of the 2026-12-03 comparison experiment
    broke: jump -540 under gravity 1200 tops out at ~121px, under a 124px
    step -- verify must now fail on the reachability gate. A second
    fixture replays the 2026-12-04 quality evaluation's finding (B-2404):
    the hand-written experiment game shipped jump -520 against a 130px
    step (jump height ~113px) and passed a teleport-collect verify; here
    the scaffolded copy's player is retuned to -520 with a 130px step,
    and verify must fail -- on the real-play check too, when an engine
    binary is available."""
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

        eval_project = os.path.join(tmp, "evalproj")
        scaffold(eval_project)
        player_path = os.path.join(eval_project, "platformer_kit", "player.gd")
        with open(player_path, encoding="utf-8") as f:
            player_src = f.read()
        with open(player_path, "w", encoding="utf-8") as f:
            f.write(player_src.replace("const JUMP_VELOCITY := -620.0",
                                       "const JUMP_VELOCITY := -520.0"))
        eval_spec = {
            "format": reach_check.SPEC_FORMAT,
            "physics": {"move_speed": 240.0, "jump_velocity": -520.0, "gravity": 1200.0},
            "platforms": [
                {"x": 40, "y": 600, "w": 500},
                {"x": 300, "y": 470, "w": 220},
            ],
            "collectibles": [{"x": 400, "y": 410}],
            "start_platform": 0,
        }
        with open(os.path.join(eval_project, "platformer_level.json"), "w", encoding="utf-8") as f:
            json.dump(eval_spec, f, ensure_ascii=False, indent=2)
        eval_bad = verify(eval_project)
        eval_detected = (not eval_bad["ok"]) and eval_bad["reach_check"] is not None \
            and not eval_bad["reach_check"]["ok"]
        eval_playtest = eval_bad["playtest"]["status"]
        if find_engine_binary():
            eval_detected = eval_detected and eval_playtest == "fail"
        return {
            "ok": bool(good["ok"]) and detected and eval_detected,
            "format": FORMAT,
            "action": "selftest",
            "scaffold_verdict": good["verdict"],
            "engine_run_status": good["engine_run"]["status"],
            "playtest_status": good["playtest"]["status"],
            "broken_level_detected": detected,
            "broken_reach_verdict": (bad["reach_check"] or {}).get("verdict"),
            "eval_fixture_detected": eval_detected,
            "eval_playtest_status": eval_playtest,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


USAGE = ("usage: platformer-kit <project> [scaffold|verify|selftest] [--out PATH] [--no-review]\n"
         "  scaffold copies the kit parts into the project and auto-runs verify\n"
         "  (presence + reachability gate + headless engine run + real-play check);\n"
         "  verify re-runs the gate on an existing kit project; selftest needs no project.\n"
         "  Verify reports carry a machine legend review (B-2302) derived from the\n"
         "  measured results -- advice only, it never changes the verdict;\n"
         "  --no-review leaves it off.")


def run_cli(project, args):
    """uzu.py platformer-kit entry: [scaffold|verify|selftest] may be a
    positional word or --action; --out also writes the report. Unknown
    options are an error, never silently ignored (B-2403)."""
    action, out, review = "scaffold", None, True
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
        elif args[i] == "--no-review":
            review = False
            i += 1
        elif args[i].startswith("-"):
            return {"ok": False, "format": FORMAT,
                    "error": f"unknown option {args[i]!r}\n{USAGE}"}
        else:
            i += 1
    if action == "selftest":
        report = selftest()
    elif action == "verify":
        report = verify(project, review=review)
    elif action == "scaffold":
        report = scaffold(project, review=review)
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
