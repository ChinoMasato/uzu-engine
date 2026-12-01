#!/usr/bin/env python3
"""Verify the explosion driver (B-2002) on real frames.

Places an auto-triggered explosion on the night stage and
reads frames through aiplayer at four moments:

  (a) brightness curve -- very bright pixels peak in the
      first frames, decay by ~0.9 s and are back at the
      baseline after the recipe's 1.93 s,
  (b) ring growth -- the bright region is wider at ~0.25 s
      than in the first flash frame,
  (c) clean end -- the driver reports active=false and the
      shake has decayed to 0.

Run:  GODOT=<engine binary> python3 verify_explosion.py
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

STATE = ["Main/Explosion:active", "Main/Explosion:elapsed",
         "Main/Explosion:shake_amount", "Main/Explosion:last_sfx"]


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


def bright_stats(path):
    w, h, rgb = visual_check.load_png(path)
    count = 0
    min_x, max_x = w, -1
    for y in range(h):
        for x in range(w):
            i = (y * w + x) * 3
            if rgb[i] > 200 and rgb[i + 1] > 150 and rgb[i + 2] > 80:
                count += 1
                min_x = min(min_x, x)
                max_x = max(max_x, x)
    return {"count": count,
            "width": (max_x - min_x + 1) if max_x >= 0 else 0}


def main():
    if "GODOT" not in os.environ:
        print(json.dumps({"ok": False,
                          "error": "set GODOT to the engine binary"}))
        return 1
    work = tempfile.mkdtemp(prefix="uzu_boom_")
    project = os.path.join(work, "explosion_demo")
    shutil.copytree(HERE, project,
                    ignore=shutil.ignore_patterns("__pycache__"))
    try:
        placed = run_uzu(project, ["explosion", "--scene", "main.tscn",
                                   "--position", "0,0.5,-0.8", "--auto"])
        frames = {}
        with aiplayer.Game(project, render=True) as game:
            game.step(frames=2, image=os.path.join(work, "base.png"))
            game.step(frames=2, state=STATE,
                      image=os.path.join(work, "flash.png"))
            game.step(frames=13, state=STATE,
                      image=os.path.join(work, "ring.png"))
            mid = game.step(frames=1, state=STATE)["state"]
            game.step(frames=36, image=os.path.join(work, "decay.png"))
            game.step(frames=80, state=STATE,
                      image=os.path.join(work, "after.png"))
            end = game.step(frames=1, state=STATE)["state"]
        for name in ("base", "flash", "ring", "decay", "after"):
            frames[name] = bright_stats(os.path.join(work, name + ".png"))
        checks = {
            "peak_then_decay": (
                frames["flash"]["count"] > frames["after"]["count"] + 300
                and frames["decay"]["count"] < frames["flash"]["count"]),
            "ring_grows": (
                frames["ring"]["width"] > frames["flash"]["width"] + 20),
            "clean_end": (
                frames["after"]["count"] < 100
                and isinstance(end, dict)
                and end.get("Main/Explosion:active") is False
                and end.get("Main/Explosion:shake_amount") == 0),
            "state_ran": (
                isinstance(mid, dict)
                and mid.get("Main/Explosion:active") is True
                and mid.get("Main/Explosion:last_sfx") == "explosion"),
        }
        report = {"placed": placed.get("node"), "frames": frames,
                  "mid_state": mid, "end_state": end, "checks": checks,
                  "ok": all(checks.values())}
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0 if report["ok"] else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
