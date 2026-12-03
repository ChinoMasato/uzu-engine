"""Unit tests for the legend-perspective review (B-2301).

The contract: all 27 viewpoints are bundled with loadable skill
data and cover the hub's four axes, auto-selection is
deterministic, axis-diverse and clamped to 2-4, explicit selection
is honoured and validated, thin materials come back as
"insufficient" (判定不能) with the missing pieces named instead of
a prompt, a ready review's prompt carries the not-the-person
disclaimer, the output template and ONLY the selected viewpoints'
skill texts, and the prompt can be issued verbatim as a fixed-mode
prompt request (B-1327).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import legend_review  # noqa: E402
import prompt_request  # noqa: E402

TEXT = ("横スクロールのアクションゲーム。猫が影を踏んで進む。"
        "影だけが本物で、本体は影についてくる。ボスは自分の真似をする敵。"
        "難易度は高めで、死んでもすぐリトライできるようにする。"
        "タイトル画面と1ステージは完成、エンディングは未実装。")


class LegendReviewTest(unittest.TestCase):
    def test_twentyseven_perspectives_cover_four_axes(self):
        self.assertEqual(len(legend_review.PERSPECTIVES), 27)
        axes = {p["axis"] for p in legend_review.PERSPECTIVES}
        self.assertEqual(axes, set(legend_review.AXES))
        ids = [p["id"] for p in legend_review.PERSPECTIVES]
        self.assertEqual(len(set(ids)), 27)
        for pid in ids:
            self.assertIn("思考オペレーティングシステム",
                          legend_review.load_skill(pid))

    def test_data_dir_matches_master_skill_names(self):
        for p in legend_review.PERSPECTIVES:
            path = os.path.join(legend_review.DATA_DIR,
                                f"{p['id']}-perspective", "SKILL.md")
            self.assertTrue(os.path.exists(path), path)
        hub = os.path.join(legend_review.DATA_DIR,
                           "game-creator-perspectives", "SKILL.md")
        procedure = os.path.join(legend_review.DATA_DIR,
                                 "legend-perspective-review", "SKILL.md")
        self.assertTrue(os.path.exists(hub))
        self.assertTrue(os.path.exists(procedure))

    def test_selection_is_deterministic_and_axis_diverse(self):
        a = legend_review.select_perspectives("アクション", TEXT)
        b = legend_review.select_perspectives("アクション", TEXT)
        self.assertEqual(a, b)
        self.assertTrue(2 <= len(a) <= 4)
        axes = [legend_review.BY_ID[pid]["axis"] for pid in a]
        self.assertEqual(len(set(axes)), len(axes))
        # The text is about shadows, mimic enemies, death and retry:
        # Miyazaki (difficulty / retry) must be in the panel.
        self.assertIn("miyazaki", a)

    def test_selection_count_is_clamped(self):
        self.assertEqual(len(legend_review.select_perspectives(count=1)), 2)
        self.assertEqual(len(legend_review.select_perspectives(count=9)), 4)
        self.assertEqual(len(legend_review.select_perspectives(count=4)), 4)

    def test_explicit_selection_and_unknown_id(self):
        picked = legend_review.select_perspectives(
            explicit=["yokoo", "sakaguchi", "yokoo"])
        self.assertEqual(picked, ["yokoo", "sakaguchi"])
        with self.assertRaises(ValueError):
            legend_review.select_perspectives(explicit=["nobody"])
        with self.assertRaises(ValueError):
            legend_review.load_skill("nobody")

    def test_thin_materials_are_insufficient(self):
        r = legend_review.build_review(subject=None, genre=None, text=None)
        self.assertEqual(r["verdict"], "insufficient")
        self.assertIsNone(r["prompt"])
        self.assertTrue(any("作品名" in m for m in r["materials"]["missing"]))
        r2 = legend_review.build_review(subject="題名だけ", text="短い")
        self.assertEqual(r2["verdict"], "insufficient")
        self.assertTrue(any("短い" in m for m in r2["materials"]["missing"]))

    def test_ready_review_shape_and_prompt(self):
        r = legend_review.build_review(subject="影の猫", genre="アクション",
                                       text=TEXT)
        self.assertEqual(r["format"], "uzu-game-review/1")
        self.assertEqual(r["verdict"], "ready")
        self.assertIn("本人の見解ではなく", r["disclaimer"])
        prompt = r["prompt"]
        for marker in ("本人の見解ではなく", "視点ごとの指摘",
                       "みんなが同じことを言っている点",
                       "意見が分かれた点", "まず直す1つ", "判定不能"):
            self.assertIn(marker, prompt)
        # Only the selected viewpoints' skills are embedded.
        selected_names = {p["name"] for p in r["perspectives"]}
        for p in legend_review.PERSPECTIVES:
            marker = f"# {p['name']} · 思考オペレーティングシステム"
            if p["name"] in selected_names:
                self.assertIn(marker, prompt)
            else:
                self.assertNotIn(marker, prompt)

    def test_prompt_request_is_valid_fixed_mode(self):
        req = legend_review.make_prompt_request(
            "影の猫", "アクション", TEXT, "review-test-1",
            explicit=["miyazaki", "sakurai"])
        prompt_request.validate_request(req)
        self.assertEqual(req["mode"], "fixed")
        self.assertEqual(req["kind"], "game-review")
        self.assertIn("宮崎英高", req["prompt"])
        with self.assertRaises(ValueError):
            legend_review.make_prompt_request("x", None, None, "review-test-2")


if __name__ == "__main__":
    unittest.main()
