#!/usr/bin/env python3
"""Manga-style direction kit: declarations and intent flags (B-1808).

Manga direction -- speed lines, impact frames, panel transitions,
onomatopoeia -- is how a game shouts. Two problems follow an agent
that adds it ad hoc:

  1. The engine side needs a contract: what effect, on which frame,
     with which parameters. This module is that contract: an effect
     catalog declared as data, a sequence spec (JSON) that places
     effects on a timeline, validation, and an expanded per-frame
     plan (uzu-manga-direction/1) that a GDScript driver reads to
     drive UZUUI overlays, full-screen flashes and hit-stop.

  2. The check side needs to know the disturbance is INTENTIONAL:
     a white flash every other frame is exactly what visual-check
     (B-1802) calls flicker. Each effect therefore declares its
     disturbance (kind + region), and a sequence compiles to the
     exclude-rectangle file visual-check already accepts (the
     "B-1808 handshake" in visual_check.check_flicker): run the
     check WITH the excludes a sequence produces, and intentional
     effects stop reading as defects -- while anything outside the
     declared regions is still checked.

The engine-side driver (GDScript) is out of this module's scope; the
plan format below is the contract it will implement:

  {"format": "uzu-manga-direction/1", "fps": N,
   "frames": [{"frame": n, "effects": [
       {"effect": id, "phase": 0..1, "params": {...resolved...}}]}],
   "hitstop_frames": [n, ...]}

Usage:
  python3 ai_loop/manga_direction.py list
  python3 ai_loop/manga_direction.py validate <sequence.json>
  python3 ai_loop/manga_direction.py plan <sequence.json>
      [--out plan.json] [--exclude-out rects.json]
Standard library only.
"""

import json
import os
import sys

FORMAT = "uzu-manga-direction/1"
SPEC_FORMAT = "uzu-manga-sequence/1"

# Catalog declaration (BACKLOG B-404): no capability needed.
CAPABILITIES = {
    "required_capabilities": [],
    "fallback": "Declarations and plans are data; the engine driver "
                "that renders them is a separate piece of work.",
}


class MangaError(Exception):
    pass


# ------------------------------------------------------------ catalog
# params: name -> (kind, min, max, default); kind in
# ("num", "int", "str", "rect", "color").
# disturbance: {"kind": "flash"|"flicker"|"shake"|"none",
#               "region": "full"|"param:<name>"}
# A "flash"/"flicker" disturbance compiles into visual-check exclude
# rectangles; "shake"/"none" do not disturb cell luminance series in
# a way the flicker check reads, so they declare no rectangle.

EFFECTS = {
    "speed-lines": {
        "name_ja": "集中線",
        "name_en": "speed lines",
        "params": {
            "duration_frames": ("int", 1, 240, 12),
            "density": ("num", 0.0, 1.0, 0.6),
            "color": ("color", None, None, "white"),
            "region": ("rect", None, None, [0.0, 0.0, 1.0, 1.0]),
        },
        "disturbance": {"kind": "flicker", "region": "param:region"},
        "drives": "UZUUI overlay shader (radial line mask)",
    },
    "impact-frame": {
        "name_ja": "インパクトフレーム",
        "name_en": "impact frame (flash + hit-stop)",
        "params": {
            "duration_frames": ("int", 1, 60, 3),
            "color": ("color", None, None, "white"),
            "hitstop_frames": ("int", 0, 30, 4),
        },
        "disturbance": {"kind": "flash", "region": "full"},
        "drives": "full-screen colour overlay + engine time freeze "
                  "for hitstop_frames",
    },
    "panel-transition": {
        "name_ja": "コマ割りトランジション",
        "name_en": "panel (koma-wari) transition",
        "params": {
            "duration_frames": ("int", 1, 240, 24),
            "panels": ("int", 2, 8, 4),
            "direction": ("str", None, None, "left"),
        },
        "disturbance": {"kind": "flicker", "region": "full"},
        "drives": "UZUUI panel masks sliding in sequence",
    },
    "effect-lines": {
        "name_ja": "効果線",
        "name_en": "effect lines (burst / parallel)",
        "params": {
            "duration_frames": ("int", 1, 240, 10),
            "pattern": ("str", None, None, "burst"),
            "strength": ("num", 0.0, 1.0, 0.7),
            "region": ("rect", None, None, [0.0, 0.0, 1.0, 1.0]),
        },
        "disturbance": {"kind": "flicker", "region": "param:region"},
        "drives": "UZUUI overlay shader (line pattern)",
    },
    "onomatopoeia": {
        "name_ja": "オノマトペ",
        "name_en": "onomatopoeia caption",
        "params": {
            "duration_frames": ("int", 1, 240, 18),
            "text": ("str", None, None, "ドン"),
            "position": ("rect", None, None, [0.4, 0.4, 0.2, 0.2]),
            "scale_from": ("num", 0.1, 4.0, 0.5),
            "scale_to": ("num", 0.1, 4.0, 1.2),
        },
        "disturbance": {"kind": "none", "region": "param:position"},
        "drives": "UZUUI label with scale animation (overshoot via "
                  "the UI kit's juice)",
    },
    "screen-shake": {
        "name_ja": "画面シェイク",
        "name_en": "screen shake",
        "params": {
            "duration_frames": ("int", 1, 120, 8),
            "amplitude_px": ("num", 0.0, 64.0, 8.0),
        },
        "disturbance": {"kind": "shake", "region": "full"},
        "drives": "camera offset noise, decaying over the duration",
    },
}

