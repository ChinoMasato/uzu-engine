#!/usr/bin/env python3
"""Closed-loop AI-player verification of the showcase game
'ルーメン・フェスト (LUMEN FEST)'.

Drives the real game through ai_loop/aiplayer.py (B-306 lockstep
control): title -> collect 3 wisps -> light shrine A -> laser the 3
anime-garden targets from the pedestal -> light shrine B -> cross
into the film night -> light 3 lanterns -> the finale at shrine C.
The judgement is mechanical, not visual:

  * telemetry checkpoints arrive in order: start, wisp_1..3,
    shrine_a, target_1..3, shrine_b, night, lantern_1..3, finale,
    cleared
  * the declared state (B-307, Main.uzu_state) ends at wisps=3,
    targets=3, lanterns=3, cleared=true
  * the juice / sfx logs prove the engine's feel and synthesized
    sound fired on every beat of the tour
  * the state hash at game start is identical across two runs with
    the same seed (determinism probe)

Usage: python3 verify_playthrough.py [report.json]
Exit code 0 = all checks passed.
"""

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from aiplayer import Game  # noqa: E402

STATE = ["Main/Player:global_position", "Main:wisps", "Main:targets_down",
         "Main:lanterns", "Main:cleared", "Main:juice_events", "Main:sfx_events"]
EXPECTED_EVENTS = ["start", "wisp_1", "wisp_2", "wisp_3", "shrine_a",
                   "target_1", "target_2", "target_3", "shrine_b", "night",
                   "lantern_1", "lantern_2", "lantern_3", "finale", "cleared"]


def event_names(events):
    names = []
    for e in events:
        if isinstance(e, dict) and e.get("type") == "checkpoint" and isinstance(e.get("id"), str):
            names.append(e["id"])
    return names


def pos_of(obs):
    v = obs.get("state", {}).get("Main/Player:global_position")
    if isinstance(v, (list, tuple)) and len(v) == 3:
        return (float(v[0]), float(v[2]))
    return None


def _want_for(dx, dz):
    want = set()
    if abs(dx) > 0.25:
        want.add("move_right" if dx > 0 else "move_left")
    if abs(dz) > 0.25:
        want.add("move_down" if dz > 0 else "move_up")
    return want


def walk_to(game, target, max_steps=900, sink=None):
    """Steer by observed position, with a tangential detour on stalls
    (the hikari pattern: round obstacles deadlock radial steering)."""
    tx, tz = target
    held = set()
    obs = game.observe(state=STATE)
    if sink is not None:
        sink += event_names(obs.get("events", []))
    best = float("inf")
    stall = 0
    detour_left = 0
    side = 1.0
    for _ in range(max_steps):
        p = pos_of(obs)
        if p is None:
            obs = game.step(frames=6, state=STATE)
            if sink is not None:
                sink += event_names(obs.get("events", []))
            continue
        dx, dz = tx - p[0], tz - p[1]
        dist = math.hypot(dx, dz)
        if dist < 1.3:
            if held:
                obs = game.step(frames=1, release=sorted(held), state=STATE)
            return obs
        if dist < best - 0.05:
            best = dist
            stall = 0
        else:
            stall += 1
        if detour_left > 0:
            detour_left -= 1
            n = max(dist, 0.001)
            ux, uz = dx / n, dz / n
            want = _want_for(-uz * side, ux * side)
        else:
            want = _want_for(dx, dz)
            if stall >= 25:
                detour_left = 14
                stall = 0
                side = -side
        obs = game.step(
            frames=6,
            press=sorted(want - held),
            release=sorted(held - want),
            state=STATE,
        )
        if sink is not None:
            sink += event_names(obs.get("events", []))
        held = want
    raise RuntimeError("walk_to timed out heading for %s" % (target,))


def interact(game, sink=None, settle=10):
    o = game.step(frames=2, press=["interact"])
    if sink is not None:
        sink += event_names(o.get("events", []))
    o = game.step(frames=settle, release=["interact"], state=STATE)
    if sink is not None:
        sink += event_names(o.get("events", []))
    return o


def settle(game, frames, sink=None):
    o = game.step(frames=frames, state=STATE)
    if sink is not None:
        sink += event_names(o.get("events", []))
    return o


