"""B-2401: 2D platformer skeleton kit (ai_loop/platformer_kit.py).

Pins the two findings of the 2026-12-03 comparison experiment: the kit
parts must be discoverable through the catalog with the very words that
used to return zero hits ("2D platformer player", "collect",
"character body"), and a scaffolded project must pass the automatic
verify -- which includes the B-2402 reachability gate, so a broken level
is caught without anyone remembering to run a check.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import catalog  # noqa: E402
import platformer_kit  # noqa: E402


class ScaffoldTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "proj"

    def tearDown(self):
        self.tmp.cleanup()

    def test_scaffold_writes_parts_and_auto_verifies_pass(self):
        report = platformer_kit.scaffold(str(self.project))
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["verdict"], "pass")
        for rel in ["project.godot", "main.tscn", "platformer_level.json",
                    "platformer_kit/player.gd", "platformer_kit/collectible.gd",
                    "platformer_kit/platformer_game.gd"]:
            self.assertTrue((self.project / rel).is_file(), rel)
        # The gate ran as part of scaffold, not as a separate favour.
        self.assertEqual(report["reach_check"]["verdict"], "pass")

    def test_kit_physics_agree_with_the_preset(self):
        preset = json.loads((LOOP / "presets" / "game" / "platformer2d.json").read_text(encoding="utf-8"))
        for key in ("move_speed", "jump_velocity", "gravity"):
            self.assertEqual(preset[key], platformer_kit.PHYSICS[key], key)

    def test_verify_catches_a_broken_level(self):
        platformer_kit.scaffold(str(self.project))
        broken = {
            "format": "uzu-platformer-level/1",
            "physics": {"move_speed": 240.0, "jump_velocity": -540.0, "gravity": 1200.0},
            "platforms": [{"x": 40, "y": 600, "w": 500}, {"x": 300, "y": 476, "w": 220}],
            "collectibles": [{"x": 400, "y": 416}],
            "start_platform": 0,
        }
        (self.project / "platformer_level.json").write_text(json.dumps(broken), encoding="utf-8")
        report = platformer_kit.verify(str(self.project))
        self.assertFalse(report["ok"])
        self.assertEqual(report["reach_check"]["verdict"], "fail")

    def test_selftest(self):
        report = platformer_kit.selftest()
        self.assertTrue(report["ok"], report)
        self.assertTrue(report["broken_level_detected"])


class CatalogDiscoveryTest(unittest.TestCase):
    """The experiment's zero-hit searches must hit the kit now."""

    @classmethod
    def setUpClass(cls):
        cls.entries = catalog.load_catalog()["entries"]

    def assert_hits_kit(self, query):
        hits = catalog.search(self.entries, query)
        names = {(h["kind"], h["name"]) for h in hits}
        self.assertTrue(
            any(name in names for name in [("script", "platformer_kit"), ("cli", "platformer-kit"),
                                           ("preset", "platformer2d"), ("mcp", "platformer_kit")]),
            f"no kit hit for {query!r}: {sorted(names)}")

    def test_zero_hit_searches_now_hit(self):
        for query in ("2D platformer player", "collect", "character body"):
            self.assert_hits_kit(query)

    def test_reach_gate_is_discoverable(self):
        hits = catalog.search(self.entries, "reachability")
        names = {(h["kind"], h["name"]) for h in hits}
        self.assertIn(("script", "reach_check"), names)


class CliTest(unittest.TestCase):
    def run_uzu(self, *argv):
        proc = subprocess.run([sys.executable, str(LOOP / "uzu.py"), *argv],
                              capture_output=True, text=True, timeout=120)
        lines = [l for l in proc.stdout.splitlines() if l.startswith("{")]
        return proc.returncode, json.loads(lines[-1]) if lines else {}

    def test_cli_scaffold_then_reach_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = str(Path(tmp) / "proj")
            code, report = self.run_uzu("platformer-kit", project, "scaffold")
            self.assertEqual(code, 0, report)
            self.assertTrue(report["ok"])
            code, report = self.run_uzu("reach-check", project)
            self.assertEqual(code, 0, report)
            self.assertEqual(report["verdict"], "pass")

    def test_cli_reach_check_fails_a_broken_spec_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = {
                "format": "uzu-platformer-level/1",
                "physics": {"move_speed": 240.0, "jump_velocity": -540.0, "gravity": 1200.0},
                "platforms": [{"x": 40, "y": 600, "w": 500}, {"x": 300, "y": 476, "w": 220}],
                "collectibles": [{"x": 400, "y": 416}],
                "start_platform": 0,
            }
            path = Path(tmp) / "level.json"
            path.write_text(json.dumps(broken), encoding="utf-8")
            code, report = self.run_uzu("reach-check", str(path))
            self.assertEqual(code, 1, report)
            self.assertEqual(report["verdict"], "fail")
            self.assertEqual(report["unreachable"]["platforms"], [1])


if __name__ == "__main__":
    unittest.main()
