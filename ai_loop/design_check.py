#!/usr/bin/env python3
"""Design verification by AI play (BACKLOG B-315).

Level design, balance and route checks that complete through AI play:
a project's verify_playthrough.py may export a DESIGN_DRIVER,

    DESIGN_DRIVER = {
        "state": ["Main/Player:global_position", "Main:cleared", ...],
        "position": "Main/Player:global_position",   # optional
        "actions": {...},          # optional direction -> input action
        "goto_tolerance": 0.45,    # optional
        "interact_action": "interact",
        "success": {"Main:cleared": True},
        "metrics": {"shards": "Main:shards"},        # optional end-state numbers
        "routes": {
            "main": [
                {"name": "shard_crate", "goto": [6.1, 0.6],
                 "expect": {"Main:shards": 1}},
                {"goto": [3.0, 3.2]},                # waypoint leg
                ...
            ],
        },
        "balance_route": "main",   # optional; default "main" or the first
    }

and this module produces three reports (format uzu-design-check/1):

  * level: every named target leg across the routes, and in which routes
    it was reached at expert skill -- a target reached nowhere is flagged
    unreachable (a blocked route shows up here),
  * routes: each route walked once at expert skill, with frames per
    route and a fastest/slowest comparison,
  * balance: the balance route played `runs` times at three skill
    levels (expert / normal / novice -- looser arrival tolerance, idle
    frames before actions, seeded input drops, fewer retries), with
    clear rates, frame statistics, per-leg failure counts (stuck
    points) and flags (unclearable at every skill, skill cliff).

The steering walker follows feel_report's _goto shape but adds stall
detection with a tangential detour, the way hikari's own verifier walks
(round obstacles deadlock purely radial steering).
"""

import json
import math
import os
import random
import sys

import feel_report

FORMAT = "uzu-design-check/1"

SKILLS = {
    "expert": {"goto_tolerance_mul": 1.0, "idle_frames": 0, "drop_rate": 0.0, "leg_tries": 4},
    "normal": {"goto_tolerance_mul": 1.6, "idle_frames": 10, "drop_rate": 0.05, "leg_tries": 3},
    "novice": {"goto_tolerance_mul": 2.5, "idle_frames": 24, "drop_rate": 0.12, "leg_tries": 2},
}
SKILL_ORDER = ["expert", "normal", "novice"]


def validate_design_driver(spec):
    """Validate a DESIGN_DRIVER dict; returns a list of error strings."""
    errors = []
    if not isinstance(spec, dict):
        return ["DESIGN_DRIVER must be a dict"]
    state = spec.get("state")
    if not isinstance(state, list) or not state or not all(isinstance(p, str) for p in state):
        errors.append("DESIGN_DRIVER['state'] must be a non-empty list of state paths")
    if not isinstance(spec.get("success"), dict) or not spec.get("success"):
        errors.append("DESIGN_DRIVER['success'] must be a non-empty dict")
    routes = spec.get("routes")
    if not isinstance(routes, dict) or not routes:
        errors.append("DESIGN_DRIVER['routes'] must be a non-empty dict of name -> legs")
    else:
        for rname, legs in routes.items():
            if not isinstance(legs, list) or not legs:
                errors.append(f"DESIGN_DRIVER['routes'][{rname!r}] must be a non-empty list")
                continue
            for i, leg in enumerate(legs):
                if not isinstance(leg, dict):
                    errors.append(f"route {rname!r} leg {i} must be a dict")
                    continue
                goto = leg.get("goto")
                if goto is None:
                    errors.append(f"route {rname!r} leg {i} has no 'goto'")
                elif not (isinstance(goto, (list, tuple)) and len(goto) in (2, 3)
                          and all(isinstance(v, (int, float)) for v in goto)):
                    errors.append(f"route {rname!r} leg {i}['goto'] must be [x, z] or [x, y, z]")
                expect = leg.get("expect")
                if expect is not None and not isinstance(expect, dict):
                    errors.append(f"route {rname!r} leg {i}['expect'] must be a dict")
    metrics = spec.get("metrics")
    if metrics is not None and not (isinstance(metrics, dict)
                                    and all(isinstance(v, str) for v in metrics.values())):
        errors.append("DESIGN_DRIVER['metrics'] must map names to state paths")
    return errors


def load_design_driver(project):
    """The project's DESIGN_DRIVER dict, or None when it defines none."""
    path = os.path.join(project, "verify_playthrough.py")
    if not os.path.exists(path):
        return None
    module = feel_report._load_verify_playthrough(project)
    return getattr(module, "DESIGN_DRIVER", None)


# ------------------------------------------------------------------ walking

