#!/usr/bin/env python3
"""MCP server for U.ZU Game Engine (BACKLOG B-402): engine and look operations as tools.

Speaks the Model Context Protocol over stdio (JSON-RPC 2.0, one message per
line) and runs ai_loop/uzu.py (engine and look) for each tool call, so an
MCP client (for example Claude Code) can operate a project directly.

Usage: ai_loop/mcp_server.py --project <project-dir> [--read-only] [--no-eval]
       ai_loop/mcp_server.py --self-test

--read-only offers and runs only tools whose effect is "read" (TOOL_EFFECTS);
--no-eval hides and refuses tools that run code chosen outside the engine.

Register with Claude Code, for example:
  claude mcp add uzu-engine -- python3 /path/to/ai_loop/mcp_server.py --project /path/to/game
Standard library only.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILLS_DIR = os.path.join(HERE, "skills")
PROTOCOL_VERSION = "2025-06-18"
DISCOVER_PROTOCOL_VERSION = "2026-07-28"
SERVER_INFO = {"name": "uzu-engine", "version": "0.1"}
CAPABILITIES = {
    "tools": {},
    "resources": {},
    "extensions": {"io.modelcontextprotocol/skills": {}},
}


def _str(description):
    return {"type": "string", "description": description}


SCENE = _str("Scene path, e.g. res://main.tscn")
NODE = _str('Node path relative to the scene root ("." is the root)')

# name: (script, command, description, properties, required)
TOOLS = {
    "animation_motion": (
        "anim", "motion", "Generate looping idle, walk and run clips for a rigged model and report clip lengths and loop seams.",
        {"model": _str("Imported rigged model path"), "out": _str("New .tscn path"), "bones": _str("Optional JSON file of bone overrides"),
         "speed": _str("Playback rate multiplier"), "stride": _str("Limb swing multiplier"), "weight": _str("0 to 1 body weight feel")},
        ["model", "out"],
    ),
    "animation_align": (
        "anim", "align", "Align transparent PNG sprite frames to a common canvas and bottom-center anchor without resampling.",
        {"frames-dir": _str("Input PNG directory"), "out": _str("New output directory")}, ["frames-dir", "out"],
    ),
    "dialogue_validate": (
        "dialogue",
        "",
        "Validate a dialogue and quest-flag graph. Report unreachable nodes, missing branches, flag errors and text lengths. Optionally write the verified graph.",
        {
            "spec": _str("Dialogue source JSON path"),
            "out": _str("Optional validated JSON output path"),
            "max-chars": _str("Character budget per text field (default 160)"),
        },
        ["spec"],
    ),
    "sfx_generate": (
        "sfx-lumina",
        "",
        "Search, render, and place Lumina SFX WAV files into the Godot project from a uzu-sfx-request/1 JSON file.",
        {
            "request": _str("Path to uzu-sfx-request/1 JSON file"),
            "lumina-dir": _str("Optional path to Lumina skill directory (overrides UZU_LUMINA_DIR)"),
            "dest": _str("Optional destination res:// directory overriding request.dest"),
        },
        ["request"],
    ),
    "autopilot_play": (
        "autopilot",
        "",
        "Replay a saved operation sequence (uzu-autopilot/1, B-312) in the project with the standard autopilot; optionally record a B-313 play log. Returns steps executed, checkpoints reached, and whether the game ended.",
        {
            "sequence": _str("Path to the uzu-autopilot/1 sequence JSON file"),
            "seed": _str("Seed override (optional)"),
            "state": _str("Comma-separated state paths to read at each step (optional)"),
            "log": _str("Optional play-log JSONL path to record"),
        },
        ["sequence"],
    ),
    "design_check": (
        "design-check",
        "",
        "Design verification by AI play (uzu-design-check/1, B-315): level targets reached per route, route time comparison, and balance statistics across expert/normal/novice skill levels with stuck-point and unclearable flags. Needs the project's verify_playthrough.py to export a DESIGN_DRIVER.",
        {
            "runs": _str("Balance runs per skill level (default 3)"),
            "seed": _str("Base seed (default 7)"),
            "skills": _str("Comma-separated skill levels (default expert,normal,novice)"),
            "routes-only": _str("Skip the balance runs: 'true' or 'false' (default false)"),
        },
        [],
    ),
    "check_view": (
        "check-view",
        "",
        "Simplified check view + numeric dump (uzu-check-view/1, B-317) from a B-1207 build spec, without running the engine: element counts, projected screen boxes, occupancy, edge margins (negative = clipped), viewport and ground occupancy grids, plus a wireframe diagram PNG keyed by element index.",
        {
            "spec": _str("Path to the build spec JSON"),
            "out": _str("Output directory for check_view.json/png (default <project>/check_view)"),
        },
        ["spec"],
    ),
    "game_diagnose": (
        "game-diagnose",
        "",
        "One game diagnosis report (uzu-game-diagnose/1, B-318): live determinism (fixed-seed replay x2, state-hash comparison) and 300-frame no-input soak checks, bundled with the design-check, feel, spec-diff, check-view and ui-quality verdicts found in the project. Returns JSON plus a text rendering listing every section's verdict and the improvement suggestions.",
        {
            "seed": _str("Seed for the live checks (default 7)"),
            "skip-live": {"type": "boolean", "description": "Skip the live determinism/soak/design runs (report sections as not_run)"},
            "out": _str("Directory to also write game_diagnose.json/.txt into"),
        },
        [],
    ),
    "step_record": (
        "step-record",
        "",
        "Fixed-step recording (uzu-step-record/1, B-319): play a replay file at the fixed 60 fps, storing every frame's inputs and B-307 state hash in a sha256 hash chain (tamper-evident verification record). With out, the full record is written to that file and the reply carries a truncated copy.",
        {
            "replay": _str("Replay JSON in the sample_replay.json shape ({events: [{frame, action, pressed}]})"),
            "seed": _str("Game seed (default 7)"),
            "out": _str("Write the full record JSON to this path"),
        },
        ["replay"],
    ),
    "step_verify": (
        "step-verify",
        "",
        "Verify a B-319 step record: recompute its hash chain offline (edits are located to the frame), then replay the game live with the recorded seed and inputs and report the first frame whose live chain diverges from the record.",
        {
            "record": _str("Path to a uzu-step-record/1 record JSON"),
        },
        ["record"],
    ),
    "rig_check": (
        "rig-check",
        "",
        "Bone/rig sanity check for a skinned GLB (uzu-rig-check/1, B-1810), standard library only (no engine, no Blender): hierarchy/template completeness, weight sums and unskinned vertices, dominant weights placed on far bones while a much closer bone exists (auto-weight misassignment), joint placement vs driven-vertex centroids, left/right symmetry, and a sampled skinning stress test per joint. Returns per-bone flags and a pass/warn/fail verdict.",
        {
            "model": _str("Path to the skinned .glb model"),
            "template": _str("Bone template: auto (default), horse, humanoid or none"),
            "max-influences": _str("Max bone influences per vertex (default 4)"),
            "out": _str("Write the full report JSON to this path"),
        },
        ["model"],
    ),
    "motion_check": (
        "motion-check",
        "",
        "Animation quality check for a GLB clip (uzu-motion-check/1, B-1801), standard library only: per-joint angular jerk outliers (median + 5 sigma of the rotation-vector jerk), foot skating measured as deviation from each foot's own contact reference velocity (zero for root motion, belt speed for in-place cycles; raw contact travel is reported alongside), loop seam pose/velocity gaps, and ground penetration. Returns findings per category and a pass/warn/fail verdict.",
        {
            "model": _str("Path to the .glb with the animation"),
            "anim": _str("Animation name (default: first clip)"),
            "fps": _str("Sampling rate (default 30)"),
            "feet": _str("Comma-separated foot bone names (default: name pattern)"),
            "ground": _str("Ground Y override (default: highest foot floor)"),
            "out": _str("Write the full report JSON to this path"),
        },
        ["model"],
    ),
    "audio_percept": (
        "audio-percept",
        "",
        "Perceptual-leaning audio checks over a set of WAVs (uzu-audio-percept/1, B-1803), standard library only: loudness balance judged on event RMS (50 ms windows near the loudest; full RMS and peak also reported) against the category or overall median, loop seam click risk (wrap sample step vs the file's own median step, plus 50 ms window RMS ratio), and masking suspicion for manifest 'together' groups via 8-band energy overlap. Input is a WAV directory (categories guessed from filename prefixes) or a manifest JSON. Returns per-file levels and a pass/warn/fail verdict.",
        {
            "source": _str("WAV directory or manifest JSON path"),
            "loop-all": _str("Treat every file as a loop when 'true' (optional)"),
            "out": _str("Write the full report JSON to this path"),
        },
        ["source"],
    ),
    "visual_check": (
        "visual-check",
        "",
        "Screen perceptual quality check over screenshot frames (uzu-visual-check/1, B-1802), standard library only (own PNG decoder): temporal flicker per grid cell after detrending (scene cuts and slow drift do not count; rectangles of intentional effects can be excluded), similarity to a reference frame from grid luminance structure plus colour histogram (with suspected missing-element cells), and information density / contrast floors. Input is a directory of frame PNGs or a single PNG. Returns findings and a pass/warn/fail verdict.",
        {
            "source": _str("Directory of frame PNGs, or one PNG"),
            "reference": _str("Reference PNG to compare against (optional)"),
            "exclude": _str("JSON list of normalized rectangles to exclude from flicker checks (optional)"),
            "out": _str("Write the full report JSON to this path"),
        },
        ["source"],
    ),
    "composition_check": (
        "composition-check",
        "",
        "Camera composition check over an existing screenshot (uzu-composition-check/1, B-1809), standard library only, no extra rendering: per-item scores for rule-of-thirds placement, subject occupancy, headroom/lookroom, camera tilt (from the declared roll), unintended edge cuts, left/right luminance balance, and subject separation (90th-percentile luminance inside the subject bbox vs its local surround ring). Input is a spec JSON declaring the image, the subject center/bbox in normalized coordinates, and optionally roll_deg and look_dir. Returns item scores and a pass/warn/fail verdict; also runs inside game_diagnose when a project carries composition_spec.json.",
        {
            "source": _str("Path to the composition spec JSON"),
            "out": _str("Write the full report JSON to this path"),
        },
        ["source"],
    ),
    "anime_check": (
        "anime-check",
        "",
        "Retro-anime look check over existing screenshots plus a state dump (uzu-anime-check/1, B-1905), standard library only, no extra rendering: per-item scores for cel shading quantization (about three bands, not a gradient), cel nodes casting no computed shadow (state dump), stepped motion matching the declared fps stage (state dump), paint-side lighting staying fixed across camera moves, and the wobble phase advancing only on moved frames (state dump). Input is a spec JSON declaring frames, cel/paint regions in normalized coordinates, camera_moved and the state dump. Returns item scores and a pass/warn/fail verdict; also runs inside game_diagnose when a project carries anime_check_spec.json.",
        {
            "source": _str("Path to the anime check spec JSON"),
            "out": _str("Write the full report JSON to this path"),
        },
        ["source"],
    ),
    "share_encode": (
        "share-encode",
        "",
        "Encode a small JSON value (a versus setup, a custom-stage recipe) into a serverless share code (uzu-share-code/1, B-1407): zlib compression when it helps, a CRC-32 checksum so a mistyped or tampered character is a structured error, base32 grouped in 4s for reading aloud. Caps: 4096 JSON bytes / 1024 code characters. Returns the code and its real length.",
        {
            "source": _str("Path to the JSON file to encode"),
        },
        ["source"],
    ),
    "share_decode": (
        "share-decode",
        "",
        "Decode a share code (uzu-share-code/1, B-1407) back to the original JSON value. The CRC-32 is verified before parsing, so mistyped or changed codes come back as errors, never as silently different data. --out also writes the JSON to a file.",
        {
            "code": _str("The share code, e.g. 'MFRGG-2DFMY-...'"),
            "out": _str("Also write the decoded JSON to this path"),
        },
        ["code"],
    ),
    "idea_generate": (
        "idea",
        "",
        "Generate a game idea with the alphaPop conversion (uzu-game-idea/1, B-2201): draw a base x theme x twist combination (deterministic for a seed; any slot may be fixed instead) and convert it through the A/B questions (theme-first: what play is only possible because of this theme? system-first: what theme makes this play shine?), an irreplaceable-point statement, the 5-layer fun check and the forced-weirdness / substitutability checks. Returns the structured conversion as JSON (default), a build brief (format=brief) that can be handed to a builder verbatim, or a planning worksheet (format=worksheet). With issue=true the brief is also filed as a fixed-mode prompt request (uzu-prompt-request/1, B-1327) in the project. All 60 themes and 40 twists carry hand-written conversion hints; unknown free inputs fall back to fill-in guidance. Every format also carries a legend perspective brief (B-2304): the viewpoints the legend review auto-selection picks for the combination, as metadata only (legend_brief in the JSON; a viewpoint section in the brief / worksheet texts).",
        {
            "base": _str("Fix the base game slot instead of drawing it"),
            "theme": _str("Fix the theme slot instead of drawing it"),
            "twist": _str("Fix the twist slot instead of drawing it"),
            "seed": _str("Draw seed; the same seed always draws the same combination"),
            "format": _str("json (default) | brief | worksheet"),
            "title": _str("Title override"),
            "pattern": _str("Title pattern index 0-5"),
            "issue": {"type": "boolean", "description": "Also file the brief as a prompt request in the project"},
            "request-id": _str("Prompt request id when issuing (default idea-<seed> or idea-manual)"),
            "out": _str("Also write the result to this path"),
        },
        [],
    ),
    "review_game": (
        "review",
        "",
        "Review a game plan or work through legend creator viewpoints (uzu-game-review/1, B-2301): select 2-4 of the 15 legend game creators' viewpoints (imitation frameworks distilled from their PUBLIC materials -- NOT the creators' own views or words, never quote them as such) by genre affinity and keyword fit, spread across the design / story / people / craft axes, and compose the full review prompt verbatim (fixed mode) embedding ONLY the selected viewpoints' skill texts. Returns the structured package: materials verdict, the selected viewpoints and the prompt. Thin or missing materials return verdict=insufficient (cannot judge) with the missing pieces named instead of a fabricated review. With issue=true the prompt is also filed as a fixed-mode prompt request (uzu-prompt-request/1, B-1327) in the project. Materials come from subject/genre/text or from source (a JSON file with subject/genre/text, or a plain text file).",
        {
            "subject": _str("The work's title / name"),
            "genre": _str("Genre, e.g. アクション, RPG, ノベル, ホラー"),
            "text": _str("The plan / work description: what the game is, its core play, current state"),
            "source": _str("Path to a materials file (JSON with subject/genre/text, or plain text)"),
            "perspectives": _str("Explicit viewpoint ids, comma-separated (sakurai,miyamoto,horii,miyazaki,yoshida,iwata,sakaguchi,kojima,yokoo,nagoshi,nomura,tajiri,masuda,zun,tobyfox); overrides auto-selection"),
            "count": _str("How many viewpoints to auto-select, 2-4 (default 3)"),
            "format": _str("json (default) | prompt"),
            "issue": {"type": "boolean", "description": "Also file the prompt as a prompt request in the project"},
            "request-id": _str("Prompt request id when issuing (default review-manual)"),
            "out": _str("Also write the result to this path"),
        },
        [],
    ),
    "platformer_kit": (
        "platformer-kit",
        "",
        "2D platformer skeleton kit (uzu-platformer-kit/1, B-2401): scaffold copies the reusable kit parts (a player character body with left/right movement and jump, collectible items with a pickup event and counter, and a clear judge -- collect every item to clear, with clear time and retry) from ai_loop/kits/platformer2d/ into the project, writes a starter main.tscn and a level spec (platformer_level.json, uzu-platformer-level/1), and automatically runs verify: part presence plus the B-2402 reachability gate over the level plus a headless engine run that fails on script parse / load errors (B-2403; the run step reports skipped when no engine binary is available) plus the B-2404 real-play verification, where the kit's playtest driver plays the game with simulated key input through the real physics and must collect everything and clear (skipped the same way). action=verify re-runs the gate on an existing kit project; action=selftest scaffolds into a temp project and proves the gate also catches a broken level. Physics numbers are published as data in ai_loop/presets/game/platformer2d.json. The kit also ships a named look and pickup feedback by default (B-2405): the spec's look section fixes the palette and the collectibles' glow, and a pickup fires a code-drawn burst plus a pop on the player and HUD counter. Verify reports also carry a machine legend review (B-2302, ai_loop/kit_review.py): agreements / splits / the one first fix derived deterministically from the verify's own measurements -- advice only, it never changes the verdict; no-review=true leaves it off.",
        {
            "action": _str("scaffold (default) | verify | selftest"),
            "out": _str("Also write the report JSON to this path"),
            "no-review": {"type": "boolean", "description": "Skip the machine legend review attachment (B-2302)"},
        },
        [],
    ),
    "reach_check": (
        "reach-check",
        "",
        "Reachability gate for a 2D platformer level (uzu-reach-check/1, B-2402), standard library only: from the player physics (move speed, jump velocity, gravity) compute the jump envelope (maximum jump height and horizontal range at any rise), then judge by breadth-first search over the jump graph whether every platform and every collectible of a level spec (uzu-platformer-level/1) is reachable from the start platform. A step or gap beyond the envelope fails the gate with the unreachable platform / collectible indices named. The project slot is a project directory holding platformer_level.json, or a spec file; spec overrides the path.",
        {
            "spec": _str("Path to the level spec JSON (default: <project>/platformer_level.json, or the project slot itself when it is a file)"),
            "out": _str("Also write the report JSON to this path"),
        },
        [],
    ),
    "platformer_kit_3d": (
        "platformer-kit-3d",
        "",
        "3D platformer skeleton kit (uzu-platformer-kit-3d/1, B-2406): scaffold copies the reusable 3D kit parts (a 3D player character body with ground-plane movement and jump, a smooth follow camera, glowing collectible items with a pickup event and counter, a clear judge -- collect every item to clear, with clear time and retry -- and a title screen) from ai_loop/kits/platformer3d/ into the project, writes a starter title.tscn / main.tscn and a 3D level spec (platformer_level_3d.json, uzu-platformer-level-3d/1), and automatically runs verify: part presence plus the B-2407 3D reachability gate over the level plus a headless engine run that fails when a script does not load or run cleanly plus the real-play verification (the kit's playtest driver starts from the title screen and plays with simulated key input through the real physics, collecting by body contact only) plus the B-2408 UI layout check, which measures the real rects of the HUD, clear panel / label and title elements and fails any element outside the viewport, and the B-2303 UI text-size floor, which fails any main UI element whose measured font size is below 20px (Norman / Toriyama readability, mechanised; the floor is published as ui_min_font_size in the preset) (the engine steps report skipped when no engine binary is available). action=verify re-runs the gate on an existing kit project; action=selftest scaffolds into a temp project and proves the gate also catches a broken level and the experiment's off-screen clear panel fixture. Physics, look and camera numbers are published as data in ai_loop/presets/game/platformer3d.json. The UZULook golden-hour look is applied by default through a guarded ClassDB call: the full finish on the U.ZU fork, a built-in golden-hour environment on stock Godot. Verify reports also carry a machine legend review (B-2302, ai_loop/kit_review.py): agreements / splits / the one first fix derived deterministically from the verify's own measurements -- advice only, it never changes the verdict; no-review=true leaves it off. Since B-2409 the game also builds its visual finish by default (backdrop decor with lamps, platform top caps, light motes, pickup bursts, landing squash and dust; post / decor / fx numbers in the same preset).",
        {
            "action": _str("scaffold (default) | verify | selftest"),
            "out": _str("Also write the report JSON to this path"),
            "no-review": {"type": "boolean", "description": "Skip the machine legend review attachment (B-2302)"},
        },
        [],
    ),
    "reach_check_3d": (
        "reach-check-3d",
        "",
        "Reachability gate for a 3D platformer level (uzu-reach-check-3d/1, B-2407), standard library only: from the player physics (move speed, jump velocity, gravity) compute the jump envelope (maximum jump height and horizontal range at any rise), then judge by breadth-first search over the jump graph whether every platform and every collectible of a 3D level spec (uzu-platformer-level-3d/1) is reachable from the start platform. A step or gap beyond the envelope fails the gate with the unreachable platform / collectible indices named. The project slot is a project directory holding platformer_level_3d.json, or a spec file; spec overrides the path.",
        {
            "spec": _str("Path to the level spec JSON (default: <project>/platformer_level_3d.json, or the project slot itself when it is a file)"),
            "out": _str("Also write the report JSON to this path"),
        },
        [],
    ),
    "pixel_check": (
        "pixel-check",
        "",
        "Pixel-art uniformity check over an existing screenshot (uzu-pixel-check/1, B-1212), standard library only, no extra rendering: verifies the game area is an exact integer multiple of the declared base resolution and that every scaled source block is a single colour (filtering blur and fractional resampling mix colours inside blocks and are reported with positions). Input is a spec JSON declaring the image, an optional crop [x,y,w,h] excluding letterbox bars, and the base [w,h]. Returns item scores and a pass/warn/fail verdict.",
        {
            "source": _str("Path to the pixel check spec JSON"),
            "out": _str("Write the full report JSON to this path"),
        },
        ["source"],
    ),
    "camera_check": (
        "camera-check",
        "",
        "Camera work check over a recorded camera trajectory (uzu-camera-check/1, B-1806), standard library only: framing (target NDC position and screen occupancy), penetration of the camera into declared AABB colliders and occlusion of the target by them, excessive rotation speed and high-frequency shake from the forward-vector series, and target-loss intervals (target behind the camera or outside the frustum margin). Input is a trajectory JSON with fps/fov/aspect, per-frame camera position/forward and target position, and optional colliders. Returns findings per category and a pass/warn/fail verdict.",
        {
            "source": _str("Path to the camera trajectory JSON"),
            "out": _str("Write the full report JSON to this path"),
        },
        ["source"],
    ),
    "asset_recipe": (
        "asset-recipe",
        "",
        "Asset recipes (uzu-asset-recipe/1, B-1804): for a needed asset kind (texture / image / model / sfx / bgm), returns the declared recipe -- which external tool to call, the fully composed prompt (pass it on verbatim, never summarised), the post-processing, import destination, verification and licence notes -- routed by the agent capability profile (B-404): action=list lists recipes annotated with availability, action=show returns one recipe, action=plan picks the recipe for a kind and fills its parameters.",
        {
            "action": _str("list, show or plan"),
            "kind": _str("Asset kind for list/plan: texture, image, model, sfx or bgm"),
            "recipe_id": _str("Recipe id for show (passed positionally)"),
            "caps": _str("Capability profile, comma-separated (e.g. image_gen,browser)"),
            "params": _str("JSON object of plan parameters (subject, project, name, ...)"),
        },
        ["action"],
    ),
    "manga_direction": (
        "manga-direction",
        "",
        "Manga direction kit (uzu-manga-direction/1, B-1808): the effect catalog (speed lines, impact frame with hit-stop, panel transitions, effect lines, onomatopoeia, screen shake) declared as data with parameter specs and disturbance declarations. action=list returns the catalog; action=validate checks a sequence spec; action=plan expands a sequence into the per-frame driver plan and can write the visual-check exclude rectangles the sequence declares (its intent flags, so intentional flashes are not read as flicker defects).",
        {
            "action": _str("list, validate or plan"),
            "source": _str("Path to the sequence JSON (validate/plan)"),
            "out": _str("Write the plan JSON to this path"),
            "exclude_out": _str("Write the visual-check exclude rectangles JSON to this path"),
        },
        ["action"],
    ),
    "pose_to_pose": (
        "pose-to-pose",
        "",
        "Pose-to-pose animation builder (uzu-pose-to-pose/1, B-1805): takes a rigged GLB plus a keypose JSON (per-bone quaternion rotations at key frames, optional root positions, loop flag) and bakes a new animation clip into a copy of the GLB, interpolating rotations with squad (Catmull-Rom control points, C1-continuous angular velocity -- no linear interpolation) and root motion with a Catmull-Rom spline. Loop clips get a closing key so the seam measures clean under motion-check (B-1801).",
        {
            "source": _str("Path to the rigged source GLB"),
            "poses": _str("Path to the keyposes JSON"),
            "out": _str("Output GLB path"),
            "name": _str("Name for the new clip (default PoseToPose)"),
        },
        ["source", "poses", "out"],
    ),
    "cine_camera": (
        "cine-camera",
        "",
        "Cinematic camera template catalog (uzu-cine-camera/1, B-1807): 37 declared film/anime shot templates (shot sizes, angles, moves including dolly zoom and whip pan, anime staples, dramatic shots), each declaring target screen position, occupancy, easing and parameters. action=list returns the catalog; action=generate fits a camera trajectory (B-1806 format) for a subject position/radius and optional subject path; action=validate re-runs the B-1806 gate over every template. Only templates that pass camera-check stay in the catalog.",
        {
            "action": _str("list, generate or validate"),
            "template": _str("Template id (generate)"),
            "subject": _str("Subject position as x,y,z (generate)"),
            "radius": _str("Subject radius in metres (default 0.9)"),
            "subject_end": _str("End of the subject path as x,y,z (for moving shots)"),
            "frames": _str("Frame count override"),
            "fps": _str("Frames per second (default 60)"),
            "colliders": _str("Path to a JSON file with AABB colliders ([cx, cy, cz, sx, sy, sz] list or {\"colliders\": [{\"aabb\": [...]}]}); the generated trajectory is corrected to avoid them (B-1812)"),
            "out": _str("Write the trajectory JSON to this path"),
        },
        ["action"],
    ),
    "music_generate": (
        "music-gen",
        "",
        "Generate procedural BGM WAV files (uzu-music/1, B-1110) into the project's bgm folder: chord progression + melody/bass/drums from scene presets (village/battle/title), seed-fixed. Returns key, tempo, length, event counts and the measured loop-seam values for each WAV.",
        {
            "preset": _str("Preset name: village, battle or title (default village)"),
            "seed": _str("Seed override (optional)"),
            "bars": _str("Bar count override (optional)"),
            "all": _str("Generate every preset when 'true' (optional)"),
            "out": _str("Output directory override (optional)"),
        },
        [],
    ),
    "debug_capture": (
        "debug-capture",
        "",
        "Replay a saved operation sequence (uzu-autopilot/1) with standard debug screenshots (uzu-debug-capture/1, B-316): saves PNGs at the start frame, every checkpoint, every N frames and the final frame, and returns the manifest mapping each shot to its frame and checkpoint. Optionally records a B-313 play log alongside.",
        {
            "sequence": _str("Path to the uzu-autopilot/1 sequence JSON file"),
            "out": _str("Output directory for shots and manifest.json (optional)"),
            "every": _str("Also capture every N frames when > 0 (optional)"),
            "log": _str("Optional play-log JSONL path to record"),
            "seed": _str("Seed override (optional)"),
        },
        ["sequence"],
    ),
    "catalog_search": ("catalog", "", "Search the feature catalog (BACKLOG B-403): every uzu.py command, MCP tool, preset, tool script and UZU class with its description, tags and place of implementation, generated from their definitions. Use it to discover what the agent tools can do before reading the docs.", {"query": _str("Keyword(s); every word should match an entry's name, description or tags (B-2501: when nothing matches every word, the best partial matches come back flagged with a fallback field; matches are grouped by feature, one representative per feature)"), "caps": _str("Agent capability profile (BACKLOG B-404): comma-separated names (image_gen, gpu, blender, browser); matches are annotated with the capabilities the profile is missing"), "profile": _str("Path to a JSON capability profile file (BACKLOG B-404)")}, ["query"]),
    "replay_compare": ("replay-compare", "", "Compare replay JSON or JSONL and report the first differing field. Snapshots matches expected fields at each frame or time.", {"expected": _str("Expected log or snapshot file path"), "actual": _str("Actual log file path"), "snapshots": {"type": "boolean"}}, ["expected", "actual"]),
    "scene_new": ("engine", "new", "Create a new scene file with a root node.", {"scene": SCENE, "type": _str("Root node class, e.g. Node3D"), "name": _str("Root node name")}, ["scene"]),
    "scene_tree": ("engine", "tree", "List the nodes of a scene with their types and scripts.", {"scene": SCENE, "depth": _str("Maximum depth (optional)")}, ["scene"]),
    "node_props": ("engine", "props", "List a node's inspector properties and their values.", {"scene": SCENE, "node": NODE}, ["scene", "node"]),
    "node_get": ("engine", "get", "Read a node property (supports indexed paths like position:y).", {"scene": SCENE, "node": NODE, "property": _str("Property name")}, ["scene", "node", "property"]),
    "node_set": ("engine", "set", 'Set a node property and save. Values use Godot text format: 1.5, "text", Vector3(1, 2, 3); res:// paths load resources; resource class names (BoxMesh) create one.', {"scene": SCENE, "node": NODE, "property": _str("Property name"), "value": _str("Value in Godot text format")}, ["scene", "node", "property", "value"]),
    "node_add": ("engine", "add", "Add a node of a class under a parent and save; 'set' is a JSON object of initial property values.", {"scene": SCENE, "parent": NODE, "type": _str("Node class"), "name": _str("Node name"), "set": _str('JSON object, e.g. {"mesh": "BoxMesh", "position": "Vector3(0, 1, 0)"}')}, ["scene", "type"]),
    "scatter": ("engine", "scatter", "Spread props (stones, tufts, flowers) over a surface node as one MultiMesh and save: even by area, the same layout for the same seed, filtered by slope, exclusion zones and spacing. Returns how many, where (bounds) and why some were rejected.", {"scene": SCENE, "surface": _str("The MeshInstance3D to scatter on, e.g. Ground"), "mesh": _str("box | sphere | cylinder | capsule | prism, or res:// mesh or scene (GLB)"), "material": _str("res:// material for the props"), "density": _str("Props per square meter (1)"), "seed": _str("Layout seed (1)"), "scale": _str("min,max scale (0.8,1.2)"), "align": _str("0..1, how much props lean with the surface (0)"), "max-slope": _str("Degrees; steeper ground gets none (90)"), "min-distance": _str("Meters between props (0)"), "sink": _str("Meters pushed into the ground (0)"), "max-count": _str("Upper limit (100000)"), "exclude": _str('JSON array of zones: [{"center": [x, y, z], "radius": r}, {"aabb": [x, y, z, sx, sy, sz]}]'), "name": _str("Node name (Scatter)"), "no-yaw": {"type": "boolean", "description": "Do not turn props randomly"}}, ["scene", "surface", "mesh"]),
    "lod": ("engine", "lod", "Add distance LOD levels to a scene's heavy meshes (MeshInstance3D and MultiMesh, simplified by meshoptimizer; the renderer picks a level by on-screen size) and save. Returns triangles per level; --imports also turns on LOD generation for imported 3D models.", {"scene": SCENE, "node": NODE, "min-triangles": _str("Only meshes with at least this many triangles (300)"), "merge-angle": _str("Normal merge angle in degrees (25)"), "split-angle": _str("Normal split angle in degrees (60)"), "imports": {"type": "boolean", "description": "Also enable LODs in the project's model imports"}}, ["scene"]),
    "pbr_presets_apply": ("look", "pbr", "Give bare models procedural PBR materials (wood, stone, brick, dirt, grass, plaster, tile: seamless textures made here, then albedo/normal/ORM), triplanar and tinted by each model's own color; untextured models look cheap.", {"scene": SCENE, "assign": _str("Rules 'NodePattern:preset,...', e.g. House*:plaster,Roof*:tile,Ground:grass"), "scale": _str("Texture repeats per meter (0.5)"), "size": _str("Texture size in pixels (256)"), "no-tint": {"type": "boolean", "description": "Do not tint by the model's color"}}, ["scene", "assign"]),
    "node_instance": ("engine", "instance", "Instance another scene under a parent and save.", {"scene": SCENE, "parent": NODE, "path": _str("Scene to instance, res://..."), "name": _str("Node name")}, ["scene", "path"]),
    "node_remove": ("engine", "remove", "Remove a node (not the root) and save.", {"scene": SCENE, "node": NODE}, ["scene", "node"]),
    "node_reparent": ("engine", "reparent", "Move a node under another parent and save.", {"scene": SCENE, "node": NODE, "parent": NODE}, ["scene", "node", "parent"]),
    "node_call": ("engine", "call", "Call a method on a node and return the result; 'args' is an array in Godot text format.", {"scene": SCENE, "node": NODE, "method": _str("Method name"), "args": _str('e.g. [1, "a"]')}, ["scene", "node", "method"]),
    "signal_connect": ("engine", "connect", "Connect a signal to a method persistently and save.", {"scene": SCENE, "from": NODE, "signal": _str("Signal name"), "to": NODE, "method": _str("Method name")}, ["scene", "from", "signal", "to", "method"]),
    "script_attach": ("engine", "script", "Attach a script to a node and save.", {"scene": SCENE, "node": NODE, "path": _str("Script path, res://...")}, ["scene", "node", "path"]),
    "script_check": ("engine", "check", "Check a GDScript, .gdshader or .gdshaderinc file without a renderer; returns errors and warnings with file, line, column, code and message.", {"path": _str("Script path, res://...")}, ["path"]),
    "class_list": ("engine", "classes", "List engine classes, optionally only those inheriting a class.", {"inherits": _str("Base class (optional)")}, []),
    "class_describe": ("engine", "describe", "Describe a class: properties, methods, signals and constants.", {"class": _str("Class name")}, ["class"]),
    "project_run": ("engine", "run", "Run the project headless for some frames; returns errors and the log tail.", {"frames": _str("Frames to run (default 120)")}, []),
    "input_actions": ("engine", "actions", "List the project's input actions (InputMap) and their key/button events.", {}, []),
 "resource_new": ("engine", "res-new", "Create a resource file (.tres) of a class, with optional initial values.", {"path": _str("res://path.tres"), "type": _str("Resource class, e.g. StandardMaterial3D"), "set": _str('JSON object of values in Godot text format')}, ["path", "type"]),
    "resource_props": ("engine", "res-props", "List a resource file's inspector properties and values.", {"path": _str("res://path.tres")}, ["path"]),
    "resource_get": ("engine", "res-get", "Read a property of a resource file.", {"path": _str("res://path.tres"), "property": _str("Property name")}, ["path", "property"]),
    "resource_set": ("engine", "res-set", "Set a property of a resource file and save.", {"path": _str("res://path.tres"), "property": _str("Property name"), "value": _str("Value in Godot text format")}, ["path", "property", "value"]),
    "setting_get": ("engine", "setting-get", "Read a project setting.", {"name": _str("Setting path, e.g. application/config/name")}, ["name"]),
    "setting_set": ("engine", "setting-set", "Change a project setting and save project.godot.", {"name": _str("Setting path"), "value": _str("Value in Godot text format")}, ["name", "value"]),
    "action_add": ("engine", "action-add", "Add an input action or add events to it (key, mouse button, joypad button).", {"name": _str("Action name"), "key": _str("Key name, e.g. Space"), "mouse": _str("left | right | middle | wheel_up | wheel_down"), "joy-button": _str("Joypad button index"), "deadzone": _str("Deadzone"), "replace": {"type": "boolean", "description": "Replace the existing events"}}, ["name"]),
    "action_remove": ("engine", "action-remove", "Remove an input action.", {"name": _str("Action name")}, ["name"]),
    "assets_import": ("engine", "import", "Import (or reimport) the project's assets: textures, sounds, models.", {}, []),
    "import_get": ("engine", "import-get", "Read an asset's import settings.", {"path": _str("res://asset path")}, ["path"]),
    "import_set": ("engine", "import-set", "Change one import setting of an asset and reimport it.", {"path": _str("res://asset path"), "param": _str("Import parameter, e.g. compress/mode"), "value": _str("Value")}, ["path", "param", "value"]),
    "export_preset": ("engine", "export-preset", "Create or update an export preset (export_presets.cfg).", {"platform": _str("web | linux | windows | macos | android"), "name": _str("Preset name"), "out": _str("Export path, relative to the project"), "template": _str("Custom export template zip (absolute path)")}, ["platform"]),
    "export_presets": ("engine", "presets", "List the project's export presets.", {}, []),
    "export_templates": ("engine", "templates", "Where export templates are looked for, which are installed, and the presets' custom templates.", {}, []),
    "project_export": ("engine", "export", "Export the project with a preset; lists the files written.", {"preset": _str("Preset name"), "out": _str("Output file (default: the preset's path)")}, ["preset"]),
    "frame_benchmark": ("bench", "run", "Measure runtime frame work average/p95/worst and startup times in a project copy. Marks are in seconds. Headless measures CPU work; render also measures wall time.", {"frames": _str("Run frames, at least 12 including 10 warmup frames (default 60)"), "repeat": _str("Measured runs (default 3), plus one discarded warmup run"), "render": {"type": "boolean", "description": "Include rendering using the existing rendering setup"}}, []),
    "project_map": ("engine", "map", "A static map of the project for understanding it: files by kind, dependencies both ways (incl. preload/extends), scenes with nodes, scripts, instanced scenes and signal connections, autoloads, global classes.", {}, []),
    "project_uids": ("engine", "uids", "Check UIDs against the files: duplicates, missing or orphan .uid files, references whose UID is stale or whose path moved; each with a proposed fix. 'fix' applies them.", {"fix": {"type": "boolean", "description": "Apply the fixes"}}, []),
    "map_import": ("engine", "map-import", "Bring in a normal or depth map made by an outside model: fixes size, offset, DirectX vs OpenGL, vector length, white = near or far and range against the picture, and reports what it changed.", {"kind": _str("normal | depth"), "in": _str("The model's map, res://..."), "for": _str("The picture, res://..."), "out": _str("Output PNG, res://..."), "depth-kind": _str("auto | disparity | linear"), "no-align": {"type": "boolean", "description": "Skip the offset search"}}, ["kind", "in", "for", "out"]),
    "map_estimate": ("engine", "map-estimate", "Run the outside model configured in estimators.json for a picture, then map_import its output. No model ships with the engine.", {"kind": _str("normal | depth"), "in": _str("The picture, res://..."), "out": _str("Output PNG, res://..."), "config": _str("Estimator config (default res://estimators.json)"), "depth-kind": _str("auto | disparity | linear"), "no-align": {"type": "boolean", "description": "Skip the offset search"}}, ["kind", "in", "out"]),
    "sfx_make": ("engine", "sfx", "Synthesize a sound effect (no sound files needed) and save it as a WAV: a preset (hit, jump, pickup, coin, explosion, laser, powerup, blip, land), varied by seed, with parameters changed by set. Returns its length, peak, loudness and pitch at the start and end, so you can judge it without listening.", {"out": _str("Output WAV, res://..."), "preset": _str("hit | jump | pickup | coin | explosion | laser | powerup | blip | land"), "seed": _str("Variation of the preset (0 = as is)"), "set": _str('JSON object of parameters to change, e.g. {"decay": 0.3, "frequency": 600}')}, ["out"]),
    "sfx_presets": ("engine", "sfx-presets", "List the sound effect presets with their parameters, and every parameter with its default.", {}, []),
    "sfx_sprite": ("engine", "sfx-sprite", "Pack several preset sound effects into ONE audio sprite WAV plus a JSON manifest of segments (name -> start/length in samples and seconds), so a game ships and loads one audio file instead of many. Play one segment in code with UZUSfx.play_sprite(parent, sprite, manifest, name). Returns the manifest, the totals and a description of the packed sound.", {"out": _str("Output WAV, res://..."), "names": _str("Comma-separated presets, e.g. hit,jump,pickup,coin (default)"), "gap-ms": _str("Silence between sounds in milliseconds (default 50)"), "seed": _str("Variation of the presets (0 = as is)"), "manifest-out": _str("Manifest JSON path (default: the WAV path with .json)")}, ["out"]),
    "vfx_describe": ("engine", "vfx", "Validate and normalize a visual-effect recipe (BACKLOG B-1109): parts (sparks, smoke, debris, ring, beam, light, shake, hitstop, kick, sfx) with every parameter filled in, out-of-range values clamped (listed as warnings), unknown parts rejected, and the total duration. Give a built-in name (explosion, laser) or a full recipe JSON. Fire a recipe in code with UZUVfx.fire / fire_named.", {"name": _str("Built-in recipe: explosion | laser"), "recipe": _str('Recipe JSON object, e.g. {"name": "pop", "parts": [{"type": "ring", "radius": 4}, {"type": "sfx", "preset": "hit"}]}')}, []),
    "vfx_recipes": ("engine", "vfx-recipes", "List the built-in visual-effect recipes (explosion, laser), each validated and normalized: their parts, parameters and total durations.", {}, []),
    "project_validate": ("engine", "validate", "Load every scene, resource and script of the project; list problems (missing files, broken scripts with errors, missing main scene or autoloads).", {}, []),
    "screenshot": ("look", "shot", "Render the main scene without a GPU and save a PNG.", {"out": _str("Output PNG path"), "frames": _str("Frames before capture (default 8)")}, ["out"]),
    "look_anime": ("look", "anime", "Apply the retro-anime look preset (B-1901, values declared in look_presets.py): nodes matching --cell get a 3-step toon shader (base colour from the node's material or cel_base/cel_shadow/cel_highlight metadata), an outline, no computed shadow casting and a blob shadow; nodes matching --paint get fixed unshaded lighting (the painted backdrop does not react to scene lights). Works in all renderers including Compatibility.", {"scene": SCENE, "cell": _str("Cel node name patterns, comma-separated wildcards, e.g. 'Hero*'"), "paint": _str("Paint node name patterns, e.g. 'Ground,House*'"), "outline": _str("Outline width 0..1 (0.55)"), "shadow-threshold": _str("NdotL shadow band threshold (0.35)"), "highlight-threshold": _str("NdotL highlight band threshold (0.75)"), "stepped": _str("B-1902 stepped-motion stage recorded as uzu_step_fps metadata on cel nodes (24 = character, 12 = prop/VFX, 6 = some VFX); the UZUSteppedMotion driver honours it")}, ["scene"]),
    "look_film": ("look", "film", "Apply the film finish preset (B-1603, values declared in look_presets.py): environment glow (fighter measurement 0.8) plus a canvas post chain with animated film grain, vignette (darkened corners 0.3) and optional colour-depth levels / contrast. Works in all renderers including Compatibility; the result JSON carries renderer_notes.", {"scene": SCENE, "glow": _str("Glow intensity (0.8)"), "grain": _str("Film grain amount 0..1 (0.25)"), "vignette": _str("Darkened corners strength 0..1 (0.3)"), "levels": _str("Colour depth levels per channel, 0 = off"), "contrast": _str("Contrast S-curve amount (0.08)"), "halation": _str("B-1903: pass '1' to enable halation (warm bleed around bright areas)"), "halation-strength": _str("Halation strength (0.35)"), "aberration": _str("B-1903: pass '1' to enable chromatic aberration"), "aberration-strength": _str("Chromatic aberration strength (0.0035)"), "bloom-masked": _str("B-1903: pass '1' to enable masked bloom (emissive surfaces keep their own pixels, only the surround blooms)"), "bloom-strength": _str("Masked bloom strength (0.6)")}, ["scene"]),
    "look_flame": (
        "look",
        "flame",
        "Place a flame kit (B-2001): crossed shader quads with a noise-eaten teardrop flame (white-yellow core to red edge), embers, a soft smoke column and a flickering omni light driven together by UZUFlameDriver (copied to res://uzu/flame_driver.gd; its flicker_value/phase are readable state). Campfire, torch or brazier from one call. Works in every renderer.",
        {
            "scene": _str("Project-relative scene path, e.g. 'main.tscn'"),
            "position": _str("Where the flame base sits, as 'x,y,z'"),
            "scale": _str("Flame size multiplier (default 1; a torch is about 0.45)"),
            "name": _str("Node name (default 'Flame'); re-applying replaces it"),
            "style": _str("Flame body method: shader (B-2001, default) | flipbook (B-2103: a precomputed 8-frame atlas saved to res://uzu/flame_atlas.png, played back in steps by UZUFlipbookFlameDriver; frame_index/flicker_value/phase are readable state) | particles (B-2104: no quads, a rising particle column with billboard sprites; kindest to oblique views)"),
            "out": _str("Save path; defaults to overwriting the scene"),
        },
        ["scene", "position"],
    ),
    "look_explosion": (
        "look",
        "explosion",
        "Place an explosion (B-2002): a UZUExplosionDriver node (copied to res://uzu/explosion_driver.gd) that plays the validated B-1109 explosion recipe for real -- flash ball and light spike, sparks, debris, an expanding ground ring and smoke over the recipe's 1.93 s. Game code fires it with trigger(); its state (active, elapsed, progress, shake_amount, hitstop_active, last_sfx) is readable for checks and camera/time code. --auto fires it when the scene starts.",
        {
            "scene": _str("Project-relative scene path, e.g. 'main.tscn'"),
            "position": _str("Where the explosion centre sits, as 'x,y,z'"),
            "scale": _str("Size multiplier for radius, range and speeds (default 1)"),
            "name": _str("Node name (default 'Explosion'); re-applying replaces it"),
            "auto": {"type": "boolean", "description": "Fire when the scene starts"},
            "style": _str("Explosion method: recipe (B-2002, default; gradient flash/sparks/smoke) | cel (B-2105: flat white/yellow/orange bands on a sphere, growing and shifting in steps, same state contract and timings; shell_step is readable state) | flipbook (B-2106: a precomputed 12-frame atlas saved to res://uzu/explosion_atlas.png, stepped playback on a billboard; frame_index/atlas_source are readable state)"),
            "out": _str("Save path; defaults to overwriting the scene"),
        },
        ["scene", "position"],
    ),
    "look_pixel_preset": ("look", "pixel-preset", "Apply the pixel-art project preset (B-1212, the AGENTS.md drawing rules) in one call: base resolution (--base WxH), viewport stretch with integer scale, default canvas texture filter Nearest, 2D transform/vertex pixel snapping on, and GUI font antialiasing off. Project-level: no scene is touched. Verify the rendered result with pixel_check.", {"base": _str("Base resolution WxH, e.g. '160x90'")}, ["base"]),
    "look_glass": ("look", "glass", "Apply the standard glass preset (B-731, values declared in look_presets.py) to geometry nodes matching --node: transparency, a fresnel rim and full specular reflection as the base, refraction on Forward+/Mobile; in Compatibility the refraction feature is inert and the same material reads as translucent + rim + reflection. One call per scene.", {"scene": SCENE, "node": _str("Glass node name patterns, comma-separated wildcards, e.g. 'Window*,Bottle'"), "alpha": _str("Base opacity 0..1 (0.18)"), "roughness": _str("Roughness (0.05)"), "rim": _str("Fresnel rim strength 0..1 (0.85)"), "rim-tint": _str("Rim tint 0..1 (0.55)"), "refraction": _str("Refraction scale (0.04)")}, ["scene", "node"]),
    "panorama": ("look", "panorama", "Capture a 360-degree equirectangular panorama around the main camera and save a PNG.", {"out": _str("Output PNG path"), "width": _str("Width in pixels (default 1024)")}, ["out"]),
    "image_check": ("look", "check", "Check a screenshot: color balance, muddiness, detail by height and composition.", {"image": _str("PNG path")}, ["image"]),
    "look_apply": ("look", "apply", "Apply the U.ZU look (sky, light, aerial perspective, color grade) and configure the sun.", {"scene": SCENE, "quality": _str("high | standard | low"), "atmosphere": _str("clear | humid | golden_hour | night"), "clouds": {"type": "boolean", "description": "Sky with clouds"}}, ["scene"]),
    "look_hd2d": ("look", "hd2d", "Apply the HD-2D preset in one go: the look, tilt-shift blur, lit outlined pixel-art sprites with blob shadows, one texel size, and a telephoto camera looking down.", {"scene": SCENE, "atmosphere": _str("clear | humid | golden_hour | night (default golden_hour)"), "no-camera": {"type": "boolean", "description": "Leave the camera as it is"}}, ["scene"]),
    "look_particles": ("look", "particles", "Add sparkle particles: light dust, fireflies, snow or embers.", {"scene": SCENE, "kind": _str("dust | fireflies | snow | embers"), "position": _str("x,y,z (default 0,1,0)"), "extents": _str("Half size of the emission box, x,y,z (default 4,2,4)")}, ["scene", "kind"]),
    "look_godrays": ("look", "godrays", "Add fake god rays: an additive shaft of light along the sun's direction through a position.", {"scene": SCENE, "position": _str("x,y,z the shaft passes through"), "width": _str("Width (default 3)"), "length": _str("Length (default 8)")}, ["scene"]),
    "look_water": ("look", "water", "Add a water surface: color and see-through by depth, moving waves, refraction of the bottom, foam at shores, and reflections at grazing angles. Works on every renderer (Web too).", {"scene": SCENE, "position": _str("x,y,z of the surface center (default 0,0,0)"), "size": _str("x,z in meters (default 10,10)"), "shallow": _str("Color of thin water, e.g. #339e94"), "deep": _str("Color of deep water, e.g. #04182a"), "clarity": _str("Meters of water the bottom stays visible through (2)"), "waves": _str("Wave slope strength (0.6)"), "wave-scale": _str("Wave size in meters (1.5)"), "wave-speed": _str("Wave speed (1)"), "swell": _str("Height of the surface swell in meters (0.04)"), "foam": _str("Foam band width in meters where water is shallow; 0 = none (0.3)"), "refraction": _str("Refraction strength (0.03)"), "reflection": _str("Screen-space reflection of the scene, 0..1 (1)"), "style": _str("Water method: shader (B-727, default) | cel (B-2102 flat anime look: two tones + scrolling shore foam, no reflection, lightest)"), "reflect": _str("Reflection method: off | low | medium | high (B-729 planar mirror: a mirrored SubViewport render, exact but a full extra pass) | env (B-2101: one static probe capture, cheap, approximate parallax). Also writes the project policy uzu/reflection/policy that other reflection consumers read. Default: the saved policy, initially off")}, ["scene"]),
    "look_rich": ("look", "rich", "Richness report of a scene: static costs (triangles, draw calls, objects, texture memory, props per square meter, lights, the heaviest nodes), model quality (PBR coverage, chamfered edges, triangle density, cheap plain boxes; budget keys min_pbr_coverage, min_bevel_share, max_cheap_meshes), what one rendered frame drew (triangles and draw calls, shadows, video memory), a budget check and hints on what to change. Budget keys are max_<metric> or min_<metric>.", {"scene": _str("Scene (default: the main scene)"), "budget": _str('JSON, e.g. {"max_triangles": 500000, "max_frame_draw_calls": 1500, "min_props_per_m2": 0.5}'), "budget-file": _str("res:// or path to a budget JSON"), "frames": _str("Frames before measuring (10)"), "top": _str("How many of the heaviest nodes (10)"), "no-render": {"type": "boolean", "description": "Static part only (no drawing)"}}, []),
    "ui_report": ("look", "ui-report", "UI richness report of a UI scene (headless): how many controls, panels, buttons and texts, the smallest font, the depth, screen coverage and edge inset, and the problems with a fix for each (small text, text overflow, buttons too small for touch, no margin at the screen edge, overlapping panels, off screen, unstyled default look). ok is false when there are problems.", {"scene": _str("The UI scene, res://..."), "resolution": _str("Screen size to measure at (1280x720)"), "shot": _str("Also save a screenshot here (PNG path)")}, ["scene"]),
    "map_nature": ("map", "nature", "Generate a natural map into a scene in one call: terrain with water (lakes, sea, river), meadows, rock, snow, forests with clearings, rocks and grass, plus collision. Everything is optional: pick a preset (plains, hills, mountains, island, valley, lakes) and override any key. The result names places to use next (spawn, peak, lake, clearings) with positions, and counts. Same spec, same map. A wrong key comes back with the closest valid one; call map_options for every key.", {"scene": SCENE, "spec": _str('JSON object, e.g. {"preset": "island", "seed": 7, "size": 256, "trees": 2}'), "overview": _str("Save a 256 px top-down picture of the map here (PNG path)"), "replace": {"type": "boolean", "description": "Rebuild a map of the same name"}, "camera": {"type": "boolean", "description": "Add a camera that sees the whole map"}, "look": _str("Also light the scene: clear | humid | golden_hour | night"), "shot": _str("Also save a screenshot here (PNG path)"), "spec-set": _str("Also write the generation spec set (B-1509: scene_spec with observed/inferred, region_graph, asset_registry, validation_report) into this folder (a path or res://); pass true for <scene>_spec_set next to the scene")}, ["scene"]),
    "map_city": ("map", "city", "Generate a city into a scene in one call: streets (grid or organic), sidewalks, blocks with buildings made of parts (stone plinth, string courses, pilasters, a door, framed windows that glow, roofs with eaves and chimneys or cornices and parapets) with PBR texture sets (detail simple: plain boxes), a plaza with a fountain, street lamps, trees and benches, plus collision and a baked navigation mesh (NavigationRegion3D) that joins every place. Everything is optional: pick a preset (village, town, city) and override any key. The result names places (spawn, plaza, gates, tallest roof) with positions, and counts. Same spec, same city. Call map_options for every key.", {"scene": SCENE, "spec": _str('JSON object, e.g. {"preset": "village", "seed": 3, "palette": "warm"}'), "overview": _str("Save a 256 px top-down picture of the city here (PNG path)"), "replace": {"type": "boolean", "description": "Rebuild a city of the same name"}, "camera": {"type": "boolean", "description": "Add a camera that sees the whole city"}, "look": _str("Also light the scene: clear | humid | golden_hour | night"), "shot": _str("Also save a screenshot here (PNG path)"), "spec-set": _str("Also write the generation spec set (B-1509: scene_spec with observed/inferred, region_graph, asset_registry, validation_report) into this folder (a path or res://); pass true for <scene>_spec_set next to the scene")}, ["scene"]),
    "map_walk": ("map", "walk", "Self-verifying walk on a generated city: a walker under physics (capsule, gravity, collisions, curb steps) follows the navigation mesh from one place to each target in turn. Per target: reached or not, seconds, meters walked against the straight distance, and where it got stuck (position, what it hit). ok when every target was reached.", {"scene": SCENE, "from": _str("Start place (spawn)"), "to": _str("Targets, comma separated (default: the plaza and every gate)"), "seconds": _str("Most seconds per target (90)")}, ["scene"]),
    "map_walk_graph": ("map", "walk-graph", "Region-graph walking verification (B-1510): a walker under physics (capsule, gravity, collisions, curb steps) walks every edge of a B-1509 region graph (uzu-region-graph/1) in both directions — along the navigation mesh where it is on it, steering straight at the target where there is none — and returns per-edge pass/fail with frames, seconds, meters walked and stuck points. ok when every edge passed both ways. block-node fences one node in with walls, to prove exactly its edges fail. The scene must already contain the generated map the graph describes.", {"graph": _str("Path to the region graph JSON (B-1509)"), "scene": SCENE, "seconds": _str("Most seconds per leg (0 = from each edge's length)"), "block-node": _str("Fence this node in so its edges fail (counter-check)")}, ["graph"]),
    "scene_audit": ("audit-scene", None, "Re-read audit of a saved scene (BACKLOG B-1511): re-opens the saved .tscn through the resource loader and recounts what is actually in the artifact -- mesh triangles, textures (count and dimensions), placed instances, collision shapes and bodies, lights, navigation meshes -- then compares the recount with the generation spec set (B-1509: asset_registry / scene_spec), never with the generator's own claims. Per check: match, difference (expected and recounted values) or not_countable with the reason. Also reports MultiMesh instances that are stored in the file but dropped on load. spec-set defaults to the spec_set folder next to the scene.", {"scene": SCENE, "spec-set": _str("Path to the B-1509 spec set folder (default: spec_set next to the scene)"), "out": _str("Also write the full report JSON here")}, ["scene"]),
    "collision_check": ("collision-check", None, "Mechanical collision check of a saved scene (BACKLOG B-1224): rasterizes the scene's collision solids and visual footprints onto a grid (cell ~ the character's width) and checks them geometrically -- visual footprints the collision does not cover, collision no visual explains (invisible walls), wall leaks (a visual barrier with a collision gap a walker slips through) and plugged gaps (invisible collision sealing an open passage), walkable connectivity from the start places under a step rule (unreachable places, disconnected starts with the bottleneck position and its required rise, pockets with no start and no place), and collision AABBs of different bodies overlapping by volume. Every finding carries coordinates and a severity; ok when no finding is an error. --heatmap also writes a top-down PNG of the raster. Static and geometric; the dynamic counterpart is map_walk_graph (B-1510). Starts default to the places whose name says spawn.", {"scene": SCENE, "start": _str("Extra start point x,z (repeatable; default: the spawn places)"), "cell": _str("Grid resolution in metres (0.5)"), "step": _str("Max rise across a surface change in metres (0.25)"), "char-width": _str("The walker's width in metres (0.7)"), "body-height": _str("Headroom a stand surface needs in metres (1.8)"), "out": _str("Also write the full report JSON here"), "heatmap": _str("Also write the top-down raster PNG here")}, ["scene"]),
    "map_options": ("map", "options", "List every key of map_nature and map_city with its default, what it accepts and what it does, and the presets.", {}, []),
    "scene_build": ("build", None, "Build a whole scene from one JSON spec (ground, models, scattered props, look, camera, lamps, particles, water, god rays) and get its richness report back; see ai_loop/look_samples/specs/village.json for an example and ai_loop/build_tool.gd for every key. Mistakes in the spec come back as a list of problems that name where they are.", {"spec": _str("res:// or path to the spec JSON"), "shot": _str("Also save a screenshot here (PNG path)"), "budget": _str("Budget JSON for the report, max_/min_ keys"), "no-render": {"type": "boolean", "description": "Static report only"}, "no-report": {"type": "boolean", "description": "Skip the report"}, "spec-set": _str("Also write the generation spec set (B-1509: scene_spec with observed/inferred, region_graph, asset_registry, validation_report) into this folder (a path or res://); pass true for <scene>_spec_set next to the scene")}, ["spec"]),
    "scene_enrich": ("enrich", None, "Make an existing scene richer in one call with a preset (village_rich, meadow, ruins: grass, flowers, stones, dust and a matching look; props keep off existing objects and stay near the camera on huge grounds). Returns the richness report before and after and the difference; applying again replaces the earlier props.", {"preset": _str("village_rich | meadow | ruins"), "scene": _str("Scene (default: the main scene)"), "surface": _str("The ground node (Ground)"), "seed": _str("Vary the layout"), "density-scale": _str("Multiply every density (1)"), "shot": _str("Also save a screenshot here (PNG path)"), "no-render": {"type": "boolean", "description": "Static report only"}}, ["preset"]),
    "ui_build": ("ui", None, "Build a UI screen (HUD, dialogs, menus) from one JSON spec: a Control tree with anchors, containers and a theme (rounded panels, borders, shadows, buttons, bars), and optionally render it over a game scene. See ai_loop/look_samples/specs/hud.json for an example and ai_loop/ui_tool.gd for every key; mistakes come back as a list that names where they are.", {"spec": _str("res:// or path to the UI spec JSON"), "shot": _str("Also save a screenshot here (PNG path)"), "over": _str("Render the UI over this scene, res://..."), "frames": _str("Frames before the shot (8)"), "theme": _str("Genre theme preset over the spec's theme: wafu | sf | fantasy"), "world": _str("World UI in one name (textured game frames and parts): fantasy | wafu | sf | horror | persona | pixel"), "font-subset": {"type": "boolean", "description": "Bundle a Latin + Japanese font subset of the UI's text (needed for web builds; needs fonttools)"}}, ["spec"]),
    "look_palette": ("look", "palette", "Add palette quantization with ordered dithering (a modern retro finish) after the look's post effects.", {"scene": SCENE, "levels": _str("Steps per color channel, 2-64 (default 6)"), "strength": _str("Dither strength 0-1 (default 1)"), "scale": _str("Pixels per dither cell 1-8 (default 1)")}, ["scene"]),
    "look_rig": ("look", "rig", "Add fill and rim lights (three-point lighting with the sun as key).", {"scene": SCENE, "atmosphere": _str("clear | humid | golden_hour | night")}, ["scene"]),
    "look_lamp": ("look", "lamp", "Add a warm lamp with a glowing bulb.", {"scene": SCENE, "position": _str("x,y,z"), "quality": _str("high | standard | low")}, ["scene", "position"]),
    "look_camera": ("look", "camera", "Set a camera's lens, eye height and vertical shift.", {"scene": SCENE, "node": NODE, "lens": _str("wide | standard | telephoto"), "eye": _str("standing | low"), "shift": _str("Fraction of view height, positive is up")}, ["scene"]),
    "lightmap_bake": ("look", "bake", "Bake the scene's LightmapGI (runs the editor with a renderer; can take minutes). 'prepare' turns on UV2 for primitive meshes.", {"scene": SCENE, "node": NODE, "prepare": {"type": "boolean", "description": "Turn on UV2 for primitive meshes"}}, ["scene"]),
    "look_sprite": ("look", "sprite", "Make Sprite3D nodes lit pixel-art sprites (light, shadows, fog; crisp texels), with optional normal map, outline and blob shadow.", {"scene": SCENE, "node": NODE, "normal": _str("Normal map, res://..."), "outline": _str("Outline width in texels (0-4)"), "blob": _str("Blob shadow radius (0 = none)")}, ["scene"]),
    "look_texels": ("look", "texels", "Check the texel density of the scene's sprites: warns on sprites whose pixels are bigger or smaller than the others', and on blurry filtering.", {"scene": SCENE, "tolerance": _str("Allowed difference, default 0.05")}, ["scene"]),
    "look_pixel": ("look", "pixel", "Pixel discipline preset: one texel size for all sprites, nearest filtering, optional snapping to the texel grid.", {"scene": SCENE, "texel": _str("Texel size in meters (default: the sprites' median)"), "snap": {"type": "boolean", "description": "Snap sprite positions to the texel grid"}}, ["scene"]),
    "look_material": ("look", "material", "Create a preset material (save to 'out', or assign to 'node' in 'scene').", {"kind": _str("skin | foliage | glass | water | lamp"), "out": _str("res://path.tres"), "scene": SCENE, "node": NODE}, ["kind"]),
}


# Capability requirements (BACKLOG B-404), declared next to the tools they
# describe: the agent capabilities a tool needs beyond what the engine
# provides itself, and what to do instead when the agent lacks one.
# ai_loop/make_catalog.py copies these onto the matching "mcp" catalog
# entries (and onto a "command" entry when exactly one tool maps to it);
# catalog search annotates entries with the capabilities a profile is
# missing instead of hiding them. Capability names: ai_loop/agent_caps.py.
TOOL_CAPABILITIES = {
    "frame_benchmark": {"required_capabilities": ["gpu"], "fallback": "Without a GPU, run the benchmark headless (omit render): it still measures CPU frame work and startup; only the render wall-time marks need a GPU."},
}


# Effect classes (ORD-20261213-004 X2), the one place a tool's effect is declared.
#   read             does not change the project or anything outside it
#   undoable_change  changes the project in a way that can be undone (add/set/apply a preset, write a new file)
#   destructive      deletes, overwrites, exports, changes project settings, runs project or outside code
# A tool missing here counts as destructive (effect_of) and tests/test_mcp_effects.py fails.
# Extras: "writes" = arguments that make a read tool write (a report file, a filed prompt request, a fix);
#   --read-only refuses a call that sets one. "exec" = runs code chosen outside the engine (a method name,
#   a shell command from a config, node scripts from a directory, the project's own Python); --no-eval
#   hides and refuses these. Running the game inside the engine is destructive but not "exec".
R, U, D = "read", "undoable_change", "destructive"
OUT = {"writes": ["out"]}
TOOL_EFFECTS = {
    "animation_motion": (U, "writes a new .tscn with generated clips", {}),
    "animation_align": (U, "writes aligned PNGs into a new directory", {}),
    "dialogue_validate": (R, "validates a graph; out optionally writes the verified JSON", OUT),
    "sfx_generate": (D, "runs the Lumina node scripts from a directory the caller can name (--lumina-dir) and writes WAVs", {"exec": True}),
    "autopilot_play": (D, "plays the game: the project's scripts run for many frames; log optionally writes a play log", {}),
    "design_check": (D, "imports and runs the project's verify_playthrough.py (Python outside the engine)", {"exec": True}),
    "check_view": (U, "always writes check_view.json/png (default <project>/check_view)", {}),
    "game_diagnose": (D, "live runs play the game and include design-check, which imports the project's Python", {"exec": True}),
    "step_record": (D, "plays the game live with recorded inputs; out writes the record", {}),
    "step_verify": (D, "replays the game live (the project's scripts run)", {}),
    "rig_check": (R, "reads a GLB; out optionally writes the report", OUT),
    "motion_check": (R, "reads a GLB clip; out optionally writes the report", OUT),
    "audio_percept": (R, "reads WAVs; out optionally writes the report", OUT),
    "visual_check": (R, "reads PNG frames; out optionally writes the report", OUT),
    "composition_check": (R, "reads a screenshot; out optionally writes the report", OUT),
    "anime_check": (R, "reads screenshots and a state dump; out optionally writes the report", OUT),
    "share_encode": (R, "encodes a JSON file into a code; writes nothing", {}),
    "share_decode": (R, "decodes a code; out optionally writes the JSON", OUT),
    "idea_generate": (R, "returns an idea; out writes it, issue files a prompt request into the project", {"writes": ["out", "issue"]}),
    "review_game": (R, "returns a review package; out writes it, issue files a prompt request into the project", {"writes": ["out", "issue"]}),
    "platformer_kit": (D, "default scaffold copies kit parts and writes main.tscn and the level spec over existing ones, then runs the engine", {}),
    "reach_check": (R, "computes reachability from a level spec; out optionally writes the report", OUT),
    "platformer_kit_3d": (D, "default scaffold copies kit parts and writes title/main scenes and the level spec over existing ones, then runs the engine", {}),
    "reach_check_3d": (R, "computes reachability from a 3D level spec; out optionally writes the report", OUT),
    "pixel_check": (R, "reads a screenshot; out optionally writes the report", OUT),
    "camera_check": (R, "reads a camera trajectory; out optionally writes the report", OUT),
    "asset_recipe": (R, "returns declared recipes and plans; writes nothing", {}),
    "manga_direction": (R, "lists, validates or plans a sequence; out / exclude_out optionally write files", {"writes": ["out", "exclude_out"]}),
    "pose_to_pose": (U, "writes a new GLB with the baked clip", {}),
    "cine_camera": (R, "lists, generates or validates trajectories; out optionally writes one", OUT),
    "music_generate": (U, "writes WAVs into the project's bgm folder", {}),
    "debug_capture": (D, "plays the game (the project's scripts run) and writes screenshots", {}),
    "catalog_search": (R, "searches the feature catalog", {}),
    "replay_compare": (R, "compares two log files", {}),
    "scene_new": (D, "creates a scene file and silently overwrites an existing scene at that path", {}),
    "scene_tree": (R, "lists nodes", {}),
    "node_props": (R, "lists a node's properties", {}),
    "node_get": (R, "reads a property", {}),
    "node_set": (U, "sets a property and saves", {}),
    "node_add": (U, "adds a node and saves", {}),
    "scatter": (U, "adds one MultiMesh of props and saves; applying again replaces it", {}),
    "lod": (U, "adds LOD levels (and with imports turns on LOD generation in import settings)", {}),
    "pbr_presets_apply": (U, "applies material presets and writes their textures", {}),
    "node_instance": (U, "instances a scene under a parent and saves", {}),
    "node_remove": (D, "removes a node", {}),
    "node_reparent": (U, "moves a node under another parent; moving it back undoes it", {}),
    "node_call": (D, "calls any method on a node with any arguments", {"exec": True}),
    "signal_connect": (U, "adds a persistent connection and saves", {}),
    "script_attach": (U, "attaches a script and saves", {}),
    "script_check": (R, "checks a script without running it", {}),
    "class_list": (R, "lists engine classes", {}),
    "class_describe": (R, "describes a class", {}),
    "project_run": (D, "runs the project headless: its scripts run", {}),
    "input_actions": (R, "lists input actions", {}),
    "resource_new": (D, "creates a .tres and overwrites an existing file at that path", {}),
    "resource_props": (R, "lists a resource's properties", {}),
    "resource_get": (R, "reads a resource property", {}),
    "resource_set": (U, "sets a resource property and saves", {}),
    "setting_get": (R, "reads a project setting", {}),
    "setting_set": (D, "overwrites a project setting in project.godot", {}),
    "action_add": (D, "changes the input map in project.godot (replace drops existing events)", {}),
    "action_remove": (D, "removes an input action from project.godot", {}),
    "assets_import": (U, "regenerates import caches; source assets are untouched", {}),
    "import_get": (R, "reads import settings", {}),
    "import_set": (D, "overwrites an import setting and reimports", {}),
    "export_preset": (D, "creates or overwrites an export preset in export_presets.cfg", {}),
    "export_presets": (R, "lists export presets", {}),
    "export_templates": (R, "lists export template locations", {}),
    "project_export": (D, "exports the project (writes build files outside the scene data)", {}),
    "frame_benchmark": (D, "runs the project (in a copy) for many frames: its scripts run", {}),
    "project_map": (R, "builds a static map of the project", {}),
    "project_uids": (R, "checks UIDs; fix applies the proposed fixes to files", {"writes": ["fix"]}),
    "map_import": (U, "writes a corrected map PNG", {}),
    "map_estimate": (D, "runs the shell command configured in estimators.json", {"exec": True}),
    "sfx_make": (U, "writes a new WAV", {}),
    "sfx_presets": (R, "lists presets", {}),
    "sfx_sprite": (U, "writes a WAV and its manifest", {}),
    "vfx_describe": (R, "validates a recipe", {}),
    "vfx_recipes": (R, "lists recipes", {}),
    "project_validate": (R, "loads every scene, resource and script and lists problems; saves nothing", {}),
    "screenshot": (U, "renders the main scene and writes a PNG", {}),
    "look_anime": (U, "applies the anime look preset to a scene", {}),
    "look_film": (U, "applies the film finish preset to a scene", {}),
    "look_flame": (U, "places a flame kit; applying again replaces it", {}),
    "look_explosion": (U, "places an explosion node; applying again replaces it", {}),
    "look_pixel_preset": (D, "overwrites project settings (base resolution, stretch, filtering, snapping)", {}),
    "look_glass": (U, "applies the glass preset", {}),
    "panorama": (U, "renders around the camera and writes a PNG", {}),
    "image_check": (R, "reads a PNG", {}),
    "look_apply": (U, "applies the U.ZU look", {}),
    "look_hd2d": (U, "applies the HD-2D preset", {}),
    "look_particles": (U, "adds a particles node", {}),
    "look_godrays": (U, "adds a god-ray node", {}),
    "look_water": (U, "adds a water surface (reflect also writes the reflection policy setting)", {}),
    "look_rich": (R, "measures a scene (may render one frame); saves nothing", {}),
    "ui_report": (R, "measures a UI scene headless; shot optionally writes a PNG", {"writes": ["shot"]}),
    "map_nature": (U, "generates a map into a scene (replace rebuilds the same-named map)", {}),
    "map_city": (U, "generates a city into a scene (replace rebuilds the same-named city)", {}),
    "map_walk": (R, "simulates a walker in the scene; saves nothing", {}),
    "map_walk_graph": (R, "simulates a walker along a region graph; saves nothing", {}),
    "scene_audit": (R, "re-reads a saved scene; out optionally writes the report", OUT),
    "collision_check": (R, "rasterizes collision; out / heatmap optionally write files", {"writes": ["out", "heatmap"]}),
    "map_options": (R, "lists map keys", {}),
    "scene_build": (D, "writes a whole scene from a spec over an existing one", {}),
    "scene_enrich": (U, "adds preset props; applying again replaces them", {}),
    "ui_build": (D, "writes a whole UI scene from a spec over an existing one", {}),
    "look_palette": (U, "adds a palette post effect", {}),
    "look_rig": (U, "adds fill and rim lights", {}),
    "look_lamp": (U, "adds a lamp", {}),
    "look_camera": (U, "sets camera lens values", {}),
    "lightmap_bake": (U, "bakes lightmap data (prepare turns on UV2 for primitive meshes)", {}),
    "look_sprite": (U, "changes sprite materials", {}),
    "look_texels": (R, "checks texel density", {}),
    "look_pixel": (U, "sets texel size and filtering on sprites (snap moves them)", {}),
    "look_material": (U, "creates a material file or assigns one", {}),
}
EFFECTS = (R, U, D)


def missing_effects(tools=None, effects=None):
    """Tools with no valid effect declaration (they would be treated as destructive)."""
    tools, effects = TOOLS if tools is None else tools, TOOL_EFFECTS if effects is None else effects
    return sorted(n for n in tools if n not in effects or effects[n][0] not in EFFECTS or not effects[n][1])


def effect_of(name):
    """The tool's effect class; a tool with no declaration is treated as destructive."""
    entry = TOOL_EFFECTS.get(name)
    return entry[0] if entry and entry[0] in EFFECTS else D


