#!/usr/bin/env python3
"""Perceptual visual quality checks on rendered frames (BACKLOG B-1802).

Reads PNG frames directly (standard library only -- no engine, no
numpy, no PIL: the PNG decoder below is a small zlib-based reader for
the common non-interlaced 8/16-bit colour types) and returns numeric
findings in the uzu-visual-check/1 format, so an AI agent can judge
screenshot sequences without looking at them:

  (a) flicker   -- the frame is split into a 16x9 grid and each cell's
                   mean-luminance time series is checked for rapid
                   back-and-forth oscillation. Slow brightness drift
                   (day/night fades, gradual lighting changes) must NOT
                   be flagged, so each series is detrended with a
                   centred moving average first: the check runs on the
                   residual (series minus trend) and requires both a
                   large residual amplitude and repeated sign reversals
                   of the residual's slope. A monotone drift leaves a
                   near-zero residual, and a single scene cut leaves at
                   most a couple of reversals, so neither is flagged.
                   Cells can be excluded with --exclude rectangles
                   (normalized coordinates) -- the interface B-1808's
                   manga-direction kit uses to declare intentional
                   flashing regions (impact frames, speed lines).
  (b) reference -- perceptual difference against a reference image:
                   a 32x18 luminance-grid distance plus a 4x4x4 colour
                   histogram intersection, combined into a 0..1
                   similarity (identical image = 1.0). Grid cells whose
                   luminance differs strongly are reported as suspected
                   missing elements (a UI element or prop that failed
                   to render lands here).
  (c) density   -- information density / contrast of the first frame:
                   edge density (share of adjacent grid-cell pairs with
                   a strong luminance step) plus the luminance p5..p95
                   spread and standard deviation. A frame that is both
                   edge-free and narrow in luminance is "too flat"; a
                   frame whose grid is almost all edges is "too noisy".

Frames are given as a directory (PNG files in name order) or as an
explicit file list. The reference comparison and the density check use
the first frame; the flicker check uses the whole sequence and needs
at least FLICKER_MIN_FRAMES frames to say anything.
"""

import argparse
import json
import math
import os
import struct
import sys
import zlib

FORMAT = "uzu-visual-check/1"

# Flicker (a)
FLICKER_COLS = 16
FLICKER_ROWS = 9
FLICKER_MIN_FRAMES = 4
TREND_HALF_WINDOW = 2          # centred moving average over +-2 frames
FLICKER_AMP_WARN = 8.0         # residual peak amplitude, 0..255 luminance
FLICKER_AMP_FAIL = 20.0
FLICKER_MIN_REVERSALS = 3      # slope sign reversals in the residual

# Reference difference (b)
REF_COLS = 32
REF_ROWS = 18
SIM_WARN = 0.90                # similarity below this -> warn
SIM_FAIL = 0.70                # similarity below this -> fail
MISSING_CELL_DIFF = 40.0       # per-cell luminance diff = suspected missing

# Density / contrast (c)
EDGE_DIFF = 25.0               # adjacent-cell luminance step = an edge
EDGE_FLAT_MAX = 0.02           # edge density at/below this ...
LUM_SPREAD_FLAT = 10.0         # ... combined with p95-p5 at/below this = flat
EDGE_NOISE_MIN = 0.85          # edge density at/above this = noisy

MAX_FINDINGS = 20              # per category, token efficiency
MAX_MISSING_CELLS = 40


class VisualCheckError(Exception):
    """Raised for unreadable or unsupported inputs."""


# ------------------------------------------------------------ PNG input

