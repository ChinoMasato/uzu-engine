#!/usr/bin/env python3
"""Perceptual-leaning checks for a set of game audio files (B-1803).

B-1111 (audio_check.py) measures one waveform mechanically: peaks,
clipping, silence runs. This layer sits above it and judges the *set*
the way a listener's ear would trip over it, still using numbers only
(standard library only -- no numpy on the CI runner):

  (a) loudness balance -- every file gets full RMS / peak dBFS plus an
      event RMS (50 ms windows within EVENT_GATE_DB of the loudest
      window, energy-averaged); balance is judged on the event RMS,
      because the full-length RMS of a sparse one-shot (a few footsteps
      in a mostly silent file) measures its silences, not how loud the
      event itself sounds. A file that sits more than
      +/-BALANCE_WARN_DB away from its reference median (the category
      median when the category has at least MIN_CATEGORY_FOR_MEDIAN
      files, else the overall median) will sound obviously louder or
      quieter than its neighbours in game;
  (b) loop seam -- for files marked as loops, the sample step across
      the wrap point (judged against the file's own median step, so a
      bright high-frequency loop is not flagged for its natural step
      size) plus the RMS ratio of the 50 ms windows either side of the
      seam: a mismatch is heard as a click or a pulse (a 5 ms window
      was tried first and only measured the instantaneous attack /
      decay asymmetry at the wrap, not an energy discontinuity);
  (c) masking suspicion -- files declared to play together (manifest
      "together" groups) are compared by 8-band energy shares from a
      self-implemented radix-2 FFT (2048-point Hann windows). Two
      files whose energy lives in the same bands at close overall
      levels compete for the same perceptual space and mask each
      other; distant spectra do not.

WAV input is PCM 16-bit (primary) or 8-bit via the wave module;
anything else is a clear error. A directory input scans *.wav and
guesses categories from filename prefixes (ambient / bgm / se / sfx /
ui / footstep / voice / ...); a manifest JSON
{"files": [{"path", "category", "loop", "together"}]} overrides all
of that per file. Paths in a manifest resolve relative to the
manifest file. Findings lists are capped (token efficiency).
"""

import argparse
import json
import math
import os
import sys
import wave
from array import array

FORMAT = "uzu-audio-percept/1"

# (a) loudness balance
BALANCE_WARN_DB = 6.0        # deviation from the reference median
BALANCE_FAIL_DB = 12.0       # deviation that is unmistakably wrong
MIN_CATEGORY_FOR_MEDIAN = 3  # category needs this many files for its own median

# (b) loop seam
SEAM_WINDOW_MS = 50.0        # RMS windows either side of the wrap point
EVENT_WINDOW_MS = 50.0       # loudness judged on event-level windows
EVENT_GATE_DB = 24.0         # windows within this of the loudest count
SEAM_STEP_RATIO = 6.0        # wrap step vs the file's own median step
SEAM_STEP_FLOOR = 0.02       # ...but ignore steps below this (inaudible)
SEAM_RMS_WARN_DB = 10.0      # head/tail window RMS mismatch
SEAM_STEP_FAIL = 0.5         # absolute wrap step that always clicks
SEAM_RMS_FAIL_DB = 20.0

# (c) masking
BAND_COUNT = 8
BAND_LOW_HZ = 50.0
FFT_SIZE = 2048
FFT_MAX_WINDOWS = 8
MASK_OVERLAP_MIN = 0.5       # histogram intersection of band shares
MASK_CLOSE_DB = 10.0         # pair levels must be this close to compete
MASK_BAND_SHARE_MIN = 0.05   # a band counts as shared above this share

MAX_FINDINGS = 20            # per category, token efficiency

CATEGORY_PREFIXES = (
    "ambient", "ambience", "bgm", "music", "se", "sfx", "ui",
    "footstep", "voice", "vo", "loop", "env", "battle", "jingle",
)


class AudioPerceptError(Exception):
    pass