def _extras(name):
    entry = TOOL_EFFECTS.get(name)
    return entry[2] if entry else {}


def is_exec(name):
    return bool(_extras(name).get("exec"))


def annotations_of(name):
    """MCP tool annotations, generated from the effect class (never hand-written)."""
    effect = effect_of(name)
    return {"readOnlyHint": effect == R, "destructiveHint": effect == D}


def allowed(name, mode):
    """Whether a tool is offered under the server mode ({"read_only": bool, "no_eval": bool})."""
    if mode.get("read_only") and effect_of(name) != R:
        return False
    if mode.get("no_eval") and is_exec(name):
        return False
    return True


def refusal(name, arguments, mode):
    """Why a call is refused under the mode, or None when it may run."""
    if not allowed(name, mode):
        why = "read-only mode" if mode.get("read_only") and effect_of(name) != R else "no-eval mode"
        return f"{name} is not available in {why} (effect: {effect_of(name)}{', runs outside code' if is_exec(name) else ''})"
    if mode.get("read_only"):
        used = [k for k in _extras(name).get("writes", []) if (arguments or {}).get(k) not in (None, "", False)]
        if used:
            return f"{name} with {', '.join(used)} writes files, which read-only mode does not allow"
    return None


def _parse_frontmatter(text, fallback_name):
    name = fallback_name
    description = ""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {"name": name, "description": description}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        if key == "name" and value:
            name = value
        elif key == "description":
            description = value
    return {"name": name, "description": description}


