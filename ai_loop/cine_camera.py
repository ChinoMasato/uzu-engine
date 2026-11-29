#!/usr/bin/env python3
"""One-shot cinematic camera generation (BACKLOG B-1807).

Turns a named template from the catalog (ai_loop/cine_templates.json)
plus a subject into a camera trajectory in the B-1806 input format
(uzu-camera-check/1 trajectory JSON), standard library only -- no
engine, no numpy. An agent picks a template by name, gives the
subject position / radius (and optionally a movement path), and gets
a framed camera path in one call.

Catalog discipline (BACKLOG B-1807): a template stays in the catalog
only while its generated trajectory passes camera_check on the
standard validation subject below. `python3 ai_loop/cine_camera.py
validate` re-runs that gate and prints every template's verdict.

Geometry notes:
  * Fit distance: the distance at which a subject sphere of the given
    radius fills the template's target occupancy of the screen
    height: d = radius / tan(occupancy * fov_rad / 2), the inverse of
    camera_check.occupancy_ratio. Distance-changing moves declare
    distance multipliers relative to this fit distance; the declared
    occupancy is the value at multiplier 1.0 (the landing state).
  * Framing: the camera forward is solved per frame so the subject
    lands exactly on the template's target NDC (converted from
    target_uv, origin top-left, v down -- the B-1809 convention):
    with alpha = ndc_x * tan_h, beta = ndc_y * tan_v and
    c = 1 / sqrt(alpha^2 + beta^2 + 1), the subject direction is
    s = c * (alpha * right + beta * up + forward); solving for
    forward given a camera basis and iterating the basis converges
    in a few steps. A template roll (Dutch angle) is applied to the
    basis inside the iteration, so the subject still lands on target
    and the emitted camera_up carries the roll.
  * Zoom moves cannot change the trajectory-wide fov_deg (the
    B-1806 format has one fov per trajectory), so frames additionally
    carry a per-frame "fov_deg" field; the top-level fov_deg is the
    first frame's. camera_check ignores the extra field and judges
    occupancy with the top-level fov, which the templates keep inside
    the sane band. For dolly_zoom the per-frame fov is back-solved so
    the *true* occupancy (with the per-frame fov) stays constant.
  * POV: the camera sits at the subject's eye (eye_height_mul *
    radius above the subject centre) and the frame target is a proxy
    point look_distance_mul * radius ahead on the view axis; the
    declared occupancy is that proxy point's.
"""

import argparse
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

FORMAT = "uzu-cine-camera/1"
CATALOG_PATH = os.path.join(HERE, "cine_templates.json")

DEFAULT_FPS = 60.0
DEFAULT_FOV_DEG = 60.0
DEFAULT_ASPECT = 16.0 / 9.0

# Standard validation subject for the catalog gate (validate CLI and
# the unit tests share it): a standing-character-sized sphere.
STANDARD_SUBJECT = (0.0, 1.0, 0.0)
STANDARD_SUBJECT_END = (3.0, 1.0, 0.0)
STANDARD_RADIUS = 0.9

WORLD_UP = (0.0, 1.0, 0.0)
TOPDOWN_UP_HINT = (0.0, 0.0, -1.0)


class CineCameraError(Exception):
    pass


# ------------------------------------------------------------- math

