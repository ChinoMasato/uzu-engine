"""CLI entry tests for the projectless uzu.py tools (B-2301 fix).

The contract: `idea` and `review` take every input as an option and
their positional project slot is optional (it is only consumed by
--issue). An options-first call such as
`uzu.py review --subject X --text Y` must reach the command with the
options intact -- the front dispatch used to park the first option
in the project slot, so --subject/--seed were silently swallowed and
review answered a bogus verdict "insufficient" (作品名が不足) for
materials that were actually complete. --help must print usage
instead of running the command on empty input. The legacy form with
an explicit project slot must keep working unchanged, and a call
with genuinely missing materials must still be "insufficient".
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]

TEXT = ("プレイヤーがジャンプとダッシュで遺跡を探索する短いアクションゲーム。"
        "敵を避けながら鍵を集めて扉を開けるのが核で、現在は3ステージ遊べる"
        "状態まで実装済み。詰まりどころはダッシュの入力受付が分かりにくい点。")


class ProjectlessCliTest(unittest.TestCase):
    def run_cli(self, *argv):
        return subprocess.run([sys.executable, str(LOOP / "uzu.py"), *argv],
                              capture_output=True, text=True, timeout=120)

    def last_json(self, proc):
        return json.loads(proc.stdout.strip().splitlines()[-1])

    # ------------------------------------------------------------- review

    def test_review_options_first_is_ready(self):
        proc = self.run_cli("review", "--subject", "テスト作品",
                            "--genre", "アクション", "--text", TEXT)
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        result = self.last_json(proc)
        self.assertTrue(result["ok"])
        self.assertEqual(result["subject"], "テスト作品")
        self.assertEqual(result["verdict"], "ready")
        self.assertTrue(result["materials"]["sufficient"])

    def test_review_legacy_project_slot_still_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_cli("review", tmp, "--subject", "テスト作品",
                                "--genre", "アクション", "--text", TEXT)
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        result = self.last_json(proc)
        self.assertEqual(result["subject"], "テスト作品")
        self.assertEqual(result["verdict"], "ready")

    def test_review_missing_materials_is_still_insufficient(self):
        # insufficient is reserved for genuinely thin materials, not
        # for a parser artefact: no --subject/--text at all.
        proc = self.run_cli("review", "--genre", "アクション")
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        result = self.last_json(proc)
        self.assertEqual(result["verdict"], "insufficient")
        self.assertIsNone(result["subject"])

    def test_review_help_prints_usage(self):
        for argv in (("review", "--help"), ("review", ".", "--help")):
            proc = self.run_cli(*argv)
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            self.assertIn("usage: uzu.py review", proc.stdout)
            self.assertIn("--subject", proc.stdout)
            self.assertNotIn('"verdict"', proc.stdout)

    # ------------------------------------------------------------- idea

    def test_idea_options_first_honours_seed(self):
        first = self.run_cli("idea", "--seed", "7")
        self.assertEqual(first.returncode, 0, first.stderr[-500:])
        a = self.last_json(first)
        self.assertTrue(a["ok"])
        self.assertEqual(a["seed"], 7)
        with tempfile.TemporaryDirectory() as tmp:
            legacy = self.run_cli("idea", tmp, "--seed", "7")
        self.assertEqual(legacy.returncode, 0, legacy.stderr[-500:])
        # The options-first form and the legacy project-slot form
        # must produce the identical draw for the same seed.
        self.assertEqual(a, self.last_json(legacy))

    def test_idea_help_prints_usage(self):
        proc = self.run_cli("idea", "--help")
        self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
        self.assertIn("usage: uzu.py idea", proc.stdout)
        self.assertIn("--seed", proc.stdout)
        self.assertNotIn('"command": "idea"', proc.stdout)


if __name__ == "__main__":
    unittest.main()
