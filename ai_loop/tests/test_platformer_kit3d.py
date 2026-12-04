"""B-2406 / B-2407 / B-2408 / B-2409: 3D platformer skeleton kit
(ai_loop/platformer_kit3d.py).

Pins the 2026-12-04 3D comparison experiment's findings: the 3D side
had no skeleton parts (the catalog answered "3d player collect" with
nothing), UZULook was the one asset that clearly earned its place,
reach margins lived in the maker's head, and the shipped game had a
clear panel hanging off-screen -- (952, 564) sized 400x140 in a
1152x648 viewport -- that production verification never saw because
it only checked a visibility flag. The kit must be discoverable with
the experiment's own words, scaffold with the look on, and pass a
verify that runs the 3D reachability gate, a headless engine run,
the real-play check and the UI layout check.
"""

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
REPO = LOOP.parent
sys.path.insert(0, str(LOOP))
import catalog  # noqa: E402
import platformer_kit3d  # noqa: E402
import reach_check_3d  # noqa: E402


class ScaffoldTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name) / "proj"

    def tearDown(self):
        self.tmp.cleanup()

    def test_scaffold_writes_parts_and_auto_verifies_pass(self):
        report = platformer_kit3d.scaffold(str(self.project))
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["verdict"], "pass")
        for rel in ["project.godot", "title.tscn", "main.tscn", "platformer_level_3d.json",
                    "platformer_kit3d/player3d.gd", "platformer_kit3d/collectible3d.gd",
                    "platformer_kit3d/camera_rig.gd", "platformer_kit3d/decor3d.gd",
                    "platformer_kit3d/pickup_effect3d.gd", "platformer_kit3d/game3d.gd",
                    "platformer_kit3d/title3d.gd", "platformer_kit3d/playtest3d.gd",
                    "platformer_kit3d/ui_probe3d.gd"]:
            self.assertTrue((self.project / rel).is_file(), rel)
        # The gates ran as part of scaffold, not as a separate favour.
        self.assertEqual(report["reach_check"]["verdict"], "pass")
        if platformer_kit3d.find_engine_binary():
            self.assertEqual(report["engine_run"]["status"], "pass", report["engine_run"])
            self.assertEqual(report["playtest"]["status"], "pass", report["playtest"])
            self.assertEqual(report["ui_layout"]["status"], "pass", report["ui_layout"])

    def test_numbers_agree_across_preset_python_spec_and_gdscript(self):
        preset = json.loads((LOOP / "presets" / "game" / "platformer3d.json").read_text(encoding="utf-8"))
        for key in ("move_speed", "jump_velocity", "gravity"):
            self.assertEqual(preset[key], platformer_kit3d.PHYSICS[key], key)
        self.assertEqual(preset["look_name"], platformer_kit3d.LOOK["name"])
        self.assertEqual(preset["look_quality"], platformer_kit3d.LOOK["quality"])
        self.assertEqual(preset["look_atmosphere"], platformer_kit3d.LOOK["atmosphere"])
        self.assertEqual(preset["look_clouds"], platformer_kit3d.LOOK["clouds"])
        self.assertEqual(preset["camera_follow_lerp"], platformer_kit3d.CAMERA["follow_lerp"])
        spec = platformer_kit3d.default_level_spec()
        self.assertEqual(spec["physics"], platformer_kit3d.PHYSICS)
        self.assertEqual(spec["look"], platformer_kit3d.LOOK)
        player = (LOOP / "kits" / "platformer3d" / "player3d.gd").read_text(encoding="utf-8")
        for const, key in [("SPEED", "move_speed"), ("JUMP_VELOCITY", "jump_velocity"),
                           ("GRAVITY", "gravity")]:
            m = re.search(rf"const {const} := ([\d.]+)", player)
            self.assertIsNotNone(m, const)
            self.assertEqual(float(m.group(1)), platformer_kit3d.PHYSICS[key], key)
        rig = (LOOP / "kits" / "platformer3d" / "camera_rig.gd").read_text(encoding="utf-8")
        m = re.search(r"const FOLLOW_LERP := ([\d.]+)", rig)
        self.assertIsNotNone(m)
        self.assertEqual(float(m.group(1)), platformer_kit3d.CAMERA["follow_lerp"])

    def test_look_ids_match_the_engine_header(self):
        header = (REPO / "scene" / "3d" / "look_preset_3d.h").read_text(encoding="utf-8")

        def enum_names(body, prefix):
            body = re.sub(r"//[^\n]*", "", body)
            return [n.strip().split("=")[0].strip().lower().removeprefix(prefix)
                    for n in body.split(",") if n.strip()]

        quality = re.search(r"enum Quality \{(.*?)\};", header, re.S).group(1)
        quality_names = enum_names(quality, "quality_")
        self.assertEqual(quality_names, ["high", "standard", "low"])
        for name, idx in platformer_kit3d.LOOK_QUALITY_IDS.items():
            self.assertEqual(quality_names[idx], name)
        atmosphere = re.search(r"enum Atmosphere \{(.*?)\};", header, re.S).group(1)
        atmosphere_names = enum_names(atmosphere, "atmosphere_")
        self.assertEqual(atmosphere_names, ["clear", "humid", "golden_hour", "night"])
        for name, idx in platformer_kit3d.LOOK_ATMOSPHERE_IDS.items():
            self.assertEqual(atmosphere_names[idx], name)

    def test_verify_catches_a_broken_level(self):
        platformer_kit3d.scaffold(str(self.project))
        broken = {
            "format": "uzu-platformer-level-3d/1",
            "physics": dict(platformer_kit3d.PHYSICS),
            "platforms": [
                {"x": 0, "z": 0, "w": 24, "d": 24, "top": 0.0, "h": 1.0},
                {"x": 0, "z": -6, "w": 4, "d": 4, "top": 2.2},
            ],
            "collectibles": [{"x": 0, "y": 3.1, "z": -6}],
            "start_platform": 0,
            "start": {"x": 0, "z": 8},
        }
        (self.project / "platformer_level_3d.json").write_text(json.dumps(broken), encoding="utf-8")
        report = platformer_kit3d.verify(str(self.project))
        self.assertFalse(report["ok"])
        self.assertEqual(report["reach_check"]["verdict"], "fail")

    def test_selftest(self):
        report = platformer_kit3d.selftest()
        self.assertTrue(report["ok"], report)
        self.assertTrue(report["broken_level_detected"])
        self.assertTrue(report["ui_fixture_detected"])
        self.assertEqual(report["ui_fixture_outside"], ["ClearPanel"])
        if platformer_kit3d.find_engine_binary():
            self.assertEqual(report["playtest_status"], "pass")
            self.assertEqual(report["ui_layout_status"], "pass")


