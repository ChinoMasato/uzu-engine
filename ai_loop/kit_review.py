#!/usr/bin/env python3
"""Machine legend review for the platformer kits (BACKLOG B-2302).

B-2301 put the Nuwa-distilled legend viewpoints behind a command
(`uzu.py review`): someone has to invoke it, with materials, before
the yardsticks say anything. The kits' verify, meanwhile, already
MEASURES the facts several of those yardsticks judge by -- the
reachability margin, the UI placement and text size, whether a look
is set, whether the game was really played. This module closes that
gap: it derives a small review deterministically from a kit verify
report and attaches it to the report itself, so the flow
(build -> verify -> fix) carries the legends' insight without an
extra invocation.

Honesty rules, inherited from legend_review and the
legend-perspective-review procedure:

- Every finding cites the measured number it rests on and the
  viewpoint(s) whose published "watch" line it maps to. Nothing is
  invented: a finding exists only when a measurement exists.
- The output follows the procedure's shape, trimmed to three
  sections: agreements (複数視点が一致する点), splits (視点が割れる
  点 = 設計判断の分かれ目) and the single first fix (まず直す1つ).
- The review is ADVICE. It never changes the verify verdict:
  "affects_gate" is False in the output and the kits compute their
  ok/verdict without looking at this block.
- The full prose review still belongs to an AI executing the
  composed prompt: the materials text is included here so it can be
  handed to `uzu.py review` verbatim, but no skill texts are
  embedded (token economy, B-2501).

Which insight became what (the B-2302/B-2303 line):
- Mechanised into GATES (they fail verify): reachability (B-2402 /
  B-2407, pre-existing), UI placement (B-2408) and, from B-2303,
  the UI text-size floor -- Norman's signifiers and Toriyama's
  at-a-glance readability, as a number.
- Mechanised here as ADVICE (measured, but a matter of degree):
  the step-margin readings of Miyazaki / Csikszentmihalyi /
  Miyamoto, the small-text reading of Norman / Toriyama above the
  gate floor, the look-is-set reading of de Jong / Faucher (3D) /
  Toriyama / Sakurai (2D), and Karpathy's "stand on the verifying
  side" when the real-play step was skipped.
- NOT mechanised, left to the full review: everything that needs
  the work itself rather than its measurements -- theme, story,
  character, sound, whether the core play is interesting. No
  number in a verify report carries those, so this module does not
  pretend to judge them.

Standard library only.
"""

import os
import re

import legend_review
import reach_check
import reach_check_3d

FORMAT = "uzu-kit-review/1"

# Step-margin bands, as a fraction of the jump envelope's maximum
# height. Above TIGHT the worst step leaves little room for a
# first-time player's imperfect jump; at or below ROOMY the margin
# is comfortable. Between them the two difficulty lenses genuinely
# disagree, which is exactly what a "split" is for.
MARGIN_TIGHT = 0.75
MARGIN_ROOMY = 0.5

# Text-size advisory band: the gate floor itself is 20px (B-2303,
# platformer_kit3d.MIN_FONT_SIZE). Between the floor and ADVISORY
# the text passes the gate but Norman / Toriyama still call it
# small; at or above ADVISORY no lens raises it.
FONT_ADVISORY = 24

# The 2D kit's UI text sizes live in kits/platformer2d/
# platformer_game.gd (the 2D kit has no UI probe); mirrored here so
# the review can cite them, and pinned against the GDScript by the
# kit review tests.
KIT_2D_FONTS = {"HudLabel": 28, "ClearLabel": 44}

GENRES = {"2d": "プラットフォーマー", "3d": "3Dプラットフォーマー"}