def goto(game, tx, tz, state_paths, actions, tol, position_key=None,
         budget=2400, rng=None, drop_rate=0.0):
    """Steering walk toward (tx, tz): press the direction actions toward
    the target in 7-frame cycles; when the best distance has not improved
    for 25 cycles, detour tangentially (the side flips on repeat stalls).
    With drop_rate > 0, a seeded share of cycles presses nothing (a
    missed input). Returns (reached, frames_used)."""
    frames = 0
    best = None
    stall = 0
    detour = None
    # Perpendicular detour offsets (metres, relative to the direction of
    # the target), tried in order when the direct line stalls or loses
    # ground (a hazard that kills back to spawn shows up as lost ground:
    # within one step cycle the player can die repeatedly, so observed
    # positions never jump -- but the distance to the target grows).
    detour_offsets = [3.4, -3.4, 5.2, -5.2, 7.5, -7.5]
    detour_idx = 0
    while frames < budget:
        obs = game.observe(state=state_paths)
        state = obs.get("state", {})
        key = position_key
        if key is None:
            key = next((k for k in state if k.endswith(":global_position")), None)
        pos = None
        if key:
            value = state.get(key)
            if not (isinstance(value, dict) and "error" in value):
                try:
                    pos = feel_report._position_of(state, key)
                except (KeyError, TypeError, ValueError):
                    pos = None
        if pos is None:
            # The scene may not be up yet (state paths answer with error
            # dicts for the first frames): step and look again.
            game.step(frames=5, state=state_paths)
            frames += 5
            continue
        x, z = pos
        gx, gz = detour if detour else (tx, tz)
        dx, dz = gx - x, gz - z
        dist = math.hypot(dx, dz)
        if detour and dist < max(tol, 0.6):
            detour = None
            best = None
            stall = 0
            continue
        if not detour:
            if dist < tol:
                return True, frames
            if best is None or dist < best - 0.05:
                best = dist
                stall = 0
            elif dist > best + 1.0:
                stall = 25  # Lost ground (death / knockback): detour now.
            else:
                stall += 1
            if stall >= 25:
                if detour_idx >= len(detour_offsets):
                    return False, frames
                dx0, dz0 = tx - x, tz - z
                d0 = math.hypot(dx0, dz0) or 1.0
                off = detour_offsets[detour_idx]
                detour_idx += 1
                detour = (x - dz0 / d0 * off, z + dx0 / d0 * off)
                best = None
                stall = 0
        if rng is not None and drop_rate > 0.0 and rng.random() < drop_rate:
            game.step(frames=7, state=state_paths)
            frames += 7
            continue
        press = []
        if dx > 0.15:
            press.append(actions["right"])
        elif dx < -0.15:
            press.append(actions["left"])
        if dz < -0.15:
            press.append(actions["up"])
        elif dz > 0.15:
            press.append(actions["down"])
        if not press:
            press.append(actions["up"])
        # Near the target, single-frame cycles: a full 6-frame cycle can
        # overshoot a sub-metre tolerance and oscillate around the goal.
        cycle = 6 if dist > 2.5 else 1
        game.step(frames=cycle, press=press, state=state_paths)
        game.step(frames=1, release=press)
        frames += cycle + 1
    return False, frames