def _db(value):
    return 20.0 * math.log10(value) if value > 0.0 else -120.0


def _median(values):
    ordered = sorted(values)
    n = len(ordered)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return ordered[mid]
    return 0.5 * (ordered[mid - 1] + ordered[mid])


# ---------------------------------------------------------------- WAV

def read_wav(path):
    """Return {rate, channels, frames, mono, rms, peak} for a PCM WAV.

    mono is a float array of per-frame channel averages in [-1, 1);
    rms / peak are over every sample of every channel. Only 8-bit and
    16-bit PCM are supported (the formats the pipeline produces)."""
    try:
        handle = wave.open(path, "rb")
    except (OSError, EOFError, wave.Error) as error:
        raise AudioPerceptError("cannot read %s: %s" % (path, error)) from error
    with handle:
        if handle.getcomptype() != "NONE":
            raise AudioPerceptError(
                "%s: compressed WAV (%s) is not supported"
                % (path, handle.getcomptype()))
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        frames = handle.getnframes()
        raw = handle.readframes(frames)
    if width == 2:
        ints = array("h")
        ints.frombytes(raw)
        if sys.byteorder == "big":
            ints.byteswap()
        samples = [v / 32768.0 for v in ints]
    elif width == 1:  # 8-bit PCM is unsigned.
        samples = [(b - 128) / 128.0 for b in raw]
    else:
        raise AudioPerceptError(
            "%s: %d-bit samples are not supported (only 8/16-bit PCM)"
            % (path, width * 8))
    if frames == 0 or not samples:
        raise AudioPerceptError("%s: empty WAV" % path)
    peak = 0.0
    square_sum = 0.0
    for v in samples:
        av = abs(v)
        if av > peak:
            peak = av
        square_sum += v * v
    rms = math.sqrt(square_sum / len(samples))
    if channels == 1:
        mono = array("f", samples)
    else:
        mono = array("f", (
            sum(samples[i:i + channels]) / channels
            for i in range(0, len(samples), channels)))
    return {"rate": rate, "channels": channels, "frames": frames,
            "mono": mono, "rms": rms, "peak": peak}


# ---------------------------------------------------------------- FFT

def _fft(values):
    """Iterative radix-2 FFT; len(values) must be a power of two."""
    n = len(values)
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            values[i], values[j] = values[j], values[i]
    size = 2
    while size <= n:
        angle = -2.0 * math.pi / size
        w_size = complex(math.cos(angle), math.sin(angle))
        half = size // 2
        for base in range(0, n, size):
            w = 1.0 + 0.0j
            for k in range(base, base + half):
                u = values[k]
                v = values[k + half] * w
                values[k] = u + v
                values[k + half] = u - v
                w *= w_size
        size *= 2
    return values


