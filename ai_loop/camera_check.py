#!/usr/bin/env python3
"""Camera-work checks on a recorded camera trajectory (BACKLOG B-1806).

Reads a camera trajectory JSON (standard library only -- no engine,
no numpy) and returns numeric findings in the uzu-camera-check/1
format, so an AI agent can judge recorded camera work without
watching it:

  (a) framing     -- the target projected into camera space: NDC
                     position and screen occupancy (the target's
                     angular diameter over the vertical FOV, from
                     target_radius and distance). Occupancy outside
                     the sane band [OCCUPANCY_MIN, OCCUPANCY_MAX]
                     means the subject is a speck or fills the whole
                     screen;
  (b) penetration -- camera positions inside a collider AABB grown
                     by a near margin (0.3 m): the camera is inside
                     (or grazing) a wall;
      occlusion   -- the camera->target segment crossing a collider
                     AABB (slab test): something stands between the
                     camera and the subject;
  (c) rotation    -- per-step angular velocity of the forward vector
                     (deg/s at the trajectory fps): instantaneous
                     rates over FAIL are a whip, over WARN are a
                     snap; plus shake: sign reversals of the signed
                     yaw / pitch rates -- many reversals at a real
                     amplitude is high-frequency judder, a steady pan
                     has none;
  (d) target lost -- runs of frames where the target is behind the
                     camera or outside the frustum (NDC beyond a
                     1.2 margin), returned as interval lists.

Trajectory JSON contract:
  {"fps": 60, "fov_deg": 60, "aspect": 1.777,
   "frames": [{"camera_pos": [x, y, z],
               "camera_forward": [x, y, z],
               "camera_up": [x, y, z],        (optional)
               "target_pos": [x, y, z],       (optional)
               "target_radius": 0.5}, ...],   (optional, metres)
   "colliders": [{"aabb": [cx, cy, cz, sx, sy, sz]}, ...]}  (optional)

Conventions: camera_forward is the viewing direction (Godot cameras
look along -Z, so forward = -basis.z when recording from a Camera3D).
NDC x is right, y is up, both in [-1, 1] inside the frustum.
Occupancy is a ratio of screen height: 2*atan(radius / distance)
over the vertical FOV.
"""

import argparse
import json
import math
import os
import sys

FORMAT = "uzu-camera-check/1"

DEFAULT_FPS = 60.0
DEFAULT_FOV_DEG = 60.0
DEFAULT_ASPECT = 16.0 / 9.0
DEFAULT_TARGET_RADIUS = 0.5

OCCUPANCY_MIN = 0.03             # subject smaller than 3% of height
OCCUPANCY_MAX = 0.9              # subject larger than 90% of height
NEAR_MARGIN_M = 0.3              # AABB growth for the penetration test
ANG_VEL_WARN_DEG_S = 180.0       # snap turn
ANG_VEL_FAIL_DEG_S = 360.0       # full revolution per second = whip
SHAKE_DEADBAND_DEG_S = 10.0      # rates below this carry no sign
SHAKE_MIN_REVERSALS = 6          # sign flips before it counts as judder
SHAKE_MIN_AMPLITUDE_DEG_S = 20.0  # mean |rate| of the flipping steps
LOST_NDC_MARGIN = 1.2            # frustum margin for the lost test

MAX_FINDINGS = 20                # per category, token efficiency
MAX_RANGES = 10                  # frame ranges per finding


class CameraCheckError(Exception):
    pass


# ------------------------------------------------------------- math

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def _norm(a):
    return math.sqrt(_dot(a, a))


def _unit(a):
    n = _norm(a)
    if n < 1e-12:
        return None
    return (a[0] / n, a[1] / n, a[2] / n)


def _vec3(value, what):
    if (not isinstance(value, (list, tuple)) or len(value) != 3
            or not all(isinstance(v, (int, float)) for v in value)):
        raise CameraCheckError("%s must be [x, y, z] numbers" % what)
    return (float(value[0]), float(value[1]), float(value[2]))


def _frame_ranges(frames):
    """Collapse sorted frame indices into [start, end] ranges, capped."""
    ranges = []
    for frame in frames:
        if ranges and frame == ranges[-1][1] + 1:
            ranges[-1][1] = frame
        elif len(ranges) < MAX_RANGES:
            ranges.append([frame, frame])
    return ranges


