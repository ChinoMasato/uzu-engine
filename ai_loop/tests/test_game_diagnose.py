"""B-318: the game diagnosis report (ai_loop/game_diagnose.py).

Pins the assembly mechanically with fixture artefacts (the live
determinism/soak/design sections are exercised by the CLI runs in the
iteration record, not here):
  * artefact sections map verdict files to statuses and findings,
  * the overall verdict is the worst section status,
  * the text rendering lists every section and every suggestion.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import game_diagnose  # noqa: E402


def _write(project, rel, data):
    path = os.path.join(project, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


class DiagnoseAssemblyTest(unittest.TestCase):
    def setUp(self):
        self.project = tempfile.mkdtemp(prefix="uzu_diag_")

    def test_missing_artefacts_are_not_run_not_dropped(self):
        report = game_diagnose.diagnose(self.project, skip_live=True)
        names = [s["name"] for s in report["sections"]]
        self.assertEqual(names, ["determinism", "soak", "design", "feel",
                                 "spec_diff", "check_view", "ui_quality",
                                 "composition", "anime"])
        self.assertTrue(all(s["status"] == "not_run" for s in report["sections"]))
        self.assertEqual(report["overall"], "pass")
        text = game_diagnose.render_text(report)
        for name in names:
            self.assertIn(name, text)

    def test_verdict_files_map_to_sections(self):
        _write(self.project, "feel_report.json",
               {"format": "uzu-feel-report/1", "cleared": True,
                "checkpoints": ["start", "shard_1", "lantern_lit"]})
        _write(self.project, "spec_diff_verdict.json",
               {"format": "uzu-spec-diff/1", "ok": False,
                "metrics": {"color": {"score": 0.9, "threshold": 0.3, "pass": True},
                            "composition": {"score": 0.1, "threshold": 0.3, "pass": False}}})
        report = game_diagnose.diagnose(self.project, skip_live=True)
        by_name = {s["name"]: s for s in report["sections"]}
        self.assertEqual(by_name["feel"]["status"], "pass")
        self.assertEqual(by_name["spec_diff"]["status"], "warn")
        self.assertEqual(len(by_name["spec_diff"]["findings"]), 1)
        self.assertIn("composition", by_name["spec_diff"]["findings"][0]["message"])
        self.assertEqual(report["overall"], "warn")
        text = game_diagnose.render_text(report)
        self.assertIn("Findings and suggestions:", text)
        self.assertIn("->", text)

    def test_failing_playthrough_verdict_fails_overall(self):
        _write(self.project, "verify_report.json", {"passed": False, "checks": []})
        report = game_diagnose.diagnose(self.project, skip_live=True)
        by_name = {s["name"]: s for s in report["sections"]}
        self.assertEqual(by_name["feel"]["status"], "fail")
        self.assertEqual(report["overall"], "fail")

    def test_compare_runs(self):
        a = (["start", "clear"], "abc123", 600)
        self.assertTrue(all(game_diagnose.compare_runs(a, a).values()))
        b = (["start"], "abc123", 600)
        self.assertFalse(game_diagnose.compare_runs(a, b)["events_equal"])


if __name__ == "__main__":
    unittest.main()
