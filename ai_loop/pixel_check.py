"""Pixel-art uniformity check (BACKLOG B-1212): does a rendered
frame keep every source pixel a single, same-sized square?

Reads an existing screenshot -- no extra rendering, the B-1809
low-cost design. The spec JSON declares the screenshot, the
game-area crop inside it (letterbox bars excluded) and the
base resolution the game renders at:

  {"image": "shot.png", "crop": [16, 9, 640, 360],
   "base": [160, 90]}

Checks:
  (a) integer_scale -- the crop is an exact integer multiple
      of the base resolution (a fractional scale is what makes
      pixels uneven: 2px-wide and 1px-wide neighbours);
  (b) block_uniformity -- with k = the integer scale, every
      k x k block of the crop is a single colour. Any filtering
      blur or fractional resampling mixes colours inside a
      block; the report counts the mixed blocks and lists the
      first few positions.

Output is the uzu-pixel-check/1 report: per-item scores and a
pass/warn/fail verdict. Standard library only; PNG decoding is
reused from visual_check. B-1217 extends this into the full
pixel QA suite (crisp / lint / shimmer / values).
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from visual_check import load_png, VisualCheckError  # noqa: E402

FORMAT = "uzu-pixel-check/1"


class PixelCheckError(ValueError):
    """Raised for an unreadable or malformed spec."""


def load_spec(path):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            spec = json.load(fh)
    except (OSError, ValueError) as error:
        raise PixelCheckError("cannot read spec %s: %s" % (path, error))
    if not isinstance(spec, dict):
        raise PixelCheckError("spec must be a JSON object: %s" % path)
    if not spec.get("image"):
        raise PixelCheckError("spec needs an 'image' path")
    base = spec.get("base")
    if not (isinstance(base, list) and len(base) == 2
            and all(isinstance(v, int) and v > 0 for v in base)):
        raise PixelCheckError("spec needs 'base': [width, height]")
    crop = spec.get("crop")
    if crop is not None and not (isinstance(crop, list)
                                 and len(crop) == 4):
        raise PixelCheckError("'crop' must be [x, y, w, h]")
    return spec


def check_spec(spec):
    image = spec["image"]
    if not os.path.isfile(image):
        raise PixelCheckError("image not found: %s" % image)
    try:
        width, height, rgb = load_png(image)
    except VisualCheckError as error:
        raise PixelCheckError(str(error))
    crop = spec.get("crop") or [0, 0, width, height]
    cx, cy, cw, ch = (int(v) for v in crop)
    if cx < 0 or cy < 0 or cx + cw > width or cy + ch > height:
        raise PixelCheckError("crop %s leaves the image %sx%s"
                              % (crop, width, height))
    base_w, base_h = (int(v) for v in spec["base"])
    checks = {}
    integer = cw % base_w == 0 and ch % base_h == 0 \
        and cw // base_w == ch // base_h and cw // base_w >= 1
    if integer:
        k = cw // base_w
        checks["integer_scale"] = {
            "score": 1.0, "level": "pass",
            "detail": "crop %sx%s is exactly %dx the base %sx%s"
                      % (cw, ch, k, base_w, base_h)}
    else:
        k = None
        checks["integer_scale"] = {
            "score": 0.0, "level": "fail",
            "detail": "crop %sx%s is not an integer multiple of "
                      "the base %sx%s (fractional scaling makes "
                      "uneven pixels)" % (cw, ch, base_w, base_h)}
    if k is None:
        checks["block_uniformity"] = {
            "score": None, "level": "not_run",
            "detail": "no integer scale to measure blocks at"}
    else:
        mixed = []
        total = 0
        for by in range(base_h):
            for bx in range(base_w):
                total += 1
                first = None
                bad = False
                for dy in range(k):
                    for dx in range(k):
                        i = ((cy + by * k + dy) * width
                             + (cx + bx * k + dx)) * 3
                        px = (rgb[i], rgb[i + 1], rgb[i + 2])
                        if first is None:
                            first = px
                        elif px != first:
                            bad = True
                            break
                    if bad:
                        break
                if bad:
                    mixed.append([bx, by])
        share = 1.0 - len(mixed) / max(1, total)
        level = "pass" if share >= 0.999 else \
            "warn" if share >= 0.98 else "fail"
        checks["block_uniformity"] = {
            "score": round(share, 4), "level": level,
            "detail": "%d of %d source blocks are mixed "
                      "(filtering blur or resampling); first at %s"
                      % (len(mixed), total, mixed[:5])}
    levels = [c["level"] for c in checks.values()
              if c["level"] != "not_run"]
    verdict = "fail" if "fail" in levels else \
        "warn" if "warn" in levels else "pass"
    return {"format": FORMAT, "image": image, "checks": checks,
            "verdict": verdict,
            "summary": {"scale": k, "crop": [cx, cy, cw, ch],
                        "base": [base_w, base_h]}}


def check_file(path):
    spec = load_spec(path)
    base = os.path.dirname(os.path.abspath(path))
    if not os.path.isabs(spec["image"]):
        spec["image"] = os.path.join(base, spec["image"])
    return check_spec(spec)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(json.dumps({"ok": False,
                          "error": "usage: pixel_check.py <spec.json>"}))
        return 1
    try:
        report = check_file(argv[0])
    except PixelCheckError as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 1
    report["ok"] = report["verdict"] != "fail"
    print(json.dumps(report, indent=1))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
