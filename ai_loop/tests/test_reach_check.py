"""B-2402: reachability gate (ai_loop/reach_check.py).

The fixtures pin the real incident from the 2026-12-03 comparison
experiment (vanilla-Godot side): with jump_velocity -540 under gravity
1200 the jump tops out at ~121px, so a 124px step is unreachable; the
fix to -620 (~160px) makes the same step reachable. Horizontal gaps and
floating collectibles get the same treatment.
"""

import sys
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import reach_check  # noqa: E402


def spec(jump_velocity, platforms, collectibles, speed=240.0):
    return {
        "format": "uzu-platformer-level/1",
        "physics": {"move_speed": speed, "jump_velocity": jump_velocity, "gravity": 1200.0},
        "platforms": platforms,
        "collectibles": collectibles,
        "start_platform": 0,
    }


GROUND = {"x": 40, "y": 600, "w": 500}
STEP_124 = {"x": 300, "y": 476, "w": 220}  # top is 124px above the ground


class EnvelopeTest(unittest.TestCase):
    def test_max_height_matches_the_experiment_numbers(self):
        env = reach_check.jump_envelope({"move_speed": 240.0, "jump_velocity": -540.0, "gravity": 1200.0})
        self.assertAlmostEqual(env["max_height"], 121.5, places=1)
        env = reach_check.jump_envelope({"move_speed": 240.0, "jump_velocity": -620.0, "gravity": 1200.0})
        self.assertAlmostEqual(env["max_height"], 160.2, places=1)

    def test_bad_physics_is_an_error_not_a_verdict(self):
        errors = reach_check.validate_spec(spec(540.0, [GROUND], []))  # positive = cannot jump up
        self.assertTrue(any("jump_velocity" in e for e in errors))


class GateTest(unittest.TestCase):
    def test_step_124_fails_with_jump_540(self):
        report = reach_check.check_level(spec(-540.0, [GROUND, STEP_124], [{"x": 400, "y": 416}]))
        self.assertFalse(report["ok"])
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual(report["unreachable"]["platforms"], [1])
        self.assertEqual(report["unreachable"]["collectibles"], [0])

    def test_step_124_passes_with_jump_620(self):
        report = reach_check.check_level(spec(-620.0, [GROUND, STEP_124], [{"x": 400, "y": 416}]))
        self.assertTrue(report["ok"])
        self.assertEqual(report["verdict"], "pass")
        self.assertEqual(report["unreachable"], {"platforms": [], "collectibles": []})

    def test_gap_beyond_flat_range_fails(self):
        # Flat range at -620/1200/240 is ~248px; a 400px gap cannot be crossed.
        far = {"x": 940, "y": 600, "w": 200}
        report = reach_check.check_level(spec(-620.0, [GROUND, far], []))
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual(report["unreachable"]["platforms"], [1])

    def test_gap_within_flat_range_passes(self):
        near = {"x": 700, "y": 600, "w": 200}  # 160px gap from the ground span
        report = reach_check.check_level(spec(-620.0, [GROUND, near], [{"x": 800, "y": 540}]))
        self.assertEqual(report["verdict"], "pass")

    def test_chain_of_steps_reaches_the_top(self):
        # No single jump clears 240px, but two 120px steps chain.
        mid = {"x": 300, "y": 480, "w": 220}
        top = {"x": 420, "y": 360, "w": 220}
        report = reach_check.check_level(spec(-620.0, [GROUND, mid, top], [{"x": 530, "y": 300}]))
        self.assertEqual(report["verdict"], "pass")
        self.assertTrue(all(p["reachable"] for p in report["platforms"]))

    def test_collectible_floats_too_high(self):
        report = reach_check.check_level(spec(-620.0, [GROUND], [{"x": 200, "y": 300}]))
        self.assertEqual(report["verdict"], "fail")
        self.assertEqual(report["unreachable"]["collectibles"], [0])

    def test_malformed_spec_fails_with_errors(self):
        report = reach_check.check_level({"physics": {"move_speed": 240.0, "jump_velocity": -620.0, "gravity": 1200.0}})
        self.assertFalse(report["ok"])
        self.assertTrue(report["errors"])


if __name__ == "__main__":
    unittest.main()