class VisualsTest(unittest.TestCase):
    """B-2409: the visual finish is data, like the physics -- the
    post / decor / fx numbers must agree across the preset, the
    Python dicts and the GDScript constants, the default spec must
    carry the decor section the dressing is built from, and the
    new visual parts must stay presentation-only (no physics
    bodies: the gate and the playtest keep seeing the same level).
    """

    def test_visual_numbers_agree_across_preset_python_and_gdscript(self):
        preset = json.loads((LOOP / "presets" / "game" / "platformer3d.json").read_text(encoding="utf-8"))
        for key, value in platformer_kit3d.VISUALS.items():
            self.assertEqual(preset[key], value, key)
        spec = platformer_kit3d.default_level_spec()
        self.assertEqual(spec["decor"], platformer_kit3d.DECOR)
        sources = {
            "game3d.gd": [("POST_GLOW_THRESHOLD", "post_glow_threshold"),
                          ("POST_GLOW_BLOOM", "post_glow_bloom"),
                          ("POST_FOG_BEGIN", "post_fog_begin"),
                          ("POST_FOG_END", "post_fog_end"),
                          ("MOTES", "fx_motes")],
            "decor3d.gd": [("PILLAR_COUNT", "decor_pillar_count"),
                           ("RING_RADIUS_MIN", "decor_ring_radius_min"),
                           ("RING_RADIUS_MAX", "decor_ring_radius_max"),
                           ("PILLAR_HEIGHT_MIN", "decor_pillar_height_min"),
                           ("PILLAR_HEIGHT_MAX", "decor_pillar_height_max"),
                           ("ROCK_COUNT", "decor_rock_count"),
                           ("LAMP_COUNT", "decor_lamp_count")],
            "collectible3d.gd": [("EMISSION_ENERGY", "fx_collectible_emission")],
            "pickup_effect3d.gd": [("DURATION", "fx_effect_seconds"),
                                   ("BURST_COUNT", "fx_burst_count")],
            "player3d.gd": [("LAND_DUST", "fx_land_dust"),
                            ("STEP_DUST", "fx_step_dust")],
        }
        for name, pairs in sources.items():
            source = (LOOP / "kits" / "platformer3d" / name).read_text(encoding="utf-8")
            for const, key in pairs:
                m = re.search(rf"const {const} := ([\d.]+)", source)
                self.assertIsNotNone(m, f"{name}:{const}")
                self.assertEqual(float(m.group(1)), float(platformer_kit3d.VISUALS[key]),
                                 f"{name}:{const}")

    def test_new_visual_parts_are_presentation_only(self):
        for name in ("decor3d.gd", "pickup_effect3d.gd"):
            source = (LOOP / "kits" / "platformer3d" / name).read_text(encoding="utf-8")
            self.assertNotIn("Collision", source, name)
            self.assertNotIn("StaticBody3D", source, name)
            self.assertNotIn("CharacterBody3D", source, name)

    def test_decor_section_does_not_change_the_reach_gate(self):
        spec = platformer_kit3d.default_level_spec()
        with_decor = reach_check_3d.check_level(spec)
        without = dict(spec)
        without.pop("decor")
        self.assertTrue(with_decor["ok"], with_decor)
        self.assertEqual(with_decor["verdict"], reach_check_3d.check_level(without)["verdict"])