def band_shares(mono, rate):
    """Energy share per band (BAND_COUNT log-spaced bands from
    BAND_LOW_HZ to Nyquist), averaged over up to FFT_MAX_WINDOWS
    Hann-windowed FFTs spread across the file. Shares sum to ~1."""
    n = len(mono)
    nyquist = rate / 2.0
    ratio = (nyquist / BAND_LOW_HZ) ** (1.0 / BAND_COUNT)
    edges = [BAND_LOW_HZ * ratio ** i for i in range(BAND_COUNT + 1)]
    edges[0] = 0.0
    edges[-1] = nyquist
    totals = [0.0] * BAND_COUNT
    if n == 0:
        return totals
    starts = []
    if n <= FFT_SIZE:
        starts = [0]
    else:
        span = n - FFT_SIZE
        count = min(FFT_MAX_WINDOWS, 1 + span // FFT_SIZE)
        starts = [int(span * i / max(1, count - 1)) if count > 1 else 0
                  for i in range(count)]
    hann = [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (FFT_SIZE - 1))
            for i in range(FFT_SIZE)]
    bin_hz = rate / FFT_SIZE
    for start in starts:
        frame = [complex((mono[start + i] if start + i < n else 0.0)
                         * hann[i], 0.0)
                 for i in range(FFT_SIZE)]
        _fft(frame)
        for k in range(FFT_SIZE // 2):
            freq = k * bin_hz
            band = BAND_COUNT - 1
            for b in range(BAND_COUNT):
                if freq < edges[b + 1]:
                    band = b
                    break
            totals[band] += frame[k].real ** 2 + frame[k].imag ** 2
    total = sum(totals)
    if total <= 0.0:
        return [0.0] * BAND_COUNT
    return [t / total for t in totals]


# ------------------------------------------------------------- checks

def guess_category(filename):
    stem = os.path.splitext(os.path.basename(filename))[0].lower()
    token = stem.replace("-", "_").split("_")[0]
    if token in CATEGORY_PREFIXES:
        return token
    return "other"


def event_rms(mono, rate):
    """Event-level RMS: energy average over the 50 ms windows that sit
    within EVENT_GATE_DB of the loudest window. Continuous material
    selects nearly every window and lands on the full RMS; sparse
    one-shots are judged on the windows where they actually sound.
    Falls back to the full RMS when the gated set is implausibly
    small (<10% of windows in a longer file)."""
    if not mono:
        return 0.0
    win = max(1, int(rate * EVENT_WINDOW_MS / 1000.0))
    energies = []
    for i in range(0, len(mono) - win + 1, win):
        seg = mono[i:i + win]
        energies.append(sum(v * v for v in seg) / len(seg))
    if not energies:
        return math.sqrt(sum(v * v for v in mono) / len(mono))
    gate = max(energies) * 10.0 ** (-EVENT_GATE_DB / 10.0)
    active = [e for e in energies if e >= gate]
    if len(active) < max(1, len(energies) // 10):
        active = energies
    return math.sqrt(sum(active) / len(active))


def check_balance(records):
    """(a) Flag files whose event RMS deviates from the reference."""
    by_category = {}
    for rec in records:
        by_category.setdefault(rec["category"], []).append(rec)
    overall = _median([r["event_rms_db"] for r in records]) if records else 0.0
    findings = []
    for rec in records:
        group = by_category[rec["category"]]
        if len(group) >= MIN_CATEGORY_FOR_MEDIAN:
            reference = _median([r["event_rms_db"] for r in group])
            scope = "category"
        else:
            reference = overall
            scope = "overall"
        rec["reference_db"] = round(reference, 2)
        rec["reference_scope"] = scope
        deviation = rec["event_rms_db"] - reference
        rec["deviation_db"] = round(deviation, 2)
        if abs(deviation) > BALANCE_WARN_DB and len(findings) < MAX_FINDINGS:
            findings.append({
                "file": rec["file"], "category": rec["category"],
                "event_rms_dbfs": rec["event_rms_db"],
                "rms_dbfs": rec["rms_db"], "reference_dbfs": round(reference, 2),
                "reference_scope": scope,
                "deviation_db": round(deviation, 2),
                "level": "fail" if abs(deviation) > BALANCE_FAIL_DB else "warn"})
    return findings


def check_loop_seam(rec):
    """(b) Click risk at the loop wrap point of one record, or None."""
    mono = rec["mono"]
    n = len(mono)
    if n < 8:
        return None
    step = abs(mono[0] - mono[-1])
    steps = sorted(abs(mono[i + 1] - mono[i]) for i in range(n - 1))
    median_step = steps[len(steps) // 2]
    win = max(1, int(rec["rate"] * SEAM_WINDOW_MS / 1000.0))
    head = mono[:win]
    tail = mono[n - win:]
    head_rms = math.sqrt(sum(v * v for v in head) / len(head))
    tail_rms = math.sqrt(sum(v * v for v in tail) / len(tail))
    if head_rms <= 0.0 or tail_rms <= 0.0:
        rms_ratio_db = 120.0 if head_rms != tail_rms else 0.0
    else:
        rms_ratio_db = abs(_db(head_rms) - _db(tail_rms))
    step_bad = step > SEAM_STEP_FLOOR and step > SEAM_STEP_RATIO * median_step
    rms_bad = rms_ratio_db > SEAM_RMS_WARN_DB
    if not (step_bad or rms_bad):
        return None
    level = "fail" if (step > SEAM_STEP_FAIL
                       or rms_ratio_db > SEAM_RMS_FAIL_DB) else "warn"
    return {"file": rec["file"], "seam_step": round(step, 4),
            "median_step": round(median_step, 4),
            "step_ratio": round(step / median_step, 2) if median_step > 0 else None,
            "window_rms_ratio_db": round(rms_ratio_db, 2),
            "level": level}


def check_masking(records):
    """(c) Flag together-group pairs whose spectra compete."""
    groups = {}
    for rec in records:
        if rec.get("together"):
            groups.setdefault(rec["together"], []).append(rec)
    findings = []
    for group_name in sorted(groups):
        members = groups[group_name]
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                a, b = members[i], members[j]
                if abs(a["event_rms_db"] - b["event_rms_db"]) > MASK_CLOSE_DB:
                    continue
                overlap = sum(min(x, y)
                              for x, y in zip(a["bands"], b["bands"]))
                shared = [k for k in range(BAND_COUNT)
                          if a["bands"][k] >= MASK_BAND_SHARE_MIN
                          and b["bands"][k] >= MASK_BAND_SHARE_MIN]
                if overlap >= MASK_OVERLAP_MIN and shared \
                        and len(findings) < MAX_FINDINGS:
                    findings.append({
                        "group": group_name,
                        "files": [a["file"], b["file"]],
                        "overlap": round(overlap, 3),
                        "shared_bands": shared,
                        "level_diff_db": round(abs(a["event_rms_db"] - b["event_rms_db"]), 2),
                        "level": "warn"})
    return findings


# -------------------------------------------------------------- input

def load_inputs(source, loop_all=False):
    """Return entry dicts {path, category, loop, together} from a
    directory of WAVs or a manifest JSON file."""
    if os.path.isdir(source):
        entries = []
        for name in sorted(os.listdir(source)):
            if name.lower().endswith(".wav"):
                entries.append({
                    "path": os.path.join(source, name),
                    "category": guess_category(name),
                    "loop": bool(loop_all), "together": None})
        if not entries:
            raise AudioPerceptError("no .wav files in %s" % source)
        return entries
    if os.path.isfile(source) and source.lower().endswith(".json"):
        try:
            with open(source, encoding="utf-8") as fh:
                manifest = json.load(fh)
        except (OSError, ValueError) as error:
            raise AudioPerceptError(
                "cannot read manifest %s: %s" % (source, error)) from error
        base = os.path.dirname(os.path.abspath(source))
        entries = []
        for item in manifest.get("files", []):
            path = item["path"]
            if not os.path.isabs(path):
                path = os.path.join(base, path)
            entries.append({
                "path": path,
                "category": item.get("category") or guess_category(path),
                "loop": bool(item.get("loop", False)) or bool(loop_all),
                "together": item.get("together")})
        if not entries:
            raise AudioPerceptError("manifest %s lists no files" % source)
        return entries
    raise AudioPerceptError(
        "input must be a directory of WAVs or a manifest JSON: %s" % source)


def check_inputs(entries):
    """Run all checks over entry dicts. Returns the
    uzu-audio-percept/1 report dict."""
    records = []
    for entry in entries:
        data = read_wav(entry["path"])
        records.append({
            "file": os.path.basename(entry["path"]),
            "path": entry["path"],
            "category": entry["category"],
            "loop": entry["loop"],
            "together": entry["together"],
            "rate": data["rate"], "channels": data["channels"],
            "duration_s": round(data["frames"] / data["rate"], 3),
            "mono": data["mono"],
            "rms_db": round(_db(data["rms"]), 2),
            "event_rms_db": round(_db(event_rms(data["mono"], data["rate"])), 2),
            "peak_db": round(_db(data["peak"]), 2),
            "bands": band_shares(data["mono"], data["rate"]),
        })
    balance = check_balance(records)
    seams = []
    for rec in records:
        if rec["loop"]:
            finding = check_loop_seam(rec)
            if finding and len(seams) < MAX_FINDINGS:
                seams.append(finding)
    masking = check_masking(records)
    all_findings = balance + seams + masking
    if any(f["level"] == "fail" for f in all_findings):
        verdict = "fail"
    elif all_findings:
        verdict = "warn"
    else:
        verdict = "pass"
    files = [{
        "file": r["file"], "category": r["category"],
        "duration_s": r["duration_s"], "sample_rate": r["rate"],
        "channels": r["channels"],
        "rms_dbfs": r["rms_db"], "event_rms_dbfs": r["event_rms_db"],
        "peak_dbfs": r["peak_db"],
        "reference_dbfs": r.get("reference_db"),
        "reference_scope": r.get("reference_scope"),
        "deviation_db": r.get("deviation_db"),
        "loop": r["loop"], "together": r["together"],
        "band_shares": [round(s, 3) for s in r["bands"]],
    } for r in records]
    return {
        "format": FORMAT,
        "files": files,
        "findings": {"balance": balance, "loop_seam": seams,
                     "masking": masking},
        "summary": {
            "files": len(records),
            "balance_flags": len(balance),
            "seam_flags": len(seams),
            "masking_flags": len(masking),
            "worst_deviation_db": max(
                (abs(r.get("deviation_db", 0.0)) for r in records),
                default=0.0)},
        "verdict": verdict}


def check_source(source, loop_all=False):
    return check_inputs(load_inputs(source, loop_all=loop_all))


def format_summary(report):
    lines = ["audio-percept: %d files, verdict: %s"
             % (report["summary"]["files"], report["verdict"].upper())]
    for f in report["files"]:
        lines.append(
            "  %-24s %-9s rms %7.2f dBFS  peak %7.2f  dev %+6.2f (%s)"
            % (f["file"], f["category"], f["rms_dbfs"], f["peak_dbfs"],
               f["deviation_db"] or 0.0, f["reference_scope"] or "-"))
    for finding in report["findings"]["balance"]:
        lines.append("  balance[%s]: %s dev %+0.2f dB vs %s median %.2f"
                     % (finding["level"], finding["file"],
                        finding["deviation_db"], finding["reference_scope"],
                        finding["reference_dbfs"]))
    for finding in report["findings"]["loop_seam"]:
        lines.append("  seam[%s]: %s step %.3f (x%s of median), "
                     "window RMS ratio %.1f dB"
                     % (finding["level"], finding["file"],
                        finding["seam_step"], finding["step_ratio"],
                        finding["window_rms_ratio_db"]))
    for finding in report["findings"]["masking"]:
        lines.append("  masking[warn]: %s + %s overlap %.2f, bands %s"
                     % (finding["files"][0], finding["files"][1],
                        finding["overlap"], finding["shared_bands"]))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="uzu.py audio-percept",
        description="Perceptual-leaning checks over a set of game audio "
                    "files (B-1803): loudness balance, loop seams, "
                    "masking suspicion.")
    parser.add_argument("input",
                        help="directory of .wav files or a manifest JSON")
    parser.add_argument("--loop-all", action="store_true",
                        help="treat every file as a loop for the seam check")
    parser.add_argument("--json", action="store_true",
                        help="print the full report as JSON")
    parser.add_argument("--out", help="also write the report JSON here")
    args = parser.parse_args(argv)
    try:
        report = check_source(args.input, loop_all=args.loop_all)
    except (AudioPerceptError, OSError, KeyError) as error:
        print("audio-percept: %s" % error, file=sys.stderr)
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
