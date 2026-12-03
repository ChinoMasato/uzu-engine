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
                    "platformer_kit/platformer_game.gd", "platformer_kit/playtest.gd",
                    "platformer_kit/pickup_effect.gd"]:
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
        # B-2404: the selftest also proves the real-play check passes
        # the shipped level and fails the evaluation fixture.
        self.assertIn(report["playtest_status"], ("pass", "skipped"))
        self.assertTrue(report["eval_fixture_detected"])
        if platformer_kit.find_engine_binary():
            self.assertEqual(report["playtest_status"], "pass")
            self.assertEqual(report["eval_playtest_status"], "fail")


class KitSourceGuardTest(unittest.TestCase):
    """B-2403: the kit ships GDScript the target fork binary must parse.
    The re-experiment found platformer_game.gd inferring a variable's
    type from JSON.parse_string (a Variant) -- a warning treated as an
    error, so a scaffolded project did not start at all. Pin the class
    of bug statically: no `:=` whose right-hand side is a Variant-
    returning call (JSON.parse_string / Dictionary.get) in the kit."""

    def test_no_variant_inference_in_kit_sources(self):
        import re
        pattern = re.compile(r":=\s*(JSON\.parse_string|[\w.\[\]]+\.get\()")
        for name in platformer_kit.COMPONENTS:
            source = (LOOP / "kits" / "platformer2d" / name).read_text(encoding="utf-8")
            for lineno, line in enumerate(source.splitlines(), 1):
                self.assertIsNone(pattern.search(line), f"{name}:{lineno}: {line.strip()}")


