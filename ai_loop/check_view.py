#!/usr/bin/env python3
"""Simplified check view + numeric dump (BACKLOG B-317).

A full render is expensive and hard to judge mechanically. This module
derives, from a B-1207 build spec alone (no engine run), the two cheap
artefacts an AI can judge composition with:

  * a numeric dump (format uzu-check-view/1): element counts, each
    element's position and its projected screen box (normalized
    0..1 viewport coordinates), screen occupancy and edge margins
    (negative margin = the element is clipped by the frame), the
    viewport occupancy grid (8x8 union coverage), and a ground-plane
    grid showing which cells hold a collision footprint;
  * a check diagram PNG: a top-down view (the view collision
    footprints, the ground grid and the layout live in) reduced to
    frames and labels -- grid cells holding a collision footprint
    shaded, card ground-line frames (orange when the card carries
    collision), marker circles, lamp dots, the camera position with
    its view direction, and each element's index number, which the
    dump's element list keys by the same index. The numeric dump keeps
    the camera-view numbers (screen boxes / occupancy / margins)
    alongside.

Removing or adding an element moves the numbers (counts, occupancy,
grid), so a missing piece is visible without opening the game.
"""

import json
import math
import os
import sys

FORMAT = "uzu-check-view/1"
VIEW_W, VIEW_H = 960, 540
ASPECT = 16.0 / 9.0
GRID = 8

BG = (16, 18, 22)
GRID_FILL = (29, 39, 51)
GRID_LINE = (42, 47, 54)
CARD_FRAME = (232, 232, 232)
CARD_FRAME_COLLISION = (255, 180, 84)
MARKER_FRAME = (255, 122, 89)
LAMP_DOT = (255, 217, 77)
LABEL = (255, 255, 255)

DIGITS = {
    "0": (7, 5, 5, 5, 7), "1": (2, 6, 2, 2, 7), "2": (7, 1, 7, 4, 7),
    "3": (7, 1, 7, 1, 7), "4": (5, 5, 7, 1, 1), "5": (7, 4, 7, 1, 7),
    "6": (7, 4, 7, 5, 7), "7": (7, 1, 1, 2, 2), "8": (7, 5, 7, 5, 7),
    "9": (7, 5, 7, 1, 7),
}


# ------------------------------------------------------------------ geometry

def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _norm(a):
    n = math.sqrt(_dot(a, a)) or 1.0
    return [a[0] / n, a[1] / n, a[2] / n]


class Camera:
    def __init__(self, spec_camera):
        self.pos = [float(v) for v in spec_camera["position"]]
        look = [float(v) for v in spec_camera["look_at"]]
        self.fov = float(spec_camera.get("fov") or 50.0)
        self.forward = _norm(_sub(look, self.pos))
        self.right = _norm(_cross(self.forward, [0.0, 1.0, 0.0]))
        self.up = _cross(self.right, self.forward)
        self.tan_half = math.tan(math.radians(self.fov / 2.0))

    def project(self, point):
        """World point -> (sx, sy, depth) in normalized viewport
        coordinates (y down), or None when behind the camera."""
        d = _sub([float(v) for v in point], self.pos)
        zc = _dot(d, self.forward)
        if zc <= 0.1:
            return None
        xc = _dot(d, self.right)
        yc = _dot(d, self.up)
        half_h = self.tan_half * zc
        half_w = half_h * ASPECT
        return (0.5 + xc / (2.0 * half_w), 0.5 - yc / (2.0 * half_h), zc)

    def plane_box(self, center, size):
        """Screen box of a card of `size` [w, h] at `center`, placed as
        the build places it: an upright axis-aligned plane (width along
        X, height along Y) facing the camera side."""
        w, h = float(size[0]) / 2.0, float(size[1]) / 2.0
        pts = []
        for sx in (-1, 1):
            for sy in (-1, 1):
                p = [center[0] + w * sx, center[1] + h * sy, center[2]]
                proj = self.project(p)
                if proj is None:
                    return None
                pts.append(proj)
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return [min(xs), min(ys), max(xs), max(ys)]


# ------------------------------------------------------------------ elements