def camera_basis(forward, up_hint):
    """Return (right, up) for a viewing direction and an up hint.
    right = forward x up (Godot check: f=(0,0,-1), u=(0,1,0) gives
    r=(1,0,0)); up = right x forward completes the frame."""
    f = _unit(forward)
    if f is None:
        raise CameraCheckError("camera_forward must be non-zero")
    r = _unit(_cross(f, up_hint))
    if r is None:  # forward parallel to the hint: pick any orthogonal
        helper = (1.0, 0.0, 0.0) if abs(f[0]) < 0.9 else (0.0, 0.0, 1.0)
        r = _unit(_cross(f, helper))
    return r, _cross(r, f)


def project(cam_pos, forward, up_hint, fov_deg, aspect, target_pos):
    """Project a target into camera space. Returns a dict with the
    camera-space coordinates, distance, NDC position (None when the
    target is behind the camera) and the in-front flag."""
    f = _unit(forward)
    right, up = camera_basis(forward, up_hint)
    v = _sub(target_pos, cam_pos)
    dist = _norm(v)
    z = _dot(v, f)
    result = {"distance_m": dist, "z_m": z, "in_front": z > 0.0,
              "ndc_x": None, "ndc_y": None}
    if z > 1e-9:
        tan_v = math.tan(math.radians(fov_deg) * 0.5)
        tan_h = tan_v * aspect
        result["ndc_x"] = (_dot(v, right) / z) / tan_h
        result["ndc_y"] = (_dot(v, up) / z) / tan_v
    return result


def occupancy_ratio(radius, distance_m, fov_deg):
    """Screen-height ratio of a sphere: angular diameter over the
    vertical FOV."""
    if distance_m <= 0.0:
        return 1.0
    angular = 2.0 * math.atan(radius / distance_m)
    return angular / math.radians(fov_deg)


# ------------------------------------------------------------- input

