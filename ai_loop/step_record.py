#!/usr/bin/env python3
"""Fixed-step recording with a hash chain (BACKLOG B-319).

The aiplayer already runs games at a fixed 60 fps. This module turns a
run into a verification record (format uzu-step-record/1): for every
frame it stores the inputs applied, the B-307 state hash after the
step, and a chain hash

    chain[n] = sha256(chain[n-1] | frame | press | release | state_hash)

so the record is tamper-evident in two independent ways:

  * verify_chain(record) recomputes the chain from the stored fields
    offline -- editing any stored input or state hash breaks it at
    that frame;
  * verify_replay(project, record) re-runs the game with the recorded
    seed and inputs and recomputes the chain from live state hashes --
    if the game (or the record) changed, the chains diverge at the
    first affected frame.

Inputs come from a replay file in the sample_replay.json shape
({"events": [{"frame": n, "action": name, "pressed": bool}]}).
"""

import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

FORMAT = "uzu-step-record/1"


def chain_step(prev, frame, press, release, state_hash):
    payload = "%s|%d|%s|%s|%s" % (prev, frame, ",".join(press), ",".join(release), state_hash or "")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def genesis(project_name, seed):
    return hashlib.sha256(("%s|%s|%s" % (FORMAT, project_name, seed)).encode("utf-8")).hexdigest()


def build_entries(project_name, seed, frames):
    """frames: list of (press, release, state_hash) per frame, in
    order. Returns the record's frame entries with the chain filled."""
    chain = genesis(project_name, seed)
    entries = []
    for i, (press, release, state_hash) in enumerate(frames):
        chain = chain_step(chain, i, press, release, state_hash)
        entries.append({"frame": i, "press": list(press), "release": list(release),
                        "state_hash": state_hash, "chain": chain})
    return entries


def verify_chain(record):
    """Offline: recompute the chain from the stored fields.
    Returns {"ok": bool, "first_bad_frame": int|None}."""
    chain = genesis(record.get("project_name", ""), record.get("seed"))
    for entry in record.get("frames", []):
        chain = chain_step(chain, entry["frame"], entry.get("press", []),
                           entry.get("release", []), entry.get("state_hash"))
        if chain != entry.get("chain"):
            return {"ok": False, "first_bad_frame": entry["frame"]}
    return {"ok": True, "first_bad_frame": None}


def _run_frames(project, replay_events, seed, max_frames=1500):
    """Play the replay frame by frame, hashing every step.
    Returns (frames, events_seen, done)."""
    from aiplayer import Game
    by_frame = {}
    for ev in replay_events:
        by_frame.setdefault(int(ev["frame"]), []).append(ev)
    frames = []
    seen = []
    done = False
    with Game(os.path.abspath(project), seed=seed) as game:
        frame = 0
        while frame < max_frames:
            press = sorted(e["action"] for e in by_frame.get(frame, []) if e["pressed"])
            release = sorted(e["action"] for e in by_frame.get(frame, []) if not e["pressed"])
            obs = game._send({"frames": 1, "press": press, "release": release, "hash": True})
            frames.append((press, release, obs.get("state_hash")))
            seen.extend(e.get("name") or e.get("id") or e.get("type") for e in obs.get("events", []))
            frame += 1
            if obs.get("done"):
                done = True
                break
    return frames, seen, done


def record(project, replay_path, seed=7, max_frames=1500):
    """Run the game once and produce the uzu-step-record/1 record."""
    with open(replay_path, encoding="utf-8") as f:
        replay = json.load(f)
    frames, seen, done = _run_frames(project, replay.get("events", []), seed, max_frames)
    name = os.path.basename(os.path.abspath(project))
    entries = build_entries(name, seed, frames)
    return {
        "format": FORMAT,
        "project": os.path.abspath(project),
        "project_name": name,
        "seed": seed,
        "fixed_fps": 60,
        "replay": replay_path,
        "frames_recorded": len(entries),
        "done": done,
        "events": seen,
        "hash_missing": sum(1 for e in entries if not e["state_hash"]),
        "final_chain": entries[-1]["chain"] if entries else genesis(name, seed),
        "frames": entries,
    }


def verify_replay(project, record):
    """Re-run the game with the record's inputs and compare chains.
    Returns {"ok": bool, "first_divergence": int|None, ...}."""
    chain_check = verify_chain(record)
    if not chain_check["ok"]:
        return {"ok": False, "stage": "chain", "first_divergence": chain_check["first_bad_frame"],
                "detail": "the record's own chain does not recompute; the record was edited"}
    with open(record["replay"], encoding="utf-8") as f:
        replay = json.load(f)
    frames, seen, done = _run_frames(project, replay.get("events", []), record["seed"],
                                     max_frames=len(record["frames"]) + 1)
    fresh = build_entries(record["project_name"], record["seed"], frames)
    for i, entry in enumerate(record["frames"]):
        if i >= len(fresh) or fresh[i]["chain"] != entry["chain"]:
            return {"ok": False, "stage": "replay", "first_divergence": entry["frame"],
                    "detail": "live replay diverges from the record at this frame",
                    "recorded_state_hash": entry.get("state_hash"),
                    "live_state_hash": fresh[i]["state_hash"] if i < len(fresh) else None}
    return {"ok": True, "stage": "replay", "first_divergence": None,
            "frames_compared": len(record["frames"]),
            "detail": "the replay reproduces the record's chain exactly"}


def run_record_cli(project, replay_path, seed=7, out_path=None):
    rec = record(project, replay_path, seed=seed)
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(rec, f, indent=1, ensure_ascii=False)
        rec = dict(rec)
        rec["record_file"] = out_path
        rec["frames"] = rec["frames"][:3]  # Keep the CLI reply small.
        rec["frames_truncated"] = True
    rec["ok"] = True
    return rec


def run_verify_cli(project, record_path):
    with open(record_path, encoding="utf-8") as f:
        rec = json.load(f)
    result = verify_replay(project, rec)
    result["record"] = record_path
    return result


if __name__ == "__main__":
    print(json.dumps(record(sys.argv[1], sys.argv[2]), indent=1, ensure_ascii=False)[:2000])
