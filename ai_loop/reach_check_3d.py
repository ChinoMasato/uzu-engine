#!/usr/bin/env python3
"""Reachability check for a 3D platformer level (BACKLOG B-2407): the
3D extension of the B-2402 gate. From the player physics (move speed,
jump velocity, gravity) compute the jump envelope -- maximum jump
height and horizontal range at any rise -- then judge whether every
platform and every collectible in a level spec is reachable from the
start platform, platform to platform, by breadth-first search over
the jump graph. A level whose step or gap exceeds the envelope fails
the gate instead of failing the player later.

The 2026-12-04 3D comparison experiment had no such gate: the U.ZU
side's step discipline (every step <= 1.2 m against a 1.84 m jump)
was transplanted by hand from the 2D kit's design, by the maker, not
provided by a tool. This module is that discipline as a tool; the
B-2406 3D platformer kit runs it automatically from scaffold / verify.

Level spec (format uzu-platformer-level-3d/1, JSON):

    {"format": "uzu-platformer-level-3d/1",
     "physics": {"move_speed": 6.0, "jump_velocity": 9.0,
                 "gravity": 22.0},
     "platforms": [{"x": 0, "z": 0, "w": 24, "d": 24, "top": 0.0}, ...],
     "collectibles": [{"x": 5, "y": 1.8, "z": 2}, ...],
     "start_platform": 0}

Coordinates are Godot 3D: x / z span the ground plane, y is up. A
platform's "x" / "z" is its centre, "w" / "d" its footprint size and
"top" the height of its walkable surface. Physics uses the positive-up
convention of the kit player (jump_velocity is the upward speed,
gravity the downward acceleration), so max jump height is
jump_velocity^2 / (2 * gravity). A collectible floats at height "y";
it counts as collectible from a platform when the jump arc, extended
by COLLECT_REACH metres of body reach (capsule height plus the item's
pickup radius, kept conservative), can pass through it.

Usage: ai_loop/uzu.py reach-check-3d <project-or-spec> [--spec <file>]
       [--out <report.json>]
       (also exposed as the MCP tool "reach_check_3d")
<project-or-spec> is a level spec JSON file, or a project directory
holding platformer_level_3d.json. Prints one JSON line
{"ok": bool, "verdict": "pass"|"fail", ...} (format
uzu-reach-check-3d/1); ok is true only when every platform and
collectible is reachable. Standard library only.
"""

import json
import math
import os
import sys

FORMAT = "uzu-reach-check-3d/1"
SPEC_FORMAT = "uzu-platformer-level-3d/1"
EPS = 1e-9

# Body reach beyond the jump arc's foot point, in metres: the player
# capsule stands 1.7 m tall and the kit collectible's pickup sphere
# has radius 1.0 m, so an item up to ~2.7 m above the arc could touch;
# 2.0 keeps the paper gate conservative. Published as data in
# ai_loop/presets/game/platformer3d.json (collect_reach).
COLLECT_REACH = 2.0


def jump_envelope(physics):
    """Jump numbers derived from the physics triple (metre units).

    Returns move_speed, jump_speed, gravity, max_height and a
    range_at(rise) function: horizontal distance coverable while the
    arc is at height `rise` above take-off (rise may be negative =
    landing lower). Raises ValueError on a physics triple that
    cannot jump.
    """
    speed = float(physics.get("move_speed", 0.0))
    jump_velocity = float(physics.get("jump_velocity", 0.0))
    gravity = float(physics.get("gravity", 0.0))
    if gravity <= 0:
        raise ValueError("physics.gravity must be positive")
    if jump_velocity <= 0:
        raise ValueError("physics.jump_velocity must be positive (3D kit convention: upward speed)")
    if speed <= 0:
        raise ValueError("physics.move_speed must be positive")
    v = jump_velocity
    max_height = v * v / (2.0 * gravity)

    def range_at(rise):
        disc = v * v - 2.0 * gravity * rise
        if disc < 0:
            return None  # the arc never gets that high
        airtime = (v + math.sqrt(disc)) / gravity
        return speed * airtime

    return {
        "move_speed": speed,
        "jump_speed": v,
        "gravity": gravity,
        "max_height": max_height,
        "range_at": range_at,
        "range_flat": range_at(0.0),
    }