def run_route(game, driver, legs, skill_name="expert", seed=7):
    """Play one route on an already-open game. Returns the run record:
    per-leg results, total frames, success against the driver's success
    expectation, end-state metrics and the telemetry checkpoints seen."""
    skill = SKILLS[skill_name]
    rng = random.Random(seed * 100003 + sum(ord(c) for c in skill_name))
    state_paths = list(driver["state"])
    for path in (driver.get("metrics") or {}).values():
        if path not in state_paths:
            state_paths.append(path)
    actions = dict(feel_report.DEFAULT_DRIVER_ACTIONS)
    actions.update(driver.get("actions") or {})
    base_tol = float(driver.get("goto_tolerance") or 0.45)
    tol = base_tol * skill["goto_tolerance_mul"]
    interact = driver.get("interact_action", "interact")
    # Boot: some games open on a title scene (hikari's main scene is its
    # title) and answer state reads with error dicts until an interact
    # press starts the game. Press interact gently until the position
    # state resolves; games without a title resolve on the first read
    # and never see a press.
    start_obs = game.observe(state=state_paths)
    boot_frames = 0
    while boot_frames < 600:
        st = start_obs.get("state", {})
        if driver.get("position"):
            value = st.get(driver["position"])
            ready = value is not None and not (isinstance(value, dict) and "error" in value)
        else:
            ready = any(not (isinstance(v, dict) and "error" in v) for v in st.values())
        if ready:
            break
        game.step(frames=3, press=[interact], state=state_paths)
        game.step(frames=27, release=[interact], state=state_paths)
        boot_frames += 30
        start_obs = game.observe(state=state_paths)
    start_frame = start_obs.get("frame") or 0
    checkpoints = []
    leg_results = []
    total_frames = 0
    final = start_obs.get("state", {})
    for leg in legs:
        leg_frames = 0
        reached = None
        if leg.get("goto"):
            g = leg["goto"]
            reached, used = goto(game, float(g[0]), float(g[-1]), state_paths, actions,
                                 tol=tol, position_key=driver.get("position"),
                                 rng=rng, drop_rate=skill["drop_rate"])
            leg_frames += used
        expect = leg.get("expect")
        met = None
        tries = 0
        if expect:
            if skill["idle_frames"]:
                game.step(frames=skill["idle_frames"], state=state_paths)
                leg_frames += skill["idle_frames"]
            action = leg.get("action", interact)
            obs = game.observe(state=state_paths)
            final = obs.get("state", {})
            met = feel_report.expect_met(final, expect)
            while tries < skill["leg_tries"] and not met:
                if action:
                    game.step(frames=3, press=[action], state=state_paths)
                    game.step(frames=2, release=[action], state=state_paths)
                    leg_frames += 5
                tries += 1
                obs = game.observe(state=state_paths)
                final = obs.get("state", {})
                for e in obs.get("events", []):
                    if isinstance(e, dict) and e.get("type") == "checkpoint":
                        checkpoints.append(e.get("id"))
                met = feel_report.expect_met(final, expect)
        leg_results.append({"name": leg.get("name", ""), "reached": reached,
                            "expect_met": met, "tries": tries, "frames": leg_frames})
        total_frames += leg_frames
    obs = game.observe(state=state_paths)
    final = obs.get("state", {}) or final
    end_frame = obs.get("frame")
    if isinstance(end_frame, int) and isinstance(start_frame, int) and end_frame >= start_frame:
        total_frames = end_frame - start_frame
    metrics = {}
    for name, path in (driver.get("metrics") or {}).items():
        value = final.get(path)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            metrics[name] = value
    return {
        "skill": skill_name, "seed": seed,
        "ok": feel_report.expect_met(final, driver["success"]),
        "frames": total_frames,
        "legs": leg_results,
        "final_state": final,
        "metrics": metrics,
        "checkpoints": checkpoints,
    }


def run_once(project, driver, legs, skill_name="expert", seed=7):
    """Open the game fresh and play one route. The project path is made
    absolute: aiplayer hands it to the engine subprocess, whose working
    directory is not the caller's, so a relative path loads no scene."""
    from aiplayer import Game
    with Game(os.path.abspath(project), seed=seed) as game:
        return run_route(game, driver, legs, skill_name=skill_name, seed=seed)


# ------------------------------------------------------------------ reports

def _leg_ok(leg):
    return leg.get("reached") is not False and leg.get("expect_met") is not False


def summarize_runs(runs):
    """Aggregate balance runs of one skill level."""
    n = len(runs)
    clears = sum(1 for r in runs if r["ok"])
    frames = [r["frames"] for r in runs]
    leg_failures = {}
    for r in runs:
        for leg in r["legs"]:
            if leg.get("name") and not _leg_ok(leg):
                leg_failures[leg["name"]] = leg_failures.get(leg["name"], 0) + 1
    metrics = {}
    names = set()
    for r in runs:
        names.update(r.get("metrics", {}))
    for name in sorted(names):
        vals = [r["metrics"][name] for r in runs if name in r.get("metrics", {})]
        if vals:
            metrics[name] = {"mean": round(sum(vals) / len(vals), 3),
                             "min": min(vals), "max": max(vals)}
    return {
        "runs": n,
        "clears": clears,
        "clear_rate": round(clears / n, 3) if n else 0.0,
        "frames_mean": round(sum(frames) / n, 1) if n else 0,
        "frames_min": min(frames) if frames else 0,
        "frames_max": max(frames) if frames else 0,
        "leg_failures": leg_failures,
        "metrics": metrics,
    }


