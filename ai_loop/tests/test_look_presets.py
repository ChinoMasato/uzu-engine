"""Unit tests for ai_loop/look_presets.py (B-1603, B-1903)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import look_presets


class PresetTest(unittest.TestCase):
    def test_fighter_values_are_pinned(self):
        # The combination measured on the fighter title (B-1603):
        # glow 0.8, darkened corners 0.3, film grain 0.25.
        values = look_presets.film_values()
        self.assertEqual(values["glow"]["intensity"], 0.8)
        self.assertEqual(values["vignette"]["strength"], 0.3)
        self.assertEqual(values["grain"]["amount"], 0.25)

    def test_preset_declaration_shape(self):
        preset = look_presets.get_preset("film")
        self.assertEqual(preset["format"], "uzu-look-presets/1")
        for section in ("glow", "vignette", "grain", "color"):
            self.assertIn(section, preset["values"])
        for effect in ("halation", "chromatic_aberration",
                       "masked_bloom"):
            self.assertIn(effect, preset["extensions"])
        self.assertIn("Compatibility", str(preset["renderer_notes"]))

    def test_glass_preset_shape(self):
        preset = look_presets.get_preset("glass")
        values = preset["values"]
        # The B-731 contract: mostly transparent, crisp
        # reflection, a real fresnel rim, refraction declared.
        self.assertLess(values["alpha"], 0.35)
        self.assertLess(values["roughness"], 0.1)
        self.assertEqual(values["metallic"], 0.0)
        self.assertGreater(values["rim"], 0.5)
        self.assertGreater(values["refraction_scale"], 0.0)
        self.assertIn("Compatibility", str(preset["renderer_notes"]))

    def test_kuwahara_gate_declaration(self):
        preset = look_presets.get_preset("kuwahara")
        values = preset["values"]
        self.assertEqual(values["renderer"], "forward_plus")
        self.assertGreater(values["radius"], 0)
        # The B-1904 budget guide: 2 ms at 1080p on an RTX 4050.
        self.assertEqual(values["budget_ms_at_1080p"], 2.0)
        # The adopted radius is the one whose measured cost fits.
        measured = values["measured_ms_at_1080p"]
        self.assertEqual(values["radius"], 3)
        self.assertLessEqual(measured[str(values["radius"])],
                             values["budget_ms_at_1080p"])
        self.assertGreater(measured["4"], values["budget_ms_at_1080p"])
        self.assertIn("Forward+", str(preset["renderer_notes"]))

    def test_unknown_preset_raises(self):
        with self.assertRaises(look_presets.LookPresetError):
            look_presets.get_preset("nope")

    def test_overrides_apply_and_validate(self):
        values = look_presets.film_values(
            {"grain.amount": 0.5, "color.levels": 12,
             "extensions.halation.enabled": True})
        self.assertEqual(values["grain"]["amount"], 0.5)
        self.assertEqual(values["color"]["levels"], 12)
        self.assertTrue(values["extensions"]["halation"]["enabled"])
        with self.assertRaises(look_presets.LookPresetError):
            look_presets.film_values({"grain.amount": 2.0})
        with self.assertRaises(look_presets.LookPresetError):
            look_presets.film_values({"bogus.key": 1.0})

    def test_extensions_default_off(self):
        values = look_presets.film_values()
        for effect in values["extensions"].values():
            self.assertFalse(effect["enabled"])

    def test_anime_preset_shape(self):
        preset = look_presets.get_preset("anime")
        cel = preset["values"]["cel"]
        # The cel/paint contract (B-1901): 3-step shading from
        # declared tints, no computed shadows on cel side, blob
        # grounding, fixed (unshaded) paint side.
        self.assertLess(cel["shadow_threshold"],
                        cel["highlight_threshold"])
        self.assertFalse(cel["cast_shadow"])
        self.assertEqual(len(cel["shadow_tint"]), 3)
        self.assertEqual(len(cel["highlight_tint"]), 3)
        self.assertEqual(preset["values"]["paint"]["shading"],
                         "unshaded")
        steps = preset["values"]["stepped_motion"]
        self.assertEqual((steps["character_fps"], steps["prop_fps"],
                          steps["vfx_fps"]), (24, 12, 6))
        self.assertIn("Compatibility", str(preset["renderer_notes"]))


if __name__ == "__main__":
    unittest.main()
