"""Output-diet tests (B-2501): per-command help and catalog output size.

The contract, from the 2026-12-03 AI-optimisation experiment
(~/workspace/exp-ai-opt-20261203/REPORT.md): the AI layer printed
~72,000 characters for three small tasks, ~60% of it the 22,175-char
full usage text repeated for every --help, plus ~4,500 chars per
catalog search with every form (cli/mcp/preset/script) of a feature
printed in full. So:

- `uzu.py <cmd> --help` prints that command's usage only; the top
  level prints a short index of command names. Nothing prints the
  whole module docstring anymore.
- Catalog matches are grouped by feature (one representative, the
  other forms as a short forms/also note); --full restores the raw
  entries, --compact returns name + one-line description only.
- A multi-word catalog search that matches nothing falls back to
  flagged partial matches instead of a bare 0.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))

import catalog  # noqa: E402

FULL_USAGE_CHARS = 22175  # The pre-B-2501 --help output, for scale.


class HelpDietTest(unittest.TestCase):
    def run_cli(self, *argv):
        return subprocess.run([sys.executable, str(LOOP / "uzu.py"), *argv],
                              capture_output=True, text=True, timeout=120)

    def test_top_level_help_is_a_short_index(self):
        proc = self.run_cli("--help")
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        self.assertIn("commands:", proc.stdout)
        self.assertIn("engine", proc.stdout)
        self.assertLess(len(proc.stdout), FULL_USAGE_CHARS // 10)
        self.assertNotIn("Environment:", proc.stdout)

    def test_bare_invocation_prints_the_short_index(self):
        proc = self.run_cli()
        self.assertEqual(proc.returncode, 2)
        self.assertLess(len(proc.stdout), FULL_USAGE_CHARS // 10)

    def test_command_help_is_that_command_only(self):
        for tool, own, other in (("engine", "uzu.py engine", "uzu.py look"),
                                 ("look", "uzu.py look", "uzu.py engine"),
                                 ("build", "--spec-set", "uzu.py catalog")):
            proc = self.run_cli(tool, "--help")
            self.assertEqual(proc.returncode, 0, f"{tool}: {proc.stderr[-300:]}")
            self.assertIn(own, proc.stdout, tool)
            self.assertNotIn(other, proc.stdout, tool)
            self.assertLess(len(proc.stdout), 1000, tool)

    def test_delegated_tool_help_is_answered_by_main(self):
        # catalog used to treat "--help" as a search word.
        proc = self.run_cli("catalog", "--help")
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        self.assertIn("uzu.py catalog", proc.stdout)
        self.assertLess(len(proc.stdout), 1000)

    def test_unknown_tool_gets_the_short_index_on_stderr(self):
        proc = self.run_cli("no-such-tool")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("commands:", proc.stderr)
        self.assertLess(len(proc.stderr), FULL_USAGE_CHARS // 10)

    def test_bare_command_prints_its_own_usage_on_stderr(self):
        proc = self.run_cli("engine")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("uzu.py engine", proc.stderr)
        self.assertLess(len(proc.stderr), 1000)


class CatalogDietTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = catalog.load_catalog()["entries"]

    def run_catalog(self, *words):
        process = subprocess.run(
            [sys.executable, str(LOOP / "uzu.py"), "catalog", *words],
            capture_output=True, text=True, check=False)
        return process.returncode, json.loads(process.stdout), len(process.stdout)

    def test_forms_of_one_feature_collapse(self):
        rc, result, chars = self.run_catalog("platformer", "collect")
        self.assertEqual(rc, 0)
        # B-2406: the 3D kit family (platformer-kit-3d, reach-check-3d,
        # platformer3d) legitimately matches the same words, so the
        # raw matches grew 6 -> 11 and the groups 3 -> 6; the diet
        # property being pinned is the collapse itself.
        self.assertEqual(result["entries_matched"], 11)
        self.assertEqual(result["count"], 6)
        kit = next(m for m in result["matches"] if m["name"] == "platformer-kit")
        self.assertEqual(set(kit["forms"]), {"cli", "mcp", "script"})
        self.assertEqual({a["name"] for a in kit["also"]}, {"platformer_kit"})
        # B-2302/B-2303: both kit families' descriptions legitimately
        # grew (the machine legend review attachment and the UI
        # text-size floor are documented on the same entries), and
        # the measured output is 6,161 chars; the bound moves with
        # the recorded reason, as it did for B-2406.
        self.assertLess(chars, 6300)  # was 4,469 before B-2501; the 2D family alone was under 3,000 before B-2406

    def test_full_flag_returns_raw_entries(self):
        rc, result, _ = self.run_catalog("platformer", "collect", "--full")
        self.assertEqual(rc, 0)
        self.assertEqual(result["count"], 11)  # 6 before B-2406 added the 3D kit family
        self.assertNotIn("entries_matched", result)
        self.assertTrue(all("forms" not in m for m in result["matches"]))

    def test_compact_is_name_and_one_line_only(self):
        rc, result, chars = self.run_catalog("platformer", "collect", "--compact")
        self.assertEqual(rc, 0)
        for m in result["matches"]:
            self.assertLessEqual(set(m), {"name", "kind", "description", "forms"})
            self.assertLessEqual(len(m["description"]), 123)
            self.assertNotIn("\n", m["description"])
        self.assertLess(chars, 1400)  # was under 1,000 before B-2406 added the 3D kit family

    def test_multiword_miss_falls_back_with_a_flag(self):
        rc, result, _ = self.run_catalog("parse", "script", "check")
        self.assertEqual(rc, 0)
        self.assertEqual(result["fallback"]["mode"], "partial")
        self.assertNotIn("parse", result["fallback"]["matched_words"])
        self.assertTrue(result["count"] > 0)
        # The strongest partial hit is the engine's script checker.
        self.assertEqual(result["matches"][0]["name"], "check")

    def test_two_word_miss_falls_back(self):
        rc, result, _ = self.run_catalog("light", "2d")
        self.assertEqual(rc, 0)
        self.assertIn("fallback", result)
        self.assertTrue(result["count"] > 0)

    def test_separator_variants_are_absorbed(self):
        hits = catalog.search(self.entries, "reach_check")
        self.assertTrue(any(h["name"] == "reach-check" for h in hits))
        hits = catalog.search(self.entries, "platformer-kit")
        self.assertTrue(any(h["kind"] == "mcp" and h["name"] == "platformer_kit" for h in hits))

    def test_partial_search_needs_two_words(self):
        hits, matched = catalog.search_partial(self.entries, "juice")
        self.assertEqual((hits, matched), ([], []))


if __name__ == "__main__":
    unittest.main()
