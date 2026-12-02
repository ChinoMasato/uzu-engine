"""Unit tests for the game idea generator (B-2201).

The contract: every pooled theme and twist carries a hand-written
conversion hint (no silent generic fallback for pooled content), a
seed draws deterministically, the conversion always carries the A/B
questions, the irreplaceable point, all five fun layers and the
three checks, and the build brief can be issued verbatim as a
fixed-mode prompt request (B-1327).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import game_idea  # noqa: E402
import prompt_request  # noqa: E402


class GameIdeaTest(unittest.TestCase):
    def test_pools_and_hint_coverage(self):
        self.assertEqual(len(game_idea.BASES), 50)
        self.assertEqual(len(game_idea.THEMES), 60)
        self.assertEqual(len(game_idea.TWISTS), 40)
        self.assertEqual(set(game_idea.THEME_PLAY), set(game_idea.THEMES))
        self.assertEqual(set(game_idea.TWIST_SYSTEM), set(game_idea.TWISTS))

    def test_draw_is_deterministic(self):
        self.assertEqual(game_idea.draw(42), game_idea.draw(42))
        self.assertNotEqual(game_idea.draw(42), game_idea.draw(43))

    def test_conversion_shape(self):
        c = game_idea.convert("レース", "猫", "影だけが本物")
        self.assertEqual(c["format"], "uzu-game-idea/1")
        self.assertTrue(c["theme_known"] and c["system_known"])
        self.assertIn("机の上の物", c["theme_only_play"])
        self.assertEqual(set(c["layers"]), {"1_see_hear", "2_touch", "3_arranged",
                                            "4_primitive", "5_brain_feels"})
        self.assertEqual(len(c["checks"]), 3)
        self.assertIn("差し替えたら成立しない", c["irreplaceable_point"])

    def test_unknown_inputs_fall_back_to_fill_in(self):
        c = game_idea.convert("パズル", "未知のテーマ", "未知のひねり")
        self.assertFalse(c["theme_known"])
        self.assertFalse(c["system_known"])
        self.assertIn("要記入", c["theme_only_play"])

    def test_brief_carries_conversion_and_twist(self):
        brief = game_idea.build_brief("鬼ごっこ", "猫", "影が先に動く")
        for marker in ("影が先に動く", "問いA", "問いB", "代わりがきかない一点",
                       "面白さのレイヤーチェック", "無理やり尖らせ"):
            self.assertIn(marker, brief)

    def test_worksheet_has_blanks(self):
        sheet = game_idea.worksheet_text("パズル", "図書館", "音だけで進む")
        self.assertIn("自分の答え", sheet)
        self.assertIn("[ ] 4 プリミティブ", sheet)

    def test_prompt_request_is_valid_fixed_mode(self):
        req = game_idea.make_prompt_request("レース", "猫", "影だけが本物", "idea-test-1")
        prompt_request.validate_request(req)
        self.assertEqual(req["mode"], "fixed")
        self.assertIn("影だけが本物", req["prompt"])
        self.assertIn("ゲーム制作ブリーフ", req["prompt"])

    def test_generate_seed_matches_external_tool_draw(self):
        # Same seed as the external v3 tool's verified draw.
        r = game_idea.generate(seed=42)
        self.assertEqual(r["combination"],
                         {"base": "オークション", "theme": "江戸時代",
                          "twist": "時間が止まる・巻き戻る"})


if __name__ == "__main__":
    unittest.main()
