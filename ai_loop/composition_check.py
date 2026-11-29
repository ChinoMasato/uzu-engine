#!/usr/bin/env python3
"""Camera composition checks on an existing screenshot (BACKLOG B-1809).

The low-cost layer above B-1806's technical camera checks: given one
screenshot that already exists (no re-rendering, no vision model --
standard library only) plus a declared subject (centre + bounding box
in normalized 0..1 coordinates, origin top-left), it judges whether
the *composition* is good and returns per-item 0..1 scores with
pass/warn/fail levels in the uzu-composition-check/1 format:

  (a) thirds     -- distance from the subject centre to the nearest
                    rule-of-thirds intersection / line. Score falls
                    linearly from 1.0 on a target to 0.0 at
                    THIRDS_SCALE (0.20 of the frame).
  (b) occupancy  -- subject bbox area as a share of the frame. Full
                    score inside the OCCUPANCY_IDEAL band (0.02..0.60);
                    linear falloff outside (to 0 at area 0 and at 1.0).
  (c) headroom / lookroom -- the margin above the bbox should sit in
                    the HEADROOM_IDEAL band (0.03..0.35). When the
                    spec declares a look direction, the margin on the
                    side the subject faces must exceed the margin
                    behind it (lookroom); the item score is the mean
                    of the headroom and lookroom sub-scores.
  (d) tilt       -- |roll_deg| from the spec (camera state dump):
                    <=2 deg pass, <=5 deg warn, beyond fail, mapped to
                    a piecewise-linear score so the shared level
                    thresholds reproduce those boundaries. Absent from
                    the spec -> "unknown", excluded from the verdict.
  (e) edge_cut   -- a bbox that overflows the frame is a fail (the
                    subject is cut, or the declaration is wrong); a
                    bbox merely touching an edge (margin <= 0.005) is
                    a warn; otherwise a graded margin score.
  (f) balance    -- left/right luminance mass from the visual-check
                    FrameStats reference grid: score = 1 - imbalance,
                    imbalance = |L - R| / (L + R).
  (g) separation -- 90th-percentile luminance inside the subject
                    bbox vs the ring around it (local surround), from
                    the decoded pixels: score reaches 1.0 at
                    SEPARATION_FULL (60 luminance levels) of
                    difference. A subject whose bright accents do not
                    stand out from what immediately surrounds it is
                    buried in it, whichever side is brighter.

Score levels for the score-based items: >= 0.70 pass, >= 0.40 warn,
below fail. The overall verdict is the worst level among the items
that are not "unknown".
"""

import argparse
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from visual_check import FrameStats, VisualCheckError, _lum, load_png  # noqa: E402

FORMAT = "uzu-composition-check/1"

PASS_SCORE = 0.70
WARN_SCORE = 0.40

# (a) rule of thirds
THIRDS_SCALE = 0.20            # distance at which the score reaches 0

# (b) occupancy
OCCUPANCY_MIN = 0.02           # ideal band for the bbox area share
OCCUPANCY_MAX = 0.60

# (c) headroom
HEADROOM_MIN = 0.03            # ideal band for the top margin
HEADROOM_MAX = 0.35
HEADROOM_HIGH_SCALE = 0.30     # falloff width above the band

# (e) edge cut
EDGE_TOUCH_EPS = 0.005         # margin at/below this counts as touching
EDGE_FULL_MARGIN = 0.10        # margin at which the graded score is 1

# (g) separation
SEPARATION_FULL = 60.0         # luminance levels for a full score
SEPARATION_MAX_SAMPLES = 250000


class CompositionError(Exception):
    """Raised for unreadable or malformed inputs."""


def _level(score):
    if score >= PASS_SCORE:
        return "pass"
    if score >= WARN_SCORE:
        return "warn"
    return "fail"


def _clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


# ------------------------------------------------------------ spec input

