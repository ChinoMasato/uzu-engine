#!/usr/bin/env python3
"""Verify the manga demo (B-1811): run the sample under aiplayer,
capture every frame, and judge the capture with visual_check
(B-1802) twice -- without the sequence's intent flags the impact
flash must read as flicker; with the exclude rectangles the
sequence itself declares (B-1808), it must not.

Usage: GODOT=<editor binary> python3 verify_manga.py [frames_dir]
Exit 0 when both judgements hold.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LOOP = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, LOOP)

import aiplayer  # noqa: E402
import manga_direction  # noqa: E402
import visual_check  # noqa: E402

FRAMES = 100


def main():
    frames_dir = sys.argv[1] if len(sys.argv) > 1 else "/tmp/manga-frames"
    os.makedirs(frames_dir, exist_ok=True)
    with aiplayer.Game(HERE, render=True) as game:
        for i in range(FRAMES):
            game.step(frames=1,
                      image=os.path.join(frames_dir, "f%03d.png" % i))
    seq = manga_direction.load_sequence(
        os.path.join(HERE, "sequence.json"))
    excludes = manga_direction.exclude_rects(seq)
    paths = [os.path.join(frames_dir, "f%03d.png" % i)
             for i in range(FRAMES)]
    bare = visual_check.check_frames(paths)
    flagged = visual_check.check_frames(paths, excludes=excludes)
    result = {
        "format": "uzu-manga-demo-verify/1",
        "frames": FRAMES,
        "without_intent_flags": {
            "verdict": bare["verdict"],
            "flicker_cells": bare["summary"]["flicker_cells"]},
        "with_intent_flags": {
            "verdict": flagged["verdict"],
            "flicker_cells": flagged["summary"]["flicker_cells"]},
        "exclude_rects": excludes,
    }
    result["ok"] = (bare["summary"]["flicker_cells"] > 0
                    and flagged["summary"]["flicker_cells"] == 0)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
