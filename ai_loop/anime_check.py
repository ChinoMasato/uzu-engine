"""Retro-anime look check (BACKLOG B-1905): is the cel/paint
split actually holding on screen?

Reads existing screenshots plus a state dump -- no extra
rendering, no vision model, the B-1809 low-cost design -- and
scores the five properties the B-1901/B-1902 presets promise:

  (a) shading_quantization -- the cel region's shading sits in
      about three bands (few distinct colours, luminance
      concentrated in a few bins), not a smooth gradient;
  (b) cel_shadow -- from the state dump: cel nodes cast no
      computed shadow (the blob grounds them instead);
  (c) stepped_motion -- from the state dump: the measured
      update rate matches the declared fps stage (B-1902);
  (d) paint_fixed -- across frames with a moved camera, the
      paint region's luminance distribution stays put (fixed,
      baked lighting), instead of tracking the light;
  (e) wobble -- from the state dump: the wobble phase advances
      only on frames where something moved, one step at a time
      (the redraw-on-move rule, B-1902).

Input is a spec JSON:
  {"frames": ["shot1.png", ...],
   "cel_region": [x, y, w, h],        normalized, optional
   "paint_region": [x, y, w, h],      normalized, optional
   "camera_moved": true,              optional
   "state": {"cel_cast_shadow": false,
             "stepped": {"measured_fps": 24.0, "declared_fps": 24},
             "wobble": {"phase": [...], "moved": [true, ...]}}}

Checks whose inputs are absent report "not_run" and do not drag
the verdict. Output is the uzu-anime-check/1 report: per-item
score + level and an overall pass/warn/fail verdict. The check
also runs inside game_diagnose when a project carries an
anime_check_spec.json. Standard library only; PNG decoding is
reused from visual_check.
"""

import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from visual_check import load_png, VisualCheckError  # noqa: E402

FORMAT = "uzu-anime-check/1"


class AnimeCheckError(ValueError):
    """Raised for an unreadable or malformed spec."""


def _level(score, pass_at, warn_at):
    if score >= pass_at:
        return "pass"
    if score >= warn_at:
        return "warn"
    return "fail"


def _item(score, pass_at, warn_at, detail):
    return {"score": round(score, 4),
            "level": _level(score, pass_at, warn_at),
            "detail": detail}


def _not_run(detail):
    return {"score": None, "level": "not_run", "detail": detail}