def load_spec(path):
    """Read and validate a composition spec JSON file."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            spec = json.load(fh)
    except (OSError, ValueError) as error:
        raise CompositionError("cannot read spec %s: %s" % (path, error))
    if not isinstance(spec, dict):
        raise CompositionError("spec must be a JSON object: %s" % path)
    image = spec.get("image")
    if not image:
        raise CompositionError("spec is missing \"image\"")
    subject = spec.get("subject")
    if not isinstance(subject, dict):
        raise CompositionError("spec is missing \"subject\"")
    bbox = subject.get("bbox")
    if (not isinstance(bbox, (list, tuple)) or len(bbox) != 4):
        raise CompositionError("subject.bbox must be [u, v, w, h]")
    u, v, w, h = (float(x) for x in bbox)
    if w <= 0.0 or h <= 0.0:
        raise CompositionError("subject.bbox w/h must be positive")
    center = subject.get("center")
    if center is None:
        center = [u + w / 2.0, v + h / 2.0]
    if (not isinstance(center, (list, tuple)) or len(center) != 2):
        raise CompositionError("subject.center must be [u, v]")
    look_dir = spec.get("look_dir")
    if look_dir is not None:
        if (not isinstance(look_dir, (list, tuple)) or len(look_dir) != 2):
            raise CompositionError("look_dir must be [du, dv]")
        look_dir = [float(look_dir[0]), float(look_dir[1])]
        if look_dir == [0.0, 0.0]:
            look_dir = None
    roll = spec.get("roll_deg")
    return {
        "image": image,
        "center": [float(center[0]), float(center[1])],
        "bbox": [u, v, w, h],
        "roll_deg": None if roll is None else float(roll),
        "look_dir": look_dir}


# ------------------------------------------------------------ checks

CENTER_TOLERANCE = 0.03  # |u - 0.5| within this reads as deliberate centre


def check_thirds(center):
    """(a) Placement against the classical patterns: the rule of
    thirds, or a deliberate centre composition. A subject centred
    horizontally (|u - 0.5| <= CENTER_TOLERANCE, v in a sane band)
    is a recognised pattern of its own (symmetry shots, most game
    cutscene cameras) and scores on the centre scale; a subject
    that is neither on a thirds line nor centred still scores low.
    Calibration (B-1807 frame validation, 2026-11-30): every cine
    template declares u = 0.5 exactly, and the thirds-only rule
    failed all of them while the other six checks passed."""
    cu, cv = center
    points = [(a, b) for a in (1.0 / 3.0, 2.0 / 3.0)
              for b in (1.0 / 3.0, 2.0 / 3.0)]
    d_point = min(math.hypot(cu - pu, cv - pv) for pu, pv in points)
    nearest_point = min(points,
                        key=lambda p: math.hypot(cu - p[0], cv - p[1]))
    d_line = min(abs(cu - 1.0 / 3.0), abs(cu - 2.0 / 3.0),
                 abs(cv - 1.0 / 3.0), abs(cv - 2.0 / 3.0))
    if d_point <= d_line:
        distance, kind, at = d_point, "point", list(nearest_point)
    else:
        distance, kind = d_line, "line"
        at = [1.0 / 3.0 if abs(cu - 1.0 / 3.0) == d_line else
              2.0 / 3.0 if abs(cu - 2.0 / 3.0) == d_line else cu,
              1.0 / 3.0 if abs(cv - 1.0 / 3.0) == d_line else
              2.0 / 3.0 if abs(cv - 2.0 / 3.0) == d_line else cv]
    score = _clamp(1.0 - distance / THIRDS_SCALE)
    if abs(cu - 0.5) <= CENTER_TOLERANCE and 0.25 <= cv <= 0.75:
        centre_score = 1.0 - abs(cu - 0.5) / CENTER_TOLERANCE * 0.15
        if centre_score > score:
            score, kind, at = centre_score, "center", [0.5, cv]
            distance = abs(cu - 0.5)
    return {"score": round(score, 4), "level": _level(score),
            "distance": round(distance, 4),
            "nearest": {"kind": kind, "at": [round(a, 4) for a in at]}}


def check_occupancy(bbox):
    """(b) Bbox area share against the ideal band."""
    area = bbox[2] * bbox[3]
    if OCCUPANCY_MIN <= area <= OCCUPANCY_MAX:
        score = 1.0
    elif area < OCCUPANCY_MIN:
        score = area / OCCUPANCY_MIN
    else:
        score = 1.0 - (area - OCCUPANCY_MAX) / (1.0 - OCCUPANCY_MAX)
    score = _clamp(score)
    return {"score": round(score, 4), "level": _level(score),
            "area": round(area, 4),
            "ideal_band": [OCCUPANCY_MIN, OCCUPANCY_MAX]}


def check_headroom(bbox, look_dir):
    """(c) Headroom band, plus lookroom when a look direction is set."""
    top = bbox[1]
    if HEADROOM_MIN <= top <= HEADROOM_MAX:
        head_score = 1.0
    elif top < HEADROOM_MIN:
        head_score = _clamp(top / HEADROOM_MIN) if HEADROOM_MIN > 0 else 0.0
    else:
        head_score = _clamp(1.0 - (top - HEADROOM_MAX) / HEADROOM_HIGH_SCALE)
    result = {"headroom": round(top, 4), "head_score": round(head_score, 4),
              "ideal_band": [HEADROOM_MIN, HEADROOM_MAX], "look": None}
    score = head_score
    if look_dir is not None:
        du, dv = look_dir
        margins = {"left": bbox[0], "top": bbox[1],
                   "right": 1.0 - (bbox[0] + bbox[2]),
                   "bottom": 1.0 - (bbox[1] + bbox[3])}
        if abs(du) >= abs(dv):
            front, back = (("right", "left") if du > 0
                           else ("left", "right"))
        else:
            front, back = (("bottom", "top") if dv > 0
                           else ("top", "bottom"))
        look_score = _clamp(0.5 + (margins[front] - margins[back]))
        result["look"] = {"front_side": front,
                          "front_margin": round(margins[front], 4),
                          "back_margin": round(margins[back], 4),
                          "score": round(look_score, 4)}
        score = (head_score + look_score) / 2.0
    result["score"] = round(score, 4)
    result["level"] = _level(score)
    return result


def check_tilt(roll_deg):
    """(d) Camera roll. Piecewise score reproducing <=2 pass /
    <=5 warn / beyond fail under the shared level thresholds."""
    if roll_deg is None:
        return {"score": None, "level": "unknown", "roll_deg": None}
    roll = abs(roll_deg)
    if roll <= 2.0:
        score = 1.0 - 0.15 * roll
    elif roll <= 5.0:
        score = 0.7 - 0.10 * (roll - 2.0)
    else:
        score = max(0.0, 0.4 - 0.08 * (roll - 5.0))
    return {"score": round(score, 4), "level": _level(score),
            "roll_deg": roll_deg}


def check_edge_cut(bbox):
    """(e) Bbox contact with / overflow past the frame edges."""
    margins = {"left": bbox[0], "top": bbox[1],
               "right": 1.0 - (bbox[0] + bbox[2]),
               "bottom": 1.0 - (bbox[1] + bbox[3])}
    min_margin = min(margins.values())
    if min_margin < 0.0:
        score, level = 0.0, "fail"
    elif min_margin <= EDGE_TOUCH_EPS:
        score, level = 0.5, "warn"
    else:
        score = _clamp(0.5 + 0.5 * min_margin / EDGE_FULL_MARGIN)
        level = "pass"
    return {"score": round(score, 4), "level": level,
            "margins": {k: round(v, 4) for k, v in margins.items()},
            "min_margin": round(min_margin, 4)}


def check_balance(stats):
    """(f) Left/right luminance mass balance (FrameStats ref grid)."""
    from visual_check import REF_COLS, REF_ROWS
    grid = stats.ref_grid
    half = REF_COLS // 2
    left = sum(grid[r * REF_COLS + c]
               for r in range(REF_ROWS) for c in range(half))
    right = sum(grid[r * REF_COLS + c]
                for r in range(REF_ROWS) for c in range(half, REF_COLS))
    total = left + right
    imbalance = 0.0 if total <= 0.0 else abs(left - right) / total
    score = _clamp(1.0 - imbalance)
    return {"score": round(score, 4), "level": _level(score),
            "left_mass": round(left, 1), "right_mass": round(right, 1),
            "imbalance": round(imbalance, 4)}


def check_separation(width, height, rgb, bbox):
    """(g) Luminance separation of the subject from its surround.

    Judged on the 90th-percentile luminance inside the bbox vs the
    ring around it (bbox grown by half its size, clipped to the
    frame): figure-ground separation is a local property, and
    accent-type subjects (a lit lantern, lit windows) carry their
    standout in a small bright area that a mean over the bbox -- let
    alone over the whole rest of the frame, moon and sky included --
    dilutes away (measured on the hikari title art: the lantern's
    mean difference was 4.3 levels, its ring p90 difference 39).
    Falls back to the rest of the frame when the ring is empty.
    Mean values are reported alongside for transparency."""
    x0 = max(0, min(width, int(bbox[0] * width)))
    y0 = max(0, min(height, int(bbox[1] * height)))
    x1 = max(0, min(width, int((bbox[0] + bbox[2]) * width)))
    y1 = max(0, min(height, int((bbox[1] + bbox[3]) * height)))
    if x1 <= x0 or y1 <= y0:
        return {"score": None, "level": "unknown",
                "reason": "bbox covers no pixels"}
    gx0 = max(0, int(x0 - (x1 - x0) * 0.25))
    gy0 = max(0, int(y0 - (y1 - y0) * 0.25))
    gx1 = min(width, int(x1 + (x1 - x0) * 0.25))
    gy1 = min(height, int(y1 + (y1 - y0) * 0.25))
    npix = width * height
    stride = max(1, int(round(math.sqrt(npix / SEPARATION_MAX_SAMPLES))))
    inside_vals, ring_vals, rest_vals = [], [], []
    for y in range(0, height, stride):
        base = y * width * 3
        in_row = y0 <= y < y1
        ring_row = gy0 <= y < gy1
        for x in range(0, width, stride):
            i = base + x * 3
            lum = _lum(rgb[i], rgb[i + 1], rgb[i + 2])
            if in_row and x0 <= x < x1:
                inside_vals.append(lum)
            elif ring_row and gx0 <= x < gx1:
                ring_vals.append(lum)
            else:
                rest_vals.append(lum)
    if not inside_vals:
        return {"score": None, "level": "unknown",
                "reason": "bbox covers no sampled pixels"}
    surround = ring_vals if ring_vals else rest_vals
    surround_name = "ring" if ring_vals else "frame"
    if not surround:
        return {"score": None, "level": "unknown",
                "reason": "bbox covers the whole frame"}

    def _p90(vals):
        vals = sorted(vals)
        return vals[min(len(vals) - 1, int(len(vals) * 0.9))]

    def _mean(vals):
        return sum(vals) / len(vals)

    diff = abs(_p90(inside_vals) - _p90(surround))
    score = _clamp(diff / SEPARATION_FULL)
    return {"score": round(score, 4), "level": _level(score),
            "inside_p90": round(_p90(inside_vals), 2),
            "surround_p90": round(_p90(surround), 2),
            "surround": surround_name,
            "inside_mean": round(_mean(inside_vals), 2),
            "surround_mean": round(_mean(surround), 2),
            "diff": round(diff, 2)}


# ------------------------------------------------------------ top level

def check_spec(spec):
    """Run all composition checks for a validated spec dict.
    Returns the uzu-composition-check/1 report dict."""
    image = spec["image"]
    if not os.path.isfile(image):
        raise CompositionError("image not found: %s" % image)
    try:
        width, height, rgb = load_png(image)
    except VisualCheckError as error:
        raise CompositionError(str(error))
    stats = FrameStats(width, height, rgb)
    checks = {
        "thirds": check_thirds(spec["center"]),
        "occupancy": check_occupancy(spec["bbox"]),
        "headroom": check_headroom(spec["bbox"], spec["look_dir"]),
        "tilt": check_tilt(spec["roll_deg"]),
        "edge_cut": check_edge_cut(spec["bbox"]),
        "balance": check_balance(stats),
        "separation": check_separation(width, height, rgb, spec["bbox"])}
    levels = [c["level"] for c in checks.values() if c["level"] != "unknown"]
    if "fail" in levels:
        verdict = "fail"
    elif "warn" in levels:
        verdict = "warn"
    else:
        verdict = "pass"
    scores = [c["score"] for c in checks.values() if c["score"] is not None]
    mean_score = (round(sum(scores) / len(scores), 4) if scores else None)
    return {
        "format": FORMAT,
        "image": os.path.basename(image),
        "size": [width, height],
        "subject": {"center": spec["center"], "bbox": spec["bbox"]},
        "checks": checks,
        "summary": {"mean_score": mean_score, "verdict_basis": levels},
        "verdict": verdict}


def check_file(spec_path):
    """Load a spec JSON file and run the checks. A relative image
    path is read as given (current directory) first, then relative
    to the spec file's directory."""
    spec = load_spec(spec_path)
    if not os.path.isabs(spec["image"]) and not os.path.isfile(spec["image"]):
        beside = os.path.join(os.path.dirname(os.path.abspath(spec_path)),
                              spec["image"])
        if os.path.isfile(beside):
            spec["image"] = beside
    return check_spec(spec)


def format_summary(report):
    lines = ["composition-check %s -- %dx%d, verdict: %s"
             % (report["image"], report["size"][0], report["size"][1],
                report["verdict"].upper()),
             "  mean score: %s" % report["summary"]["mean_score"]]
    for name, check in report["checks"].items():
        lines.append("  %-10s score %s (%s)"
                     % (name, check["score"], check["level"]))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="composition_check.py",
        description="Camera composition checks on an existing "
                    "screenshot (B-1809): rule of thirds, occupancy, "
                    "headroom/lookroom, tilt, edge cuts, left/right "
                    "balance, subject/background luminance separation.")
    parser.add_argument("spec", help="composition spec JSON "
                                     "({image, subject{...}, ...})")
    parser.add_argument("--json", action="store_true",
                        help="print the full report as JSON")
    parser.add_argument("--out", help="also write the report JSON here")
    args = parser.parse_args(argv)
    try:
        report = check_file(args.spec)
    except (CompositionError, OSError, KeyError, IndexError,
            ValueError) as error:
        print("composition-check: %s" % error, file=sys.stderr)
        return 2
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_summary(report))
    return 0 if report["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
