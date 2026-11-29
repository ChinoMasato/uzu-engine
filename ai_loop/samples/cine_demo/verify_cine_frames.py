#!/usr/bin/env python3
"""Verify cine-camera templates on real rendered frames (B-1807).

For each representative template: generate the trajectory with
cine_camera (standard subject), play it back in the cine_demo stage
under aiplayer, capture the final frame, declare the subject from
the trajectory's own projection (camera_check.project +
occupancy_ratio), and judge the PNG with composition_check
(B-1809). This is the acceptance half that needs rendered frames;
the B-1806 gate over all templates lives in cine_camera.validate.

Usage: GODOT=<editor binary> python3 verify_cine_frames.py
Exit 0 when every judged frame is composition pass or warn with a
mean score >= 0.7 (the synthetic stage is deliberately plain, so
brightness separation is scored but not gated on).
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOOP = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, LOOP)

import aiplayer  # noqa: E402
import camera_check  # noqa: E402
import cine_camera  # noqa: E402
import composition_check  # noqa: E402

SUBJECT = (0.0, 1.0, 0.0)
RADIUS = 0.9
TEMPLATES = ["full_shot", "medium_shot", "close_up",
             "low_angle", "orbit", "dolly_in"]
OUT_DIR = "/tmp/cine-frames"


def subject_spec(traj, image_path):
    fr = traj["frames"][-1]
    proj = camera_check.project(fr["camera_pos"], fr["camera_forward"],
                                  fr["camera_up"], traj["fov_deg"],
                                  traj["aspect"], fr["target_pos"])
    dist = camera_check._dist(fr["camera_pos"], fr["target_pos"]) \
        if hasattr(camera_check, "_dist") else None
    if dist is None:
        import math
        dist = math.dist(fr["camera_pos"], fr["target_pos"])
    occ = camera_check.occupancy_ratio(fr["target_radius"], dist,
                                       traj["fov_deg"])
    u = (proj["ndc_x"] + 1.0) / 2.0
    v = (1.0 - proj["ndc_y"]) / 2.0
    return {"image": image_path,
            "subject": {"center": [round(u, 4), round(v, 4)],
                        "bbox": [round(u - occ / traj["aspect"] / 2.0, 4),
                                 round(v - occ / 2.0, 4),
                                 round(occ / traj["aspect"], 4),
                                 round(occ, 4)]},
            "roll_deg": 0.0}


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    results = []
    for tid in TEMPLATES:
        tpl = cine_camera.get_template(tid)
        end = (3.0, 1.0, 0.0) if tpl.get("requires_subject_motion") \
            else None
        traj = cine_camera.generate(tpl, SUBJECT, RADIUS,
                                    subject_end=end)
        with open(os.path.join(HERE, "traj.json"), "w",
                  encoding="utf-8") as f:
            json.dump(traj, f)
        image = os.path.join(OUT_DIR, tid + ".png")
        n = len(traj["frames"])
        with aiplayer.Game(HERE, render=True) as game:
            game.step(frames=n - 1)
            game.step(frames=1, image=image)
        spec = subject_spec(traj, image)
        spec_path = os.path.join(OUT_DIR, tid + "-spec.json")
        with open(spec_path, "w", encoding="utf-8") as f:
            json.dump(spec, f)
        report = composition_check.check_file(spec_path)
        results.append({
            "template": tid, "verdict": report["verdict"],
            "mean_score": report["summary"]["mean_score"],
            "checks": {k: v["level"] for k, v in
                       report["checks"].items()}})
        print("%-12s %s mean=%.3f" % (tid, report["verdict"],
                                      report["summary"]["mean_score"]))
    ok = all(r["verdict"] in ("pass", "warn") and r["mean_score"] >= 0.7
             for r in results)
    print(json.dumps({"ok": ok, "results": results},
                     ensure_ascii=False, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
