#!/usr/bin/env python3
"""3D platformer skeleton kit (BACKLOG B-2406): scaffold a 3D
platformer skeleton into a project -- a 3D player character body
with ground-plane movement and jump, a smooth follow camera,
glowing collectible items with a pickup event and counter, a clear
judge (collect every item -> clear state, clear time, retry) and a
title screen -- then verify it automatically, 3D reachability gate,
real-play check and UI layout check included.

The 2026-12-04 3D comparison experiment found the 3D side had no
skeleton parts at all (the catalog answered "3d player collect"
with nothing; movement, collection, the clear judge and the camera
were all hand-written), while UZULook was the one asset that
clearly earned its place (one call decided sky, sun, shadows and
post). This kit is the 2D platformer kit's (B-2401..B-2405) other
half: the reusable parts live in ai_loop/kits/platformer3d/
(player3d.gd, collectible3d.gd, camera_rig.gd, decor3d.gd,
pickup_effect3d.gd, game3d.gd, title3d.gd, playtest3d.gd,
ui_probe3d.gd); their physics, look and camera numbers are
published as data in ai_loop/presets/game/platformer3d.json and
repeated in the level spec the scaffold writes
(platformer_level_3d.json, format uzu-platformer-level-3d/1).

The visual finish is part of the kit since B-2409: the scaffolded
game builds its stage dressing by default (decor3d.gd's silhouette
ring, arch, rocks and lamps with real warm point lights; platform
top caps; light motes; pickup_effect3d.gd's burst on every
collection; landing squash and dust) and unifies the published
glow pair on both look paths, because the kit's 2026-12-04
re-evaluation tied stock Godot at 41 points with its looks
carried by the sky alone. The numbers are in the same preset
(post_* / decor_* / fx_*); the spec carries a "decor" section
(enabled + seed) the dressing is built from.

The look is on by default: the level spec's "look" section names a
UZULook atmosphere (default "golden_hour", quality "standard",
clouds on). UZULook is a fork class, so the game part reaches it
only through ClassDB behind a class_exists guard -- on the U.ZU
fork the full finish applies, on stock Godot the game falls back
to a small built-in golden-hour environment, and no kit file names
the fork class directly, so every part still parses on stock
Godot. The dependency is confined to that one guarded call site.

Scaffold copies the parts into <project>/platformer_kit3d/, writes
a starter title.tscn / main.tscn and level spec, and immediately
runs verify: file presence, the B-2407 3D reachability gate
(ai_loop/reach_check_3d.py), a headless engine run that fails on
script parse / load errors, the real-play check (the kit's
playtest3d.gd driver starts from the title screen and plays with
simulated key input through the real physics; collection by
position writes is banned, as in B-2404), and the B-2408 UI layout
check (the kit's ui_probe3d.gd measures the real rects of the HUD,
clear panel / label and title elements, and any element sticking
out of the viewport fails -- the experiment game shipped a clear
panel at (952, 564) sized 400x140 in a 1152x648 viewport, its text
unreadable off-screen, because production verification only ever
checked a visibility flag). Engine-dependent steps report
"skipped" with the reason when no engine binary is available and
never fail the gate on that absence.

The UI layout check also judges text size (B-2303): the probe
reports each element's effective font size and any element below
MIN_FONT_SIZE (20px) fails -- Norman's signifier readability and
Toriyama's at-a-glance legibility, mechanised as a floor (the kit's
own smallest text, the title info label at 22px, passes). Verify
reports also carry a machine legend review (B-2302,
ai_loop/kit_review.py): findings derived deterministically from
the verify's own measurements (reachability margin, UI text size,
the look being set, real-play coverage), shaped as agreements /
splits / the one first fix in the legend-perspective-review
procedure's style. It is advice only -- it never changes the
gate's verdict -- and --no-review leaves it off.

Usage: ai_loop/uzu.py platformer-kit-3d <project> [scaffold|verify|selftest]
       [--out <report.json>] [--no-review]
       (also exposed as the MCP tool "platformer_kit_3d")
Prints one JSON line (format uzu-platformer-kit-3d/1). Standard
library only.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import platformer_kit  # noqa: E402  (shared engine-run step, B-2403)
import reach_check_3d  # noqa: E402

FORMAT = "uzu-platformer-kit-3d/1"
KIT_DIR = os.path.join(HERE, "kits", "platformer3d")
COMPONENTS = ["player3d.gd", "collectible3d.gd", "camera_rig.gd", "decor3d.gd",
              "pickup_effect3d.gd", "game3d.gd", "title3d.gd", "playtest3d.gd",
              "ui_probe3d.gd"]

PHYSICS = {"move_speed": 6.0, "jump_velocity": 9.0, "gravity": 22.0}

# Default look (B-2406): the UZULook combination the 2026-12-04 3D
# experiment won its looks item with. Written into the level spec
# and mirrored in presets/game/platformer3d.json; the *_IDS values
# mirror the enum order of scene/3d/look_preset_3d.h.
LOOK = {"name": "golden_hour", "quality": "standard", "atmosphere": "golden_hour", "clouds": True}
LOOK_QUALITY_IDS = {"high": 0, "standard": 1, "low": 2}
LOOK_ATMOSPHERE_IDS = {"clear": 0, "humid": 1, "golden_hour": 2, "night": 3}

# Follow camera numbers (B-2406), same mirroring: camera_rig.gd
# holds the constants, the preset publishes them.
CAMERA = {"offset": [0.0, 8.5, 10.5], "follow_lerp": 0.08, "look_height": 1.0}

# Visual finish numbers (B-2409), same mirroring: the kit parts
# hold the constants (game3d.gd post / motes, decor3d.gd,
# collectible3d.gd, pickup_effect3d.gd, player3d.gd dust), the
# preset publishes them as post_* / decor_* / fx_*.
VISUALS = {
    "post_glow_threshold": 1.0,
    "post_glow_bloom": 0.05,
    "post_fog_begin": 15.0,
    "post_fog_end": 48.0,
    "decor_pillar_count": 10,
    "decor_ring_radius_min": 27.0,
    "decor_ring_radius_max": 33.0,
    "decor_pillar_height_min": 6.0,
    "decor_pillar_height_max": 14.0,
    "decor_rock_count": 5,
    "decor_lamp_count": 4,
    "fx_motes": 96,
    "fx_burst_count": 18,
    "fx_collectible_emission": 3.5,
    "fx_effect_seconds": 0.45,
    "fx_land_dust": 12,
    "fx_step_dust": 4,
}

# Backdrop decoration section of the level spec (B-2409):
# decor3d.gd builds the stage dressing from it, deterministically
# (the seed fixes the layout for screenshots and verification).
# The reachability gate ignores the section by design.
DECOR = {"enabled": True, "seed": 2409}

VIEWPORT = (1152, 648)

# UI text-size floor (B-2303): no main UI element may render text
# below this size. The insight mechanised here is Don Norman's
# (signifiers: the first move must read at a glance; illegibility is
# a design fault, not a user fault) and Akira Toriyama's (a shape --
# or a screen -- must be graspable at first sight), as a number:
# 20px, the same minimum the owner's published class slides are
# held to. Published in presets/game/platformer3d.json as
# ui_min_font_size and pinned against this constant by the tests.
MIN_FONT_SIZE = 20

PROJECT_GODOT = """; Engine configuration file.
; It's best edited using the editor UI and not directly.