def _gap(a, b):
    """Horizontal distance between two platform footprints (0 when
    they overlap): the Euclidean gap between the two AABBs in the
    ground plane."""
    dx = max(0.0, abs(a["x"] - b["x"]) - (a["w"] + b["w"]) / 2.0)
    dz = max(0.0, abs(a["z"] - b["z"]) - (a["d"] + b["d"]) / 2.0)
    return math.hypot(dx, dz)


def _can_reach(env, src, dst):
    """True when a jump from platform src lands on platform dst."""
    rise = dst["top"] - src["top"]
    if rise > env["max_height"] + EPS:
        return False
    reach = env["range_at"](rise)
    return reach is not None and _gap(src, dst) <= reach + EPS


def _point_gap(plat, item):
    """Horizontal distance from an item's ground-plane point to a
    platform footprint (0 when the item is over the platform)."""
    dx = max(0.0, abs(item["x"] - plat["x"]) - plat["w"] / 2.0)
    dz = max(0.0, abs(item["z"] - plat["z"]) - plat["d"] / 2.0)
    return math.hypot(dx, dz)


def _collectible_reachable(env, plat, item):
    """True when the player on platform plat can pass through the
    item: the item's height above the platform, less the body reach,
    must fit the jump envelope, and the horizontal offset must fit
    the arc's range at that effective rise."""
    rise = item["y"] - plat["top"] - COLLECT_REACH
    if rise > env["max_height"] + EPS:
        return False
    reach = env["range_at"](rise)
    if reach is None:
        return False
    return _point_gap(plat, item) <= reach + EPS


def validate_spec(spec):
    """Validate a 3D level spec dict; returns a list of error strings."""
    errors = []
    if not isinstance(spec, dict):
        return ["level spec must be a JSON object"]
    physics = spec.get("physics")
    if not isinstance(physics, dict):
        errors.append("spec['physics'] must be an object with move_speed / jump_velocity / gravity")
    else:
        try:
            jump_envelope(physics)
        except (TypeError, ValueError) as e:
            errors.append(f"spec['physics']: {e}")
    platforms = spec.get("platforms")
    if not isinstance(platforms, list) or not platforms:
        errors.append("spec['platforms'] must be a non-empty list")
    else:
        for i, p in enumerate(platforms):
            if not isinstance(p, dict) or not all(isinstance(p.get(k), (int, float)) for k in ("x", "z", "w", "d", "top")):
                errors.append(f"spec['platforms'][{i}] must have numeric x / z / w / d / top")
            elif p["w"] <= 0 or p["d"] <= 0:
                errors.append(f"spec['platforms'][{i}]['w'] and ['d'] must be positive")
    collectibles = spec.get("collectibles", [])
    if not isinstance(collectibles, list):
        errors.append("spec['collectibles'] must be a list")
    else:
        for i, c in enumerate(collectibles):
            if not isinstance(c, dict) or not all(isinstance(c.get(k), (int, float)) for k in ("x", "y", "z")):
                errors.append(f"spec['collectibles'][{i}] must have numeric x / y / z")
    start = spec.get("start_platform", 0)
    if isinstance(platforms, list) and platforms and (not isinstance(start, int) or not 0 <= start < len(platforms)):
        errors.append("spec['start_platform'] must be a valid platform index")
    start_point = spec.get("start")
    if start_point is not None:
        if not isinstance(start_point, dict) or not all(
                isinstance(start_point.get(k), (int, float)) for k in ("x", "z")):
            errors.append("spec['start'] must have numeric x / z")
        elif (isinstance(platforms, list) and platforms and isinstance(start, int)
              and 0 <= start < len(platforms) and isinstance(platforms[start], dict)
              and all(isinstance(platforms[start].get(k), (int, float)) for k in ("x", "z", "w", "d"))):
            plat = platforms[start]
            if (abs(start_point["x"] - plat["x"]) > plat["w"] / 2.0 + EPS
                    or abs(start_point["z"] - plat["z"]) > plat["d"] / 2.0 + EPS):
                errors.append("spec['start'] must lie on the start platform")
    return errors