def _load_skills():
    skills = []
    resources = {}
    if not os.path.isdir(SKILLS_DIR):
        return skills, resources
    for entry_name in sorted(os.listdir(SKILLS_DIR)):
        skill_dir = os.path.join(SKILLS_DIR, entry_name)
        skill_md_path = os.path.join(skill_dir, "SKILL.md")
        if not os.path.isdir(skill_dir) or not os.path.isfile(skill_md_path):
            continue
        with open(skill_md_path, "rb") as f:
            skill_md_raw = f.read()
        frontmatter = _parse_frontmatter(skill_md_raw.decode("utf-8", errors="replace"), entry_name)
        skill_uri = f"skill://{entry_name}/SKILL.md"
        skill_resources = []

        file_paths = []
        for root, _, files in os.walk(skill_dir):
            for fname in sorted(files):
                full_path = os.path.join(root, fname)
                rel_path = os.path.relpath(full_path, skill_dir).replace(os.sep, "/")
                file_paths.append((rel_path, full_path))
        file_paths.sort(key=lambda item: (0 if item[0] == "SKILL.md" else 1, item[0]))

        for rel_path, full_path in file_paths:
            uri = f"skill://{entry_name}/{rel_path}"
            mime = "text/markdown" if rel_path.endswith(".md") else "text/plain"
            with open(full_path, "rb") as f:
                raw = f.read()
            digest = "sha256:" + hashlib.sha256(raw).hexdigest()
            skill_resources.append({
                "uri": uri,
                "digest": digest,
                "size": len(raw),
            })
            resources[uri] = {
                "uri": uri,
                "name": rel_path,
                "mimeType": mime,
                "text": raw.decode("utf-8", errors="replace"),
            }

        skills.append({
            "uri": skill_uri,
            "frontmatter": frontmatter,
            "resources": skill_resources,
        })
    return skills, resources