_FULL_RECT = [0.0, 0.0, 1.0, 1.0]


# --------------------------------------------------------- validation

def _check_rect(value, what):
    if (not isinstance(value, (list, tuple)) or len(value) != 4):
        raise MangaError("%s must be [x, y, w, h]" % what)
    x, y, w, h = (float(v) for v in value)
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > 1.0 or y + h > 1.0:
        raise MangaError("%s must lie inside the unit frame: %r"
                         % (what, value))
    return [x, y, w, h]


def resolve_params(effect_id, given):
    """Validate the given params against the catalog and fill in
    defaults. Returns the resolved dict."""
    spec = EFFECTS[effect_id]["params"]
    given = given or {}
    unknown = set(given) - set(spec)
    if unknown:
        raise MangaError("effect %s: unknown params %s (known: %s)"
                         % (effect_id, sorted(unknown), sorted(spec)))
    resolved = {}
    for name, (kind, lo, hi, default) in spec.items():
        value = given.get(name, default)
        if kind == "int":
            value = int(value)
        elif kind == "num":
            value = float(value)
        elif kind == "rect":
            value = _check_rect(value, "%s.%s" % (effect_id, name))
        elif kind == "color":
            if value not in ("white", "black"):
                raise MangaError("%s.color must be white or black"
                                 % effect_id)
        elif kind == "str":
            if not isinstance(value, str) or not value:
                raise MangaError("%s.%s must be a non-empty string"
                                 % (effect_id, name))
        if kind in ("int", "num") and lo is not None \
                and not (lo <= value <= hi):
            raise MangaError("%s.%s = %r outside [%s, %s]"
                             % (effect_id, name, value, lo, hi))
        resolved[name] = value
    return resolved


def validate_sequence(seq):
    """Validate a sequence spec; returns (events, warnings) with
    events carrying resolved params. Raises MangaError on errors."""
    if not isinstance(seq, dict) or seq.get("format") != SPEC_FORMAT:
        raise MangaError("sequence format must be %s" % SPEC_FORMAT)
    events_in = seq.get("events")
    if not isinstance(events_in, list) or not events_in:
        raise MangaError("sequence needs a non-empty events list")
    events, warnings = [], []
    full_screen_until = -1
    for i, ev in enumerate(events_in):
        if not isinstance(ev, dict):
            raise MangaError("event %d must be an object" % i)
        effect_id = ev.get("effect")
        if effect_id not in EFFECTS:
            raise MangaError("event %d: unknown effect %r (known: %s)"
                             % (i, effect_id, ", ".join(EFFECTS)))
        start = ev.get("start_frame")
        if not isinstance(start, int) or start < 0:
            raise MangaError("event %d: start_frame must be an int "
                             ">= 0" % i)
        params = resolve_params(effect_id, ev.get("params"))
        duration = params["duration_frames"]
        disturbance = EFFECTS[effect_id]["disturbance"]
        if disturbance["kind"] in ("flash", "flicker") \
                and _disturbance_region(effect_id, params) == _FULL_RECT:
            if start < full_screen_until:
                warnings.append(
                    "event %d (%s) overlaps another full-screen "
                    "disturbance; stacked full-screen effects usually "
                    "read as a defect, not direction"
                    % (i, effect_id))
            full_screen_until = max(full_screen_until, start + duration)
        events.append({"effect": effect_id, "start_frame": start,
                       "duration_frames": duration, "params": params})
    events.sort(key=lambda e: e["start_frame"])
    return events, warnings