def collect_elements(spec):
    """All dumpable elements of a build spec, in a stable order."""
    elements = []
    for card in spec.get("cards") or []:
        elements.append({"kind": "card", "name": card.get("name", "card"),
                         "position": card.get("position"),
                         "size": card.get("size"),
                         "collision": bool(card.get("collision"))})
    for i, lamp in enumerate(spec.get("lamps") or []):
        pos = lamp if isinstance(lamp, list) else lamp.get("position")
        elements.append({"kind": "lamp", "name": "lamp_%d" % i, "position": pos,
                         "size": None, "collision": False})
    for marker in spec.get("markers") or []:
        elements.append({"kind": "marker", "name": marker.get("name", "marker"),
                         "position": marker.get("position"),
                         "size": None, "collision": False,
                         "radius": marker.get("radius")})
    for model in spec.get("models") or []:
        if isinstance(model, dict):
            elements.append({"kind": "model", "name": model.get("name", "model"),
                             "position": model.get("position"),
                             "size": model.get("size"), "collision": False})
    return elements


def _box_metrics(box):
    if box is None:
        return {"screen_bbox": None, "screen_occupancy": 0.0,
                "margins": None, "clipped": False, "behind": True}
    x0, y0, x1, y1 = box
    ix0, iy0 = max(x0, 0.0), max(y0, 0.0)
    ix1, iy1 = min(x1, 1.0), min(y1, 1.0)
    occupancy = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
    margins = {"left": round(x0, 3), "right": round(1.0 - x1, 3),
               "top": round(y0, 3), "bottom": round(1.0 - y1, 3)}
    return {"screen_bbox": [round(v, 3) for v in box],
            "screen_occupancy": round(occupancy, 4),
            "margins": margins,
            "clipped": any(v < 0 for v in margins.values()),
            "behind": False}


def numeric_dump(spec):
    """The uzu-check-view/1 dump for a build spec dict."""
    cam = Camera(spec["camera"])
    elements = []
    occupied_cells = set()
    occupancy_sum = 0.0
    for idx, el in enumerate(collect_elements(spec)):
        entry = {"index": idx, "kind": el["kind"], "name": el["name"],
                 "position": el["position"], "size": el["size"],
                 "collision": el["collision"]}
        box = None
        if el["position"] is not None:
            if el["size"]:
                box = cam.plane_box(el["position"], el["size"])
            else:
                proj = cam.project(el["position"])
                if proj is not None:
                    r = 0.0
                    if el.get("radius"):
                        # Screen radius at the element's depth.
                        r = float(el["radius"]) / (2.0 * cam.tan_half * proj[2])
                    box = [proj[0] - r, proj[1] - r, proj[0] + r, proj[1] + r]
        metrics = _box_metrics(box)
        entry.update(metrics)
        if box is not None:
            occupancy_sum += metrics["screen_occupancy"]
            for gy in range(GRID):
                for gx in range(GRID):
                    cx0, cy0 = gx / GRID, gy / GRID
                    cx1, cy1 = (gx + 1) / GRID, (gy + 1) / GRID
                    if box[0] < cx1 and box[2] > cx0 and box[1] < cy1 and box[3] > cy0:
                        occupied_cells.add((gx, gy))
        elements.append(entry)

    ground_grid = None
    ground = spec.get("ground")
    if ground and ground.get("size") and ground.get("position"):
        gw, gd = float(ground["size"][0]), float(ground["size"][1])
        gx0 = float(ground["position"][0]) - gw / 2.0
        gz0 = float(ground["position"][2]) - gd / 2.0
        cells = set()
        for el in collect_elements(spec):
            if not el["collision"] or not el["position"] or not el["size"]:
                continue
            fx0 = float(el["position"][0]) - float(el["size"][0]) / 2.0
            fx1 = float(el["position"][0]) + float(el["size"][0]) / 2.0
            fz0 = float(el["position"][2]) - 0.1
            fz1 = float(el["position"][2]) + 0.1
            for gy in range(GRID):
                for gx in range(GRID):
                    cx0 = gx0 + gw * gx / GRID
                    cx1 = gx0 + gw * (gx + 1) / GRID
                    cz0 = gz0 + gd * gy / GRID
                    cz1 = gz0 + gd * (gy + 1) / GRID
                    if fx0 < cx1 and fx1 > cx0 and fz0 < cz1 and fz1 > cz0:
                        cells.add((gx, gy))
        ground_grid = {"cols": GRID, "rows": GRID, "occupied": len(cells),
                       "share": round(len(cells) / float(GRID * GRID), 3)}

    counts = {}
    for el in elements:
        counts[el["kind"]] = counts.get(el["kind"], 0) + 1
    counts["total"] = len(elements)
    return {
        "format": FORMAT,
        "scene": spec.get("scene"),
        "counts": counts,
        "elements": elements,
        "totals": {
            "screen_occupancy_sum": round(occupancy_sum, 4),
            "grid": {"cols": GRID, "rows": GRID, "occupied": len(occupied_cells),
                     "share": round(len(occupied_cells) / float(GRID * GRID), 3)},
            "ground_grid": ground_grid,
            "clipped": [el["name"] for el in elements if el["clipped"]],
            "behind": [el["name"] for el in elements if el["behind"]],
        },
    }