class EngineRunTest(unittest.TestCase):
    """B-2403: verify carries a headless engine-run step. With a binary
    it must pass on the shipped kit and fail on the parse error the
    re-experiment hit; without a binary it must report "skipped" and
    leave the rest of the gate standing."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "proj"

    def tearDown(self):
        self.tmp.cleanup()

    def test_verify_reports_engine_run(self):
        report = platformer_kit.scaffold(str(self.project))
        engine = report["engine_run"]
        if platformer_kit.find_engine_binary():
            self.assertEqual(engine["status"], "pass", engine)
            self.assertTrue(engine["ran"])
        else:
            self.assertEqual(engine["status"], "skipped", engine)
        self.assertTrue(report["ok"], report)

    def test_engine_run_catches_the_re_experiment_parse_error(self):
        if not platformer_kit.find_engine_binary():
            self.skipTest("no engine binary in this environment")
        platformer_kit.scaffold(str(self.project))
        game = self.project / "platformer_kit" / "platformer_game.gd"
        source = game.read_text(encoding="utf-8")
        self.assertIn("var parsed: Variant = JSON.parse_string", source)
        game.write_text(source.replace("var parsed: Variant = JSON.parse_string",
                                       "var parsed := JSON.parse_string"), encoding="utf-8")
        report = platformer_kit.verify(str(self.project))
        self.assertFalse(report["ok"])
        self.assertEqual(report["engine_run"]["status"], "fail", report["engine_run"])
        self.assertTrue(any("Parse Error" in e for e in report["engine_run"]["errors"]))

    def test_missing_binary_skips_without_failing(self):
        platformer_kit.scaffold(str(self.project))
        original = platformer_kit.find_engine_binary
        platformer_kit.find_engine_binary = lambda: None
        try:
            report = platformer_kit.verify(str(self.project))
        finally:
            platformer_kit.find_engine_binary = original
        self.assertEqual(report["engine_run"]["status"], "skipped")
        self.assertFalse(report["engine_run"]["ran"])
        self.assertIn("not found", report["engine_run"]["reason"])
        self.assertTrue(report["ok"], report)

    def test_selftest_reports_engine_run_status(self):
        report = platformer_kit.selftest()
        self.assertTrue(report["ok"], report)
        self.assertIn(report["engine_run_status"], ("pass", "skipped"))


class PlaytestVisualTest(unittest.TestCase):
    """B-2404: verify gains a real-play step, and the kit ships
    presentation defaults. The quality evaluation
    (exp-uzu-vs-godot-20261203/quality/EVALUATION.md) found the
    hand-written experiment game physically impossible to finish
    (jump -520, ~113px, against a 130px step) while its teleport-collect
    verify passed, and the kit game weakest on looks (default grey
    background, small HUD label, clear text over a platform)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "proj"

    def tearDown(self):
        self.tmp.cleanup()

    def test_verify_reports_playtest_pass_on_the_shipped_level(self):
        report = platformer_kit.scaffold(str(self.project))
        playtest = report["playtest"]
        if platformer_kit.find_engine_binary():
            self.assertEqual(playtest["status"], "pass", playtest)
            self.assertTrue(playtest["ran"])
        else:
            self.assertEqual(playtest["status"], "skipped", playtest)
        self.assertTrue(report["ok"], report)

    def test_playtest_fails_the_evaluation_fixture(self):
        if not platformer_kit.find_engine_binary():
            self.skipTest("no engine binary in this environment")
        platformer_kit.scaffold(str(self.project))
        player = self.project / "platformer_kit" / "player.gd"
        source = player.read_text(encoding="utf-8")
        self.assertIn("const JUMP_VELOCITY := -620.0", source)
        player.write_text(source.replace("const JUMP_VELOCITY := -620.0",
                                         "const JUMP_VELOCITY := -520.0"), encoding="utf-8")
        fixture = {
            "format": "uzu-platformer-level/1",
            "physics": {"move_speed": 240.0, "jump_velocity": -520.0, "gravity": 1200.0},
            "platforms": [{"x": 40, "y": 600, "w": 500}, {"x": 300, "y": 470, "w": 220}],
            "collectibles": [{"x": 400, "y": 410}],
            "start_platform": 0,
        }
        (self.project / "platformer_level.json").write_text(json.dumps(fixture), encoding="utf-8")
        report = platformer_kit.verify(str(self.project))
        self.assertFalse(report["ok"])
        self.assertEqual(report["reach_check"]["verdict"], "fail")
        self.assertEqual(report["playtest"]["status"], "fail", report["playtest"])
        self.assertTrue(any("PLAYTEST FAIL" in f for f in report["playtest"]["failures"]))

    def test_missing_binary_playtest_skips_without_failing(self):
        platformer_kit.scaffold(str(self.project))
        original = platformer_kit.find_engine_binary
        platformer_kit.find_engine_binary = lambda: None
        try:
            report = platformer_kit.verify(str(self.project))
        finally:
            platformer_kit.find_engine_binary = original
        self.assertEqual(report["playtest"]["status"], "skipped")
        self.assertFalse(report["playtest"]["ran"])
        self.assertIn("not found", report["playtest"]["reason"])
        self.assertTrue(report["ok"], report)

    def test_playtest_driver_never_writes_the_player_position(self):
        import re
        source = (LOOP / "kits" / "platformer2d" / "playtest.gd").read_text(encoding="utf-8")
        # Collection must be by body contact under simulated input:
        # no position writes anywhere in the driver (the teleport
        # verify is exactly what B-2404 removes).
        self.assertIsNone(re.search(r"\.global_position\s*=[^=]", source))
        self.assertIsNone(re.search(r"\.position\s*=[^=]", source))
        self.assertIn("PLAYTEST PASS", source)
        self.assertIn("Input.parse_input_event", source)

    def test_visual_defaults_in_spec_preset_and_game_source(self):
        spec = platformer_kit.default_level_spec()
        self.assertEqual(spec["background"], platformer_kit.BACKGROUND)
        preset = json.loads((LOOP / "presets" / "game" / "platformer2d.json").read_text(encoding="utf-8"))
        self.assertEqual(preset["background_top"], platformer_kit.BACKGROUND["top"])
        self.assertEqual(preset["background_bottom"], platformer_kit.BACKGROUND["bottom"])
        game = (LOOP / "kits" / "platformer2d" / "platformer_game.gd").read_text(encoding="utf-8")
        self.assertIn("GradientTexture2D", game)  # background, not the default grey
        self.assertIn('"font_size", 28', game)  # HUD counter size
        self.assertIn('"font_size", 44', game)  # clear overlay size
        self.assertIn("clear_panel", game)  # dim overlay behind the clear text
        self.assertIn("_pick_start", game)  # headroom-aware start position

    def test_default_level_start_spot_has_clear_headroom(self):
        # Mirror of platformer_game._pick_start's rule on the shipped
        # spec data: at the start platform's centre, no other platform
        # may hang within the 200px band overhead.
        spec = platformer_kit.default_level_spec()
        platforms = spec["platforms"]
        start = platforms[spec["start_platform"]]
        cx = start["x"] + start["w"] / 2.0
        for j, p in enumerate(platforms):
            if j == spec["start_platform"]:
                continue
            if p["y"] < start["y"] and p["y"] > start["y"] - 200.0:
                self.assertFalse(cx + 14.0 > p["x"] and cx - 14.0 < p["x"] + p["w"],
                                 f"platform {j} hangs over the start spot")


