"""B-1807: one-shot cinematic camera (ai_loop/cine_camera.py).

Pins:
  * the catalog holds 30+ templates across all five categories, each
    with the full declaration (names, shot size, angle, move, easing,
    target_uv, occupancy, frames, params),
  * EVERY catalog template's generated trajectory passes the B-1806
    gate (camera_check verdict == pass) on the standard subject --
    the catalog only keeps templates that pass,
  * representative size templates land the subject on the declared
    target NDC / occupancy at the reference (last) frame,
  * dolly_in ramps occupancy up to the declared target,
  * orbit keeps its distance and sweeps the declared azimuth,
  * dolly_zoom keeps the true (per-frame-fov) occupancy constant
    while the camera closes in,
  * zoom_in steps the per-frame fov down with a static camera,
  * the CLI lists templates and generates a passing trajectory,
  * generation is deterministic.
"""

import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import camera_check  # noqa: E402
import cine_camera  # noqa: E402

SUBJECT = cine_camera.STANDARD_SUBJECT
SUBJECT_END = cine_camera.STANDARD_SUBJECT_END
RADIUS = cine_camera.STANDARD_RADIUS

# Tolerances for the declared-target checks (defined here and in the
# iteration record): generation is exact geometry, so these are
# loose -- NDC within 0.06, occupancy within 12% relative.
NDC_TOL = 0.06
OCC_TOL_REL = 0.12


def check_generated(traj):
    """Run a generated trajectory dict through the real B-1806 gate
    (via a temp file, exactly as a caller would)."""
    with tempfile.NamedTemporaryFile(
            "w", suffix=".json", delete=False, encoding="utf-8") as fh:
        json.dump(traj, fh)
        path = fh.name
    try:
        return camera_check.check_file(path)
    finally:
        os.unlink(path)


def project_frame(traj, frame):
    return camera_check.project(
        frame["camera_pos"], frame["camera_forward"],
        frame.get("camera_up", (0.0, 1.0, 0.0)),
        traj["fov_deg"], traj["aspect"], frame["target_pos"])


class CatalogTest(unittest.TestCase):
    def test_catalog_size_and_categories(self):
        by_id = cine_camera.load_catalog()
        self.assertGreaterEqual(len(by_id), 30)
        cats = {}
        for tpl in by_id.values():
            cats[tpl["category"]] = cats.get(tpl["category"], 0) + 1
        self.assertEqual(set(cats),
                         {"size", "angle", "move", "anime", "style"})
        # The BACKLOG-mandated initial sets.
        self.assertGreaterEqual(cats["size"], 9)
        self.assertGreaterEqual(cats["angle"], 6)
        self.assertGreaterEqual(cats["move"], 12)
        self.assertGreaterEqual(cats["anime"], 4)
        self.assertGreaterEqual(cats["style"], 4)

    def test_template_declarations_complete(self):
        for tid, tpl in cine_camera.load_catalog().items():
            for key in ("name_ja", "name_en", "category", "shot_size",
                        "angle", "move", "easing", "target_uv",
                        "occupancy", "frames", "params"):
                self.assertIn(key, tpl, "%s missing %s" % (tid, key))
            self.assertIn(tpl["easing"], cine_camera.EASINGS)
            self.assertTrue(0.0 < tpl["occupancy"] < 1.0)
            self.assertGreaterEqual(tpl["frames"], 12)
            u, v = tpl["target_uv"]
            self.assertTrue(0.0 <= u <= 1.0 and 0.0 <= v <= 1.0)


class GateTest(unittest.TestCase):
    def test_all_templates_pass_camera_check(self):
        for tid, tpl in sorted(cine_camera.load_catalog().items()):
            subject, end = cine_camera.standard_subject_for(tpl)
            traj = cine_camera.generate(tpl, subject, RADIUS, end)
            report = check_generated(traj)
            self.assertEqual(
                report["verdict"], "pass",
                "%s: %s (summary %s)" % (tid, report["verdict"],
                                         report["summary"]))


class DeclaredTargetTest(unittest.TestCase):
    def assert_hits_target(self, template_id):
        tpl = cine_camera.get_template(template_id)
        traj = cine_camera.generate(tpl, SUBJECT, RADIUS)
        frame = traj["frames"][-1]  # reference frame: the last one
        proj = project_frame(traj, frame)
        want_ndc = cine_camera.uv_to_ndc(tpl["target_uv"])
        self.assertAlmostEqual(proj["ndc_x"], want_ndc[0], delta=NDC_TOL)
        self.assertAlmostEqual(proj["ndc_y"], want_ndc[1], delta=NDC_TOL)
        occ = camera_check.occupancy_ratio(
            RADIUS, proj["distance_m"], traj["fov_deg"])
        self.assertAlmostEqual(occ, tpl["occupancy"],
                               delta=tpl["occupancy"] * OCC_TOL_REL)

    def test_size_templates_hit_declared_targets(self):
        # Three size templates: static, slight-push and plain static.
        for tid in ("full_shot", "medium_shot", "close_up"):
            self.assert_hits_target(tid)

    def test_dolly_in_ramps_to_declared_occupancy(self):
        tpl = cine_camera.get_template("dolly_in")
        traj = cine_camera.generate(tpl, SUBJECT, RADIUS)
        occs = []
        for frame in traj["frames"]:
            proj = project_frame(traj, frame)
            occs.append(camera_check.occupancy_ratio(
                RADIUS, proj["distance_m"], traj["fov_deg"]))
        self.assertLess(occs[0], occs[-1])
        self.assertAlmostEqual(occs[-1], tpl["occupancy"],
                               delta=tpl["occupancy"] * OCC_TOL_REL)
        self.assert_hits_target("dolly_in")

    def test_orbit_keeps_distance_and_sweeps(self):
        tpl = cine_camera.get_template("orbit")
        traj = cine_camera.generate(tpl, SUBJECT, RADIUS)
        dists = []
        azs = []
        for frame in traj["frames"]:
            proj = project_frame(traj, frame)
            dists.append(proj["distance_m"])
            rel = [frame["camera_pos"][k] - SUBJECT[k] for k in range(3)]
            azs.append(math.degrees(math.atan2(rel[0], rel[2])))
        self.assertAlmostEqual(max(dists), min(dists),
                               delta=min(dists) * 0.015)
        sweep = azs[-1] - azs[0]
        want = (tpl["params"]["azimuth_to_deg"]
                - tpl["params"]["azimuth_from_deg"])
        self.assertAlmostEqual(sweep, want, delta=4.0)
        self.assert_hits_target("orbit")