class KitSourceGuardTest(unittest.TestCase):
    """The 2D kit's B-2403 lesson, applied to 3D from the start: no
    `:=` whose right-hand side is a Variant-returning call in the kit
    sources (a scaffolded project must start), and the playtest
    driver never writes positions (collection is by body contact
    under simulated input -- the teleport verify is what B-2404
    removed on the 2D side)."""

    def test_no_variant_inference_in_kit_sources(self):
        pattern = re.compile(r":=\s*(JSON\.parse_string|[\w.\[\]]+\.get\()")
        for name in platformer_kit3d.COMPONENTS:
            source = (LOOP / "kits" / "platformer3d" / name).read_text(encoding="utf-8")
            for lineno, line in enumerate(source.splitlines(), 1):
                self.assertIsNone(pattern.search(line), f"{name}:{lineno}: {line.strip()}")

    def test_playtest_driver_never_writes_positions(self):
        source = (LOOP / "kits" / "platformer3d" / "playtest3d.gd").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\.global_position\s*=[^=]", source))
        self.assertIsNone(re.search(r"\.position\s*=[^=]", source))
        self.assertIn("PLAYTEST PASS", source)
        self.assertIn("Input.parse_input_event", source)

    def test_look_dependency_is_one_guarded_classdb_call(self):
        # UZULook is the kit's selling point but a fork class: the
        # dependency must stay behind the ClassDB guard in game3d.gd
        # alone, with the built-in environment as the fallback, and
        # no other kit file may name the class at all.
        for name in platformer_kit3d.COMPONENTS:
            source = (LOOP / "kits" / "platformer3d" / name).read_text(encoding="utf-8")
            if name == "game3d.gd":
                self.assertIn('ClassDB.class_exists("UZULook")', source)
                self.assertIn("class_call_static", source)
                self.assertIn("_apply_fallback_environment", source)
            else:
                self.assertNotIn("UZULook", source, name)


class UiLayoutTest(unittest.TestCase):
    """B-2408: the layout judgement itself, on the evaluation's
    measured fixture and on the kit's structural defaults."""

    def test_experiment_fixture_is_outside(self):
        fixture = platformer_kit3d.UI_FIXTURE_EXPERIMENT
        judged = platformer_kit3d.check_rects(fixture["rects"], fixture["viewport"])
        self.assertFalse(judged["ok"])
        self.assertEqual(judged["outside"], ["ClearPanel"])

    def test_kit_structural_layout_is_inside(self):
        # The kit's layout by construction: a full-rect clear panel
        # and label, the HUD at its fixed offset.
        rects = [
            {"name": "ClearPanel", "x": 0, "y": 0, "w": 1152, "h": 648},
            {"name": "ClearLabel", "x": 0, "y": 0, "w": 1152, "h": 648},
            {"name": "HudLabel", "x": 24, "y": 16, "w": 325, "h": 44},
        ]
        judged = platformer_kit3d.check_rects(rects, (1152, 648))
        self.assertTrue(judged["ok"], judged)


class FontFloorTest(unittest.TestCase):
    """B-2303: the UI text-size floor -- Norman's signifiers and
    Toriyama's at-a-glance readability, mechanised at 20px."""

    def test_small_text_fixture_fails(self):
        judged = platformer_kit3d.check_font_sizes(platformer_kit3d.UI_FONT_FIXTURE_SMALL)
        self.assertFalse(judged["ok"])
        self.assertEqual(judged["too_small"], [{"name": "HudLabel", "font_size": 14}])
        self.assertEqual(judged["minimum"], platformer_kit3d.MIN_FONT_SIZE)

    def test_kit_text_passes(self):
        judged = platformer_kit3d.check_font_sizes(platformer_kit3d.UI_FONT_FIXTURE_KIT)
        self.assertTrue(judged["ok"], judged)

    def test_floor_agrees_with_preset(self):
        preset = json.loads((LOOP / "presets" / "game" / "platformer3d.json").read_text(encoding="utf-8"))
        self.assertEqual(preset["ui_min_font_size"], platformer_kit3d.MIN_FONT_SIZE)

    def test_probe_reports_font_sizes(self):
        # The probe must emit UIFONT lines for text-bearing elements
        # (the Python side cannot judge what it cannot see).
        probe = (LOOP / "kits" / "platformer3d" / "ui_probe3d.gd").read_text(encoding="utf-8")
        self.assertIn("UIFONT", probe)
        self.assertIn('get_theme_font_size("font_size")', probe)