def _disturbance_region(effect_id, params):
    region = EFFECTS[effect_id]["disturbance"]["region"]
    if region == "full":
        return list(_FULL_RECT)
    return list(params[region.split(":", 1)[1]])


# -------------------------------------------------------------- plan

def build_plan(seq):
    """Expand a sequence into the per-frame driver plan plus the
    validation warnings."""
    events, warnings = validate_sequence(seq)
    fps = seq.get("fps", 60)
    frames = {}
    hitstop = []
    for ev in events:
        for f in range(ev["start_frame"],
                       ev["start_frame"] + ev["duration_frames"]):
            phase = ((f - ev["start_frame"] + 1)
                     / ev["duration_frames"])
            frames.setdefault(f, []).append(
                {"effect": ev["effect"], "phase": round(phase, 4),
                 "params": ev["params"]})
        if ev["effect"] == "impact-frame":
            stop = ev["params"]["hitstop_frames"]
            hitstop.extend(range(ev["start_frame"],
                                 ev["start_frame"] + stop))
    plan = {"format": FORMAT, "fps": fps,
            "frames": [{"frame": f, "effects": frames[f]}
                       for f in sorted(frames)],
            "hitstop_frames": sorted(set(hitstop)),
            "warnings": warnings,
            "events": len(events)}
    return plan


def exclude_rects(seq):
    """The visual-check exclude rectangles a sequence declares, in
    visual_check's own format (a list of {"x","y","w","h"} dicts in
    normalized coordinates, as load_excludes validates): every
    flash/flicker disturbance region, deduplicated. This is the
    intent flag: regions NOT listed here are still checked."""
    events, _warnings = validate_sequence(seq)
    rects = []
    for ev in events:
        if EFFECTS[ev["effect"]]["disturbance"]["kind"] \
                in ("flash", "flicker"):
            x, y, w, h = _disturbance_region(ev["effect"],
                                             ev["params"])
            rect = {"x": x, "y": y, "w": w, "h": h}
            if rect not in rects:
                rects.append(rect)
    return rects


def load_sequence(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as e:
        raise MangaError("cannot read sequence %s: %s" % (path, e))


# ---------------------------------------------------------------- CLI

def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(json.dumps({"ok": False, "error": "usage: "
                          "manga_direction.py list | validate <seq> | "
                          "plan <seq> [--out P] [--exclude-out P]"}))
        return 2
    command, rest = argv[0], argv[1:]
    try:
        if command == "list":
            result = {"format": FORMAT, "effects": [
                {"id": eid, "name_ja": e["name_ja"],
                 "name_en": e["name_en"],
                 "params": {k: {"kind": v[0], "min": v[1], "max": v[2],
                                "default": v[3]}
                            for k, v in e["params"].items()},
                 "disturbance": e["disturbance"],
                 "drives": e["drives"]}
                for eid, e in EFFECTS.items()]}
        elif command in ("validate", "plan") and rest:
            seq = load_sequence(rest[0])
            if command == "validate":
                _events, warnings = validate_sequence(seq)
                result = {"format": FORMAT, "valid": True,
                          "warnings": warnings}
            else:
                plan = build_plan(seq)
                result = plan
                out = _flag(rest, "--out")
                if out:
                    with open(out, "w", encoding="utf-8") as fh:
                        json.dump(plan, fh, ensure_ascii=False,
                                  indent=1)
                exclude_out = _flag(rest, "--exclude-out")
                if exclude_out:
                    with open(exclude_out, "w",
                              encoding="utf-8") as fh:
                        json.dump(exclude_rects(seq), fh,
                                  ensure_ascii=False)
        else:
            raise MangaError("usage: list | validate <seq> | "
                             "plan <seq>")
    except MangaError as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 2
    result = dict(result)
    result.setdefault("ok", True)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


def _flag(argv, name):
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return None


if __name__ == "__main__":
    sys.exit(main())
