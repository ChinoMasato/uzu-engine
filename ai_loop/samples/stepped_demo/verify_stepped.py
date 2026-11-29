#!/usr/bin/env python3
"""Verify stepped motion + wobble on real frames (B-1902).

Copies the stepped_demo stage to a temp dir, applies the anime
look (so the wobble driver has a real toon material to drive),
then plays 170 fixed-fps frames under aiplayer, reading state
every frame:

- while the source moves (frames < 90): the smooth reference
  changes almost every frame; the 24 fps hero's position changes
  only every 2-3 frames (mean ~2.5); update counters match the
  declared stages (hero ~24/s, prop ~12/s);
- after the source stops (frame 90+): the wobble phase, which
  advanced while things moved, is perfectly frozen.

Usage: GODOT=<editor binary> python3 verify_stepped.py
Exit 0 when every gate holds.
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

import aiplayer  # noqa: E402

UZU = os.path.join(LOOP, "uzu.py")
STATE = ["Main/SourceMover:global_position",
         "Main/SteppedHero:global_position",
         "Main/SteppedHero:updates",
         "Main/SteppedProp:updates",
         "Main/WobbleDriver:wobble_phase"]
FRAMES = 170
MOVE_END = 90


def x_of(obs, key):
    value = obs.get("state", {}).get(key)
    if isinstance(value, (list, tuple)):
        return float(value[0])
    return None


def main():
    work = tempfile.mkdtemp(prefix="uzu_stepped_")
    project = os.path.join(work, "stepped_demo")
    shutil.copytree(HERE, project)
    proc = subprocess.run(
        [sys.executable, UZU, "look", project, "anime",
         "--scene", "res://main.tscn", "--cell", "HeroMesh",
         "--paint", "Ground"],
        capture_output=True, text=True, timeout=600)
    applied = None
    for line in proc.stdout.splitlines():
        if line.startswith("{"):
            applied = json.loads(line)
    if not applied or not applied.get("ok"):
        print(json.dumps({"ok": False, "stage": "apply anime",
                          "out": proc.stdout[-300:],
                          "err": proc.stderr[-300:]}))
        return 1

    series = []
    game = aiplayer.Game(project)
    try:
        for _ in range(FRAMES):
            obs = game.step(frames=1, state=STATE)
            series.append(obs.get("state", {}))
    finally:
        game.close()

    smooth = [x_of({"state": s}, STATE[0]) for s in series]
    stepped = [x_of({"state": s}, STATE[1]) for s in series]
    hero_updates = [s.get(STATE[2]) for s in series]
    prop_updates = [s.get(STATE[3]) for s in series]
    phase = [s.get(STATE[4]) for s in series]

    def change_frames(values, lo, hi):
        out = []
        for i in range(max(1, lo), min(hi, len(values))):
            if values[i] is not None and values[i - 1] is not None \
                    and abs(values[i] - values[i - 1]) > 1e-4:
                out.append(i)
        return out

    smooth_changes = change_frames(smooth, 5, MOVE_END)
    stepped_changes = change_frames(stepped, 5, MOVE_END)
    intervals = [b - a for a, b in zip(stepped_changes,
                                       stepped_changes[1:])]
    mean_interval = sum(intervals) / len(intervals) if intervals else 0
    hero_rate = (hero_updates[MOVE_END - 1] - hero_updates[5]) \
        / ((MOVE_END - 5) / 60.0)
    prop_rate = (prop_updates[MOVE_END - 1] - prop_updates[5]) \
        / ((MOVE_END - 5) / 60.0)
    result = {
        "smooth_change_frames": len(smooth_changes),
        "stepped_change_frames": len(stepped_changes),
        "stepped_intervals": sorted(set(intervals)),
        "stepped_mean_interval": round(mean_interval, 2),
        "hero_updates_per_sec": round(hero_rate, 1),
        "prop_updates_per_sec": round(prop_rate, 1),
        "wobble_phase_at_10": phase[10],
        "wobble_phase_at_85": phase[85],
        "wobble_phase_at_110": phase[110],
        "wobble_phase_at_165": phase[165],
    }
    result["smooth_moves"] = len(smooth_changes) >= 70
    result["stepped_interval_ok"] = bool(intervals) \
        and set(intervals) <= {2, 3} and 2.3 <= mean_interval <= 2.7
    result["hero_rate_ok"] = 21.0 <= hero_rate <= 27.0
    result["prop_rate_ok"] = 10.0 <= prop_rate <= 14.0
    result["wobble_advances"] = phase[85] > phase[10]
    result["wobble_frozen"] = phase[165] == phase[110]
    result["ok"] = all(result[k] for k in
                       ("smooth_moves", "stepped_interval_ok",
                        "hero_rate_ok", "prop_rate_ok",
                        "wobble_advances", "wobble_frozen"))
    print(json.dumps(result, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
