"""B-317: the simplified check view + numeric dump (ai_loop/check_view.py).

Pins the judgement mechanically on synthetic build specs:
  * a card's projected screen box, occupancy and margins are computed
    from the spec camera,
  * removing an element moves the numbers (counts, occupancy, grid),
  * the diagram is a real PNG of the expected size with frame pixels
    where the card is.
"""

import sys
import unittest
from pathlib import Path

LOOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOOP))
import check_view  # noqa: E402
from image_diff import read_png  # noqa: E402

SPEC = {
    "scene": "res://test/test.tscn",
    "camera": {"position": [0, 0, 0], "look_at": [0, 0, -10], "fov": 90.0},
    "ground": {"size": [40.0, 20.0], "position": [0, 0, -10], "collision": True},
    "cards": [
        # At depth 10 with fov 90: half-height 10, half-width 17.78.
        # This card spans x -8.89..8.89, y -5..5 -> screen [0.25, 0.25, 0.75, 0.75].
        {"name": "Centre", "position": [0, 0, -10], "size": [17.78, 10.0], "collision": True},
        {"name": "Edge", "position": [-17.0, 0, -10], "size": [4.0, 4.0]},
    ],
    "lamps": [[0, 5, -10]],
    "markers": [{"name": "Candidate_Glow_0", "kind": "glow",
                 "position": [4, 4, -10], "radius": 0.9}],
}


class CheckViewTest(unittest.TestCase):
    def test_projection_and_margins(self):
        dump = check_view.numeric_dump(SPEC)
        self.assertEqual(dump["counts"], {"card": 2, "lamp": 1, "marker": 1, "total": 4})
        centre = dump["elements"][0]
        self.assertEqual(centre["name"], "Centre")
        for got, want in zip(centre["screen_bbox"], [0.25, 0.25, 0.75, 0.75]):
            self.assertAlmostEqual(got, want, places=2)
        self.assertAlmostEqual(centre["screen_occupancy"], 0.25, places=2)
        self.assertFalse(centre["clipped"])
        edge = dump["elements"][1]
        self.assertTrue(edge["clipped"])  # Spills past the left edge.
        self.assertLess(edge["margins"]["left"], 0)

    def test_removing_an_element_moves_the_numbers(self):
        full = check_view.numeric_dump(SPEC)
        shrunk = dict(SPEC)
        shrunk["cards"] = SPEC["cards"][1:]
        part = check_view.numeric_dump(shrunk)
        self.assertEqual(part["counts"]["total"], full["counts"]["total"] - 1)
        self.assertLess(part["totals"]["screen_occupancy_sum"],
                        full["totals"]["screen_occupancy_sum"])
        self.assertLessEqual(part["totals"]["grid"]["occupied"],
                             full["totals"]["grid"]["occupied"])

    def test_ground_grid_counts_collision_footprints(self):
        dump = check_view.numeric_dump(SPEC)
        grid = dump["totals"]["ground_grid"]
        self.assertIsNotNone(grid)
        self.assertGreater(grid["occupied"], 0)

    def test_diagram_is_a_png_with_the_frame(self):
        data = check_view.render_diagram(SPEC)
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        import os
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            f.write(data)
            path = f.name
        try:
            w, h, channels, rows = read_png(path)
        finally:
            os.unlink(path)
        self.assertEqual((w, h), (check_view.VIEW_W, check_view.VIEW_H))
        # The Centre card carries collision, so its top-down ground-line
        # frame is drawn in the collision colour: a healthy number of
        # orange pixels exists in the diagram.
        orange = tuple(check_view.CARD_FRAME_COLLISION)
        found = 0
        for row in rows:
            for x in range(w):
                if tuple(row[x * channels:x * channels + 3]) == orange:
                    found += 1
        self.assertGreater(found, 50)


if __name__ == "__main__":
    unittest.main()