_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def load_png(path):
    """Decode a PNG to (width, height, rgb_bytes) with rgb 8-bit per
    channel, alpha dropped. Supports colour types 0/2/3/4/6 at bit
    depth 8, and 16 (high byte taken); non-interlaced only. Anything
    else raises VisualCheckError with a specific reason."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise VisualCheckError("not a PNG file: %s" % path)
    pos = 8
    ihdr = None
    palette = None
    idat = bytearray()
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        ctype = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", chunk)
        elif ctype == b"PLTE":
            palette = [tuple(chunk[i:i + 3]) for i in range(0, len(chunk), 3)]
        elif ctype == b"IDAT":
            idat.extend(chunk)
        elif ctype == b"IEND":
            break
    if ihdr is None:
        raise VisualCheckError("PNG without IHDR: %s" % path)
    width, height, depth, color, _comp, _filt, interlace = ihdr
    if interlace != 0:
        raise VisualCheckError(
            "interlaced PNG not supported: %s" % path)
    if color not in _CHANNELS:
        raise VisualCheckError(
            "unsupported PNG colour type %d: %s" % (color, path))
    if depth not in (8, 16) or (color == 3 and depth != 8):
        raise VisualCheckError(
            "unsupported PNG bit depth %d for colour type %d: %s"
            % (depth, color, path))
    if color == 3 and palette is None:
        raise VisualCheckError("palette PNG without PLTE: %s" % path)
    channels = _CHANNELS[color]
    sample_bytes = depth // 8
    bpp = channels * sample_bytes       # bytes per pixel, for unfiltering
    stride = width * bpp
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error as e:
        raise VisualCheckError("corrupt IDAT in %s: %s" % (path, e))
    expected = (stride + 1) * height
    if len(raw) < expected:
        raise VisualCheckError(
            "truncated PNG data in %s (%d < %d bytes)"
            % (path, len(raw), expected))
    # Unfilter scanlines.
    pixels = bytearray(width * height * bpp)
    prev = bytearray(stride)
    src = 0
    for y in range(height):
        ftype = raw[src]
        src += 1
        line = bytearray(raw[src:src + stride])
        src += stride
        if ftype == 1:      # Sub
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:    # Up
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:    # Average
            for i in range(stride):
                left = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:    # Paeth
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pred) & 0xFF
        elif ftype != 0:
            raise VisualCheckError(
                "unknown PNG filter %d in %s" % (ftype, path))
        pixels[y * stride:(y + 1) * stride] = line
        prev = line
    # Convert to packed 8-bit RGB.
    rgb = bytearray(width * height * 3)
    if sample_bytes == 1:
        samples = pixels
        step = channels
    else:                   # 16-bit: keep the high byte of each sample
        samples = pixels[0::2]
        step = channels
    if color == 2 and sample_bytes == 1:
        rgb[:] = samples
    elif color == 6:
        for i in range(width * height):
            rgb[i * 3:i * 3 + 3] = samples[i * step:i * step + 3]
    elif color == 0 or color == 4:
        for i in range(width * height):
            g = samples[i * step]
            rgb[i * 3] = rgb[i * 3 + 1] = rgb[i * 3 + 2] = g
    elif color == 3:
        for i in range(width * height):
            idx = samples[i]
            if idx >= len(palette):
                raise VisualCheckError(
                    "palette index %d out of range in %s" % (idx, path))
            rgb[i * 3:i * 3 + 3] = bytes(palette[idx])
    elif color == 2:        # 16-bit RGB
        for i in range(width * height):
            rgb[i * 3:i * 3 + 3] = samples[i * step:i * step + 3]
    return width, height, bytes(rgb)


# ------------------------------------------------------------ frame stats

def _lum(r, g, b):
    return 0.299 * r + 0.587 * g + 0.114 * b


class FrameStats:
    """Grid aggregates for one decoded frame.

    Holds the flicker grid (16x9 mean luminance), the reference grid
    (32x18 mean luminance), the 4x4x4 colour histogram and the pixel
    luminance histogram / moments used by the density check."""

    def __init__(self, width, height, rgb):
        self.width = width
        self.height = height
        fcols, frows = FLICKER_COLS, FLICKER_ROWS
        rcols, rrows = REF_COLS, REF_ROWS
        self.flicker_grid = [0.0] * (fcols * frows)
        self.ref_grid = [0.0] * (rcols * rrows)
        fcount = [0] * (fcols * frows)
        rcount = [0] * (rcols * rrows)
        self.color_hist = [0.0] * 64
        self.lum_hist = [0] * 256
        lum_sum = 0.0
        lum_sq = 0.0
        npix = width * height
        for y in range(height):
            frow = (y * frows) // height
            rrow = (y * rrows) // height
            base = y * width * 3
            for x in range(width):
                i = base + x * 3
                r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
                lum = _lum(r, g, b)
                fi = frow * fcols + (x * fcols) // width
                self.flicker_grid[fi] += lum
                fcount[fi] += 1
                ri = rrow * rcols + (x * rcols) // width
                self.ref_grid[ri] += lum
                rcount[ri] += 1
                self.color_hist[((r >> 6) << 4) | ((g >> 6) << 2) | (b >> 6)] += 1
                li = int(lum)
                if li > 255:
                    li = 255
                self.lum_hist[li] += 1
                lum_sum += lum
                lum_sq += lum * lum
        for i in range(len(self.flicker_grid)):
            self.flicker_grid[i] /= max(1, fcount[i])
        for i in range(len(self.ref_grid)):
            self.ref_grid[i] /= max(1, rcount[i])
        self.color_hist = [c / npix for c in self.color_hist]
        self.lum_mean = lum_sum / npix
        var = lum_sq / npix - self.lum_mean * self.lum_mean
        self.lum_std = math.sqrt(var) if var > 0.0 else 0.0

    def lum_percentile(self, pct):
        total = sum(self.lum_hist)
        need = total * pct / 100.0
        acc = 0
        for value, count in enumerate(self.lum_hist):
            acc += count
            if acc >= need:
                return float(value)
        return 255.0


# ------------------------------------------------------------ checks

def _cell_excluded(cx, cy, cols, rows, excludes):
    """True when the cell centre falls inside any exclude rectangle
    (normalized 0..1 coordinates: {"x","y","w","h"})."""
    if not excludes:
        return False
    px = (cx + 0.5) / cols
    py = (cy + 0.5) / rows
    for rect in excludes:
        if (rect["x"] <= px <= rect["x"] + rect["w"]
                and rect["y"] <= py <= rect["y"] + rect["h"]):
            return True
    return False


def check_flicker(stats_list, excludes=None):
    """(a) Rapid back-and-forth oscillation of grid-cell luminance.

    Each cell series is detrended with a centred moving average; the
    residual must both swing widely and reverse direction at least
    FLICKER_MIN_REVERSALS times, where a reversal only counts when
    the residual retraces at least half the peak amplitude from its
    last extreme (hysteresis peak counting). Drift does neither, and
    a one-off scene cut -- whose detrended residual steps once and
    then only wiggles with rendering noise far below the hysteresis
    band -- does not count either (verified on a real boot-to-title
    capture: a naive slope-sign count fired on the cut, the
    hysteresis count does not). Sampling caveat: the check judges
    the sampled stream as given; when frames are sampled sparsely
    relative to the animation, a slow intentional blink (a title
    prompt, a pulsing glow) aliases into apparent rapid oscillation
    and is flagged -- exclude intentional effect regions with the
    exclude rectangles (the B-1808 handshake) in that case.
    Returns (findings, worst_amplitude)."""
    findings = []
    worst = 0.0
    n = len(stats_list)
    if n < FLICKER_MIN_FRAMES:
        return findings, worst
    cols, rows = FLICKER_COLS, FLICKER_ROWS
    for cy in range(rows):
        for cx in range(cols):
            if _cell_excluded(cx, cy, cols, rows, excludes):
                continue
            idx = cy * cols + cx
            series = [s.flicker_grid[idx] for s in stats_list]
            residual = []
            for t in range(n):
                lo = max(0, t - TREND_HALF_WINDOW)
                hi = min(n, t + TREND_HALF_WINDOW + 1)
                trend = sum(series[lo:hi]) / (hi - lo)
                residual.append(series[t] - trend)
            amp = max(abs(v) for v in residual)
            band = 0.5 * amp
            reversals = 0
            extreme = residual[0]
            direction = 0
            for v in residual[1:]:
                if direction == 0:
                    if v > extreme:
                        extreme, direction = v, 1
                    elif v < extreme:
                        extreme, direction = v, -1
                elif direction == 1:
                    if v > extreme:
                        extreme = v
                    elif extreme - v >= band:
                        reversals += 1
                        extreme, direction = v, -1
                else:
                    if v < extreme:
                        extreme = v
                    elif v - extreme >= band:
                        reversals += 1
                        extreme, direction = v, 1
            if reversals >= FLICKER_MIN_REVERSALS and amp >= FLICKER_AMP_WARN:
                worst = max(worst, amp)
                if len(findings) < MAX_FINDINGS:
                    findings.append({
                        "cell": [cx, cy],
                        "amplitude": round(amp, 2),
                        "reversals": reversals,
                        "level": "fail" if amp >= FLICKER_AMP_FAIL else "warn"})
    findings.sort(key=lambda f: -f["amplitude"])
    return findings, worst


def check_reference(stats, ref_stats):
    """(b) Perceptual difference against a reference frame.
    Returns (report_dict, similarity)."""
    cells = REF_COLS * REF_ROWS
    diff_sum = 0.0
    missing = []
    for i in range(cells):
        diff = abs(stats.ref_grid[i] - ref_stats.ref_grid[i])
        diff_sum += diff
        if diff > MISSING_CELL_DIFF and len(missing) < MAX_MISSING_CELLS:
            missing.append({"cell": [i % REF_COLS, i // REF_COLS],
                            "diff": round(diff, 1)})
    grid_sim = 1.0 - (diff_sum / cells) / 255.0
    hist_sim = sum(min(a, b) for a, b in zip(stats.color_hist,
                                             ref_stats.color_hist))
    similarity = 0.5 * grid_sim + 0.5 * hist_sim
    report = {
        "similarity": round(similarity, 4),
        "grid_similarity": round(grid_sim, 4),
        "color_similarity": round(hist_sim, 4),
        "missing_cells": missing,
        "missing_cell_count": sum(
            1 for i in range(cells)
            if abs(stats.ref_grid[i] - ref_stats.ref_grid[i])
            > MISSING_CELL_DIFF)}
    return report, similarity


def check_density(stats):
    """(c) Information density / contrast of one frame.
    Returns (findings, metrics_dict)."""
    cols, rows = REF_COLS, REF_ROWS
    pairs = 0
    edges = 0
    for cy in range(rows):
        for cx in range(cols):
            v = stats.ref_grid[cy * cols + cx]
            if cx + 1 < cols:
                pairs += 1
                if abs(v - stats.ref_grid[cy * cols + cx + 1]) > EDGE_DIFF:
                    edges += 1
            if cy + 1 < rows:
                pairs += 1
                if abs(v - stats.ref_grid[(cy + 1) * cols + cx]) > EDGE_DIFF:
                    edges += 1
    edge_density = edges / pairs if pairs else 0.0
    p5 = stats.lum_percentile(5)
    p95 = stats.lum_percentile(95)
    spread = p95 - p5
    findings = []
    if edge_density <= EDGE_FLAT_MAX and spread <= LUM_SPREAD_FLAT:
        findings.append({
            "kind": "too_flat",
            "edge_density": round(edge_density, 4),
            "lum_spread": round(spread, 1)})
    elif edge_density >= EDGE_NOISE_MIN:
        findings.append({
            "kind": "too_noisy",
            "edge_density": round(edge_density, 4),
            "lum_spread": round(spread, 1)})
    metrics = {"edge_density": round(edge_density, 4),
               "lum_p5": round(p5, 1), "lum_p95": round(p95, 1),
               "lum_spread": round(spread, 1),
               "lum_std": round(stats.lum_std, 2),
               "lum_mean": round(stats.lum_mean, 2)}
    return findings, metrics


# ------------------------------------------------------------ report

def check_frames(paths, reference=None, excludes=None):
    """Run all checks over a frame sequence. Returns the
    uzu-visual-check/1 report dict."""
    if not paths:
        raise VisualCheckError("no input frames")
    stats_list = []
    for path in paths:
        w, h, rgb = load_png(path)
        stats_list.append(FrameStats(w, h, rgb))
    first = stats_list[0]

    flicker_findings, flicker_amp = check_flicker(stats_list, excludes)
    density_findings, density = check_density(first)

    ref_report = None
    similarity = None
    if reference is not None:
        w, h, rgb = load_png(reference)
        ref_report, similarity = check_reference(
            first, FrameStats(w, h, rgb))

    fail = (any(f["level"] == "fail" for f in flicker_findings)
            or (similarity is not None and similarity < SIM_FAIL))
    warn = (bool(flicker_findings) or bool(density_findings)
            or (similarity is not None and similarity < SIM_WARN)
            or (ref_report is not None
                and ref_report["missing_cell_count"] > 0))
    verdict = "fail" if fail else ("warn" if warn else "pass")

    return {
        "format": FORMAT,
        "frames": len(paths),
        "files": [os.path.basename(p) for p in paths],
        "size": [first.width, first.height],
        "findings": {
            "flicker": flicker_findings,
            "reference": ref_report,
            "density": density_findings},
        "summary": {
            "flicker_cells": len(flicker_findings),
            "max_flicker_amplitude": round(flicker_amp, 2),
            "similarity": None if similarity is None
            else round(similarity, 4),
            "missing_cells": 0 if ref_report is None
            else ref_report["missing_cell_count"],
            "edge_density": density["edge_density"],
            "lum_spread": density["lum_spread"],
            "lum_std": density["lum_std"]},
        "density": density,
        "verdict": verdict}


def format_summary(report):
    lines = [
        "visual-check %s -- %d frame(s) %dx%d, verdict: %s"
        % (", ".join(report["files"][:3])
           + ("..." if report["frames"] > 3 else ""),
           report["frames"], report["size"][0], report["size"][1],
           report["verdict"].upper()),
        "  flicker cells: %d (max amplitude %.1f), similarity: %s, "
        "missing cells: %d"
        % (report["summary"]["flicker_cells"],
           report["summary"]["max_flicker_amplitude"],
           report["summary"]["similarity"],
           report["summary"]["missing_cells"]),
        "  edge density: %.3f, luminance spread: %.1f, std: %.1f"
        % (report["summary"]["edge_density"],
           report["summary"]["lum_spread"],
           report["summary"]["lum_std"])]
    for finding in report["findings"]["flicker"]:
        lines.append("  flicker: cell %s amplitude %.1f, %d reversals (%s)"
                     % (finding["cell"], finding["amplitude"],
                        finding["reversals"], finding["level"]))
    for finding in report["findings"]["density"]:
        lines.append("  density: %s (edge density %.3f, spread %.1f)"
                     % (finding["kind"], finding["edge_density"],
                        finding["lum_spread"]))
    return "\n".join(lines)


def resolve_inputs(inputs):
    """Expand CLI inputs: a directory expands to its PNG files in
    name order; files are taken in the order given."""
    paths = []
    for item in inputs:
        if os.path.isdir(item):
            names = sorted(n for n in os.listdir(item)
                           if n.lower().endswith(".png"))
            if not names:
                raise VisualCheckError("no PNG files in %s" % item)
            paths.extend(os.path.join(item, n) for n in names)
        elif os.path.isfile(item):
            paths.append(item)
        else:
            raise VisualCheckError("no such file or directory: %s" % item)
    return paths


def load_excludes(path):
    with open(path, "r", encoding="utf-8") as fh:
        rects = json.load(fh)
    if not isinstance(rects, list):
        raise VisualCheckError("exclude file must be a JSON list: %s" % path)
    for rect in rects:
        for key in ("x", "y", "w", "h"):
            if key not in rect:
                raise VisualCheckError(
                    "exclude rectangle missing %r: %s" % (key, path))
    return rects


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="uzu.py visual-check",
        description="Perceptual visual quality checks on PNG frames "
                    "(B-1802): flicker, reference difference, density.")
    parser.add_argument("inputs", nargs="+",
                        help="frame directory (PNGs in name order) "
                             "or frame PNG files")
    parser.add_argument("--reference",
                        help="reference PNG for the perceptual diff")
    parser.add_argument("--exclude",
                        help="JSON list of normalized rectangles "
                             "{\"x\",\"y\",\"w\",\"h\"} excluded from "
                             "the flicker check (intentional effects)")
    parser.add_argument("--json", action="store_true",
                        help="print the full report as JSON")
    parser.add_argument("--out", help="also write the report JSON here")
    args = parser.parse_args(argv)
    try:
        paths = resolve_inputs(args.inputs)
        excludes = load_excludes(args.exclude) if args.exclude else None
        report = check_frames(paths, reference=args.reference,
                              excludes=excludes)
    except (VisualCheckError, OSError, KeyError, IndexError,
            struct.error, ValueError) as error:
        print("visual-check: %s" % error, file=sys.stderr)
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