def load_trajectory(path):
    with open(path, "r", encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as error:
            raise CameraCheckError("not valid JSON: %s" % error)
    if not isinstance(data, dict) or not isinstance(
            data.get("frames"), list) or not data["frames"]:
        raise CameraCheckError("trajectory needs a non-empty 'frames' list")
    fps = float(data.get("fps", DEFAULT_FPS))
    fov_deg = float(data.get("fov_deg", DEFAULT_FOV_DEG))
    aspect = float(data.get("aspect", DEFAULT_ASPECT))
    if fps <= 0.0 or not 0.0 < fov_deg < 180.0 or aspect <= 0.0:
        raise CameraCheckError("fps / fov_deg / aspect out of range")
    frames = []
    for i, raw in enumerate(data["frames"]):
        if not isinstance(raw, dict):
            raise CameraCheckError("frame %d must be an object" % i)
        frame = {
            "camera_pos": _vec3(raw.get("camera_pos"),
                                "frame %d camera_pos" % i),
            "camera_forward": _vec3(raw.get("camera_forward"),
                                    "frame %d camera_forward" % i),
            "camera_up": (_vec3(raw["camera_up"], "frame %d camera_up" % i)
                          if raw.get("camera_up") is not None
                          else (0.0, 1.0, 0.0)),
            "target_pos": (_vec3(raw["target_pos"],
                                 "frame %d target_pos" % i)
                           if raw.get("target_pos") is not None else None),
            "target_radius": float(raw.get("target_radius",
                                           DEFAULT_TARGET_RADIUS)),
        }
        if _unit(frame["camera_forward"]) is None:
            raise CameraCheckError("frame %d camera_forward is zero" % i)
        frames.append(frame)
    colliders = []
    for i, raw in enumerate(data.get("colliders") or []):
        aabb = raw.get("aabb") if isinstance(raw, dict) else None
        if (not isinstance(aabb, (list, tuple)) or len(aabb) != 6
                or not all(isinstance(v, (int, float)) for v in aabb)):
            raise CameraCheckError(
                "collider %d needs aabb [cx, cy, cz, sx, sy, sz]" % i)
        colliders.append(tuple(float(v) for v in aabb))
    return {"fps": fps, "fov_deg": fov_deg, "aspect": aspect,
            "frames": frames, "colliders": colliders}


# ------------------------------------------------------------- checks

def check_framing(traj, projections):
    """(a) Occupancy outside the sane band, over frames that have a
    target in front of the camera. Returns (findings, stats)."""
    out_frames = []
    occupancies = []
    for i, proj in enumerate(projections):
        if proj is None or not proj["in_front"]:
            continue
        occ = occupancy_ratio(traj["frames"][i]["target_radius"],
                              proj["distance_m"], traj["fov_deg"])
        occupancies.append(occ)
        if occ < OCCUPANCY_MIN or occ > OCCUPANCY_MAX:
            out_frames.append(i)
    findings = []
    if out_frames:
        vals = [occupancy_ratio(traj["frames"][i]["target_radius"],
                                projections[i]["distance_m"],
                                traj["fov_deg"]) for i in out_frames]
        findings.append({
            "frames": _frame_ranges(out_frames),
            "frame_count": len(out_frames),
            "min_occupancy": round(min(vals), 4),
            "max_occupancy": round(max(vals), 4),
            "band": [OCCUPANCY_MIN, OCCUPANCY_MAX],
            "level": "warn"})
    stats = {
        "min_occupancy": round(min(occupancies), 4) if occupancies else None,
        "max_occupancy": round(max(occupancies), 4) if occupancies else None,
        "occupancy_out_frames": len(out_frames)}
    return findings, stats


def _aabb_bounds(aabb, grow=0.0):
    cx, cy, cz, sx, sy, sz = aabb
    return ((cx - sx * 0.5 - grow, cy - sy * 0.5 - grow,
             cz - sz * 0.5 - grow),
            (cx + sx * 0.5 + grow, cy + sy * 0.5 + grow,
             cz + sz * 0.5 + grow))


def _point_in_aabb(point, lo, hi):
    return all(lo[k] <= point[k] <= hi[k] for k in range(3))


def _segment_hits_aabb(a, b, lo, hi):
    """Slab test: True when the open segment a->b passes through the
    box interior (endpoint touches do not count)."""
    t_min, t_max = 0.0, 1.0
    for k in range(3):
        d = b[k] - a[k]
        if abs(d) < 1e-12:
            if a[k] <= lo[k] or a[k] >= hi[k]:
                return False
            continue
        t1 = (lo[k] - a[k]) / d
        t2 = (hi[k] - a[k]) / d
        if t1 > t2:
            t1, t2 = t2, t1
        t_min = max(t_min, t1)
        t_max = min(t_max, t2)
        if t_min >= t_max:
            return False
    # Require a real interior stretch, not a graze at an endpoint.
    return t_max - t_min > 1e-6 and t_min < 1.0 - 1e-6 and t_max > 1e-6


def check_colliders(traj):
    """(b) Camera penetration (AABB grown by the near margin) and
    target occlusion (segment through an ungrown AABB).
    Returns (penetration_findings, occlusion_findings, stats)."""
    pen_frames = {}   # collider index -> [frames]
    occ_frames = {}
    for ci, aabb in enumerate(traj["colliders"]):
        lo_g, hi_g = _aabb_bounds(aabb, NEAR_MARGIN_M)
        lo, hi = _aabb_bounds(aabb)
        for i, frame in enumerate(traj["frames"]):
            if _point_in_aabb(frame["camera_pos"], lo_g, hi_g):
                pen_frames.setdefault(ci, []).append(i)
            if frame["target_pos"] is not None and _segment_hits_aabb(
                    frame["camera_pos"], frame["target_pos"], lo, hi):
                occ_frames.setdefault(ci, []).append(i)
    pen_findings = [{
        "collider": ci, "frames": _frame_ranges(frames),
        "frame_count": len(frames), "level": "fail"}
        for ci, frames in sorted(pen_frames.items())][:MAX_FINDINGS]
    occ_findings = [{
        "collider": ci, "frames": _frame_ranges(frames),
        "frame_count": len(frames), "level": "warn"}
        for ci, frames in sorted(occ_frames.items())][:MAX_FINDINGS]
    stats = {
        "penetration_frames": sum(len(v) for v in pen_frames.values()),
        "occluded_frames": sum(len(v) for v in occ_frames.values())}
    return pen_findings, occ_findings, stats


def _signed_rate(f0, f1, axis, fps):
    """Signed angular rate (deg/s) of the forward vector's rotation
    about an axis, or None when the projection degenerates."""
    def proj(f):
        d = _dot(f, axis)
        p = (f[0] - d * axis[0], f[1] - d * axis[1], f[2] - d * axis[2])
        return _unit(p)
    p0, p1 = proj(f0), proj(f1)
    if p0 is None or p1 is None:
        return None
    cross = _cross(p0, p1)
    angle = math.atan2(_dot(cross, axis), max(-1.0, min(1.0, _dot(p0, p1))))
    return math.degrees(angle) * fps


def check_rotation(traj):
    """(c) Angular velocity magnitude (warn/fail) and shake (sign
    reversals of the signed yaw / pitch rates at real amplitude).
    Returns (rotation_findings, shake_findings, stats)."""
    frames = traj["frames"]
    fps = traj["fps"]
    speeds = []           # deg/s per step
    yaw_rates, pitch_rates = [], []
    for i in range(len(frames) - 1):
        f0 = _unit(frames[i]["camera_forward"])
        f1 = _unit(frames[i + 1]["camera_forward"])
        cosang = max(-1.0, min(1.0, _dot(f0, f1)))
        speeds.append(math.degrees(math.acos(cosang)) * fps)
        up = frames[i]["camera_up"]
        right, _up2 = camera_basis(frames[i]["camera_forward"], up)
        yaw_rates.append(_signed_rate(f0, f1, _unit(up) or (0.0, 1.0, 0.0),
                                      fps))
        pitch_rates.append(_signed_rate(f0, f1, right, fps))

    findings = []
    if speeds:
        worst = max(speeds)
        if worst > ANG_VEL_WARN_DEG_S:
            hot = [i for i, s in enumerate(speeds)
                   if s > ANG_VEL_WARN_DEG_S]
            findings.append({
                "frames": _frame_ranges(hot),
                "frame_count": len(hot),
                "max_ang_vel_deg_s": round(worst, 1),
                "warn_deg_s": ANG_VEL_WARN_DEG_S,
                "fail_deg_s": ANG_VEL_FAIL_DEG_S,
                "level": "fail" if worst > ANG_VEL_FAIL_DEG_S else "warn"})

    shake = []
    reversal_stats = {}
    for axis_name, rates in (("yaw", yaw_rates), ("pitch", pitch_rates)):
        signs = []
        counted = []
        for rate in rates:
            if rate is None or abs(rate) < SHAKE_DEADBAND_DEG_S:
                continue
            signs.append(1 if rate > 0 else -1)
            counted.append(abs(rate))
        reversals = sum(1 for a, b in zip(signs, signs[1:]) if a != b)
        reversal_stats[axis_name] = reversals
        if (reversals >= SHAKE_MIN_REVERSALS and counted
                and sum(counted) / len(counted)
                >= SHAKE_MIN_AMPLITUDE_DEG_S):
            shake.append({
                "axis": axis_name,
                "reversals": reversals,
                "mean_rate_deg_s": round(sum(counted) / len(counted), 1),
                "level": "warn"})
    stats = {
        "max_ang_vel_deg_s": round(max(speeds), 1) if speeds else 0.0,
        "mean_ang_vel_deg_s": (round(sum(speeds) / len(speeds), 1)
                               if speeds else 0.0),
        "yaw_reversals": reversal_stats.get("yaw", 0),
        "pitch_reversals": reversal_stats.get("pitch", 0)}
    return findings, shake, stats


def check_lost(traj, projections):
    """(d) Intervals where the target is behind the camera or beyond
    the frustum margin. Returns (findings, stats)."""
    lost = []
    for i, proj in enumerate(projections):
        if proj is None:
            continue
        if (not proj["in_front"] or abs(proj["ndc_x"]) > LOST_NDC_MARGIN
                or abs(proj["ndc_y"]) > LOST_NDC_MARGIN):
            lost.append(i)
    findings = []
    for start, end in _frame_ranges(lost):
        findings.append({
            "start_frame": start, "end_frame": end,
            "frame_count": end - start + 1, "level": "warn"})
    stats = {"lost_frames": len(lost), "lost_intervals": len(findings)}
    return findings[:MAX_FINDINGS], stats


# ----------------------------------------------------------- report

def check_trajectory(traj):
    """Run all checks on a loaded trajectory. Returns the
    uzu-camera-check/1 report dict."""
    frames = traj["frames"]
    projections = []
    for frame in frames:
        if frame["target_pos"] is None:
            projections.append(None)
        else:
            projections.append(project(
                frame["camera_pos"], frame["camera_forward"],
                frame["camera_up"], traj["fov_deg"], traj["aspect"],
                frame["target_pos"]))

    framing, framing_stats = check_framing(traj, projections)
    penetration, occlusion, collider_stats = check_colliders(traj)
    rotation, shake, rotation_stats = check_rotation(traj)
    lost, lost_stats = check_lost(traj, projections)

    fail = (bool(penetration)
            or any(f["level"] == "fail" for f in rotation))
    warn = bool(framing or occlusion or rotation or shake or lost)
    verdict = "fail" if fail else ("warn" if warn else "pass")

    summary = {}
    summary.update(framing_stats)
    summary.update(collider_stats)
    summary.update(rotation_stats)
    summary.update(lost_stats)
    return {
        "format": FORMAT,
        "fps": traj["fps"],
        "fov_deg": traj["fov_deg"],
        "aspect": traj["aspect"],
        "frames": len(frames),
        "duration_s": round(len(frames) / traj["fps"], 3),
        "target_frames": sum(1 for p in projections if p is not None),
        "colliders": len(traj["colliders"]),
        "findings": {
            "framing": framing,
            "penetration": penetration,
            "occlusion": occlusion,
            "rotation": rotation,
            "shake": shake,
            "target_lost": lost},
        "summary": summary,
        "verdict": verdict}


def check_file(path):
    return check_trajectory(load_trajectory(path))


def format_summary(report):
    s = report["summary"]
    lines = [
        "camera-check -- %d frames @ %g fps (fov %g, aspect %.3f), "
        "verdict: %s"
        % (report["frames"], report["fps"], report["fov_deg"],
           report["aspect"], report["verdict"].upper()),
        "  targets on %d frames, colliders: %d"
        % (report["target_frames"], report["colliders"]),
        "  occupancy %s..%s (out %d), penetration %d fr, occluded %d fr"
        % (s["min_occupancy"], s["max_occupancy"],
           s["occupancy_out_frames"], s["penetration_frames"],
           s["occluded_frames"]),
        "  ang vel max %.1f deg/s (mean %.1f), yaw rev %d, pitch rev %d, "
        "lost %d fr in %d interval(s)"
        % (s["max_ang_vel_deg_s"], s["mean_ang_vel_deg_s"],
           s["yaw_reversals"], s["pitch_reversals"],
           s["lost_frames"], s["lost_intervals"])]
    for finding in report["findings"]["penetration"]:
        lines.append("  penetration: collider %d, frames %s"
                     % (finding["collider"], finding["frames"]))
    for finding in report["findings"]["occlusion"]:
        lines.append("  occlusion: collider %d, frames %s"
                     % (finding["collider"], finding["frames"]))
    for finding in report["findings"]["rotation"]:
        lines.append("  rotation: max %.1f deg/s, frames %s"
                     % (finding["max_ang_vel_deg_s"], finding["frames"]))
    for finding in report["findings"]["shake"]:
        lines.append("  shake: %s, %d reversals, mean %.1f deg/s"
                     % (finding["axis"], finding["reversals"],
                        finding["mean_rate_deg_s"]))
    for finding in report["findings"]["target_lost"]:
        lines.append("  lost: frames %d..%d (%d)"
                     % (finding["start_frame"], finding["end_frame"],
                        finding["frame_count"]))
    for finding in report["findings"]["framing"]:
        lines.append("  framing: occupancy %s..%s outside %s, frames %s"
                     % (finding["min_occupancy"], finding["max_occupancy"],
                        finding["band"], finding["frames"]))
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="uzu.py camera-check",
        description="Camera-work checks for a recorded trajectory "
                    "(B-1806): framing, penetration/occlusion, rotation "
                    "and shake, target-lost intervals.")
    parser.add_argument("file", help="the trajectory JSON to inspect")
    parser.add_argument("--json", action="store_true",
                        help="print the full report as JSON")
    parser.add_argument("--out", help="also write the report JSON here")
    args = parser.parse_args(argv)
    try:
        report = check_file(args.file)
    except (CameraCheckError, OSError, KeyError, IndexError,
            ValueError) as error:
        print("camera-check: %s" % error, file=sys.stderr)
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
