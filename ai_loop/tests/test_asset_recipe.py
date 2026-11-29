"""Tests for ai_loop/asset_recipe.py (BACKLOG B-1804)."""

import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import asset_recipe  # noqa: E402

REQUIRED_FIELDS = ("id", "kind", "title", "when", "requires_caps",
                   "steps", "postprocess", "import_to", "verify",
                   "license_notes", "fallback")


class CatalogTest(unittest.TestCase):
    def test_recipes_have_all_fields_and_unique_ids(self):
        ids = [r["id"] for r in asset_recipe.RECIPES]
        self.assertEqual(len(ids), len(set(ids)))
        for r in asset_recipe.RECIPES:
            for field in REQUIRED_FIELDS:
                self.assertIn(field, r, (r["id"], field))
            self.assertTrue(r["steps"], r["id"])
            for step in r["steps"]:
                self.assertIn("do", step)
                self.assertTrue("tool" in step or "command" in step,
                                (r["id"], step))

    def test_all_kinds_covered_with_fallback_depth(self):
        kinds = {}
        for r in asset_recipe.RECIPES:
            kinds.setdefault(r["kind"], []).append(r["id"])
        for kind in ("texture", "image", "model", "sfx", "bgm"):
            self.assertIn(kind, kinds)
        # texture and image have a no-generation route to fall back to
        self.assertGreaterEqual(len(kinds["texture"]), 2)
        self.assertGreaterEqual(len(kinds["image"]), 3)

    def test_fallback_references_exist(self):
        ids = {r["id"] for r in asset_recipe.RECIPES}
        for r in asset_recipe.RECIPES:
            if r["fallback"] is not None:
                self.assertIn(r["fallback"], ids, r["id"])

    def test_requires_caps_use_the_known_vocabulary(self):
        import agent_caps
        for r in asset_recipe.RECIPES:
            for cap in r["requires_caps"]:
                self.assertIn(cap, agent_caps.KNOWN_CAPABILITIES,
                              (r["id"], cap))


class PlanTest(unittest.TestCase):
    def test_texture_with_image_gen_composes_prompt_and_steps(self):
        result = asset_recipe.plan(
            "texture", profile=("image_gen",),
            params={"subject": "weathered oak planks",
                    "material_detail": "visible grain and knots",
                    "project": "myproj", "name": "oak",
                    "image": "oak.png", "work_dir": "out"})
        self.assertEqual(result["recipe_id"], "texture-pbr-from-image")
        self.assertTrue(result["available"])
        self.assertIn("weathered oak planks", result["prompt"])
        self.assertNotIn("$subject", result["prompt"])
        commands = " ".join(s.get("command", "")
                             for s in result["steps"])
        self.assertIn("pbrmake", commands)
        self.assertIn("res://materials/oak", result["import_to"])

    def test_texture_without_caps_falls_back_to_procedural(self):
        result = asset_recipe.plan("texture", profile=())
        self.assertEqual(result["recipe_id"],
                         "texture-procedural-preset")
        self.assertTrue(result["available"])

    def test_image_without_caps_uses_prompt_request(self):
        result = asset_recipe.plan("image", profile=())
        self.assertEqual(result["recipe_id"], "prompt-request-image")
        self.assertTrue(result["available"])

    def test_model_without_browser_is_unavailable_with_missing(self):
        result = asset_recipe.plan("model", profile=())
        self.assertFalse(result["available"])
        self.assertEqual(result["missing_caps"], ["browser"])

    def test_unknown_kind_and_recipe_raise(self):
        with self.assertRaises(asset_recipe.RecipeError):
            asset_recipe.plan("video")
        with self.assertRaises(asset_recipe.RecipeError):
            asset_recipe.get_recipe("no-such-recipe")


class CliTest(unittest.TestCase):
    def test_list_and_plan_cli(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = asset_recipe.main(["list", "--kind", "sfx"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertTrue(data["ok"])
        self.assertEqual([r["id"] for r in data["recipes"]],
                         ["sfx-lumina"])
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = asset_recipe.main(
                ["plan", "bgm", "--param", "project=demo",
                 "--param", "preset=village"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["recipe_id"], "bgm-music-gen")
        commands = " ".join(s.get("command", "")
                             for s in data["steps"])
        self.assertIn("music-gen demo", commands)


if __name__ == "__main__":
    unittest.main()
