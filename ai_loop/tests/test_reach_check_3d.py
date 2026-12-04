"""B-2407: 3D reachability gate (ai_loop/reach_check_3d.py).

The 2026-12-04 3D comparison experiment had no such gate: reach
margins were ported by hand into the maker's head, and the 2D
experiment's lesson (an impossible level passing a teleport verify)
says margins belong in a check, not in memory. Fixtures pin the kit
physics envelope (jump 9.0 against gravity 22.0 tops out at ~1.84 m,
flat range ~4.91 m): a 0.9 m step passes, a 2.2 m step fails, a gap
past the flat range fails, floating collectibles are judged against
the capsule-extended pickup reach.
"""

import sys
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import reach_check_3d  # noqa: E402

KIT_PHYSICS = {"move_speed": 6.0, "jump_velocity": 9.0, "gravity": 22.0}
GROUND = {"x": 0, "z": 0, "w": 24, "d": 24, "top": 0.0}


def spec(platforms, collectibles, physics=None, start=None):
    out = {
        "format": "uzu-platformer-level-3d/1",
        "physics": physics or dict(KIT_PHYSICS),
        "platforms": platforms,
        "collectibles": collectibles,
        "start_platform": 0,
    }
    if start is not None:
        out["start"] = start
    return out


class EnvelopeTest(unittest.TestCase):
    def test_kit_physics_envelope(self):
        env = reach_check_3d.jump_envelope(KIT_PHYSICS)
        self.assertAlmostEqual(env["max_height"], 1.841, places=3)
        self.assertAlmostEqual(env["range_at"](0.0), 4.909, places=3)
        self.assertEqual(reach_check_3d.COLLECT_REACH, 2.0)

    def test_bad_physics_is_an_error_not_a_verdict(self):
        errors = reach_check_3d.validate_spec(
            spec([GROUND], [], physics={"move_speed": 6.0, "jump_velocity": -9.0, "gravity": 22.0}))
        self.assertTrue(any("jump_velocity" in e for e in errors))


class GateTest(unittest.TestCase):
    def test_step_within_the_envelope_passes(self):
        step = {"x": 5, "z": 2, "w": 4, "d": 4, "top": 0.9}
        report = reach_check_3d.check_level(spec([GROUND, step], [{"x": 5, "y": 1.8, "z": 2}]))
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["verdict"], "pass")

    def test_step_beyond_the_envelope_fails(self):
        # The high platform sits beyond the ground's edge (6 m gap,
        # past the ~4.91 m flat range) as well as above it, so neither
        # it nor its collectible can be reached -- a collectible over
        # the ground itself would be grabbable mid-jump from below.
        high = {"x": 0, "z": -20, "w": 4, "d": 4, "top": 2.2}
        report = reach_check_3d.check_level(spec([GROUND, high], [{"x": 0, "y": 3.1, "z": -20}]))
        self.assertFalse(report["ok"])
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual(report["unreachable"]["platforms"], [1])
        self.assertEqual(report["unreachable"]["collectibles"], [0])

    def test_gap_beyond_flat_range_fails(self):
        # Flat range is ~4.91 m; a platform whose nearest edge is 6 m
        # away across the plane cannot be landed on.
        far = {"x": 20, "z": 0, "w": 4, "d": 4, "top": 0.0}
        report = reach_check_3d.check_level(spec([GROUND, far], []))
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual(report["unreachable"]["platforms"], [1])

    def test_gap_within_flat_range_passes(self):
        near = {"x": 16, "z": 0, "w": 4, "d": 4, "top": 0.0}  # 2 m gap from the ground edge
        report = reach_check_3d.check_level(spec([GROUND, near], [{"x": 16, "y": 0.9, "z": 0}]))
        self.assertEqual(report["verdict"], "pass")

    def test_chain_of_steps_reaches_the_top(self):
        mid = {"x": 5, "z": -3, "w": 4, "d": 4, "top": 0.9}
        top = {"x": 5, "z": -8, "w": 4, "d": 4, "top": 1.8}
        report = reach_check_3d.check_level(
            spec([GROUND, mid, top], [{"x": 5, "y": 2.7, "z": -8}]))
        self.assertEqual(report["verdict"], "pass")
        self.assertTrue(all(p["reachable"] for p in report["platforms"]))

    def test_collectible_floats_too_high(self):
        report = reach_check_3d.check_level(spec([GROUND], [{"x": 0, "y": 5.0, "z": 0}]))
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual(report["unreachable"]["collectibles"], [0])

    def test_collectible_within_pickup_reach_passes(self):
        # 1.8 m above the ground: inside COLLECT_REACH (2.0 m) of a
        # standing pickup, below the jump apex band.
        report = reach_check_3d.check_level(spec([GROUND], [{"x": 0, "y": 1.8, "z": 0}]))
        self.assertEqual(report["verdict"], "pass")

    def test_start_outside_the_start_platform_fails(self):
        report = reach_check_3d.check_level(spec([GROUND], [], start={"x": 40, "z": 40}))
        self.assertFalse(report["ok"])
        self.assertTrue(any("start" in e for e in report["errors"]))

    def test_malformed_spec_fails_with_errors(self):
        report = reach_check_3d.check_level({"physics": dict(KIT_PHYSICS)})
        self.assertFalse(report["ok"])
        self.assertTrue(report["errors"])


if __name__ == "__main__":
    unittest.main()