def call_tool(project, name, arguments):
    script, command, _, _, _ = TOOLS[name]
    if script in ("replay-compare", "catalog", "dialogue"):
        argv = [sys.executable, os.path.join(HERE, "uzu.py"), script]
    elif script == "bench":
        argv = [sys.executable, os.path.join(HERE, "bench.py"), command, "--project", project]
    else:
        argv = [sys.executable, os.path.join(HERE, "uzu.py"), script, project] + ([command] if command else [])  # Cross-platform entry (B-801).
    for key, value in (arguments or {}).items():
        if value is None or value == "" or value is False:
            continue
        argv += [f"--{key}"] if value is True else [f"--{key}", str(value)]
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=600)
    lines = [l for l in proc.stdout.splitlines() if l.startswith("{")]
    text = lines[-1] if lines else json.dumps({"ok": False, "error": (proc.stderr or proc.stdout)[-2000:]})
    try:
        ok = json.loads(text).get("ok", False)
    except ValueError:
        ok = False
    return {"content": [{"type": "text", "text": text}], "isError": not ok}


def handle(project, message, mode=None):
    mode = mode or {}
    method, mid = message.get("method"), message.get("id")
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL_VERSION, "capabilities": CAPABILITIES, "serverInfo": SERVER_INFO}
    elif method == "server/discover":
        result = {"protocolVersion": DISCOVER_PROTOCOL_VERSION, "capabilities": CAPABILITIES, "serverInfo": SERVER_INFO}
    elif method == "skills/list":
        skills, _ = _load_skills()
        result = {"skills": skills, "ttlMs": 60000, "cacheScope": "private"}
    elif method == "skills/get":
        params = message.get("params") or {}
        uri = params.get("uri")
        skills, _ = _load_skills()
        skill = next((s for s in skills if s["uri"] == uri), None)
        if skill is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown skill uri"}}
        result = {"skill": skill}
    elif method == "resources/list":
        _, resources = _load_skills()
        result = {"resources": [{"uri": r["uri"], "name": r["name"], "mimeType": r["mimeType"]} for r in resources.values()]}
    elif method == "resources/read":
        params = message.get("params") or {}
        uri = params.get("uri")
        _, resources = _load_skills()
        resource = resources.get(uri)
        if resource is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": "unknown resource uri"}}
        result = {"contents": [{"uri": resource["uri"], "mimeType": resource["mimeType"], "text": resource["text"]}]}
    elif method == "tools/list":
        result = {"tools": [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": p, "required": r}, "annotations": annotations_of(n)}
                            for n, (_, _, d, p, r) in TOOLS.items() if allowed(n, mode)]}
    elif method == "tools/call":
        params = message.get("params", {})
        if params.get("name") not in TOOLS:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool {params.get('name')}"}}
        why = refusal(params["name"], params.get("arguments"), mode)
        if why:  # Refused, never run silently (X2 read-only / no-eval gate).
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": why}}
        result = call_tool(project, params["name"], params.get("arguments"))
    elif method == "ping":
        result = {}
    elif mid is None:
        return None  # Notifications (e.g. notifications/initialized) get no response.
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve(project, mode=None):
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            response = handle(project, json.loads(line), mode)
        except Exception as e:  # Keep serving; report the failure to the client.
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32603, "message": str(e)}}
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()


