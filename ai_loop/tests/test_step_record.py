"""B-319: fixed-step recording with a hash chain (ai_loop/step_record.py).

Pins the chain mechanics without the engine (live record/replay runs
are in the iteration record):
  * the chain is deterministic for the same inputs and state hashes,
  * editing a stored state hash or input breaks verify_chain at
    exactly that frame,
  * a different seed produces a different chain from frame 0.
"""

import sys
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import step_record  # noqa: E402

FRAMES = [
    (["move_right"], [], "hash-a"),
    ([], [], "hash-b"),
    (["jump"], [], "hash-c"),
    ([], ["jump"], "hash-d"),
]


def _record(frames=FRAMES, seed=7):
    return {"format": step_record.FORMAT, "project_name": "sample_game",
            "seed": seed, "frames": step_record.build_entries("sample_game", seed, frames)}


class StepRecordChainTest(unittest.TestCase):
    def test_chain_is_deterministic(self):
        a = _record()
        b = _record()
        self.assertEqual([e["chain"] for e in a["frames"]],
                         [e["chain"] for e in b["frames"]])
        self.assertTrue(step_record.verify_chain(a)["ok"])

    def test_tampered_state_hash_breaks_at_that_frame(self):
        rec = _record()
        rec["frames"][2]["state_hash"] = "hash-FORGED"
        result = step_record.verify_chain(rec)
        self.assertFalse(result["ok"])
        self.assertEqual(result["first_bad_frame"], 2)

    def test_tampered_input_breaks_at_that_frame(self):
        rec = _record()
        rec["frames"][1]["press"] = ["jump"]
        result = step_record.verify_chain(rec)
        self.assertFalse(result["ok"])
        self.assertEqual(result["first_bad_frame"], 1)

    def test_seed_changes_the_chain(self):
        a = _record(seed=7)
        b = _record(seed=8)
        self.assertNotEqual(a["frames"][0]["chain"], b["frames"][0]["chain"])


if __name__ == "__main__":
    unittest.main()