def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _scale(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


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


def _lerp(a, b, t):
    return a + (b - a) * t


def _lerp3(a, b, t):
    return (_lerp(a[0], b[0], t), _lerp(a[1], b[1], t),
            _lerp(a[2], b[2], t))


def _vec3(value, what):
    if (not isinstance(value, (list, tuple)) or len(value) != 3
            or not all(isinstance(v, (int, float)) for v in value)):
        raise CineCameraError("%s must be [x, y, z] numbers" % what)
    return (float(value[0]), float(value[1]), float(value[2]))


def _basis(forward, up_hint):
    """(right, up) for a viewing direction; mirrors
    camera_check.camera_basis so generated frames project exactly
    the way the checker measures them."""
    f = _unit(forward)
    if f is None:
        raise CineCameraError("camera forward must be non-zero")
    r = _unit(_cross(f, up_hint))
    if r is None:
        helper = (1.0, 0.0, 0.0) if abs(f[0]) < 0.9 else (0.0, 0.0, 1.0)
        r = _unit(_cross(f, helper))
    return r, _cross(r, f)


def _roll_basis(right, up, forward, roll_deg):
    """Rotate (right, up) around forward by roll_deg (Dutch angle)."""
    if not roll_deg:
        return right, up
    th = math.radians(roll_deg)
    c, s = math.cos(th), math.sin(th)
    r2 = _add(_scale(right, c), _scale(up, s))
    u2 = _add(_scale(up, c), _scale(right, -s))
    return r2, u2


def offset_dir(azimuth_deg, elevation_deg):
    """Unit offset direction from subject to camera: azimuth around
    Y from +Z, elevation above the horizontal plane."""
    az = math.radians(azimuth_deg)
    el = math.radians(elevation_deg)
    return (math.sin(az) * math.cos(el), math.sin(el),
            math.cos(az) * math.cos(el))


def fit_distance(radius, occupancy, fov_deg):
    """Distance at which a sphere of `radius` fills `occupancy` of
    the screen height under a vertical `fov_deg`."""
    if not 0.0 < occupancy < 1.0:
        raise CineCameraError("occupancy must be in (0, 1)")
    return radius / math.tan(occupancy * math.radians(fov_deg) * 0.5)


def uv_to_ndc(uv):
    """Normalized screen position (origin top-left, v down -- the
    B-1809 convention) to NDC (x right, y up)."""
    return (2.0 * uv[0] - 1.0, 1.0 - 2.0 * uv[1])


def solve_forward(cam_pos, target_pos, ndc_x, ndc_y, fov_deg, aspect,
                  roll_deg=0.0, up_hint=WORLD_UP):
    """Forward vector (and rolled camera up) placing target_pos at
    the given NDC from cam_pos. Fixed-point iteration over the
    camera basis; see the module docstring for the derivation."""
    s = _unit(_sub(target_pos, cam_pos))
    if s is None:
        raise CineCameraError("camera and target coincide")
    tan_v = math.tan(math.radians(fov_deg) * 0.5)
    tan_h = tan_v * aspect
    alpha = ndc_x * tan_h
    beta = ndc_y * tan_v
    inv_c = math.sqrt(alpha * alpha + beta * beta + 1.0)
    forward = s
    right = up = None
    for _ in range(8):
        right, up = _basis(forward, up_hint)
        right, up = _roll_basis(right, up, forward, roll_deg)
        nxt = _unit(_sub(_scale(s, inv_c),
                         _add(_scale(right, alpha), _scale(up, beta))))
        if nxt is None:
            break
        delta = _norm(_sub(nxt, forward))
        forward = nxt
        if delta < 1e-9:
            break
    right, up = _basis(forward, up_hint)
    right, up = _roll_basis(right, up, forward, roll_deg)
    return forward, up


# ------------------------------------------------------------- easing

def _ease_whip(t):
    """Near-constant high speed with softened ends: derivative
    1 - 0.3*cos(2*pi*t) peaks at 1.3x the mean rate (a smoothstep
    would peak at 1.5x and push a wide whip over the B-1806 warn
    line). Monotonic, e(0)=0, e(1)=1."""
    return t - 0.3 * math.sin(2.0 * math.pi * t) / (2.0 * math.pi)


EASINGS = {
    "linear": lambda t: t,
    "ease_in": lambda t: t * t,
    "ease_out": lambda t: 1.0 - (1.0 - t) * (1.0 - t),
    "ease_in_out": lambda t: t * t * (3.0 - 2.0 * t),
    "whip": _ease_whip,
    "step": lambda t: t,
}


# ------------------------------------------------------------- catalog

def load_catalog(path=None):
    with open(path or CATALOG_PATH, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    templates = data.get("templates")
    if not isinstance(templates, list) or not templates:
        raise CineCameraError("catalog has no templates")
    by_id = {}
    for tpl in templates:
        tid = tpl.get("id")
        if not tid or tid in by_id:
            raise CineCameraError("duplicate or missing template id: %r"
                                  % (tid,))
        by_id[tid] = tpl
    return by_id


def get_template(template_id):
    by_id = load_catalog()
    if template_id not in by_id:
        raise CineCameraError("unknown template id: %s (known: %s)"
                              % (template_id, ", ".join(sorted(by_id))))
    return by_id[template_id]


# ------------------------------------------------------------- generation

def _frame_fov(tpl, t, e, base_fov):
    """Per-frame fov for zoom moves; None for the rest (dolly_zoom
    computes its fov from the distance and is handled separately)."""
    move = tpl["move"]
    p = tpl["params"]
    if move == "zoom":
        return base_fov * _lerp(p["fov_mul_from"], p["fov_mul_to"], e)
    if move == "step_zoom":
        steps = p["fov_steps"]
        k = min(int(t * len(steps)), len(steps) - 1)
        return base_fov * steps[k]
    return None


def generate(template, subject, radius, subject_end=None, frames=None,
             fps=DEFAULT_FPS, fov_deg=DEFAULT_FOV_DEG,
             aspect=DEFAULT_ASPECT, colliders=None):
    """Generate a B-1806 trajectory dict from a template (id string
    or template dict), a subject position and radius, and optionally
    the end of the subject's movement path. With colliders (a list
    of [cx, cy, cz, sx, sy, sz] AABBs), the trajectory is corrected
    by avoid_collisions and the colliders are embedded in it."""
    tpl = get_template(template) if isinstance(template, str) else template
    p = tpl["params"]
    move = tpl["move"]
    ease = EASINGS[tpl["easing"]]
    n = int(frames) if frames else int(tpl["frames"])
    if n < 2:
        raise CineCameraError("frames must be >= 2")
    if radius <= 0.0:
        raise CineCameraError("radius must be positive")
    s0 = _vec3(subject, "subject")
    s1 = _vec3(subject_end, "subject_end") if subject_end is not None else s0
    occ = float(tpl["occupancy"])
    target_ndc = uv_to_ndc(tpl["target_uv"])
    roll = float(p.get("roll_deg", 0.0))

    # Fit distance: for dolly_zoom the declared occupancy is defined
    # against the caller's base fov; for everything else against the
    # first frame's fov (the trajectory's top-level fov).
    if move == "dolly_zoom":
        fit = fit_distance(radius, occ, fov_deg)
    else:
        fov0 = _frame_fov(tpl, 0.0, ease(0.0), fov_deg) or fov_deg
        fit = fit_distance(radius, occ, fov0)

    def subject_at(t):
        return _lerp3(s0, s1, t)

    # Move scaffolding that does not depend on the frame's subject.
    az = float(p.get("azimuth_deg", 0.0))
    el = float(p.get("elevation_deg", 0.0))
    up_hint = (TOPDOWN_UP_HINT if abs(offset_dir(az, el)[1]) > 0.95
               else WORLD_UP)
    anchor = s0  # fixed-camera moves anchor on the subject start
    if move == "follow_pan":
        anchor = _scale(_add(s0, s1), 0.5)
    base_pos = _add(anchor, _scale(offset_dir(az, el), fit))
    base_right = None
    if move == "lateral":
        f0 = _unit(_sub(anchor, base_pos))
        base_right, _ = _basis(f0, up_hint)

    move_dir = None
    if move == "follow" and subject_end is not None:
        flat = (s1[0] - s0[0], 0.0, s1[2] - s0[2])
        move_dir = _unit(flat)

    out_frames = []
    traj_fov = None
    for i in range(n):
        t = i / (n - 1)
        e = ease(t)
        subj = subject_at(t)
        ndc = target_ndc
        fov_frame = _frame_fov(tpl, t, e, fov_deg)
        target = subj
        target_radius = radius

        if move in ("static", "zoom", "step_zoom", "hold"):
            cam = _add(subj, _scale(offset_dir(az, el), fit))
        elif move == "dolly":
            mul = _lerp(p["distance_mul_from"], p["distance_mul_to"], e)
            cam = _add(subj, _scale(offset_dir(az, el), fit * mul))
        elif move == "crane":
            el_t = _lerp(p["elevation_from_deg"], p["elevation_to_deg"], e)
            mul = _lerp(p.get("distance_mul_from", 1.0),
                        p.get("distance_mul_to", 1.0), e)
            cam = _add(subj, _scale(offset_dir(az, el_t), fit * mul))
        elif move == "orbit":
            az_t = _lerp(p["azimuth_from_deg"], p["azimuth_to_deg"], e)
            mul = _lerp(p.get("distance_mul_from", 1.0),
                        p.get("distance_mul_to", 1.0), e)
            cam = _add(subj, _scale(offset_dir(az_t, el), fit * mul))
        elif move == "aim":
            cam = base_pos
            uv = _lerp3(tuple(p["uv_from"]) + (0.0,),
                        tuple(p["uv_to"]) + (0.0,), e)
            ndc = uv_to_ndc((uv[0], uv[1]))
        elif move == "lateral":
            lat = _lerp(p["lateral_from_m"], p["lateral_to_m"], e)
            cam = _add(base_pos, _scale(base_right, lat))
            uv = _lerp3(tuple(p["uv_from"]) + (0.0,),
                        tuple(p["uv_to"]) + (0.0,), e)
            ndc = uv_to_ndc((uv[0], uv[1]))
        elif move == "track":
            cam = _add(subj, _scale(offset_dir(az, el), fit))
        elif move == "follow":
            if move_dir is not None:
                el_r = math.radians(el)
                off = (-move_dir[0] * math.cos(el_r) * fit,
                       math.sin(el_r) * fit,
                       -move_dir[2] * math.cos(el_r) * fit)
                cam = _add(subj, off)
            else:
                cam = _add(subj, _scale(offset_dir(az, el), fit))
        elif move == "follow_pan":
            cam = base_pos
        elif move == "dolly_zoom":
            mul = _lerp(p["distance_mul_from"], p["distance_mul_to"], e)
            dist = fit * mul
            cam = _add(subj, _scale(offset_dir(az, el), dist))
            # Back-solve the fov that keeps the true occupancy (with
            # this frame's fov) equal to the declared occupancy.
            fov_frame = math.degrees(
                2.0 * math.atan(radius / dist) / occ)
        elif move == "pov":
            eye = (subj[0], subj[1] + radius * p["eye_height_mul"],
                   subj[2])
            yaw = az + float(p["look_pan_deg"]) * e
            forward = offset_dir(yaw, -2.0)
            cam = eye
            target = _add(eye, _scale(forward,
                                      radius * p["look_distance_mul"]))
            fov_frame = fov_deg
            up_hint_frame = WORLD_UP
            out_frames.append({
                "camera_pos": [round(v, 6) for v in cam],
                "camera_forward": [round(v, 6) for v in forward],
                "camera_up": [round(v, 6) for v in
                              _basis(forward, up_hint_frame)[1]],
                "target_pos": [round(v, 6) for v in target],
                "target_radius": target_radius,
                "fov_deg": round(fov_frame, 4)})
            if traj_fov is None:
                traj_fov = fov_frame
            continue
        else:
            raise CineCameraError("unknown move type: %s" % move)

        eff_fov = fov_frame if fov_frame is not None else fov_deg
        if traj_fov is None:
            traj_fov = eff_fov
        forward, up = solve_forward(cam, target, ndc[0], ndc[1],
                                    eff_fov, aspect, roll, up_hint)
        if move == "hold":
            # Micro vibration: rotate the solved forward by sub-degree
            # angles. Peak rate = amp * 2*pi*hz stays under the
            # B-1806 shake deadband (10 deg/s) at the catalog values.
            right, _ = _basis(forward, up_hint)
            t_sec = i / fps
            a1 = math.radians(p["vibrate_deg"]) * math.sin(
                2.0 * math.pi * p["vibrate_hz"] * t_sec)
            a2 = math.radians(p["vibrate_deg"] * 0.7) * math.sin(
                2.0 * math.pi * p["vibrate_hz"] * 1.35 * t_sec + 1.3)
            forward = _unit(_add(forward,
                                 _add(_scale(right, a1), _scale(up, a2))))
            _, up = _basis(forward, up_hint)
        frame = {
            "camera_pos": [round(v, 6) for v in cam],
            "camera_forward": [round(v, 6) for v in forward],
            "camera_up": [round(v, 6) for v in up],
            "target_pos": [round(v, 6) for v in target],
            "target_radius": target_radius}
        if fov_frame is not None:
            frame["fov_deg"] = round(fov_frame, 4)
        out_frames.append(frame)

    traj = {"fps": fps, "fov_deg": traj_fov, "aspect": aspect,
            "cine_template": tpl["id"], "format_note": FORMAT,
            "frames": out_frames}
    if colliders:
        traj["colliders"] = [{"aabb": [float(v) for v in box]}
                             for box in colliders]
        traj = avoid_collisions(traj, colliders)
    return traj


def _rotate_between(a, b, v):
    """Rotate vector v by the rotation taking unit vector a to
    unit vector b (the minimal arc)."""
    a = _unit(a)
    b = _unit(b)
    d = max(-1.0, min(1.0, _dot(a, b)))
    if d > 0.99999:
        return list(v)
    if d < -0.99999:
        axis = _unit(_cross(a, (1.0, 0.0, 0.0))
                     if abs(a[0]) < 0.9 else _cross(a, (0.0, 1.0, 0.0)))
        return [2.0 * axis[k] * _dot(axis, v) - v[k] for k in range(3)]
    axis = _cross(a, b)
    s = math.sqrt((1.0 + d) * 2.0)
    inv = 1.0 / s
    q = (axis[0] * inv, axis[1] * inv, axis[2] * inv, s * 0.5)
    # v' = v + 2 * q_xyz x (q_xyz x v + w * v)
    t = _cross(q[:3], _add(_cross(q[:3], v),
                           [q[3] * v[k] for k in range(3)]))
    return [v[k] + 2.0 * t[k] for k in range(3)]


def _push_out(pos, boxes, prefer=None):
    """Push pos out of every grown collider. The escape axis is
    the least-penetration one, but a `prefer`red (axis, sign) from
    the previous frame wins when it is nearly as shallow -- near a
    box centre all escapes are equal and an unpreferred choice
    flips between frames, which the rotation check reads as shake
    (measured in B-1812: 421 deg/s on a static shot). Returns
    (pos, used_preference)."""
    import camera_check
    used = prefer
    for box in boxes:
        lo, hi = camera_check._aabb_bounds(
            box, camera_check.NEAR_MARGIN_M)
        if not camera_check._point_in_aabb(pos, lo, hi):
            continue
        pushes = []
        for k in range(3):
            pushes.append((pos[k] - lo[k], k, -1.0))
            pushes.append((hi[k] - pos[k], k, 1.0))
        depth, axis_k, sign = min(pushes)
        if prefer is not None:
            for d, k, s in pushes:
                if (k, s) == prefer and d <= depth * 1.25 + 0.02:
                    depth, axis_k, sign = d, k, s
                    break
        pos[axis_k] += sign * (depth + 0.01)
        used = (axis_k, sign)
    return pos, used


def _required_lift(pos, target, boxes):
    """Minimal upward lift (>= 0) that clears the camera->target
    segment of every collider, by bisection (continuous, so the
    lift curve has no steps). 0 when already clear; None when a
    12 m lift still does not clear."""
    import camera_check

    def blocked(p):
        return any(camera_check._segment_hits_aabb(
            p, target, *camera_check._aabb_bounds(box))
            for box in boxes)

    if not blocked(pos):
        return 0.0
    lo_l, hi_l = 0.0, 12.0
    if blocked([pos[0], pos[1] + hi_l, pos[2]]):
        return None
    for _ in range(14):
        mid = (lo_l + hi_l) / 2.0
        if blocked([pos[0], pos[1] + mid, pos[2]]):
            lo_l = mid
        else:
            hi_l = mid
    return hi_l


def _clear_segment(pos, target, boxes, prefer_kind=None):
    """Move pos the shortest way that clears the camera->target
    segment of every collider: an upward lift or a horizontal
    lateral shift to either side, whichever travels least
    (bisected). Flying over a tall occluder can need metres of
    climb where a step sideways needs one metre; the lateral
    option is what keeps the detour's re-aim rotation inside the
    B-1806 bounds. A `prefer_kind` from the previous frame wins
    when nearly as cheap -- when lift and lateral cost about the
    same, an unpreferred per-frame choice flips between frames
    and reads as shake. Returns (pos, kind); pos unchanged when
    already clear or when no option within range clears."""
    import camera_check

    def blocked(p):
        return any(camera_check._segment_hits_aabb(
            p, target, *camera_check._aabb_bounds(box))
            for box in boxes)

    if not blocked(pos):
        return pos, prefer_kind
    options = []
    lift = _required_lift(pos, target, boxes)
    if lift is not None:
        options.append((lift, "lift",
                        [pos[0], pos[1] + lift, pos[2]]))
    seg = _sub(target, pos)
    lat = _cross(seg, (0.0, 1.0, 0.0))
    if _norm(lat) < 1e-6:
        lat = _cross(seg, (1.0, 0.0, 0.0))
    lat = _unit(lat)
    for sign in (1.0, -1.0):
        def shifted(s, sign=sign):
            return [pos[k] + sign * s * lat[k] for k in range(3)]
        if blocked(shifted(6.0)):
            continue
        lo_s, hi_s = 0.0, 6.0
        for _ in range(12):
            mid = (lo_s + hi_s) / 2.0
            if blocked(shifted(mid)):
                lo_s = mid
            else:
                hi_s = mid
        options.append((hi_s, "lat+" if sign > 0 else "lat-",
                        shifted(hi_s)))
    if not options:
        return pos, prefer_kind
    options.sort(key=lambda o: o[0])
    chosen = options[0]
    if prefer_kind is not None:
        for cost, kind, p in options:
            if kind == prefer_kind and cost <= chosen[0] * 1.3 + 0.05:
                chosen = (cost, kind, p)
                break
    return chosen[2], chosen[1]


def _smooth_offsets(offsets, passes=6):
    """Smooth the per-frame correction field (not the path): the
    detour fades in and out over several frames instead of
    switching at the collider boundary, which is what the
    rotation check reads as shake."""
    for _ in range(passes):
        src = [list(o) for o in offsets]
        for i in range(len(offsets)):
            if 0 < i < len(offsets) - 1:
                offsets[i] = [
                    0.25 * src[i - 1][k] + 0.5 * src[i][k]
                    + 0.25 * src[i + 1][k] for k in range(3)]


def avoid_collisions(traj, colliders, rounds=12):
    """Correct a trajectory against AABB colliders (B-1812).

    Iterates on the correction field (per-frame offsets from the
    generated path): apply the offsets, repair what is still
    infeasible -- push out of any collider grown by the B-1806
    near margin (escape axis kept continuous across frames) and
    clear the camera->target segment by the cheapest of lift /
    lateral shift -- then fold the repair back into the offsets
    and smooth them, so the detour fades in and out over several
    frames instead of stepping at the collider boundary (an
    unsmoothed exact repair measured 400+ deg/s of re-aim
    rotation). The final round runs unsmoothed. Each frame is
    re-aimed by rotating its forward/up with the change in the
    direction to the target, which preserves the declared screen
    offset of the subject. The result is meant to be re-judged
    by camera_check.
    """
    boxes = [tuple(float(v) for v in box) for box in colliders]
    frames = [dict(fr) for fr in traj["frames"]]
    originals = [list(fr["camera_pos"]) for fr in frames]
    offsets = [[0.0, 0.0, 0.0] for _ in frames]
    for rnd in range(rounds):
        changed = False
        prefer = None
        clear_prefer = None
        for i, fr in enumerate(frames):
            pos = [originals[i][k] + offsets[i][k] for k in range(3)]
            pos, prefer = _push_out(pos, boxes, prefer)
            pos, clear_prefer = _clear_segment(
                pos, fr["target_pos"], boxes, clear_prefer)
            new_offset = [pos[k] - originals[i][k] for k in range(3)]
            if new_offset != offsets[i]:
                changed = True
                offsets[i] = new_offset
            fr["camera_pos"] = pos
        if rnd < rounds - 1:
            _smooth_offsets(offsets)
        if not changed and rnd > 0:
            break
    for fr, orig in zip(frames, originals):
        target = fr["target_pos"]
        old_dir = _sub(target, orig)
        new_dir = _sub(target, fr["camera_pos"])
        if _norm(old_dir) < 1e-9 or _norm(new_dir) < 1e-9:
            continue
        if _norm(_sub(_unit(old_dir), _unit(new_dir))) < 1e-6:
            continue
        fwd = _unit(_rotate_between(old_dir, new_dir,
                                    fr["camera_forward"]))
        up = _rotate_between(old_dir, new_dir, fr["camera_up"])
        up = _unit(_sub(up, [fwd[k] * _dot(up, fwd) for k in range(3)])) \
            if _norm(_sub(up, [fwd[k] * _dot(up, fwd)
                               for k in range(3)])) > 1e-9 \
            else list(fr["camera_up"])
        fr["camera_forward"] = [round(v, 6) for v in fwd]
        fr["camera_up"] = [round(v, 6) for v in up]
        fr["camera_pos"] = [round(v, 6) for v in fr["camera_pos"]]
    out = dict(traj)
    out["frames"] = frames
    out["colliders"] = [{"aabb": list(box)} for box in boxes]
    return out


def standard_subject_for(tpl):
    """(subject, subject_end) for the catalog gate: templates that
    declare requires_subject_motion get the standard moving subject,
    the rest a static one."""
    if tpl.get("requires_subject_motion"):
        return STANDARD_SUBJECT, STANDARD_SUBJECT_END
    return STANDARD_SUBJECT, None


def validate_all():
    """Run the catalog gate: generate every template on the standard
    subject and judge it with camera_check (B-1806). Returns a list
    of per-template result dicts."""
    import camera_check
    results = []
    for tid, tpl in sorted(load_catalog().items()):
        subject, end = standard_subject_for(tpl)
        traj = generate(tpl, subject, STANDARD_RADIUS, end)
        with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False,
                encoding="utf-8") as fh:
            json.dump(traj, fh)
            path = fh.name
        try:
            report = camera_check.check_file(path)
        finally:
            os.unlink(path)
        s = report["summary"]
        results.append({
            "id": tid, "verdict": report["verdict"],
            "max_ang_vel_deg_s": s["max_ang_vel_deg_s"],
            "min_occupancy": s["min_occupancy"],
            "max_occupancy": s["max_occupancy"],
            "lost_frames": s["lost_frames"]})
    return results


# ------------------------------------------------------------- CLI

def _parse_vec(text, what):
    parts = text.split(",")
    if len(parts) != 3:
        raise CineCameraError("%s must be x,y,z" % what)
    try:
        return tuple(float(v) for v in parts)
    except ValueError:
        raise CineCameraError("%s must be numbers: %s" % (what, text))


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="cine_camera.py",
        description="One-shot cinematic camera generation (B-1807): "
                    "named film/anime camera-work templates -> "
                    "B-1806 trajectory JSON.")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="list the template catalog")

    gen = sub.add_parser("generate", help="generate a trajectory")
    gen.add_argument("template", help="template id (see list)")
    gen.add_argument("--subject", required=True,
                     help="subject centre as x,y,z")
    gen.add_argument("--radius", type=float, required=True,
                     help="subject radius in metres")
    gen.add_argument("--subject-end",
                     help="end of the subject's path as x,y,z")
    gen.add_argument("--frames", type=int,
                     help="frame count (default: the template's)")
    gen.add_argument("--colliders",
                     help="JSON file with AABB colliders, either a "
                          "list of [cx, cy, cz, sx, sy, sz] or "
                          "{\"colliders\": [{\"aabb\": [...]}]}; the "
                          "trajectory is corrected to avoid them "
                          "(B-1812)")
    gen.add_argument("--fps", type=float, default=DEFAULT_FPS)
    gen.add_argument("--fov", type=float, default=DEFAULT_FOV_DEG,
                     help="vertical fov in degrees")
    gen.add_argument("--aspect", type=float, default=DEFAULT_ASPECT)
    gen.add_argument("--out", help="write the trajectory JSON here "
                                   "(default: stdout)")

    sub.add_parser("validate", help="run the B-1806 gate over the "
                                    "whole catalog")

    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            for tid, tpl in sorted(load_catalog().items()):
                print("%-18s %-6s %-28s move=%-10s frames=%d "
                      "occupancy=%.2f" % (
                          tid, tpl["category"],
                          tpl["name_en"], tpl["move"], tpl["frames"],
                          tpl["occupancy"]))
            return 0
        if args.command == "generate":
            colliders = None
            if args.colliders:
                with open(args.colliders, encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, dict):
                    raw = raw.get("colliders", [])
                colliders = [
                    list(c["aabb"]) if isinstance(c, dict) else list(c)
                    for c in raw]
            traj = generate(
                args.template, _parse_vec(args.subject, "--subject"),
                args.radius,
                _parse_vec(args.subject_end, "--subject-end")
                if args.subject_end else None,
                frames=args.frames, fps=args.fps, fov_deg=args.fov,
                aspect=args.aspect, colliders=colliders)
            text = json.dumps(traj, indent=1, ensure_ascii=False)
            if args.out:
                with open(args.out, "w", encoding="utf-8") as fh:
                    fh.write(text + "\n")
            else:
                print(text)
            return 0
        if args.command == "validate":
            bad = 0
            for r in validate_all():
                print("%-18s %-4s ang_vel_max=%6.1f deg/s "
                      "occupancy %s..%s lost=%d" % (
                          r["id"], r["verdict"].upper(),
                          r["max_ang_vel_deg_s"], r["min_occupancy"],
                          r["max_occupancy"], r["lost_frames"]))
                if r["verdict"] != "pass":
                    bad += 1
            print("catalog gate: %d template(s) not passing" % bad)
            return 1 if bad else 0
    except (CineCameraError, OSError, KeyError, ValueError) as error:
        print("cine-camera: %s" % error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