class ZoomTest(unittest.TestCase):
    def test_zoom_in_steps_fov_down_with_static_camera(self):
        traj = cine_camera.generate("zoom_in", SUBJECT, RADIUS)
        fovs = [f["fov_deg"] for f in traj["frames"]]
        self.assertTrue(all(a >= b for a, b in zip(fovs, fovs[1:])))
        self.assertLess(fovs[-1], fovs[0])
        poss = {tuple(f["camera_pos"]) for f in traj["frames"]}
        self.assertEqual(len(poss), 1)

    def test_dolly_zoom_keeps_true_occupancy(self):
        tpl = cine_camera.get_template("dolly_zoom")
        traj = cine_camera.generate(tpl, SUBJECT, RADIUS)
        dists = []
        for frame in traj["frames"]:
            proj = camera_check.project(
                frame["camera_pos"], frame["camera_forward"],
                frame["camera_up"], frame["fov_deg"], traj["aspect"],
                frame["target_pos"])
            dists.append(proj["distance_m"])
            true_occ = camera_check.occupancy_ratio(
                RADIUS, proj["distance_m"], frame["fov_deg"])
            self.assertAlmostEqual(
                true_occ, tpl["occupancy"],
                delta=tpl["occupancy"] * 0.10)
        self.assertLess(dists[-1], dists[0])  # the camera did close in


class AvoidanceTest(unittest.TestCase):
    """B-1812: trajectories corrected against declared colliders."""

    def _pen_occ_counts(self, report):
        return (len(report["findings"]["penetration"]),
                len(report["findings"]["occlusion"]))

    def _check(self, traj):
        with tempfile.NamedTemporaryFile(
                "w", suffix=".json", delete=False,
                encoding="utf-8") as fh:
            json.dump(traj, fh)
            path = fh.name
        try:
            return camera_check.check_file(path)
        finally:
            os.unlink(path)

    def test_penetration_is_pushed_out(self):
        base = cine_camera.generate("full_shot", SUBJECT, RADIUS)
        cam = base["frames"][0]["camera_pos"]
        box = [cam[0], cam[1], cam[2], 1.2, 1.2, 1.2]
        raw = cine_camera.generate("full_shot", SUBJECT, RADIUS)
        raw["colliders"] = [{"aabb": box}]
        pen, _ = self._pen_occ_counts(self._check(raw))
        self.assertGreater(pen, 0)  # sanity: uncorrected would fail
        fixed = cine_camera.avoid_collisions(raw, [box])
        report = self._check(fixed)
        pen, occ = self._pen_occ_counts(report)
        self.assertEqual(pen, 0)
        self.assertEqual(occ, 0)
        # The B-1812 acceptance is zero penetration / occlusion
        # with the subject kept at the declared position. A box
        # centred exactly on the camera is adversarial: the pushed
        # -out camera slides along the grown face and around its
        # corner, which costs one warn-level rotation frame, so
        # the verdict is held to "not fail" here (the occlusion
        # case below does reach a clean pass).
        self.assertNotEqual(report["verdict"], "fail")
        # The subject stays at the declared screen position.
        fr = fixed["frames"][0]
        proj = camera_check.project(
            fr["camera_pos"], fr["camera_forward"], fr["camera_up"],
            fixed["fov_deg"], fixed["aspect"], fr["target_pos"])
        tpl = cine_camera.get_template("full_shot")
        ndc = cine_camera.uv_to_ndc(tpl["target_uv"])
        self.assertAlmostEqual(proj["ndc_x"], ndc[0], delta=0.06)
        self.assertAlmostEqual(proj["ndc_y"], ndc[1], delta=0.06)

    def test_occluder_is_lifted_over(self):
        base = cine_camera.generate("orbit", SUBJECT, RADIUS)
        cam = base["frames"][0]["camera_pos"]
        mid = [(cam[k] + SUBJECT[k]) / 2.0 for k in range(3)]
        box = [mid[0], mid[1], mid[2], 1.2, 2.2, 1.2]
        traj = cine_camera.generate("orbit", SUBJECT, RADIUS,
                                    colliders=[box])
        report = self._check(traj)
        pen, occ = self._pen_occ_counts(report)
        self.assertEqual(pen, 0)
        self.assertEqual(occ, 0)
        self.assertEqual(report["verdict"], "pass")


class CliTest(unittest.TestCase):
    def test_cli_list_and_generate(self):
        self.assertEqual(cine_camera.main(["list"]), 0)
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "traj.json")
            rc = cine_camera.main(
                ["generate", "orbit", "--subject", "0,1,0",
                 "--radius", "0.9", "--out", out])
            self.assertEqual(rc, 0)
            report = camera_check.check_file(out)
            self.assertEqual(report["verdict"], "pass")

    def test_deterministic(self):
        a = cine_camera.generate("crane_up", SUBJECT, RADIUS)
        b = cine_camera.generate("crane_up", SUBJECT, RADIUS)
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
