"""B-2302 / B-2304: the legend viewpoints inside the production
flow (ai_loop/kit_review.py, legend_review.build_brief).

B-2301 left the Nuwa-distilled viewpoints behind a command nobody
runs mid-build. These tests pin the flow integration: a kit verify
report carries a machine legend review derived from its own
measurements (agreements / splits / the one first fix), the review
never changes the gate verdict and can be turned off, the findings
cite measured numbers, the 3D panel includes the visual axis, and
the idea entry point carries the perspective brief.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import kit_review  # noqa: E402
import legend_review  # noqa: E402
import platformer_kit  # noqa: E402
import platformer_kit3d  # noqa: E402


def report_3d():
    """A verify-shaped report for the default 3D kit level."""
    return {
        "reach_check": {"verdict": "pass", "physics": {"max_jump_height": 1.841}},
        "playtest": {"status": "pass"},
        "ui_layout": {"status": "pass", "rects": [
            {"scene": "title", "name": "TitleLabel", "font_size": 56},
            {"scene": "title", "name": "InfoLabel", "font_size": 22},
            {"scene": "main", "name": "HudLabel", "font_size": 30},
            {"scene": "main", "name": "ClearLabel", "font_size": 40}]},
    }


class KitReviewTest(unittest.TestCase):
    def test_3d_review_shape_and_first_fix(self):
        review = kit_review.build_kit_review(
            "3d", "/tmp/kit-proj", platformer_kit3d.default_level_spec(), report_3d())
        self.assertEqual(review["format"], "uzu-kit-review/1")
        self.assertFalse(review["affects_gate"])
        self.assertIn("InfoLabel", review["first_fix"]["action"])
        # The default kit's smallest text (InfoLabel 22px) is the
        # measured first fix; every finding cites its evidence.
        for finding in review["agreements"] + review["splits"] + review["notes"]:
            self.assertTrue(finding["evidence"], finding)
            self.assertTrue(finding["perspectives"], finding)
        topics = [a["topic"] for a in review["agreements"]]
        self.assertIn("文字が小さめ", topics)
        self.assertIn("ルックが名前で決まっている", topics)
        self.assertIn("段差に余裕がある", topics)  # required worst step is 49%

    def test_3d_panel_includes_visual_axis(self):
        # B-2304: for 3D / look work the auto-selection must reach
        # the visual axis (de Jong / Faucher / Karis).
        review = kit_review.build_kit_review(
            "3d", "/tmp/kit-proj", platformer_kit3d.default_level_spec(), report_3d())
        axes = {p["axis"] for p in review["perspectives"]}
        self.assertIn("visual", axes)

    def test_2d_default_level_splits_on_margin(self):
        report = {"reach_check": {"verdict": "pass",
                                  "physics": {"max_jump_height": 160.167}},
                  "playtest": {"status": "pass"}}
        review = kit_review.build_kit_review(
            "2d", "/tmp/kit-proj", platformer_kit.default_level_spec(), report)
        # The 2D starter's required worst step is 120px of a 160px
        # jump (75%): Miyazaki and Csikszentmihalyi genuinely split.
        self.assertEqual(len(review["splits"]), 1)
        self.assertIn("75%", review["splits"][0]["topic"])
        self.assertTrue(review["first_fix"]["action"])

    def test_reach_failure_becomes_the_first_fix(self):
        report = report_3d()
        report["reach_check"] = {
            "verdict": "fail", "physics": {"max_jump_height": 1.841},
            "unreachable": {"platforms": [5], "collectibles": []}}
        review = kit_review.build_kit_review(
            "3d", "/tmp/kit-proj", platformer_kit3d.default_level_spec(), report)
        self.assertIn("足場5", review["first_fix"]["action"])
        topics = [a["topic"] for a in review["agreements"]]
        self.assertIn("到達できない場所がある", topics)

    def test_skipped_playtest_is_named_not_hidden(self):
        report = report_3d()
        report["playtest"] = {"status": "skipped", "reason": "engine binary not found"}
        review = kit_review.build_kit_review(
            "3d", "/tmp/kit-proj", platformer_kit3d.default_level_spec(), report)
        self.assertEqual([n["topic"] for n in review["notes"]], ["実プレイ未確認"])

    def test_2d_fonts_mirror_the_kit_part(self):
        # KIT_2D_FONTS cites the 2D kit's part constants; pin them
        # against the GDScript so the citation cannot drift.
        source = (LOOP / "kits" / "platformer2d" / "platformer_game.gd").read_text(encoding="utf-8")
        for size in kit_review.KIT_2D_FONTS.values():
            self.assertIn(f'"font_size", {size}', source)


class BriefTest(unittest.TestCase):
    """B-2304: the lightweight perspective brief."""

    def test_brief_shape_is_metadata_only(self):
        brief = legend_review.build_brief("RPG", "物語の導入で仲間と町を巡るRPG。音楽とBGMも作る。")
        self.assertEqual(brief["format"], "uzu-legend-brief/1")
        self.assertTrue(2 <= len(brief["perspectives"]) <= 4)
        for p in brief["perspectives"]:
            self.assertEqual(set(p), {"id", "name", "axis", "axis_name", "watch"})
        # Deterministic: same materials, same panel.
        again = legend_review.build_brief("RPG", "物語の導入で仲間と町を巡るRPG。音楽とBGMも作る。")
        self.assertEqual([p["id"] for p in brief["perspectives"]],
                         [p["id"] for p in again["perspectives"]])

    def test_brief_text_carries_disclaimer_and_names(self):
        text = legend_review.brief_text(None, "3Dのライティングと光と影で見た目を作るゲーム")
        self.assertIn("視点ブリーフ", text)
        self.assertIn(legend_review.DISCLAIMER, text)
        brief = legend_review.build_brief(None, "3Dのライティングと光と影で見た目を作るゲーム")
        for p in brief["perspectives"]:
            self.assertIn(p["name"], text)
        self.assertIn("visual", {p["axis"] for p in brief["perspectives"]})


class IdeaCliTest(unittest.TestCase):
    """B-2304 at the CLI surface: `uzu.py idea` carries the brief."""

    def run_idea(self, *extra):
        proc = subprocess.run(
            [sys.executable, str(LOOP / "uzu.py"), "idea", "--seed", "7", *extra],
            capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        return json.loads(proc.stdout.strip().splitlines()[-1])

    def test_idea_json_carries_legend_brief(self):
        payload = self.run_idea()
        brief = payload["legend_brief"]
        self.assertEqual(brief["format"], "uzu-legend-brief/1")
        self.assertTrue(2 <= len(brief["perspectives"]) <= 4)

    def test_idea_brief_format_appends_viewpoint_section(self):
        proc = subprocess.run(
            [sys.executable, str(LOOP / "uzu.py"), "idea", "--seed", "7",
             "--format", "brief"],
            capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertIn("視点ブリーフ", payload["brief"])


class VerifyAttachmentTest(unittest.TestCase):
    """B-2302 on a real scaffolded project (2D kit): the review is
    attached by default, absent with review=False, and the gate
    verdict is identical either way."""

    def test_review_attached_and_gate_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = str(Path(tmp) / "proj")
            with_review = platformer_kit.scaffold(project)
            self.assertIn("legend_review", with_review)
            review = with_review["legend_review"]
            self.assertEqual(review["format"], "uzu-kit-review/1")
            self.assertFalse(review["affects_gate"])
            self.assertTrue(review["first_fix"]["action"])
            without = platformer_kit.verify(project, review=False)
            self.assertNotIn("legend_review", without)
            self.assertEqual(with_review["verdict"], without["verdict"])
            self.assertEqual(with_review["ok"], without["ok"])


if __name__ == "__main__":
    unittest.main()