# ------------------------------------------------------------------ diagram

def _draw_label(px, x, y, text, color):
    """3x5 digits, scaled x2, at (x, y)."""
    cx = x
    for ch in text:
        glyph = DIGITS.get(ch)
        if glyph is None:
            cx += 8
            continue
        for row in range(5):
            bits = glyph[row]
            for col in range(3):
                if bits & (1 << (2 - col)):
                    for dy in range(2):
                        for dx in range(2):
                            xx, yy = cx + col * 2 + dx, y + row * 2 + dy
                            if 0 <= xx < VIEW_W and 0 <= yy < VIEW_H:
                                o = (yy * VIEW_W + xx) * 4
                                px[o:o + 3] = bytes(color)
        cx += 8


def render_diagram(spec):
    """The check-view PNG bytes for a build spec dict: a top-down
    diagram (the view collision footprints, the ground grid and the
    element layout actually live in). The ground rectangle is drawn
    with its 8x8 grid, cells holding a collision footprint shaded;
    cards are frames on their ground line (orange when they carry
    collision), markers are circles, lamps are dots, the camera is a
    dot with a view-direction line, and every element carries its
    index number, keyed to the dump's element list."""
    import image_scene
    dump = numeric_dump(spec)
    px = bytearray(VIEW_W * VIEW_H * 4)
    for i in range(VIEW_W * VIEW_H):
        px[i * 4:i * 4 + 3] = bytes(BG)
        px[i * 4 + 3] = 255

    ground = spec.get("ground") or {}
    gpos = ground.get("position") or [0, 0, -10]
    gsize = ground.get("size") or [32.0, 20.0]
    gx0, gx1 = float(gpos[0]) - float(gsize[0]) / 2.0, float(gpos[0]) + float(gsize[0]) / 2.0
    gz0, gz1 = float(gpos[2]) - float(gsize[1]) / 2.0, float(gpos[2]) + float(gsize[1]) / 2.0
    # World window: the ground rect plus a margin, extended to any
    # element sticking out of it.
    wx0, wx1, wz0, wz1 = gx0, gx1, gz0, gz1
    for el in dump["elements"]:
        if el["position"]:
            wx0 = min(wx0, float(el["position"][0]) - 1.0)
            wx1 = max(wx1, float(el["position"][0]) + 1.0)
            wz0 = min(wz0, float(el["position"][2]) - 1.0)
            wz1 = max(wz1, float(el["position"][2]) + 1.0)
    mx = (wx1 - wx0) * 0.04
    mz = (wz1 - wz0) * 0.04
    wx0, wx1, wz0, wz1 = wx0 - mx, wx1 + mx, wz0 - mz, wz1 + mz
    scale = min(VIEW_W / (wx1 - wx0), VIEW_H / (wz1 - wz0))

    def to_px(x, z):
        return int((x - wx0) * scale), int((z - wz0) * scale)

    def set_px(xx, yy, color):
        if 0 <= xx < VIEW_W and 0 <= yy < VIEW_H:
            o = (yy * VIEW_W + xx) * 4
            px[o:o + 3] = bytes(color)

    def fill_rect(x0, z0, x1, z1, color):
        ax, ay = to_px(min(x0, x1), min(z0, z1))
        bx, by = to_px(max(x0, x1), max(z0, z1))
        for yy in range(ay, by + 1):
            for xx in range(ax, bx + 1):
                set_px(xx, yy, color)

    def frame_rect(x0, z0, x1, z1, color):
        ax, ay = to_px(min(x0, x1), min(z0, z1))
        bx, by = to_px(max(x0, x1), max(z0, z1))
        for xx in range(ax, bx + 1):
            for t in range(2):
                set_px(xx, ay + t, color)
                set_px(xx, by - t, color)
        for yy in range(ay, by + 1):
            for t in range(2):
                set_px(ax + t, yy, color)
                set_px(bx - t, yy, color)

    # Ground grid: shaded cells hold a collision footprint.
    cell_w = (gx1 - gx0) / GRID
    cell_d = (gz1 - gz0) / GRID
    footprints = []
    for el in dump["elements"]:
        if el["position"] and el["kind"] in ("card", "model") and el["size"]:
            fx0 = float(el["position"][0]) - float(el["size"][0]) / 2.0
            fx1 = float(el["position"][0]) + float(el["size"][0]) / 2.0
            fz0 = float(el["position"][2]) - 0.1
            fz1 = float(el["position"][2]) + 0.1
            footprints.append((el, fx0, fz0, fx1, fz1))
    for gy in range(GRID):
        for gx in range(GRID):
            cx0, cx1 = gx0 + cell_w * gx, gx0 + cell_w * (gx + 1)
            cz0, cz1 = gz0 + cell_d * gy, gz0 + cell_d * (gy + 1)
            if any(el["collision"] and fx0 < cx1 and fx1 > cx0 and fz0 < cz1 and fz1 > cz0
                   for el, fx0, fz0, fx1, fz1 in footprints):
                fill_rect(cx0, cz0, cx1, cz1, GRID_FILL)
    for gx in range(GRID + 1):
        frame_rect(gx0 + cell_w * gx, gz0, gx0 + cell_w * gx, gz1, GRID_LINE)
    for gy in range(GRID + 1):
        frame_rect(gx0, gz0 + cell_d * gy, gx1, gz0 + cell_d * gy, GRID_LINE)
    frame_rect(gx0, gz0, gx1, gz1, GRID_LINE)

    for el, fx0, fz0, fx1, fz1 in footprints:
        color = CARD_FRAME_COLLISION if el["collision"] else CARD_FRAME
        frame_rect(fx0, fz0, fx1, fz1, color)
        ax, ay = to_px(fx0, fz0)
        _draw_label(px, ax + 3, ay + 3, str(el["index"]), LABEL)
    for el in dump["elements"]:
        if not el["position"]:
            continue
        ex, ez = float(el["position"][0]), float(el["position"][2])
        cxp, cyp = to_px(ex, ez)
        if el["kind"] == "lamp":
            for dy in range(-3, 4):
                for dx in range(-3, 4):
                    if dx * dx + dy * dy <= 9:
                        set_px(cxp + dx, cyp + dy, LAMP_DOT)
            _draw_label(px, cxp + 5, cyp - 5, str(el["index"]), LABEL)
        elif el["kind"] == "marker":
            r = max(5, int(float(el.get("radius") or 0.9) * scale))
            for a in range(72):
                ang = a / 72.0 * 2.0 * math.pi
                set_px(int(cxp + r * math.cos(ang)), int(cyp + r * math.sin(ang)), MARKER_FRAME)
            _draw_label(px, cxp + r + 3, cyp - 5, str(el["index"]), LABEL)
    cam = spec.get("camera")
    if cam and cam.get("position"):
        cxp, cyp = to_px(float(cam["position"][0]), float(cam["position"][2]))
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                if dx * dx + dy * dy <= 16:
                    set_px(cxp + dx, cyp + dy, LABEL)
        look = cam.get("look_at") or [float(cam["position"][0]), 0, float(cam["position"][2]) - 5]
        lx, ly = to_px(float(look[0]), float(look[2]))
        steps = 40
        for i in range(steps + 1):
            set_px(int(cxp + (lx - cxp) * i / steps), int(cyp + (ly - cyp) * i / steps), LABEL)
    return image_scene.write_png_bytes(VIEW_W, VIEW_H, px)


# ------------------------------------------------------------------ CLI

def run_cli(project, spec_path, out_dir=None):
    """uzu.py entry: read the spec, write dump + diagram, return the dump."""
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    dump = numeric_dump(spec)
    out_dir = out_dir or os.path.join(project, "check_view")
    os.makedirs(out_dir, exist_ok=True)
    diagram_path = os.path.join(out_dir, "check_view.png")
    with open(diagram_path, "wb") as f:
        f.write(render_diagram(spec))
    dump["diagram"] = diagram_path
    dump_path = os.path.join(out_dir, "check_view.json")
    with open(dump_path, "w", encoding="utf-8") as f:
        json.dump(dump, f, indent=1, ensure_ascii=False)
    dump["dump"] = dump_path
    dump["ok"] = True
    return dump


if __name__ == "__main__":
    print(json.dumps(run_cli(sys.argv[1], sys.argv[2]), indent=1, ensure_ascii=False))