def load_spec(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            spec = json.load(fh)
    except (OSError, ValueError) as error:
        raise AnimeCheckError("cannot read spec %s: %s" % (path, error))
    if not isinstance(spec, dict):
        raise AnimeCheckError("spec must be a JSON object: %s" % path)
    frames = spec.get("frames")
    if not isinstance(frames, list) or not frames:
        raise AnimeCheckError("spec needs a non-empty 'frames' list")
    for key in ("cel_region", "paint_region"):
        region = spec.get(key)
        if region is not None:
            if not (isinstance(region, list) and len(region) == 4):
                raise AnimeCheckError("%s must be [x, y, w, h]" % key)
    return spec


def _region_pixels(rgb, width, height, region):
    x0 = int(region[0] * width)
    y0 = int(region[1] * height)
    x1 = int((region[0] + region[2]) * width)
    y1 = int((region[1] + region[3]) * height)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(width, x1), min(height, y1)
    out = []
    for y in range(y0, y1):
        for x in range(x0, x1):
            i = (y * width + x) * 3
            out.append((rgb[i], rgb[i + 1], rgb[i + 2]))
    return out


def _lum(pixel):
    return 0.2126 * pixel[0] + 0.7152 * pixel[1] + 0.0722 * pixel[2]


def check_shading(pixels):
    """(a) Two concentration signals over the cel region: the
    distinct-colour ratio (sampled) and the share of pixels in
    the three fullest luminance bins (of 16). A toon cel
    concentrates both; a smooth gradient spreads both."""
    if not pixels:
        return _not_run("empty cel region")
    sampled = pixels[::2]
    unique_ratio = len(set(sampled)) / len(sampled)
    bins = [0] * 16
    for pixel in sampled:
        bins[min(15, int(_lum(pixel) // 16))] += 1
    top3 = sum(sorted(bins, reverse=True)[:3]) / len(sampled)
    # Calibrated on the B-1901 sample: toon crop unique ~0.003 /
    # top3 ~0.97; a smooth lambert crop unique ~0.014 / top3 lower.
    colour_score = max(0.0, min(1.0, (0.02 - unique_ratio) / 0.017))
    bin_score = max(0.0, min(1.0, (top3 - 0.45) / 0.5))
    score = 0.5 * colour_score + 0.5 * bin_score
    return _item(score, 0.6, 0.35,
                 "unique colour ratio %.4f, top-3 luminance bin "
                 "share %.3f over %d sampled pixels"
                 % (unique_ratio, top3, len(sampled)))


def check_cel_shadow(state):
    if "cel_cast_shadow" not in state:
        return _not_run("state dump carries no cel_cast_shadow")
    if state["cel_cast_shadow"]:
        return _item(0.0, 0.6, 0.35,
                     "cel nodes cast a computed shadow; the preset "
                     "grounds them with a blob instead")
    return _item(1.0, 0.6, 0.35, "cel nodes cast no computed shadow")


def check_stepped(state):
    stepped = state.get("stepped")
    if not isinstance(stepped, dict) \
            or "measured_fps" not in stepped \
            or "declared_fps" not in stepped:
        return _not_run("state dump carries no stepped measurement")
    measured = float(stepped["measured_fps"])
    declared = float(stepped["declared_fps"])
    if declared <= 0:
        return _not_run("declared fps stage is not positive")
    ratio = measured / declared
    score = max(0.0, 1.0 - abs(ratio - 1.0) / 0.5)
    return _item(score, 0.7, 0.4,
                 "measured %.1f fps against the declared %.1f fps "
                 "stage" % (measured, declared))


def check_paint_fixed(frames_pixels):
    """(d) Luminance-distribution distance of the paint region
    between the first and last frame. Fixed lighting keeps the
    palette; light-tracking shading moves it."""
    if len(frames_pixels) < 2:
        return _not_run("needs at least two frames")
    def histogram(pixels):
        bins = [0] * 16
        for pixel in pixels[::2]:
            bins[min(15, int(_lum(pixel) // 16))] += 1
        total = max(1, sum(bins))
        return [b / total for b in bins]
    first = histogram(frames_pixels[0])
    last = histogram(frames_pixels[-1])
    distance = 0.5 * sum(abs(a - b) for a, b in zip(first, last))
    score = max(0.0, 1.0 - distance / 0.35)
    return _item(score, 0.7, 0.4,
                 "paint luminance distribution distance %.3f "
                 "between first and last frame" % distance)


def check_wobble(state):
    wobble = state.get("wobble")
    if not isinstance(wobble, dict) \
            or not isinstance(wobble.get("phase"), list) \
            or not isinstance(wobble.get("moved"), list):
        return _not_run("state dump carries no wobble series")
    phase = [float(v) for v in wobble["phase"]]
    moved = [bool(v) for v in wobble["moved"]]
    if len(phase) != len(moved) or len(phase) < 2:
        return _not_run("wobble series are empty or mismatched")
    violations = 0
    big_steps = 0
    for i in range(1, len(phase)):
        delta = phase[i] - phase[i - 1]
        if delta > 0 and not moved[i]:
            violations += 1
        if delta > 1.5 or delta < 0:
            big_steps += 1
    bad = violations + big_steps
    score = 1.0 if bad == 0 else max(0.0, 1.0 - bad / max(1, len(phase) - 1))
    return _item(score, 0.99, 0.6,
                 "%d phase advances without movement, %d steps "
                 "larger than one over %d frames"
                 % (violations, big_steps, len(phase)))


def check_spec(spec):
    frames = spec["frames"]
    for frame in frames:
        if not os.path.isfile(frame):
            raise AnimeCheckError("frame not found: %s" % frame)
    try:
        width, height, rgb = load_png(frames[-1])
    except VisualCheckError as error:
        raise AnimeCheckError(str(error))
    state = spec.get("state") or {}
    checks = {}
    if spec.get("cel_region"):
        pixels = _region_pixels(rgb, width, height, spec["cel_region"])
        checks["shading_quantization"] = check_shading(pixels)
    else:
        checks["shading_quantization"] = _not_run("no cel_region declared")
    checks["cel_shadow"] = check_cel_shadow(state)
    checks["stepped_motion"] = check_stepped(state)
    if spec.get("paint_region") and spec.get("camera_moved") \
            and len(frames) >= 2:
        paint_frames = []
        for frame in frames:
            try:
                w2, h2, rgb2 = load_png(frame)
            except VisualCheckError as error:
                raise AnimeCheckError(str(error))
            paint_frames.append(
                _region_pixels(rgb2, w2, h2, spec["paint_region"]))
        checks["paint_fixed"] = check_paint_fixed(paint_frames)
    else:
        checks["paint_fixed"] = _not_run(
            "needs paint_region, camera_moved and 2+ frames")
    checks["wobble"] = check_wobble(state)
    levels = [item["level"] for item in checks.values()]
    measured = [lv for lv in levels if lv != "not_run"]
    if not measured:
        verdict = "warn"
    elif "fail" in measured:
        verdict = "fail"
    elif "warn" in measured:
        verdict = "warn"
    else:
        verdict = "pass"
    scores = [item["score"] for item in checks.values()
              if item["score"] is not None]
    return {"format": FORMAT, "frames": frames,
            "checks": checks, "verdict": verdict,
            "summary": {"mean_score": round(sum(scores) / len(scores), 4)
                        if scores else None,
                        "measured": len(measured),
                        "not_run": len(levels) - len(measured)}}


def check_file(path):
    """Load a spec file and run it; relative frame paths resolve
    against the spec's own directory."""
    spec = load_spec(path)
    base = os.path.dirname(os.path.abspath(path))
    spec["frames"] = [f if os.path.isabs(f) else os.path.join(base, f)
                      for f in spec["frames"]]
    return check_spec(spec)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(json.dumps({"ok": False,
                          "error": "usage: anime_check.py <spec.json>"}))
        return 1
    try:
        spec = load_spec(argv[0])
        base = os.path.dirname(os.path.abspath(argv[0]))
        spec["frames"] = [f if os.path.isabs(f) else os.path.join(base, f)
                          for f in spec["frames"]]
        report = check_spec(spec)
    except AnimeCheckError as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 1
    report["ok"] = report["verdict"] != "fail"
    print(json.dumps(report, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