config_version=5

[application]

config/name="Platformer Kit 3D Sample"
run/main_scene="res://title.tscn"
config/features=PackedStringArray("4.8", "Forward Plus")

[display]

window/size/viewport_width=1152
window/size/viewport_height=648

[rendering]

renderer/rendering_method="forward_plus"
"""

TITLE_TSCN = """[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://platformer_kit3d/title3d.gd" id="1_kit"]

[node name="Title" type="Control"]
layout_mode = 3
anchors_preset = 15
anchor_right = 1.0
anchor_bottom = 1.0
script = ExtResource("1_kit")
"""

MAIN_TSCN = """[gd_scene load_steps=2 format=3]

[ext_resource type="Script" path="res://platformer_kit3d/game3d.gd" id="1_kit"]

[node name="Main" type="Node3D"]
script = ExtResource("1_kit")
"""


def default_level_spec():
    """The starter level: a ground plane and five step platforms
    (0.9 m steps, inside the kit physics envelope: max jump height
    ~1.84 m, flat range ~4.91 m), ten collectibles, spawn on the
    ground near the +Z edge."""
    return {
        "format": reach_check_3d.SPEC_FORMAT,
        "physics": dict(PHYSICS),
        "look": dict(LOOK),
        "decor": dict(DECOR),
        "platforms": [
            {"x": 0, "z": 0, "w": 24, "d": 24, "top": 0.0, "h": 1.0},
            {"x": 5, "z": 2, "w": 4, "d": 4, "top": 0.9},
            {"x": 5, "z": -3, "w": 4, "d": 4, "top": 1.8},
            {"x": -5, "z": -4, "w": 5, "d": 5, "top": 0.9},
            {"x": -5, "z": 1, "w": 3, "d": 3, "top": 1.8},
            {"x": 0, "z": -8, "w": 4, "d": 4, "top": 2.7},
        ],
        "collectibles": [
            {"x": 8, "y": 0.9, "z": 7},
            {"x": 3, "y": 0.9, "z": 5},
            {"x": -3, "y": 0.9, "z": 4},
            {"x": -8, "y": 0.9, "z": -8},
            {"x": 0, "y": 0.9, "z": -2},
            {"x": 5, "y": 1.8, "z": 2},
            {"x": 5, "y": 2.7, "z": -3},
            {"x": -5, "y": 1.8, "z": -4},
            {"x": -5, "y": 2.7, "z": 1},
            {"x": 0, "y": 3.6, "z": -8},
        ],
        "start_platform": 0,
        "start": {"x": 0, "z": 8},
    }


def scaffold(project, review=True):
    """Copy the kit into a project and write its starter files.

    Existing project.godot / platformer_level_3d.json are kept (a
    tuned level is the project's own); everything else is refreshed.
    Always finishes by running verify() and embedding its report.
    """
    os.makedirs(project, exist_ok=True)
    written = []
    kit_out = os.path.join(project, "platformer_kit3d")
    os.makedirs(kit_out, exist_ok=True)
    for name in COMPONENTS:
        shutil.copyfile(os.path.join(KIT_DIR, name), os.path.join(kit_out, name))
        written.append(f"platformer_kit3d/{name}")
    if not os.path.exists(os.path.join(project, "project.godot")):
        with open(os.path.join(project, "project.godot"), "w", encoding="utf-8") as f:
            f.write(PROJECT_GODOT)
        written.append("project.godot")
    for name, text in (("title.tscn", TITLE_TSCN), ("main.tscn", MAIN_TSCN)):
        with open(os.path.join(project, name), "w", encoding="utf-8") as f:
            f.write(text)
        written.append(name)
    spec_path = os.path.join(project, "platformer_level_3d.json")
    if not os.path.exists(spec_path):
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(default_level_spec(), f, ensure_ascii=False, indent=2)
        written.append("platformer_level_3d.json")
    report = verify(project, review=review)
    report["action"] = "scaffold"
    report["written"] = written
    return report


def find_engine_binary():
    return platformer_kit.find_engine_binary()


def _run_driver(project, driver_rel, timeout, pass_marker, fail_marker):
    """Shared shape of the engine-driven steps (playtest, UI probe):
    run a kit SceneTree driver under the engine binary and judge by
    its marker lines. A missing driver or binary is a skip with the
    reason, never a silent pass."""
    driver = os.path.join(project, driver_rel)
    if not os.path.isfile(driver):
        return {"status": "skipped", "ran": False, "binary": None,
                "reason": f"driver not found in the project ({driver_rel}); step not performed",
                "failures": []}
    binary = find_engine_binary()
    if not binary or not os.path.isfile(binary):
        return {"status": "skipped", "ran": False, "binary": binary,
                "reason": "engine binary not found (set $GODOT or build target=editor); step not performed",
                "failures": []}
    cmd = [binary, "--headless", "--path", project, "-s", driver]
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        output = proc.stdout.decode("utf-8", errors="replace")
        exit_code = proc.returncode
    except subprocess.TimeoutExpired:
        return {"status": "fail", "ran": True, "binary": binary,
                "reason": f"driver timed out after {timeout}s", "failures": ["timeout"], "output": ""}
    failures = [line.strip() for line in output.splitlines() if fail_marker in line][:5]
    errors = [line.strip() for line in output.splitlines()
              if any(marker in line for marker in platformer_kit.ENGINE_ERROR_MARKERS)][:5]
    passed = exit_code == 0 and pass_marker in output and not failures and not errors
    if not passed and not failures:
        failures = errors or [f"driver exited with code {exit_code} without a {pass_marker}"]
    return {
        "status": "pass" if passed else "fail",
        "ran": True,
        "binary": binary,
        "exit_code": exit_code,
        "failures": [] if passed else failures,
        "output": output,
    }


def playtest_check(project):
    """Real-play verification (B-2406): the kit's playtest3d.gd
    driver starts from the title screen and plays the game with
    simulated key input through the real physics -- fall / respawn,
    route-planned collection of every item, clear, retry."""
    report = _run_driver(project, "platformer_kit3d/playtest3d.gd", 600,
                         "PLAYTEST PASS", "PLAYTEST FAIL")
    report.pop("output", None)
    return report


def _run_ui_probe(project):
    """Run the UI probe on a real (virtual) display: layout rects
    only mean something when the window has the project's declared
    size, and a headless window is degenerate (measured 64x64), so
    this step needs a display -- Xvfb when no DISPLAY is set, the
    same route the 2026-12-04 evaluation measured with. Without
    either, the step reports "skipped" with the reason."""
    driver_rel = "platformer_kit3d/ui_probe3d.gd"
    driver = os.path.join(project, driver_rel)
    if not os.path.isfile(driver):
        return {"status": "skipped", "ran": False, "binary": None,
                "reason": f"driver not found in the project ({driver_rel}); step not performed",
                "failures": []}
    binary = find_engine_binary()
    if not binary or not os.path.isfile(binary):
        return {"status": "skipped", "ran": False, "binary": binary,
                "reason": "engine binary not found (set $GODOT or build target=editor); step not performed",
                "failures": []}
    base = [binary, "--path", project, "--rendering-method", "gl_compatibility", "-s", driver]
    if os.environ.get("DISPLAY"):
        cmd = base
    elif shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 1280x800x24"] + base
    else:
        return {"status": "skipped", "ran": False, "binary": binary,
                "reason": "no display and no Xvfb available; the UI layout step needs a real "
                          "window size and does not run headless",
                "failures": []}
    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
        output = proc.stdout.decode("utf-8", errors="replace")
        exit_code = proc.returncode
    except subprocess.TimeoutExpired:
        return {"status": "fail", "ran": True, "binary": binary,
                "reason": "UI probe timed out after 300s", "failures": ["timeout"], "output": ""}
    failures = [line.strip() for line in output.splitlines() if "UIPROBE FAIL" in line][:5]
    errors = [line.strip() for line in output.splitlines()
              if any(marker in line for marker in platformer_kit.ENGINE_ERROR_MARKERS)][:5]
    passed = exit_code == 0 and "UIPROBE DONE" in output and not failures and not errors
    if not passed and not failures:
        failures = errors or [f"UI probe exited with code {exit_code} without a UIPROBE DONE"]
    return {
        "status": "pass" if passed else "fail",
        "ran": True,
        "binary": binary,
        "exit_code": exit_code,
        "failures": [] if passed else failures,
        "output": output,
    }


def check_rects(rects, viewport):
    """UI layout judgement (B-2408), pure: every element rect must
    lie inside the viewport. Returns {"ok": bool, "outside": [names]}
    with a 1px tolerance for rounding at the edges."""
    vw, vh = viewport
    outside = []
    for r in rects:
        if r["x"] < -1 or r["y"] < -1 or r["x"] + r["w"] > vw + 1 or r["y"] + r["h"] > vh + 1:
            outside.append(r["name"])
    return {"ok": not outside, "outside": outside}


def check_font_sizes(elements, minimum=MIN_FONT_SIZE):
    """UI text-size judgement (B-2303), pure: every measured main UI
    element's effective font size must be at least `minimum` px --
    Norman's signifier readability and Toriyama's at-a-glance
    legibility, mechanised (see MIN_FONT_SIZE). Elements without a
    measured size are not judged here (presence is check_rects' and
    the probe's missing-element path's job). Returns
    {"ok": bool, "too_small": [{name, font_size}], "minimum": int}."""
    too_small = [{"name": e["name"], "font_size": e["font_size"]}
                 for e in elements
                 if e.get("font_size") is not None and e["font_size"] < minimum]
    return {"ok": not too_small, "too_small": too_small, "minimum": minimum}


def ui_layout_check(project):
    """UI layout verification (B-2408): run the kit's ui_probe3d.gd
    driver, which measures the real rects of the title elements,
    the HUD and the clear panel / label in the clear state, and
    judge them against the viewport with check_rects()."""
    probe = _run_ui_probe(project)
    if probe["status"] != "pass":
        return {"status": probe["status"], "ran": probe["ran"], "binary": probe.get("binary"),
                "reason": probe.get("reason"), "failures": probe["failures"],
                "viewport": None, "rects": [], "outside": [],
                "fonts": {"ok": True, "too_small": [], "minimum": MIN_FONT_SIZE}}
    viewport = VIEWPORT
    rects = []
    missing = []
    fonts = {}
    for line in probe["output"].splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] == "UIVIEWPORT":
            viewport = (int(parts[1]), int(parts[2]))
        elif len(parts) == 7 and parts[0] == "UIRECT":
            rects.append({"scene": parts[1], "name": parts[2],
                          "x": int(parts[3]), "y": int(parts[4]),
                          "w": int(parts[5]), "h": int(parts[6])})
        elif len(parts) == 4 and parts[0] == "UIRECT" and parts[3] == "MISSING":
            missing.append(parts[2])
        elif len(parts) == 4 and parts[0] == "UIFONT":
            fonts[(parts[1], parts[2])] = int(parts[3])
    for r in rects:
        if (r["scene"], r["name"]) in fonts:
            r["font_size"] = fonts[(r["scene"], r["name"])]
    judged = check_rects(rects, viewport)
    judged_fonts = check_font_sizes(rects)
    failures = []
    if missing:
        failures.append(f"UI elements not found: {', '.join(missing)}")
    if not judged["ok"]:
        failures.append(f"UI elements outside the viewport: {', '.join(judged['outside'])}")
    if not judged_fonts["ok"]:
        failures.append("UI text below the minimum size "
                        f"({judged_fonts['minimum']}px): "
                        + ", ".join(f"{t['name']} {t['font_size']}px"
                                    for t in judged_fonts["too_small"]))
    return {
        "status": "fail" if failures else "pass",
        "ran": True,
        "binary": probe["binary"],
        "viewport": list(viewport),
        "rects": rects,
        "outside": judged["outside"],
        "fonts": judged_fonts,
        "failures": failures,
    }


def verify(project, review=True):
    """The automatic gate for a 3D kit project: parts present, level
    spec present, the B-2407 3D reachability check passing over that
    spec, a headless engine run with no script parse / load errors,
    the real-play check clearing the level with simulated input,
    and the B-2408 UI layout check keeping every main UI element
    inside the viewport and at or above the B-2303 text-size floor
    (the engine-dependent steps skip explicitly when no engine
    binary is available).

    With review=True (the default) the report also carries a
    "legend_review" block (B-2302, ai_loop/kit_review.py): a machine
    legend review derived from this verify's own measurements --
    agreements / splits / the one first fix. It is advice only and
    never changes ok / verdict; --no-review turns the attachment off.
    """
    missing = []
    for rel in ["project.godot", "title.tscn", "main.tscn"] + [f"platformer_kit3d/{n}" for n in COMPONENTS]:
        if not os.path.isfile(os.path.join(project, rel)):
            missing.append(rel)
    spec_path = os.path.join(project, "platformer_level_3d.json")
    reach = None
    spec = None
    if not os.path.isfile(spec_path):
        missing.append("platformer_level_3d.json")
    else:
        try:
            spec = reach_check_3d.load_spec(spec_path)
            reach = reach_check_3d.check_level(spec)
        except (OSError, ValueError) as e:
            reach = {"ok": False, "verdict": "fail", "errors": [f"cannot read level spec: {e}"]}
    skipped = {"status": "skipped", "ran": False, "binary": None,
               "reason": "project files missing; step not performed", "errors": [], "failures": []}
    engine = platformer_kit.engine_run_check(project) if not missing else dict(skipped)
    playtest = playtest_check(project) if not missing else dict(skipped)
    ui_layout = ui_layout_check(project) if not missing else {
        "status": "skipped", "ran": False, "binary": None,
        "reason": "project files missing; step not performed", "failures": [],
        "viewport": None, "rects": [], "outside": [],
        "fonts": {"ok": True, "too_small": [], "minimum": MIN_FONT_SIZE}}
    ok = (not missing and reach is not None and reach.get("ok", False)
          and engine["status"] != "fail" and playtest["status"] != "fail"
          and ui_layout["status"] != "fail")
    report = {
        "ok": ok,
        "format": FORMAT,
        "action": "verify",
        "project": project,
        "missing": missing,
        "reach_check": reach,
        "engine_run": engine,
        "playtest": playtest,
        "ui_layout": ui_layout,
        "verdict": "pass" if ok else "fail",
    }
    if review:
        import kit_review
        report["legend_review"] = kit_review.build_kit_review("3d", project, spec, report)
    return report


# The 2026-12-04 3D evaluation's measured defect, as a rect fixture:
# the experiment game's clear panel, in its 1152x648 viewport.
UI_FIXTURE_EXPERIMENT = {
    "viewport": (1152, 648),
    "rects": [{"scene": "main", "name": "ClearPanel", "x": 952, "y": 564, "w": 400, "h": 140}],
}

# Text-size fixture for the B-2303 floor: a HUD set at 14px is the
# kind of small print the evaluation kept flagging ("UI文字が小さい")
# across the student works; it must fail check_font_sizes, while
# the kit's own smallest text (the title info label, 22px) passes.
UI_FONT_FIXTURE_SMALL = [{"scene": "main", "name": "HudLabel", "font_size": 14}]
UI_FONT_FIXTURE_KIT = [{"scene": "title", "name": "InfoLabel", "font_size": 22},
                       {"scene": "main", "name": "HudLabel", "font_size": 30}]


def selftest():
    """Scaffold into a temp project (must pass every stage, real-play
    and UI layout included), then break its level beyond the jump
    envelope (a 2.2 m step against a ~1.84 m jump) -- verify must
    fail on the 3D reachability gate. The UI half replays the
    2026-12-04 evaluation fixture through check_rects(): the
    experiment game's off-screen clear panel must be judged
    outside."""
    tmp = tempfile.mkdtemp(prefix="uzu-platformer-kit-3d-")
    try:
        project = os.path.join(tmp, "proj")
        good = scaffold(project)
        broken_spec = {
            "format": reach_check_3d.SPEC_FORMAT,
            "physics": dict(PHYSICS),
            "platforms": [
                {"x": 0, "z": 0, "w": 24, "d": 24, "top": 0.0, "h": 1.0},
                {"x": 0, "z": -6, "w": 4, "d": 4, "top": 2.2},
            ],
            "collectibles": [{"x": 0, "y": 3.1, "z": -6}],
            "start_platform": 0,
            "start": {"x": 0, "z": 8},
        }
        with open(os.path.join(project, "platformer_level_3d.json"), "w", encoding="utf-8") as f:
            json.dump(broken_spec, f, ensure_ascii=False, indent=2)
        bad = verify(project)
        detected = (not bad["ok"]) and bad["reach_check"] is not None and not bad["reach_check"]["ok"]
        fixture = check_rects(UI_FIXTURE_EXPERIMENT["rects"], UI_FIXTURE_EXPERIMENT["viewport"])
        font_small = check_font_sizes(UI_FONT_FIXTURE_SMALL)
        font_kit = check_font_sizes(UI_FONT_FIXTURE_KIT)
        return {
            "ok": bool(good["ok"]) and detected and not fixture["ok"]
                  and not font_small["ok"] and font_kit["ok"],
            "format": FORMAT,
            "action": "selftest",
            "scaffold_verdict": good["verdict"],
            "engine_run_status": good["engine_run"]["status"],
            "playtest_status": good["playtest"]["status"],
            "ui_layout_status": good["ui_layout"]["status"],
            "broken_level_detected": detected,
            "broken_reach_verdict": (bad["reach_check"] or {}).get("verdict"),
            "ui_fixture_detected": not fixture["ok"],
            "ui_fixture_outside": fixture["outside"],
            "font_fixture_detected": not font_small["ok"],
            "font_kit_passes": font_kit["ok"],
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


USAGE = ("usage: platformer-kit-3d <project> [scaffold|verify|selftest] [--out PATH] [--no-review]\n"
         "  scaffold copies the 3D kit parts into the project and auto-runs verify\n"
         "  (presence + 3D reachability gate + headless engine run + real-play check\n"
         "  + UI layout check incl. the B-2303 text-size floor); verify re-runs the\n"
         "  gate on an existing kit project; selftest needs no project.\n"
         "  Verify reports carry a machine legend review (B-2302) derived from the\n"
         "  measured results -- advice only, it never changes the verdict;\n"
         "  --no-review leaves it off.")


def run_cli(project, args):
    """uzu.py platformer-kit-3d entry: [scaffold|verify|selftest] may
    be a positional word or --action; --out also writes the report.
    Unknown options are an error, never silently ignored (B-2403)."""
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
        print(json.dumps({"ok": False, "error": f"platformer-kit-3d needs a project directory\n{USAGE}"}))
        return 2
    report = run_cli(os.path.abspath(argv[0]), argv[1:])
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