class LookJuiceTest(unittest.TestCase):
    """B-2405: the kit carries a named look and pickup feedback by
    default. The quality evaluation scored the kit game weakest on
    looks / feedback (4/10) while the hand-written entry won that one
    item with a faced player, glowing swaying lights and a pickup
    effect; B-2404 had only raised the floor (gradient background,
    HUD, clear overlay). The look numbers live in exactly one place
    per layer -- platformer_kit.LOOK / LOOK_ANIM, the preset JSON and
    the GDScript defaults -- and these tests pin their agreement."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "proj"

    def tearDown(self):
        self.tmp.cleanup()

    def test_look_agrees_across_preset_python_and_spec(self):
        preset = json.loads((LOOP / "presets" / "game" / "platformer2d.json").read_text(encoding="utf-8"))
        self.assertEqual(preset["look_name"], platformer_kit.LOOK["name"])
        for key, value in platformer_kit.LOOK.items():
            if key == "name":
                continue
            self.assertEqual(preset[f"look_{key}"], value, key)
        for key, value in platformer_kit.LOOK_ANIM.items():
            self.assertEqual(preset[key], value, key)
        spec = platformer_kit.default_level_spec()
        self.assertEqual(spec["look"], platformer_kit.LOOK)

    def test_game_source_paints_the_look_and_fires_feedback(self):
        game = (LOOP / "kits" / "platformer2d" / "platformer_game.gd").read_text(encoding="utf-8")
        for key, value in platformer_kit.LOOK.items():
            if key == "name":
                continue
            self.assertIn(f'"{key}": "{value}"', game, key)
        self.assertIn("pickup_effect.gd", game)  # effect part is preloaded
        self.assertIn("_make_player_visual", game)  # faced player, not a bare rect
        self.assertIn("_spawn_pickup_effect", game)
        self.assertIn('"platform_top"', game)  # lit platform edge is painted

    def test_collectible_and_effect_numbers_agree_with_the_preset(self):
        import re
        collectible = (LOOP / "kits" / "platformer2d" / "collectible.gd").read_text(encoding="utf-8")
        for const, key in [("PULSE_SCALE", "collectible_pulse_scale"),
                           ("PULSE_PERIOD", "collectible_pulse_period"),
                           ("SWAY_PX", "collectible_sway_px")]:
            m = re.search(rf"const {const} := ([\d.]+)", collectible)
            self.assertIsNotNone(m, const)
            self.assertEqual(float(m.group(1)), platformer_kit.LOOK_ANIM[key], key)
        effect = (LOOP / "kits" / "platformer2d" / "pickup_effect.gd").read_text(encoding="utf-8")
        m = re.search(r"const DURATION := ([\d.]+)", effect)
        self.assertIsNotNone(m)
        self.assertEqual(float(m.group(1)), platformer_kit.LOOK_ANIM["pickup_effect_seconds"])
        # The pulse moves the drawing only: the collision circle the
        # gate and the playtest rely on keeps its radius and centre.
        self.assertIn("circle.radius = 14.0", collectible)

    def test_scaffold_writes_the_effect_part_and_the_look_spec(self):
        report = platformer_kit.scaffold(str(self.project))
        self.assertTrue(report["ok"], report)
        self.assertTrue((self.project / "platformer_kit" / "pickup_effect.gd").is_file())
        spec = json.loads((self.project / "platformer_level.json").read_text(encoding="utf-8"))
        self.assertEqual(spec["look"], platformer_kit.LOOK)
        # The three-stage gate still passes with the look in place.
        self.assertEqual(report["reach_check"]["verdict"], "pass")
        if platformer_kit.find_engine_binary():
            self.assertEqual(report["playtest"]["status"], "pass", report["playtest"])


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
