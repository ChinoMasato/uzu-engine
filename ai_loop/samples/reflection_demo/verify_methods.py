#!/usr/bin/env python3
"""Verify the method swaps on the lakeside stage (B-2107).

Two configurations of the same stage, each effect on an
alternative method, and every part must still read on real
frames:

  A: env-reflection water + flipbook flame + cel explosion
  B: cel water + particle flame + flipbook explosion

The censuses are the ones each method's own verify proved
(env mirror redness in the tower column, flipbook warm
pixels and frame stepping, cel band counts, cel-water
palette share, particle-flame warmth and flicker state,
flipbook burst colours and the shared end contract).

Run:  GODOT=<engine binary> python3 verify_methods.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
AI_LOOP = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, AI_LOOP)

import visual_check  # noqa: E402
import aiplayer  # noqa: E402

SHORE_ROW = 160
TOWER_COLUMN = (280, 360)
CEL_PALETTE = [(15, 79, 147), (49, 167, 202), (249, 253, 255)]
CEL_REGION = (120, 520, 190, 320)


def run_uzu(project, args):
    proc = subprocess.run(
        [sys.executable, os.path.join(AI_LOOP, "uzu.py"),
         "look", project] + args,
        capture_output=True, text=True,
        env={**os.environ, "GODOT": os.environ["GODOT"]})
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            return json.loads(line)
    raise RuntimeError("uzu look %s failed: %s%s"
                       % (args[0], proc.stdout, proc.stderr))


def census(path):
    w, h, rgb = visual_check.load_png(path)
    out = {"mirror_red": 0, "warm": 0, "white": 0, "yellow": 0,
           "orange": 0, "burst": 0, "cel_on": 0, "cel_total": 0}
    x0, x1, y0, y1 = CEL_REGION
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 3
            r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
            if (y > SHORE_ROW and TOWER_COLUMN[0] <= x <= TOWER_COLUMN[1]
                    and r - max(g, b) > 40):
                out["mirror_red"] += 1
            if r > 180 and g > 80 and b < 110:
                out["warm"] += 1
            if r > 240 and g > 232 and b > 205:
                out["white"] += 1
            elif r > 225 and g > 165 and b < 120:
                out["yellow"] += 1
            elif r > 205 and 80 < g < 175 and b < 80:
                out["orange"] += 1
            if r > 200 and g > 90 and b < 110:
                out["burst"] += 1
            if x0 <= x <= x1 and y0 <= y <= y1:
                out["cel_total"] += 1
                best = min(sum((v - c[k]) ** 2
                               for k, v in enumerate((r, g, b)))
                           for c in CEL_PALETTE)
                if best <= 48 ** 2:
                    out["cel_on"] += 1
    return out


def stage(work, label, builds):
    project = os.path.join(work, "stage_" + label)
    shutil.copytree(HERE, project,
                    ignore=shutil.ignore_patterns("__pycache__"))
    for args in builds:
        run_uzu(project, args)
    return project


def config_a(work):
    project = stage(work, "a", [
        ["water", "--scene", "main.tscn", "--position", "0,0,-1",
         "--size", "14,10", "--reflect", "env"],
        ["flame", "--scene", "main.tscn",
         "--position", "2.6,-0.42,-6.5", "--scale", "2",
         "--style", "flipbook"],
        ["explosion", "--scene", "main.tscn",
         "--position", "-2.5,0.5,-1", "--style", "cel", "--auto"],
    ])
    state = ["Main/WaterReflection:captures",
             "Main/Flame:frame_index", "Main/Explosion:active"]
    frames = []
    states = []
    with aiplayer.Game(project, render=True) as game:
        for label, count in (("a26", 26), ("a60", 34), ("aend", 80)):
            shot = game.step(frames=count, state=state,
                             image=os.path.join(work, label + ".png"))
            states.append(shot.get("state") or {})
            frames.append(census(os.path.join(work, label + ".png")))
    idx = [s.get("Main/Flame:frame_index") for s in states]
    checks = {
        "env_mirror": (frames[-1]["mirror_red"] > 60
                       and states[-1].get(
                           "Main/WaterReflection:captures") == 1),
        "flipbook_flame": (frames[-1]["warm"] > 150
                           and len(set(idx)) >= 2),
        "cel_explosion": (frames[0]["white"] > 100
                          and frames[0]["yellow"] > 100
                          and frames[0]["orange"] > 100
                          and states[0].get(
                              "Main/Explosion:active") is True
                          and states[-1].get(
                              "Main/Explosion:active") is False),
    }
    return {"frames": frames, "flame_indices": idx, "checks": checks}


def config_b(work):
    project = stage(work, "b", [
        ["water", "--scene", "main.tscn", "--position", "0,0,-1",
         "--size", "14,10", "--style", "cel"],
        ["flame", "--scene", "main.tscn",
         "--position", "2.6,-0.42,-6.5", "--scale", "2",
         "--style", "particles"],
        ["explosion", "--scene", "main.tscn",
         "--position", "-2.5,0.5,-1", "--style", "flipbook",
         "--auto"],
    ])
    state = ["Main/Flame:phase", "Main/Explosion:active",
             "Main/Explosion:frame_index"]
    frames = []
    states = []
    with aiplayer.Game(project, render=True) as game:
        for label, count in (("b15", 15), ("b45", 30), ("bend", 95)):
            shot = game.step(frames=count, state=state,
                             image=os.path.join(work, label + ".png"))
            states.append(shot.get("state") or {})
            frames.append(census(os.path.join(work, label + ".png")))
    end = frames[-1]
    cel_share = end["cel_on"] / max(end["cel_total"], 1)
    idx = [s.get("Main/Explosion:frame_index") for s in states]
    phases = [s.get("Main/Flame:phase") for s in states]
    checks = {
        "cel_water": cel_share > 0.65,
        "particle_flame": (end["warm"] > 150
                           and (phases[-1] or 0) - (phases[0] or 0) > 3.0),
        "flipbook_explosion": (
            frames[0]["burst"] > 800
            and len(set(idx)) >= 2
            and states[-1].get("Main/Explosion:active") is False),
    }
    return {"frames": frames, "cel_share": round(cel_share, 3),
            "explosion_indices": idx, "checks": checks}


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_methods_")
    try:
        a = config_a(work)
        b = config_b(work)
        report = {"config_a": a, "config_b": b,
                  "ok": (all(a["checks"].values())
                         and all(b["checks"].values()))}
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