def playthrough(seed):
    seen = []
    hashes = {}
    final = {}
    with Game(HERE, seed=seed) as game:
        o0 = game.observe(state=STATE)
        seen += event_names(o0.get("events", []))
        obs = game.step(frames=30, press=["interact"], state=STATE)
        seen += event_names(obs.get("events", []))
        obs = game.step(frames=5, release=["interact"], state=STATE)
        seen += event_names(obs.get("events", []))
        settle(game, 150, sink=seen)  # The phased build finishes.
        hashes["start"] = game.state_hash()

        # Zone A: the three wisps are collected by walking into them.
        for i, wp in enumerate([(-4.6, 3.2), (5.4, 1.2), (-3.2, -1.0)]):
            if i == 2:
                walk_to(game, (-1.5, 0.8), sink=seen)
            obs = walk_to(game, wp, sink=seen)
            obs = settle(game, 15, sink=seen)
            if obs.get("state", {}).get("Main:wisps") != i + 1:
                raise RuntimeError("wisp %d not collected: %s" % (i + 1, obs.get("state")))

        # Shrine A.
        walk_to(game, (0.0, -1.0), sink=seen)
        for _try in range(4):
            obs = interact(game, sink=seen, settle=20)
            if "shrine_a" in seen:
                break
        if "shrine_a" not in seen:
            raise RuntimeError("shrine A did not light")

        # Zone B: three shots from the pedestal.
        walk_to(game, (0.0, -7.5), sink=seen)
        for want in (1, 2, 3):
            for _try in range(4):
                obs = interact(game, sink=seen, settle=45)
                if obs.get("state", {}).get("Main:targets_down") == want:
                    break
            if obs.get("state", {}).get("Main:targets_down") != want:
                raise RuntimeError("target %d not down: %s" % (want, obs.get("state")))

        # Shrine B.
        walk_to(game, (0.0, -13.2), sink=seen)
        for _try in range(4):
            obs = interact(game, sink=seen, settle=20)
            if "shrine_b" in seen:
                break
        if "shrine_b" not in seen:
            raise RuntimeError("shrine B did not light")

        # Zone C: the three lanterns.
        legs = [((-5.5, -17.5), None), ((5.5, -17.5), (0.0, -16.6)), ((0.0, -21.5), (1.2, -17.8))]
        for want, (wp, via) in enumerate(legs, start=1):
            if via:
                walk_to(game, via, sink=seen)
            walk_to(game, wp, sink=seen)
            for _try in range(4):
                obs = interact(game, sink=seen, settle=20)
                if obs.get("state", {}).get("Main:lanterns") == want:
                    break
            if obs.get("state", {}).get("Main:lanterns") != want:
                raise RuntimeError("lantern %d not lit: %s" % (want, obs.get("state")))

        # The festival shrine: the finale, then the clear.
        walk_to(game, (0.0, -24.5), sink=seen)
        obs = interact(game, sink=seen, settle=20)
        if "finale" not in seen:
            raise RuntimeError("finale did not start")
        for _ in range(200):
            obs = settle(game, 30, sink=seen)
            if obs.get("state", {}).get("Main:cleared"):
                break
        final = obs.get("state", {})
    return {"events": seen, "hashes": hashes, "final_state": final}


def _juice_ok(events):
    if not isinstance(events, list):
        return False
    return (events.count("pickup") >= 6 and events.count("laser") == 3
            and events.count("kick") == 2 and events.count("slowmo") == 1)


def _sfx_ok(events):
    if not isinstance(events, list):
        return False
    return (events.count("coin") == 3 and events.count("powerup") >= 5
            and events.count("explosion") >= 6 and events.count("footstep") >= 1)


def main():
    out_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "verify_report.json")
    runs = [playthrough(7), playthrough(7)]
    checks = []
    for i, run in enumerate(runs):
        subseq = [e for e in run["events"] if e in EXPECTED_EVENTS]
        checks.append({
            "run": i + 1,
            "checkpoints_in_order": subseq == EXPECTED_EVENTS,
            "final_wisps": run["final_state"].get("Main:wisps"),
            "final_targets": run["final_state"].get("Main:targets_down"),
            "final_lanterns": run["final_state"].get("Main:lanterns"),
            "final_cleared": run["final_state"].get("Main:cleared"),
            "juice_events": run["final_state"].get("Main:juice_events"),
            "juice_fired": _juice_ok(run["final_state"].get("Main:juice_events")),
            "sfx_events": run["final_state"].get("Main:sfx_events"),
            "sfx_fired": _sfx_ok(run["final_state"].get("Main:sfx_events")),
        })
    report = {
        "game": "lumen fest (ai_loop/samples/showcase)",
        "tool": "ai_loop/aiplayer.py (B-306) + state hash (B-307)",
        "runs": runs,
        "checks": checks,
        "start_hash_deterministic": runs[0]["hashes"].get("start") == runs[1]["hashes"].get("start"),
    }
    report["passed"] = all(
        c["checkpoints_in_order"] and c["final_wisps"] == 3 and c["final_targets"] == 3
        and c["final_lanterns"] == 3 and c["final_cleared"] is True
        and c["juice_fired"] and c["sfx_fired"]
        for c in checks
    ) and report["start_hash_deterministic"]
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("UZU_RESULT " + json.dumps({
        "passed": report["passed"],
        "checks": checks,
        "start_hash_deterministic": report["start_hash_deterministic"],
        "report": out_path,
    }, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
