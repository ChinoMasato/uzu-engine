#!/usr/bin/env python3
"""Reachability check for a 2D platformer level (BACKLOG B-2402): from the
player physics (move speed, jump velocity, gravity) compute the jump
envelope -- maximum jump height and horizontal range at any rise -- then
judge whether every platform and every collectible in a level spec is
reachable from the start platform, platform to platform, by breadth-first
search over the jump graph. A level whose step or gap exceeds the envelope
fails the gate instead of failing the player later.

Level spec (format uzu-platformer-level/1, JSON):

    {"format": "uzu-platformer-level/1",
     "physics": {"move_speed": 240.0, "jump_velocity": -620.0,
                 "gravity": 1200.0},
     "platforms": [{"x": 0, "y": 0, "w": 400}, ...],
     "collectibles": [{"x": 200, "y": -40}, ...],
     "start_platform": 0}

Coordinates are Godot 2D (y grows downward): a platform's "y" is its top
surface, "x"/"w" its horizontal span. jump_velocity follows the Godot
sign (negative = upward). The B-2401 platformer kit writes this spec into
a project as platformer_level.json and runs this check automatically
from its scaffold / verify flow.

Usage: ai_loop/uzu.py reach-check <project-or-spec> [--spec <file>]
       [--out <report.json>]
       (also exposed as the MCP tool "reach_check")
<project-or-spec> is a level spec JSON file, or a project directory
holding platformer_level.json. Prints one JSON line
{"ok": bool, "verdict": "pass"|"fail", ...} (format uzu-reach-check/1);
ok is true only when every platform and collectible is reachable.
Standard library only.
"""

import json
import math
import os
import sys

FORMAT = "uzu-reach-check/1"
SPEC_FORMAT = "uzu-platformer-level/1"
EPS = 1e-9


def jump_envelope(physics):
    """Jump numbers derived from the physics triple (all floats, px units).

    Returns move_speed, jump_speed (positive), gravity, max_height and a
    range_at(rise) function: horizontal distance coverable while the arc
    is at height `rise` above take-off (rise may be negative = landing
    lower). Raises ValueError on a physics triple that cannot jump.
    """
    speed = float(physics.get("move_speed", 0.0))
    jump_velocity = float(physics.get("jump_velocity", 0.0))
    gravity = float(physics.get("gravity", 0.0))
    if gravity <= 0:
        raise ValueError("physics.gravity must be positive")
    if jump_velocity >= 0:
        raise ValueError("physics.jump_velocity must be negative (Godot sign: up is -y)")
    if speed <= 0:
        raise ValueError("physics.move_speed must be positive")
    v = -jump_velocity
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
    """Horizontal gap between two platform spans (0 when they overlap)."""
    return max(0.0, max(a["x"] - (b["x"] + b["w"]), b["x"] - (a["x"] + a["w"])))


def _can_reach(env, src, dst):
    """True when a jump from platform src lands on platform dst."""
    rise = src["y"] - dst["y"]  # positive when dst is higher (y is down)
    if rise > env["max_height"] + EPS:
        return False
    reach = env["range_at"](rise)
    return reach is not None and _gap(src, dst) <= reach + EPS


def _collectible_reachable(env, plat, item):
    """True when the player on platform plat can pass through the item."""
    rise = plat["y"] - item["y"]
    if rise > env["max_height"] + EPS:
        return False
    reach = env["range_at"](rise)
    if reach is None:
        return False
    dx = max(0.0, max(plat["x"] - item["x"], item["x"] - (plat["x"] + plat["w"])))
    return dx <= reach + EPS


def validate_spec(spec):
    """Validate a level spec dict; returns a list of error strings."""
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
            if not isinstance(p, dict) or not all(isinstance(p.get(k), (int, float)) for k in ("x", "y", "w")):
                errors.append(f"spec['platforms'][{i}] must have numeric x / y / w")
            elif p["w"] <= 0:
                errors.append(f"spec['platforms'][{i}]['w'] must be positive")
    collectibles = spec.get("collectibles", [])
    if not isinstance(collectibles, list):
        errors.append("spec['collectibles'] must be a list")
    else:
        for i, c in enumerate(collectibles):
            if not isinstance(c, dict) or not all(isinstance(c.get(k), (int, float)) for k in ("x", "y")):
                errors.append(f"spec['collectibles'][{i}] must have numeric x / y")
    start = spec.get("start_platform", 0)
    if isinstance(platforms, list) and platforms and (not isinstance(start, int) or not 0 <= start < len(platforms)):
        errors.append("spec['start_platform'] must be a valid platform index")
    return errors


def check_level(spec):
    """Run the reachability gate over a level spec dict.

    Returns the uzu-reach-check/1 report: per-platform and per-collectible
    reachability, the derived jump envelope numbers, and verdict pass only
    when everything is reachable from the start platform.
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
            "jump_velocity": -env["jump_speed"],
            "gravity": env["gravity"],
            "max_jump_height": round(env["max_height"], 3),
            "max_jump_range_flat": round(env["range_flat"], 3),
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
    """A spec file wins; a directory means <dir>/platformer_level.json."""
    if spec_arg:
        return spec_arg
    if os.path.isdir(project_or_spec):
        return os.path.join(project_or_spec, "platformer_level.json")
    return project_or_spec


USAGE = ("usage: reach-check <project-or-spec> [--spec FILE] [--out PATH]\n"
         "  <project-or-spec> is a level spec JSON (uzu-platformer-level/1) or a\n"
         "  project directory holding platformer_level.json.")


def run_cli(project, args):
    """uzu.py reach-check entry: project slot is a spec file or a project
    directory; --spec overrides, --out also writes the report. Unknown
    options are an error, never silently ignored (B-2403)."""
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
                "errors": [f"level spec not found: {path} (expected a uzu-platformer-level/1 JSON, "
                           "or a project directory holding platformer_level.json)"]}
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
        # (B-2403, same entry bug class as platformer-kit --help).
        print(json.dumps({"ok": False, "error": f"reach-check needs a project directory or a level spec file\n{USAGE}"}))
        return 2
    report = run_cli(argv[0], argv[1:])
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