def _project_name(project):
    """config/name from the project's project.godot, else the
    directory name -- the review's subject."""
    try:
        with open(os.path.join(project, "project.godot"), encoding="utf-8") as f:
            for line in f:
                m = re.match(r'\s*config/name\s*=\s*"([^"]+)"', line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return os.path.basename(os.path.abspath(project))


def _worst_step_ratio(kind, spec):
    """The worst step a player MUST clear, as a fraction of the
    jump height: over the reach gate's own graph (reach_check /
    reach_check_3d envelope and edge test), the minimax rise --
    for each platform, the path from the start that minimises the
    largest single rise, then the worst of those. A staircase level
    therefore reads as its step size, not as the biggest jump the
    graph happens to allow (a tall platform standing on the ground
    plane is jumpable in one leap, but no one has to)."""
    if not spec or not spec.get("physics"):
        return None
    platforms = spec.get("platforms") or []
    if len(platforms) < 2:
        return 0.0
    reach_mod = reach_check_3d if kind == "3d" else reach_check
    try:
        env = reach_mod.jump_envelope(spec["physics"])
    except (TypeError, ValueError, KeyError):
        return None

    def rise(src, dst):
        return (dst["top"] - src["top"]) if kind == "3d" else (src["y"] - dst["y"])

    start = spec.get("start_platform", 0)
    if not isinstance(start, int) or not 0 <= start < len(platforms):
        start = 0
    best = [None] * len(platforms)
    best[start] = 0.0
    changed = True
    while changed:
        changed = False
        for i, src in enumerate(platforms):
            if best[i] is None:
                continue
            for j, dst in enumerate(platforms):
                if i == j or not reach_mod._can_reach(env, src, dst):
                    continue
                cand = max(best[i], max(0.0, rise(src, dst)))
                if best[j] is None or cand < best[j]:
                    best[j] = cand
                    changed = True
    required = [b for b in best if b is not None]
    if not required:
        return None
    return max(required) / env["max_height"]


def _pct(ratio):
    return f"{round(ratio * 100)}%"


def _finding(topic, perspectives, point, evidence):
    people = []
    for pid in perspectives:
        p = legend_review.BY_ID[pid]
        people.append({"id": pid, "name": p["name"], "watch": p["watch"]})
    return {"topic": topic, "perspectives": people,
            "point": point, "evidence": evidence}


def build_kit_review(kind, project, spec, report):
    """Derive the review block for one kit verify report.

    kind is "2d" or "3d"; spec is the project's level spec dict (or
    None); report is the verify report the block will be attached
    to (its reach_check / engine_run / playtest / ui_layout entries
    are the evidence base). Pure: no engine run, no file writes
    beyond reading project.godot for the subject name.
    """
    subject = _project_name(project)
    genre = GENRES[kind]
    reach = report.get("reach_check") or {}
    physics = reach.get("physics") or {}
    max_jump = physics.get("max_jump_height")
    ratio = _worst_step_ratio(kind, spec)
    look = (spec or {}).get("look") or {}
    ui_layout = report.get("ui_layout") or {}

    # The measured UI text sizes: the 3D probe reports them per
    # element; the 2D kit's are its published part constants.
    fonts = {}
    if kind == "3d":
        for r in ui_layout.get("rects") or []:
            if r.get("font_size"):
                fonts[r["name"]] = r["font_size"]
    else:
        fonts = dict(KIT_2D_FONTS)
    min_font = min(fonts.values()) if fonts else None
    min_font_name = min(fonts, key=fonts.get) if fonts else None

    unit = "m" if kind == "3d" else "px"
    measured = [
        f"到達性: {reach.get('verdict', '未実施')}",
        f"実プレイ: {(report.get('playtest') or {}).get('status', '未実施')}",
    ]
    if kind == "3d":
        measured.append(f"UI配置: {ui_layout.get('status', '未実施')}")
    materials = (
        f"{genre}『{subject}』。移動とジャンプで収集物を全て集めるとクリア、"
        f"タイム表示とリトライがある。足場{len((spec or {}).get('platforms') or [])}個、"
        f"収集物{len((spec or {}).get('collectibles') or [])}個。"
    )
    if max_jump:
        materials += f"ジャンプ到達高さ{max_jump}{unit}、最悪段差は到達高さの{_pct(ratio)}。"
    if look.get("name"):
        if kind == "3d":
            materials += (f"見た目はルック「{look['name']}」が既定で、"
                          f"ライティングと光と影で画面のリッチさを決める。")
        else:
            materials += (f"見た目はルック「{look['name']}」が既定で、"
                          f"足場と収集物とプレイヤーの色を決める。")
    if min_font:
        materials += f"一番小さいUI文字は{min_font}px（{min_font_name}）。"

    agreements, splits, notes = [], [], []
    fixes = []  # (priority, action, basis, perspective ids); lower wins

    # --- Reachability: a failed gate is also the review's top fix.
    if reach.get("verdict") == "fail":
        un = reach.get("unreachable") or {}
        names = ([f"足場{i}" for i in un.get("platforms", [])]
                 + [f"収集物{i}" for i in un.get("collectibles", [])])
        agreements.append(_finding(
            "到達できない場所がある", ["miyazaki", "csikszentmihalyi", "miyamoto"],
            f"{'、'.join(names) or '一部'}に物理的に届かない。難しさではなく進行の断絶として直す対象",
            f"到達性ゲート verdict=fail、未到達: {names}"))
        fixes.append((0,
                      f"{names[0] if names else '未到達の足場'}への段差・距離をジャンプ到達範囲"
                      f"（高さ{max_jump}{unit}）の内側に収める",
                      "到達性ゲートの実測（reach_check）", ["miyazaki", "csikszentmihalyi"]))

    # --- Step margin: the difficulty lenses read one number.
    if ratio is not None and reach.get("verdict") != "fail":
        if ratio > MARGIN_TIGHT:
            agreements.append(_finding(
                "段差の余裕が薄い", ["miyazaki", "csikszentmihalyi"],
                f"最悪段差が到達高さの{_pct(ratio)}。届くが初見では詰まりやすい余裕の薄さ",
                f"最悪段差比 {_pct(ratio)}（到達高さ {max_jump}{unit}）"))
            fixes.append((3,
                          "最悪段差を下げるかジャンプ力を上げ、段差比を到達高さの75%以下にする",
                          f"段差比 {_pct(ratio)}", ["miyazaki", "csikszentmihalyi"]))
        elif ratio > MARGIN_ROOMY:
            splits.append(_finding(
                "段差の余裕（到達高さの" + _pct(ratio) + "）",
                ["miyazaki", "csikszentmihalyi"],
                "宮崎英高の物差しでは「届くが油断できない」手応えとして成立しうる。"
                "チクセントミハイの物差しでは、技能が追いつく前に不安側へ寄る余地がある。"
                "狙う手応えか、初見の詰まりかは設計判断の分かれ目",
                f"最悪段差比 {_pct(ratio)}（到達高さ {max_jump}{unit}）"))
            fixes.append((4,
                          "最悪段差が狙った手応えか初見の詰まりか、実プレイで詰まる場所を観察して決める",
                          f"段差比 {_pct(ratio)}", ["miyazaki", "csikszentmihalyi"]))
        else:
            agreements.append(_finding(
                "段差に余裕がある", ["miyamoto", "csikszentmihalyi"],
                f"最悪段差は到達高さの{_pct(ratio)}で、初めて触る人でも進める余裕がある",
                f"最悪段差比 {_pct(ratio)}（到達高さ {max_jump}{unit}）"))

    # --- UI text size: gate floor is B-2303's; this is the band above it.
    if min_font is not None:
        if min_font < 20:
            agreements.append(_finding(
                "文字が下限未満", ["norman", "toriyama-akira"],
                f"一番小さい文字（{min_font_name} {min_font}px）が下限20pxを割っている",
                f"最小フォント {min_font}px（{min_font_name}）"))
            fixes.append((1, f"{min_font_name} の文字を20px以上にする",
                          f"最小フォント {min_font}px", ["norman", "toriyama-akira"]))
        elif min_font < FONT_ADVISORY:
            agreements.append(_finding(
                "文字が小さめ", ["norman", "toriyama-akira"],
                f"一番小さい文字（{min_font_name} {min_font}px）は下限は満たすが、"
                "一目で掴む情報としては小さい",
                f"最小フォント {min_font}px（{min_font_name}）"))
            fixes.append((2, f"{min_font_name} の文字を{FONT_ADVISORY}px以上に上げる",
                          f"最小フォント {min_font}px", ["norman", "toriyama-akira"]))
        else:
            agreements.append(_finding(
                "文字の大きさ", ["norman", "toriyama-akira"],
                f"UI文字は最小でも{min_font}pxあり、一目で読める大きさが保たれている",
                f"最小フォント {min_font}px（{min_font_name}）"))

    # --- Look: set by name, or left to part defaults.
    if look.get("name"):
        people = ["sjoerd-dejong", "faucher"] if kind == "3d" else ["toriyama-akira", "sakurai"]
        agreements.append(_finding(
            "ルックが名前で決まっている", people,
            f"ルック「{look['name']}」が仕様に入り、色と光の設計が最初から名前で決まっている",
            f"レベル仕様 look.name = {look['name']}"))
    else:
        people = ["sjoerd-dejong", "faucher"] if kind == "3d" else ["toriyama-akira", "sakurai"]
        agreements.append(_finding(
            "ルックが未設定", people,
            "レベル仕様にルックが無く、見た目が部品の既定色任せになっている",
            "レベル仕様に look 節が無い"))
        fixes.append((5, "レベル仕様に look 節を入れ、色と光を名前つきルックで決める",
                      "look 節の不在", people))

    # --- Verification honesty: a skipped real-play step is a hole
    # the review names instead of papering over (Karpathy's lens).
    playtest = report.get("playtest") or {}
    if playtest.get("status") == "skipped":
        notes.append(_finding(
            "実プレイ未確認", ["karpathy"],
            "実プレイ検証が skipped で、「実際に遊んで通せるか」はまだ検証の外にある",
            f"playtest skipped: {playtest.get('reason')}"))
        fixes.append((6, "エンジンバイナリのある環境で verify を再実行し、実プレイ検証を通す",
                      "playtest skipped", ["karpathy"]))

    if fixes:
        fixes.sort(key=lambda f: f[0])
        _pri, action, basis, pids = fixes[0]
        first_fix = {"action": action, "basis": basis,
                     "perspectives": [legend_review.BY_ID[p]["name"] for p in pids]}
    else:
        first_fix = {
            "action": "機械計測の範囲では直す点は見つからなかった。次の一手は初めての人に"
                      "実プレイしてもらい、詰まる場所を観察すること",
            "basis": "計測した全項目が物差しの範囲内",
            "perspectives": [legend_review.BY_ID["newell"]["name"]],
        }

    brief = legend_review.build_brief(genre, materials)
    return {
        "format": FORMAT,
        "kind": "machine",
        "affects_gate": False,
        "note": ("助言であり verify の合否は変えない。指摘は全て verify の実測値に"
                 "根拠を持ち、測っていないこと（テーマ・物語・音・遊びの核）は判定していない。"
                 "全文のレビューは、この材料テキストを uzu.py review に渡して得られる。"),
        "disclaimer": legend_review.DISCLAIMER,
        "subject": subject,
        "genre": genre,
        "materials": materials,
        "measured": measured,
        "perspectives": brief["perspectives"],
        "agreements": agreements,
        "splits": splits,
        "notes": notes,
        "first_fix": first_fix,
    }