def check_level(spec):
    """Run the 3D reachability gate over a level spec dict.

    Returns the uzu-reach-check-3d/1 report: per-platform and
    per-collectible reachability, the derived jump envelope numbers,
    and verdict pass only when everything is reachable from the
    start platform.
    """
    errors = validate_spec(spec)
    if errors:
        return {"ok": False, "format": FORMAT, "verdict": "fail", "errors": errors}
    env = jump_envelope(spec["physics"])
    platforms = spec["platforms"]
    start = spec.get("start_platform", 0)

    reachable = [False] * len(platforms)
    reachable[start] = True
    queue = [start]
    while queue:
        src = queue.pop(0)
        for dst in range(len(platforms)):
            if not reachable[dst] and _can_reach(env, platforms[src], platforms[dst]):
                reachable[dst] = True
                queue.append(dst)

    item_reports = []
    for i, item in enumerate(spec.get("collectibles", [])):
        from_platform = None
        for pi, plat in enumerate(platforms):
            if reachable[pi] and _collectible_reachable(env, plat, item):
                from_platform = pi
                break
        item_reports.append({"index": i, "reachable": from_platform is not None, "from_platform": from_platform})

    unreachable_platforms = [i for i, r in enumerate(reachable) if not r]
    unreachable_items = [r["index"] for r in item_reports if not r["reachable"]]
    verdict = "pass" if not unreachable_platforms and not unreachable_items else "fail"
    return {
        "ok": verdict == "pass",
        "format": FORMAT,
        "verdict": verdict,
        "physics": {
            "move_speed": env["move_speed"],
            "jump_velocity": env["jump_speed"],
            "gravity": env["gravity"],
            "max_jump_height": round(env["max_height"], 3),
            "max_jump_range_flat": round(env["range_flat"], 3),
            "collect_reach": COLLECT_REACH,
        },
        "platforms": [{"index": i, "reachable": reachable[i]} for i in range(len(platforms))],
        "collectibles": item_reports,
        "unreachable": {"platforms": unreachable_platforms, "collectibles": unreachable_items},
        "errors": [],
    }


def load_spec(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def resolve_spec_path(project_or_spec, spec_arg=None):
    """A spec file wins; a directory means <dir>/platformer_level_3d.json."""
    if spec_arg:
        return spec_arg
    if os.path.isdir(project_or_spec):
        return os.path.join(project_or_spec, "platformer_level_3d.json")
    return project_or_spec


USAGE = ("usage: reach-check-3d <project-or-spec> [--spec FILE] [--out PATH]\n"
         "  <project-or-spec> is a 3D level spec JSON (uzu-platformer-level-3d/1)\n"
         "  or a project directory holding platformer_level_3d.json.")


def run_cli(project, args):
    """uzu.py reach-check-3d entry: project slot is a spec file or a
    project directory; --spec overrides, --out also writes the report.
    Unknown options are an error, never silently ignored (B-2403)."""
    spec_arg, out = None, None
    i = 0
    while i < len(args):
        if args[i] == "--spec" and i + 1 < len(args):
            spec_arg = args[i + 1]
            i += 2
        elif args[i] == "--out" and i + 1 < len(args):
            out = args[i + 1]
            i += 2
        elif args[i].startswith("-"):
            return {"ok": False, "format": FORMAT, "verdict": "fail",
                    "errors": [f"unknown option {args[i]!r}\n{USAGE}"]}
        else:
            i += 1
    path = resolve_spec_path(project, spec_arg)
    if not os.path.isfile(path):
        return {"ok": False, "format": FORMAT, "verdict": "fail",
                "errors": [f"level spec not found: {path} (expected a uzu-platformer-level-3d/1 JSON, "
                           "or a project directory holding platformer_level_3d.json)"]}
    try:
        spec = load_spec(path)
    except (OSError, ValueError) as e:
        return {"ok": False, "format": FORMAT, "verdict": "fail", "errors": [f"cannot read level spec {path}: {e}"]}
    report = check_level(spec)
    report["spec"] = path
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main(argv):
    if argv and argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    if not argv or argv[0].startswith("-"):
        # An option in the project slot is a usage error, never a path
        # (B-2403, same entry bug class as reach-check --help).
        print(json.dumps({"ok": False, "error": f"reach-check-3d needs a project directory or a level spec file\n{USAGE}"}))
        return 2
    report = run_cli(argv[0], argv[1:])
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
