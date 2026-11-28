"""B-315: design verification by AI play (ai_loop/design_check.py).

A FakeGame world pins the mechanics without the engine: the player
walks a plane, targets are collected with interact, and a hazard band
kills back to spawn -- narrow enough to detour around (deaths counted,
route still clears), wide enough to be an overpowered hazard (no skill
clears, the unclearable + stuck-point flags fire). A sealed target
stands in for a blocked route: its expectation can never be met.
"""

import sys
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import design_check  # noqa: E402

TARGETS = {"a": (4.0, 0.0), "b": (4.0, 6.0)}


class FakeGame:
    def __init__(self, hazard_half_width=None):
        self.x, self.z = 0.0, 0.0
        self.frame = 0
        self.collected = set()
        self.deaths = 0
        self.last = {}
        self.hazard_half_width = hazard_half_width  # None = no hazard

    def observe(self, state=None, **kw):
        st = {}
        for p in state or []:
            if p == "Main/Player:global_position":
                st[p] = [self.x, 0.0, self.z]
            elif p == "Main:collected":
                st[p] = len(self.collected)
            elif p == "Main:deaths":
                st[p] = self.deaths
            elif p == "Main:cleared":
                st[p] = len(self.collected) >= 2
        return {"frame": self.frame, "state": st, "events": []}

    def step(self, frames=1, press=(), release=(), state=None, image=None):
        import math
        for _ in range(frames):
            self.frame += 1
            if "move_right" in press:
                self.x += 0.35
            if "move_left" in press:
                self.x -= 0.35
            if "move_up" in press:
                self.z -= 0.35
            if "move_down" in press:
                self.z += 0.35
            if self.hazard_half_width is not None and 1.5 <= self.x <= 2.5 \
                    and abs(self.z) <= self.hazard_half_width:
                self.deaths += 1
                self.x, self.z = 0.0, 0.0
            if "interact" in press:
                for name, (tx, tz) in TARGETS.items():
                    if math.hypot(tx - self.x, tz - self.z) < 0.9:
                        self.collected.add(name)
        return self.observe(state=state)


DRIVER = {
    "state": ["Main/Player:global_position", "Main:collected", "Main:cleared"],
    "position": "Main/Player:global_position",
    "success": {"Main:cleared": True},
    "metrics": {"deaths": "Main:deaths", "collected": "Main:collected"},
    "routes": {
        "main": [
            {"name": "a", "goto": [4, 0], "expect": {"Main:collected": 1}},
            {"name": "b", "goto": [4, 6], "expect": {"Main:collected": 2}},
        ],
    },
}


class DesignCheckTest(unittest.TestCase):
    def test_validate(self):
        self.assertEqual(design_check.validate_design_driver(DRIVER), [])
        self.assertTrue(design_check.validate_design_driver({"routes": {}}))
        bad = dict(DRIVER)
        bad["routes"] = {"main": [{"expect": {"x": 1}}]}
        self.assertTrue(any("goto" in e for e in design_check.validate_design_driver(bad)))

    def test_route_clears_without_hazard(self):
        game = FakeGame()
        run = design_check.run_route(game, DRIVER, DRIVER["routes"]["main"])
        self.assertTrue(run["ok"])
        self.assertTrue(all(leg["expect_met"] for leg in run["legs"]))
        self.assertEqual(run["metrics"]["deaths"], 0)
        self.assertGreater(run["frames"], 0)

    def test_narrow_hazard_costs_deaths_but_clears(self):
        game = FakeGame(hazard_half_width=1.0)
        run = design_check.run_route(game, DRIVER, DRIVER["routes"]["main"])
        self.assertTrue(run["ok"])
        self.assertGreaterEqual(run["metrics"]["deaths"], 1)

    def test_overpowered_hazard_is_unclearable_at_all_skills(self):
        per_skill = {}
        for skill in design_check.SKILL_ORDER:
            game = FakeGame(hazard_half_width=8.0)
            run = design_check.run_route(game, DRIVER, DRIVER["routes"]["main"],
                                         skill_name=skill, seed=3)
            self.assertFalse(run["ok"], skill)
            per_skill[skill] = design_check.summarize_runs([run])
        flags = design_check.balance_flags({"skills": per_skill})
        kinds = [f["kind"] for f in flags]
        self.assertIn("unclearable", kinds)
        self.assertIn("stuck_point", kinds)
        stuck = [f for f in flags if f["kind"] == "stuck_point"]
        # The hazard guards leg "a"; downstream legs fail with it.
        self.assertTrue(any(f["leg"] == "a" for f in stuck))

    def test_sealed_target_leg_never_meets_expectation(self):
        legs = [{"name": "sealed", "goto": [4, 0], "expect": {"Main:collected": 3}}]
        game = FakeGame()
        run = design_check.run_route(game, DRIVER, legs)
        self.assertFalse(run["legs"][0]["expect_met"])
        self.assertFalse(design_check._leg_ok(run["legs"][0]))

    def test_summarize_runs_math(self):
        runs = [
            {"ok": True, "frames": 100, "legs": [{"name": "a", "reached": True, "expect_met": True}], "metrics": {"deaths": 1}},
            {"ok": False, "frames": 300, "legs": [{"name": "a", "reached": False, "expect_met": False}], "metrics": {"deaths": 3}},
        ]
        s = design_check.summarize_runs(runs)
        self.assertEqual(s["clear_rate"], 0.5)
        self.assertEqual(s["frames_mean"], 200.0)
        self.assertEqual(s["leg_failures"], {"a": 1})
        self.assertEqual(s["metrics"]["deaths"]["mean"], 2.0)


if __name__ == "__main__":
    unittest.main()
