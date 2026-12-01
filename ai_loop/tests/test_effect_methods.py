"""Pin the effect-method table (B-2107).

effect_methods.json is the single declaration of which
methods exist for water / flame / explosion and what each
is for; `look info` surfaces it verbatim. This test pins
the table's shape and cross-checks the method names against
the option values look_tool.gd actually accepts, so the
table cannot drift away from the CLI in silence.
"""

import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
AI_LOOP = os.path.dirname(HERE)

EXPECTED = {
    "water": {"shader", "planar", "env", "cel"},
    "flame": {"shader", "flipbook", "particles"},
    "explosion": {"recipe", "cel", "flipbook"},
}
REQUIRED_KEYS = {"method", "how", "cost", "character", "best_for"}


class EffectMethodsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(AI_LOOP, "effect_methods.json"),
                  encoding="utf-8") as fh:
            cls.table = json.load(fh)
        with open(os.path.join(AI_LOOP, "look_tool.gd"),
                  encoding="utf-8") as fh:
            cls.tool_source = fh.read()

    def test_effects_and_methods(self):
        self.assertEqual(set(self.table), set(EXPECTED))
        for effect, methods in EXPECTED.items():
            entries = self.table[effect]
            self.assertEqual({e["method"] for e in entries}, methods,
                             "%s methods drifted" % effect)

    def test_entry_shape(self):
        for effect, entries in self.table.items():
            for entry in entries:
                self.assertTrue(REQUIRED_KEYS <= set(entry),
                                "%s/%s misses keys" % (
                                    effect, entry.get("method")))
                self.assertTrue(
                    entry["how"].startswith("look "),
                    "%s/%s how must name the command" % (
                        effect, entry["method"]))

    def test_methods_exist_in_the_cli(self):
        # The option values the table advertises must be the
        # ones look_tool.gd validates.
        src = self.tool_source
        for token in ('"env"', '"cel"', '"flipbook"', '"particles"',
                      '"recipe"', '"shader"'):
            self.assertIn(token, src)
        # And the info command must surface the table.
        self.assertIn("effect_methods", src)
        self.assertIn("effect_methods.json", src)


if __name__ == "__main__":
    unittest.main()
