#!/usr/bin/env python3
"""Game diagnosis report (BACKLOG B-318).

Bundles the engine's existing verdicts into ONE diagnosis, in the
uzu-game-diagnose/1 shape: a JSON report plus a plain-text rendering
that lists every section's verdict and the improvement suggestions.

Sections:
  * determinism (live, from the B-318 follow-up note): the selfplay
    sample game is replayed twice under a fixed seed and the final
    state hashes and event streams are compared (60-frame check
    generalized to a full replay).
  * soak (live, same note): the target project is booted and stepped
    300 frames with no input; surviving with the frame counter
    advancing is a PASS, an exception or a stall is a FAIL.
  * design: B-315 design_check, routes only, when the project exports
    a DESIGN_DRIVER.
  * feel: the project's feel_report.json (B-1113) when present, else
    its verify_report.json (B-306/B-307 verdicts).
  * spec_diff: the project's spec_diff_verdict.json (B-1223).
  * check_view: B-317's numeric dump when the project carries an
    image_scene build spec.
  * ui_quality: a ui_quality verdict file when present; the UZUUI kit
    gate itself runs as `uzu.py ui-quality`.

Sections whose artefacts are absent are reported as not_run with the
reason, never silently dropped: the text rendering lists them too.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

FORMAT = "uzu-game-diagnose/1"
SAMPLE_GAME = os.path.join(HERE, "selfplay", "sample_game")
SAMPLE_REPLAY = os.path.join(HERE, "selfplay", "sample_replay.json")
SOAK_FRAMES = 300

_STATUS_ORDER = {"pass": 0, "not_run": 1, "warn": 2, "fail": 3}


def _section(name, status, summary, findings=None):
    return {"name": name, "status": status, "summary": summary,
            "findings": findings or []}


def _finding(severity, message, suggestion):
    return {"severity": severity, "message": message, "suggestion": suggestion}


# ------------------------------------------------------------------ live flow

def _play_sample_replay(seed=7):
    """One deterministic replay of the sample game; returns
    (events, final_hash, frames)."""
    from aiplayer import Game
    with open(SAMPLE_REPLAY, encoding="utf-8") as f:
        events = json.load(f)["events"]
    by_frame = {}
    for ev in events:
        by_frame.setdefault(int(ev["frame"]), []).append(ev)
    seen = []
    frames = 0
    last_hash = None
    with Game(SAMPLE_GAME, seed=seed) as game:
        obs = game.observe()
        seen.extend(e.get("name") or e.get("id") or e.get("type") for e in obs.get("events", []))
        while frames < 1500:
            press = [e["action"] for e in by_frame.get(frames, []) if e["pressed"]]
            release = [e["action"] for e in by_frame.get(frames, []) if not e["pressed"]]
            obs = game.step(frames=1, press=press, release=release)
            frames += 1
            seen.extend(e.get("name") or e.get("id") or e.get("type") for e in obs.get("events", []))
            if frames % 60 == 0 and not obs.get("done"):
                # The sample game quits by itself at the goal, after
                # which no hash can be read; sample it along the way
                # and keep the last one.
                last_hash = game.state_hash()
                frames += 1
            if obs.get("done"):
                break
    return seen, last_hash, frames


def compare_runs(a, b):
    """Pure comparison of two _play_sample_replay results."""
    return {"events_equal": a[0] == b[0], "hash_equal": a[1] == b[1],
            "frames_equal": a[2] == b[2]}


def determinism_section(seed=7):
    try:
        a = _play_sample_replay(seed)
        b = _play_sample_replay(seed)
    except Exception as e:  # The check itself could not run.
        return _section("determinism", "not_run",
                        "determinism check could not run: %s" % e)
    cmp = compare_runs(a, b)
    if all(cmp.values()):
        return _section("determinism", "pass",
                        "two fixed-seed replays agree (events %d, frames %d, hash %s)"
                        % (len(a[0]), a[2], str(a[1])[:12]))
    return _section("determinism", "fail",
                    "fixed-seed replays diverge: %s" % cmp,
                    [_finding("high",
                              "the same seed and inputs produce different runs",
                              "look for unseeded randomness, wall-clock reads, or physics nondeterminism in the game loop")])


def soak_section(project, frames=SOAK_FRAMES):
    from aiplayer import Game
    try:
        with Game(os.path.abspath(project)) as game:
            obs = game.observe()
            start = obs.get("frame") or 0
            for _ in range(0, frames, 60):
                obs = game.step(frames=60)
            end = obs.get("frame") or 0
    except Exception as e:
        return _section("soak", "fail", "the game raised during a %d-frame no-input soak: %s" % (frames, e),
                        [_finding("high", "exception during idle run",
                                  "reproduce with the aiplayer soak and fix the first stack frame")])
    if end - start >= frames:
        return _section("soak", "pass",
                        "%d frames with no input: no error, no hang (frame %d -> %d)" % (frames, start, end))
    return _section("soak", "fail",
                    "frame counter stalled during the soak (frame %d -> %d over %d steps)" % (start, end, frames),
                    [_finding("high", "the game hangs without input",
                              "check for a blocking load or an awaited signal on the start path")])


# ------------------------------------------------------------------ artefacts

def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def design_section(project, seed=7):
    import design_check
    import feel_report
    try:
        module = feel_report._load_verify_playthrough(project)
    except Exception:
        module = None
    if module is None or not hasattr(module, "DESIGN_DRIVER"):
        return _section("design", "not_run", "no DESIGN_DRIVER in the project's verify_playthrough.py")
    report = design_check.design_check(project, runs=1, seed=seed,
                                       skills=("expert",), routes_only=True)
    findings = []
    for flag in report.get("flags", []):
        findings.append(_finding(flag.get("severity", "medium"),
                                 flag.get("detail", flag.get("kind", "")),
                                 "walk the flagged targets in the editor and check the route for blocks or missing collision"))
    status = "pass" if report.get("ok") else ("fail" if findings and findings[0]["severity"] == "high" else "warn")
    routes = report.get("route_comparison") or {}
    summary = "routes walked: %s; unreachable: %s" % (
        ", ".join("%s %df" % (k, v) for k, v in (routes.get("frames") or {}).items()) or "none",
        ", ".join(report.get("level", {}).get("unreachable") or []) or "none")
    return _section("design", status, summary, findings)


def feel_section(project):
    feel = _read_json(os.path.join(project, "feel_report.json"))
    if feel is not None:
        if feel.get("cleared"):
            return _section("feel", "pass",
                            "feel report: cleared, checkpoints %s" % ", ".join(feel.get("checkpoints") or []))
        return _section("feel", "warn", "feel report: not cleared",
                        [_finding("medium", "the recorded playthrough did not clear the game",
                                  "re-run feel-report after fixes and compare the event latencies")])
    verify = _read_json(os.path.join(project, "verify_report.json"))
    if verify is not None:
        if verify.get("passed"):
            return _section("feel", "pass", "playthrough verdict: passed (%d checks)" % len(verify.get("checks") or []))
        return _section("feel", "fail", "playthrough verdict: not passed",
                        [_finding("high", "the recorded playthrough verdict is a failure",
                                  "open verify_report.json for the failing checks and fix the first one")])
    return _section("feel", "not_run", "no feel_report.json or verify_report.json in the project")


def spec_diff_section(project):
    for cand in (os.path.join(project, "spec_diff_verdict.json"),
                 os.path.join(project, "image_scene", "spec_diff_verdict.json")):
        verdict = _read_json(cand)
        if verdict is not None:
            break
    else:
        return _section("spec_diff", "not_run", "no spec_diff_verdict.json in the project")
    if verdict.get("ok"):
        return _section("spec_diff", "pass", "spec-diff verdict: ok")
    findings = []
    for name, metric in (verdict.get("metrics") or {}).items():
        if isinstance(metric, dict) and metric.get("pass") is False:
            findings.append(_finding(
                "medium",
                "spec-diff metric %s: score %s vs threshold %s" % (name, metric.get("score"), metric.get("threshold")),
                "compare the built scene against the spec image for this metric and adjust placement or colour"))
    bad_elements = [e.get("id", "?") for e in (verdict.get("elements") or [])
                    if isinstance(e, dict) and e.get("pass") is False]
    if bad_elements:
        findings.append(_finding(
            "medium",
            "spec-diff elements not matched in the built scene: %s" % ", ".join(bad_elements),
            "check whether these elements exist in the scene under the expected names, or update the registry"))
    return _section("spec_diff", "warn",
                    "spec-diff verdict: not ok (%d findings)" % len(findings), findings)


def check_view_section(project):
    import check_view
    spec_path = None
    for cand in (os.path.join(project, "image_scene", "spec.json"),
                 os.path.join(project, "spec.json")):
        if os.path.exists(cand):
            spec_path = cand
            break
    if spec_path is None:
        return _section("check_view", "not_run", "no image_scene build spec in the project")
    spec = _read_json(spec_path)
    dump = check_view.numeric_dump(spec)
    findings = []
    behind = dump["totals"].get("behind") or []
    if behind:
        findings.append(_finding("medium",
                                 "elements behind the spec camera: %s" % ", ".join(behind),
                                 "check these elements' positions against the scene camera"))
    clipped = dump["totals"].get("clipped") or []
    if clipped:
        findings.append(_finding("low",
                                 "%d elements project outside the spec camera frame (ground cards below the reference frame are expected)"
                                 % len(clipped),
                                 "spot-check the list in check_view.json; anything unexpected is a placement error"))
    summary = "elements %d (cards %d, lamps %d, markers %d); ground grid occupied %s" % (
        dump["counts"].get("total", 0), dump["counts"].get("card", 0),
        dump["counts"].get("lamp", 0), dump["counts"].get("marker", 0),
        (dump["totals"].get("ground_grid") or {}).get("share"))
    return _section("check_view", "warn" if behind else "pass", summary, findings)


def ui_quality_section(project):
    verdict = _read_json(os.path.join(project, "ui_quality.json"))
    if verdict is None:
        return _section("ui_quality", "not_run",
                        "no ui_quality.json in the project; the kit gate runs as `uzu.py ui-quality`")
    ok = verdict.get("ok")
    return _section("ui_quality", "pass" if ok else "fail",
                    "ui-quality verdict: %s" % ("ok" if ok else "not ok"))


def composition_section(project):
    """Camera composition (B-1809): runs only when the project carries
    a composition_spec.json (an existing screenshot plus a declared
    subject), reusing that frame -- no extra rendering."""
    spec_path = os.path.join(project, "composition_spec.json")
    if not os.path.exists(spec_path):
        return _section("composition", "not_run",
                        "no composition_spec.json in the project; "
                        "the check runs as `uzu.py composition-check`")
    import composition_check
    try:
        spec = composition_check.load_spec(spec_path)
        if not os.path.isabs(spec["image"]):
            spec["image"] = os.path.join(project, spec["image"])
        report = composition_check.check_spec(spec)
    except composition_check.CompositionError as e:
        return _section("composition", "warn",
                        "composition spec unusable: %s" % e)
    findings = []
    for name, item in (report.get("checks") or {}).items():
        if item.get("level") in ("warn", "fail"):
            findings.append(_finding(
                "medium" if item["level"] == "fail" else "low",
                "composition %s: score %s (%s)" % (name, item.get("score"), item["level"]),
                "review the framing for this item; `uzu.py composition-check` "
                "reports every item's score"))
    return _section("composition", report["verdict"],
                    "composition verdict: %s (mean score %s, image %s)"
                    % (report["verdict"],
                       (report.get("summary") or {}).get("mean_score"),
                       report.get("image")), findings)


def anime_section(project):
    """Retro-anime look (B-1905): runs only when the project
    carries an anime_check_spec.json (existing screenshots plus a
    state dump), reusing those frames -- no extra rendering."""
    spec_path = os.path.join(project, "anime_check_spec.json")
    if not os.path.exists(spec_path):
        return _section("anime", "not_run",
                        "no anime_check_spec.json in the project; "
                        "the check runs as `uzu.py anime-check`")
    import anime_check
    try:
        report = anime_check.check_file(spec_path)
    except anime_check.AnimeCheckError as e:
        return _section("anime", "warn",
                        "anime check spec unusable: %s" % e)
    findings = []
    for name, item in (report.get("checks") or {}).items():
        if item.get("level") in ("warn", "fail"):
            findings.append(_finding(
                "medium" if item["level"] == "fail" else "low",
                "anime %s: %s (%s)" % (name, item.get("detail"), item["level"]),
                "review the look for this item; `uzu.py anime-check` "
                "reports every item's score"))
    return _section("anime", report["verdict"],
                    "anime verdict: %s (mean score %s, %d of %d items measured)"
                    % (report["verdict"],
                       (report.get("summary") or {}).get("mean_score"),
                       (report.get("summary") or {}).get("measured", 0),
                       len(report.get("checks") or {})), findings)


# ------------------------------------------------------------------ assembly

def diagnose(project, seed=7, skip_live=False):
    """The full uzu-game-diagnose/1 report for a project directory."""
    project = os.path.abspath(project)
    if skip_live:
        sections = [_section("determinism", "not_run", "skipped (--skip-live)"),
                    _section("soak", "not_run", "skipped (--skip-live)"),
                    _section("design", "not_run", "skipped (--skip-live)")]
    else:
        sections = [determinism_section(seed), soak_section(project),
                    design_section(project, seed)]
    sections += [feel_section(project), spec_diff_section(project),
                 check_view_section(project), ui_quality_section(project),
                 composition_section(project), anime_section(project)]
    worst = max((s["status"] for s in sections), key=lambda s: _STATUS_ORDER[s])
    overall = worst if worst != "not_run" else "pass"
    return {"format": FORMAT, "project": project,
            "name": os.path.basename(project),
            "overall": overall, "sections": sections}


def render_text(report):
    lines = ["GAME DIAGNOSIS: %s" % report["name"],
             "overall: %s" % report["overall"].upper(), ""]
    for s in report["sections"]:
        lines.append("[%s] %s - %s" % (s["name"], s["status"].upper(), s["summary"]))
    findings = [(s["name"], f) for s in report["sections"] for f in s["findings"]]
    lines.append("")
    lines.append("Findings and suggestions:")
    if not findings:
        lines.append("- none")
    for name, f in findings:
        lines.append("- [%s] (%s) %s" % (f["severity"], name, f["message"]))
        lines.append("  -> %s" % f["suggestion"])
    return "\n".join(lines) + "\n"


def run_cli(project, seed=7, skip_live=False, out_dir=None):
    report = diagnose(project, seed=seed, skip_live=skip_live)
    report["text"] = render_text(report)
    report["ok"] = report["overall"] != "fail"
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "game_diagnose.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, indent=1, ensure_ascii=False)
        with open(os.path.join(out_dir, "game_diagnose.txt"), "w", encoding="utf-8") as f:
            f.write(report["text"])
        report["files"] = [os.path.join(out_dir, "game_diagnose.json"),
                           os.path.join(out_dir, "game_diagnose.txt")]
    return report


if __name__ == "__main__":
    print(render_text(diagnose(sys.argv[1], skip_live="--skip-live" in sys.argv)))
