"""Unit tests for ai_loop/audio_percept.py (BACKLOG B-1803).

WAVs are synthesized with the wave module: balanced sets, one loud
outlier, a clean integer-cycle loop, the same loop truncated
mid-cycle, and together-group pairs in the same vs distant bands.
"""

import json
import math
import os
import sys
import tempfile
import unittest
import wave
from array import array

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import audio_percept  # noqa: E402

RATE = 22050


def write_wav(path, samples, rate=RATE):
    ints = array("h", (max(-32768, min(32767, int(round(v * 32767))))
                       for v in samples))
    if sys.byteorder == "big":
        ints.byteswap()
    with wave.open(path, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(ints.tobytes())


def sine(freq, amp, seconds, rate=RATE):
    count = int(rate * seconds)
    return [amp * math.sin(2.0 * math.pi * freq * i / rate)
            for i in range(count)]


def entry(path, category="se", loop=False, together=None):
    return {"path": path, "category": category,
            "loop": loop, "together": together}


class AudioPerceptTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def _wav(self, name, samples):
        path = os.path.join(self.dir, name)
        write_wav(path, samples)
        return path

    def test_balanced_set_passes(self):
        entries = [entry(self._wav("se_%s.wav" % name,
                                   sine(440.0 + 40 * i, 0.25, 0.2)))
                   for i, name in enumerate(("a", "b", "c", "d"))]
        report = audio_percept.check_inputs(entries)
        self.assertEqual(report["verdict"], "pass", json.dumps(report["findings"]))
        self.assertEqual(report["findings"]["balance"], [])
        for f in report["files"]:
            self.assertAlmostEqual(f["rms_dbfs"], -15.05, delta=0.6)

    def test_loud_outlier_detected(self):
        entries = [entry(self._wav("se_quiet%d.wav" % i, sine(440.0, 0.1, 0.2)))
                   for i in range(3)]
        entries.append(entry(self._wav("se_loud.wav", sine(440.0, 0.4, 0.2))))
        report = audio_percept.check_inputs(entries)
        flagged = {f["file"]: f for f in report["findings"]["balance"]}
        self.assertIn("se_loud.wav", flagged)
        self.assertGreater(flagged["se_loud.wav"]["deviation_db"], 6.0)
        self.assertNotIn("se_quiet0.wav", flagged)
        self.assertEqual(report["verdict"], "fail")

    def test_clean_loop_seam_ok(self):
        # 441 Hz at 22050 Hz sampling is exactly 50 samples per cycle;
        # 1000 samples hold exactly 20 cycles, so the wrap is seamless.
        samples = sine(441.0, 0.5, 1000 / RATE)
        path = self._wav("ambient_clean.wav", samples)
        report = audio_percept.check_inputs(
            [entry(path, category="ambient", loop=True)])
        self.assertEqual(report["findings"]["loop_seam"], [])
        self.assertEqual(report["verdict"], "pass")

    def test_truncated_loop_seam_flagged(self):
        samples = sine(441.0, 0.5, 1000 / RATE)[:988]
        path = self._wav("ambient_cut.wav", samples)
        report = audio_percept.check_inputs(
            [entry(path, category="ambient", loop=True)])
        seams = report["findings"]["loop_seam"]
        self.assertEqual(len(seams), 1)
        self.assertEqual(seams[0]["file"], "ambient_cut.wav")
        self.assertGreater(seams[0]["seam_step"], 0.3)
        self.assertNotEqual(report["verdict"], "pass")

    def test_masking_same_band_detected(self):
        a = self._wav("bgm_a.wav", sine(440.0, 0.3, 0.5))
        b = self._wav("se_b.wav", sine(490.0, 0.3, 0.5))
        report = audio_percept.check_inputs([
            entry(a, category="bgm", together="scene"),
            entry(b, category="se", together="scene")])
        masking = report["findings"]["masking"]
        self.assertEqual(len(masking), 1)
        self.assertGreaterEqual(masking[0]["overlap"], 0.5)
        self.assertEqual(report["verdict"], "warn")

    def test_masking_distant_bands_not_flagged(self):
        a = self._wav("bgm_low.wav", sine(200.0, 0.3, 0.5))
        b = self._wav("se_high.wav", sine(6000.0, 0.3, 0.5))
        report = audio_percept.check_inputs([
            entry(a, category="bgm", together="scene"),
            entry(b, category="se", together="scene")])
        self.assertEqual(report["findings"]["masking"], [])

    def test_cli_directory_and_out(self):
        for i, name in enumerate(("day", "dusk", "night")):
            self._wav("ambient_%s.wav" % name, sine(330.0, 0.2, 0.2))
        out_path = os.path.join(self.dir, "report.json")
        code = audio_percept.main([self.dir, "--out", out_path])
        self.assertEqual(code, 0)
        with open(out_path, encoding="utf-8") as fh:
            report = json.load(fh)
        self.assertEqual(report["format"], "uzu-audio-percept/1")
        self.assertEqual(report["summary"]["files"], 3)
        self.assertTrue(all(f["category"] == "ambient"
                            for f in report["files"]))

    def test_unsupported_sample_width_rejected(self):
        path = os.path.join(self.dir, "wide.wav")
        with wave.open(path, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(3)  # 24-bit: out of scope for this layer
            handle.setframerate(RATE)
            handle.writeframes(b"\x00\x00\x00" * 100)
        with self.assertRaises(audio_percept.AudioPerceptError):
            audio_percept.check_inputs([entry(path)])


if __name__ == "__main__":
    unittest.main()
