"""CLI entry tests for platformer-kit / reach-check (B-2403).

The contract: these commands take a required project slot, and
platformer-kit writes into it (scaffold creates the directory). An
option parked in that slot must never be treated as a path -- the
2026-12-03 re-experiment ran `uzu.py platformer-kit --help` and got a
scaffolded directory literally named "--help" in the working tree.
--help (any position) prints usage and exits 0 with no side effects;
an option in the project slot is a usage error (exit 2); the legacy
project-first form keeps working. The audit half of the fix: other
project-first commands also answer a slot-position --help with the
usage text instead of a bogus "not a project" error.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]


class KitEntryCliTest(unittest.TestCase):
    def run_cli(self, cwd, *argv):
        return subprocess.run([sys.executable, str(LOOP / "uzu.py"), *argv],
                              capture_output=True, text=True, timeout=120, cwd=cwd)

    def run_module(self, cwd, module, *argv):
        return subprocess.run([sys.executable, str(LOOP / module), *argv],
                              capture_output=True, text=True, timeout=120, cwd=cwd)

    # ---------------------------------------------------- --help handling

    def test_platformer_kit_help_creates_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_cli(tmp, "platformer-kit", "--help")
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            self.assertIn("usage: uzu.py platformer-kit", proc.stdout)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_reach_check_help(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_cli(tmp, "reach-check", "--help")
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            self.assertIn("usage: uzu.py reach-check", proc.stdout)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_help_after_project_does_not_scaffold(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = str(Path(tmp) / "proj")
            proc = self.run_cli(tmp, "platformer-kit", project, "--help")
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            self.assertIn("usage: uzu.py platformer-kit", proc.stdout)
            self.assertFalse(Path(project).exists())

    def test_module_entry_help_creates_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_module(tmp, "platformer_kit.py", "--help")
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            self.assertIn("usage: platformer-kit", proc.stdout)
            proc = self.run_module(tmp, "reach_check.py", "--help")
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            self.assertIn("usage: reach-check", proc.stdout)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    # ------------------------------------------- option in the project slot

    def test_platformer_kit_options_first_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_cli(tmp, "platformer-kit", "--out", "report.json")
            self.assertEqual(proc.returncode, 2, proc.stdout[-500:])
            result = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertFalse(result["ok"])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_reach_check_options_first_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_cli(tmp, "reach-check", "--spec", "level.json")
            self.assertEqual(proc.returncode, 2, proc.stdout[-500:])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_platformer_kit_bare_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_cli(tmp, "platformer-kit")
            self.assertEqual(proc.returncode, 2)
            self.assertIn("usage: uzu.py platformer-kit", proc.stderr)

    def test_unknown_option_after_project_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = str(Path(tmp) / "proj")
            proc = self.run_cli(tmp, "platformer-kit", project, "--bogus")
            self.assertEqual(proc.returncode, 1, proc.stdout[-500:])
            result = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertFalse(result["ok"])
            self.assertIn("unknown option", result["error"])
            self.assertFalse(Path(project).exists())

    # ------------------------------------------------------------- audit

    def test_other_project_first_command_help_prints_usage(self):
        # B-2403 audit: `look` used to park --help in the project slot
        # and answer "not a project"; it now prints the usage, exit 0.
        with tempfile.TemporaryDirectory() as tmp:
            proc = self.run_cli(tmp, "look", "--help")
            self.assertEqual(proc.returncode, 0, proc.stderr[-500:])
            self.assertIn("uzu.py", proc.stdout)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    # ------------------------------------------------------ legacy form

    def test_legacy_project_first_form_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = str(Path(tmp) / "proj")
            proc = self.run_cli(tmp, "platformer-kit", project, "verify")
            # verify on a not-yet-scaffolded project is a clean JSON
            # failure (exit 1), not an entry error.
            self.assertEqual(proc.returncode, 1, proc.stdout[-500:])
            result = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertFalse(result["ok"])
            self.assertIn("project.godot", result["missing"])


if __name__ == "__main__":
    unittest.main()