def balance_flags(balance):
    """Flags from the per-skill aggregates: unclearable everywhere,
    stuck points (a leg failing in at least half of a skill's runs),
    and a skill cliff (expert always clears, novice mostly fails)."""
    flags = []
    skills = balance.get("skills", {})
    if skills and all(s["clear_rate"] == 0.0 for s in skills.values()):
        flags.append({"kind": "unclearable", "severity": "high",
                      "detail": "no skill level cleared the balance route in any run"})
    for name in SKILL_ORDER:
        s = skills.get(name)
        if not s or not s["runs"]:
            continue
        for leg, count in sorted(s["leg_failures"].items()):
            if count >= max(1, s["runs"] // 2):
                flags.append({"kind": "stuck_point", "severity": "medium",
                              "skill": name, "leg": leg, "failures": count,
                              "runs": s["runs"],
                              "detail": f"leg {leg!r} failed in {count}/{s['runs']} {name} runs"})
    expert = skills.get("expert")
    novice = skills.get("novice")
    if expert and novice and expert["clear_rate"] == 1.0 and novice["clear_rate"] < 0.5:
        flags.append({"kind": "skill_cliff", "severity": "low",
                      "detail": "expert clears every run but novice clears "
                                f"{novice['clear_rate']:.0%}: the difficulty gap is steep"})
    return flags


def design_check(project, runs=3, seed=7, skills=None, routes_only=False):
    """The full B-315 report for a project with a DESIGN_DRIVER."""
    driver = load_design_driver(project)
    if driver is None:
        return {"format": FORMAT, "ok": False,
                "error": "verify_playthrough.py defines no DESIGN_DRIVER"}
    errors = validate_design_driver(driver)
    if errors:
        return {"format": FORMAT, "ok": False,
                "error": "invalid DESIGN_DRIVER: " + "; ".join(errors)}
    skills = list(skills) if skills else list(SKILL_ORDER)
    routes = driver["routes"]

    route_reports = []
    level_targets = {}
    for rname, legs in routes.items():
        run = run_once(project, driver, legs, skill_name="expert", seed=seed)
        run["route"] = rname
        route_reports.append({"name": rname, "ok": run["ok"], "frames": run["frames"],
                              "legs": run["legs"], "checkpoints": run["checkpoints"]})
        for leg, result in zip(legs, run["legs"]):
            if leg.get("name") and leg.get("expect"):
                target = level_targets.setdefault(leg["name"], {"reached_in": [], "missed_in": []})
                target["reached_in" if _leg_ok(result) else "missed_in"].append(rname)
    unreachable = [name for name, t in sorted(level_targets.items()) if not t["reached_in"]]
    level = {"targets": level_targets, "unreachable": unreachable}

    timed = [r for r in route_reports if r["ok"]]
    comparison = None
    if len(timed) >= 2:
        fastest = min(timed, key=lambda r: r["frames"])
        slowest = max(timed, key=lambda r: r["frames"])
        comparison = {"fastest": fastest["name"], "slowest": slowest["name"],
                      "frames": {r["name"]: r["frames"] for r in route_reports},
                      "slowest_over_fastest": round(slowest["frames"] / max(fastest["frames"], 1), 3)}

    balance = None
    flags = []
    if unreachable:
        flags.append({"kind": "unreachable_targets", "severity": "high",
                      "targets": unreachable,
                      "detail": "targets reached in no route at expert skill: "
                                + ", ".join(unreachable)})
    if not routes_only:
        balance_name = driver.get("balance_route") or ("main" if "main" in routes else next(iter(routes)))
        per_skill = {}
        for skill_name in skills:
            skill_runs = [run_once(project, driver, routes[balance_name],
                                   skill_name=skill_name, seed=seed + i)
                          for i in range(runs)]
            per_skill[skill_name] = summarize_runs(skill_runs)
        balance = {"route": balance_name, "skills": per_skill}
        flags.extend(balance_flags(balance))

    return {
        "format": FORMAT,
        "ok": not unreachable and all(r["ok"] for r in route_reports),
        "game": os.path.basename(os.path.abspath(project)),
        "level": level,
        "routes": route_reports,
        "route_comparison": comparison,
        "balance": balance,
        "flags": flags,
    }


def run_cli(project, argv):
    """uzu.py entry: parse --runs/--seed/--skills/--routes-only, run, report."""
    runs = 3
    seed = 7
    skills = None
    routes_only = False
    it = iter(range(len(argv)))
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--runs" and i + 1 < len(argv):
            runs = int(argv[i + 1]); i += 2; continue
        if arg == "--seed" and i + 1 < len(argv):
            seed = int(argv[i + 1]); i += 2; continue
        if arg == "--skills" and i + 1 < len(argv):
            skills = [s.strip() for s in argv[i + 1].split(",") if s.strip() in SKILLS]
            i += 2; continue
        if arg == "--routes-only":
            # MCP passes every argument as --key value, so an explicit
            # true/false value may follow the flag.
            if i + 1 < len(argv) and argv[i + 1] in ("true", "false"):
                routes_only = argv[i + 1] == "true"
                i += 2
            else:
                routes_only = True
                i += 1
            continue
        raise ValueError(f"design-check: unknown or incomplete option {arg!r}")
    return design_check(project, runs=runs, seed=seed, skills=skills,
                        routes_only=routes_only)


if __name__ == "__main__":
    print(json.dumps(run_cli(sys.argv[1], sys.argv[2:]), indent=1, ensure_ascii=False))
