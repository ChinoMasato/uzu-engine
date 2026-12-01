"""Unit tests for share codes (B-1407).

The contract: a roundtrip is exact, one changed character is
always caught (checksum), and oversize data is a structured
error rather than a quietly enormous code.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import share_code  # noqa: E402

VERSUS = {"stage": "harbor", "seed": 42137, "p1": "fox",
          "p2": "owl", "items": ["rope", "lantern"], "stock": 3,
          "timer": 180, "handicap": {"p1": 0, "p2": 10}}


class ShareCodeTest(unittest.TestCase):
    def test_roundtrip_is_exact(self):
        encoded = share_code.encode_data(VERSUS)
        decoded = share_code.decode_code(encoded["code"])
        self.assertEqual(decoded["data"], VERSUS)

    def test_roundtrip_unicode_and_nested(self):
        data = {"name": "灯りの欠片", "rules": {"items": True},
                "scores": [1, 2.5, None]}
        code = share_code.encode_data(data)["code"]
        self.assertEqual(share_code.decode_code(code)["data"], data)

    def test_code_alphabet_is_transcribable(self):
        code = share_code.encode_data(VERSUS)["code"]
        for ch in code:
            self.assertIn(ch, "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567-")

    def test_one_character_change_is_detected(self):
        code = share_code.encode_data(VERSUS)["code"]
        # Flip a character in the payload region and one in the
        # checksum region; both must be structured errors.
        for pos in (2, len(code) // 2, len(code) - 2):
            chars = list(code)
            chars[pos] = "A" if chars[pos] != "A" else "B"
            with self.assertRaises(share_code.ShareCodeError):
                share_code.decode_code("".join(chars))

    def test_hyphens_and_case_are_forgiving(self):
        code = share_code.encode_data(VERSUS)["code"]
        plain = code.replace("-", "").lower()
        self.assertEqual(share_code.decode_code(plain)["data"], VERSUS)
        spaced = " ".join(code.split("-"))
        self.assertEqual(share_code.decode_code(spaced)["data"], VERSUS)

    def test_invalid_character_is_an_error(self):
        code = share_code.encode_data(VERSUS)["code"]
        with self.assertRaises(share_code.ShareCodeError):
            share_code.decode_code(code[:-1] + "1")  # '1' is not base32
        with self.assertRaises(share_code.ShareCodeError):
            share_code.decode_code("")

    def test_oversize_data_is_a_structured_error(self):
        big = {"blob": "x" * (share_code.MAX_JSON_BYTES + 1)}
        with self.assertRaises(share_code.ShareCodeError):
            share_code.encode_data(big)

    def test_compression_wins_for_repetitive_data(self):
        data = {"tiles": ["grass"] * 120}
        encoded = share_code.encode_data(data)
        self.assertTrue(encoded["compressed"])
        self.assertLess(encoded["characters"], encoded["json_bytes"])
        self.assertEqual(
            share_code.decode_code(encoded["code"])["data"], data)


if __name__ == "__main__":
    unittest.main()