def self_test():
    with tempfile.TemporaryDirectory() as project:
        with open(os.path.join(project, "project.godot"), "w") as f:
            f.write('config_version=5\n\n[application]\n\nconfig/name="mcp selftest"\nrun/main_scene="res://main.tscn"\n')
        with open(os.path.join(project, "bad.gdshader"), "w") as f:
            f.write("shader_type canvas_item;\nvoid fragment() { COLOR = nope; }\n")
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": {"name": "selftest", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "scene_new", "arguments": {"scene": "res://main.tscn", "type": "Node3D"}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "node_add", "arguments": {"scene": "res://main.tscn", "parent": ".", "type": "OmniLight3D", "name": "Light"}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "look_apply", "arguments": {"scene": "res://main.tscn", "atmosphere": "humid"}}},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "scene_tree", "arguments": {"scene": "res://main.tscn"}}},
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "node_get", "arguments": {"scene": "res://main.tscn", "node": "Nope", "property": "position"}}},
            {"jsonrpc": "2.0", "id": 8, "method": "nope"},
            {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "script_check", "arguments": {"path": "res://bad.gdshader"}}},
            {"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "frame_benchmark", "arguments": {"frames": "40", "repeat": "1"}}},
            {"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "frame_benchmark", "arguments": {"frames": "0"}}},
            {"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "catalog_search", "arguments": {"query": "sfx"}}},
            {"jsonrpc": "2.0", "id": 13, "method": "tools/call", "params": {"name": "catalog_search", "arguments": {"query": "no-such-feature-zzz"}}},
            {"jsonrpc": "2.0", "id": 14, "method": "tools/call", "params": {"name": "catalog_search", "arguments": {"query": "benchmark", "caps": "image_gen"}}},
            {"jsonrpc": "2.0", "id": 15, "method": "tools/call", "params": {"name": "vfx_describe", "arguments": {"name": "laser"}}},
            {"jsonrpc": "2.0", "id": 16, "method": "tools/call", "params": {"name": "vfx_describe", "arguments": {"recipe": "{\"parts\": [{\"type\": \"shockwave\"}]}"}}},
        ]
        proc = subprocess.run([sys.executable, os.path.abspath(__file__), "--project", project], input="\n".join(json.dumps(r) for r in requests) + "\n", capture_output=True, text=True, timeout=600)
        responses = {r["id"]: r for r in map(json.loads, proc.stdout.splitlines())}
        assert responses[1]["result"]["serverInfo"]["name"] == "uzu-engine", responses[1]
        assert len(responses[2]["result"]["tools"]) == len(TOOLS), responses[2]
        for i in (3, 4, 5, 6):
            assert not responses[i]["result"]["isError"], responses[i]
        tree = json.loads(responses[6]["result"]["content"][0]["text"])
        paths = [n["path"] for n in tree["nodes"]]
        assert "Light" in paths and "WorldEnvironment" in paths and "Sun" in paths, tree
        assert responses[7]["result"]["isError"], responses[7]
        assert responses[8]["error"]["code"] == -32601, responses[8]
        shader = json.loads(responses[9]["result"]["content"][0]["text"])
        assert responses[9]["result"]["isError"] and shader["errors"][0]["line"] == 2, shader
        timing = json.loads(responses[10]["result"]["content"][0]["text"])
        assert not responses[10]["result"]["isError"], timing
        assert timing["marks"]["[Frame] work worst"] >= timing["marks"]["[Frame] work average"] > 0, timing
        assert responses[11]["result"]["isError"], responses[11]
        found = json.loads(responses[12]["result"]["content"][0]["text"])
        # Since B-2501 grouped the catalog, MCP aliases such as sfx_make
        # live under the representative entry's "also" list, not as
        # top-level matches (same pattern as tests/test_catalog.py).
        found_names = [m["name"] for m in found["matches"]] + [
            a["name"] for m in found["matches"] for a in m.get("also", [])]
        assert not responses[12]["result"]["isError"] and "sfx_make" in found_names, found
        missed = json.loads(responses[13]["result"]["content"][0]["text"])
        assert not responses[13]["result"]["isError"] and missed["count"] == 0, missed
        capped = json.loads(responses[14]["result"]["content"][0]["text"])
        assert not responses[14]["result"]["isError"] and capped["profile"] == ["image_gen"], capped
        bench = next(m for m in capped["matches"] if m["name"] == "frame_benchmark")
        assert bench["missing_capabilities"] == ["gpu"], bench
        laser = json.loads(responses[15]["result"]["content"][0]["text"])
        assert not responses[15]["result"]["isError"] and laser["parts"][0]["type"] == "beam" and laser["duration"] > 0, laser
        bad = json.loads(responses[16]["result"]["content"][0]["text"])
        assert responses[16]["result"]["isError"] and "shockwave" in str(bad["errors"]), bad
        assert len(responses) == 16, "notifications must not get a response"
    print("mcp selftest: ok")
    return 0


def main():
    if "--self-test" in sys.argv:
        return self_test()
    if "--project" not in sys.argv:
        print(__doc__, file=sys.stderr)
        return 2
    # --read-only: offer and run only "read" tools (and refuse their file-writing arguments).
    # --no-eval: hide and refuse tools that run code chosen outside the engine (TOOL_EFFECTS "exec").
    # Without flags the server behaves as before (tools/list only gains the generated annotations).
    mode = {"read_only": "--read-only" in sys.argv, "no_eval": "--no-eval" in sys.argv}
    serve(os.path.abspath(sys.argv[sys.argv.index("--project") + 1]), mode)
    return 0


if __name__ == "__main__":
    sys.exit(main())

