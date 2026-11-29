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


if __name__ == "__main__":
    unittest.main()