class LegendReviewAttachmentTest(unittest.TestCase):
    """B-2302: the scaffolded project's verify report carries the
    machine legend review, fonts measured by the real probe."""

    def test_scaffold_report_carries_review_and_font_judgement(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = str(Path(tmp) / "proj")
            report = platformer_kit3d.scaffold(project)
            self.assertTrue(report["ok"], report)
            self.assertIn("legend_review", report)
            review = report["legend_review"]
            self.assertFalse(review["affects_gate"])
            self.assertTrue(review["first_fix"]["action"])
            if report["ui_layout"]["status"] == "pass":
                # The probe measured real font sizes and the floor
                # judged them: the kit's smallest text is 22px.
                fonts = report["ui_layout"]["fonts"]
                self.assertTrue(fonts["ok"], fonts)
                sizes = {r["name"]: r.get("font_size") for r in report["ui_layout"]["rects"]}
                self.assertEqual(sizes.get("InfoLabel"), 22)
                self.assertEqual(sizes.get("HudLabel"), 30)
            without = platformer_kit3d.verify(project, review=False)
            self.assertNotIn("legend_review", without)
            self.assertEqual(report["verdict"], without["verdict"])


class CatalogDiscoveryTest(unittest.TestCase):
    """The 3D experiment's zero-hit searches must hit the kit now."""

    @classmethod
    def setUpClass(cls):
        cls.entries = catalog.load_catalog()["entries"]

    def assert_hits_kit(self, query):
        hits = catalog.search(self.entries, query)
        names = {(h["kind"], h["name"]) for h in hits}
        self.assertTrue(
            any(name in names for name in [("script", "platformer_kit3d"), ("cli", "platformer-kit-3d"),
                                           ("preset", "platformer3d"), ("mcp", "platformer_kit_3d")]),
            f"no 3D kit hit for {query!r}: {sorted(names)}")

    def test_zero_hit_searches_now_hit(self):
        for query in ("3d player collect", "3d platformer"):
            self.assert_hits_kit(query)

    def test_reach_gate_3d_is_discoverable(self):
        hits = catalog.search(self.entries, "reachability 3d")
        names = {(h["kind"], h["name"]) for h in hits}
        self.assertTrue(any(name in names for name in [("script", "reach_check_3d"),
                                                       ("cli", "reach-check-3d"),
                                                       ("mcp", "reach_check_3d")]),
                        sorted(names))


class CliTest(unittest.TestCase):
    def run_uzu(self, *argv):
        proc = subprocess.run([sys.executable, str(LOOP / "uzu.py"), *argv],
                              capture_output=True, text=True, timeout=600)
        lines = [l for l in proc.stdout.splitlines() if l.startswith("{")]
        return proc.returncode, json.loads(lines[-1]) if lines else {}

    def test_cli_scaffold_then_reach_check_3d(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = str(Path(tmp) / "proj")
            code, report = self.run_uzu("platformer-kit-3d", project, "scaffold")
            self.assertEqual(code, 0, report)
            self.assertTrue(report["ok"])
            code, report = self.run_uzu("reach-check-3d", project)
            self.assertEqual(code, 0, report)
            self.assertEqual(report["verdict"], "pass")

    def test_cli_reach_check_3d_fails_a_broken_spec_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            broken = {
                "format": "uzu-platformer-level-3d/1",
                "physics": dict(platformer_kit3d.PHYSICS),
                "platforms": [
                    {"x": 0, "z": 0, "w": 24, "d": 24, "top": 0.0, "h": 1.0},
                    {"x": 0, "z": -6, "w": 4, "d": 4, "top": 2.2},
                ],
                "collectibles": [{"x": 0, "y": 3.1, "z": -6}],
                "start_platform": 0,
                "start": {"x": 0, "z": 8},
            }
            path = Path(tmp) / "level3d.json"
            path.write_text(json.dumps(broken), encoding="utf-8")
            code, report = self.run_uzu("reach-check-3d", str(path))
            self.assertEqual(code, 1, report)
            self.assertEqual(report["verdict"], "fail")
            self.assertEqual(report["unreachable"]["platforms"], [1])


if __name__ == "__main__":
    unittest.main()
