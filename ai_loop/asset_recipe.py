#!/usr/bin/env python3
"""Asset recipes: how an agent makes a game asset (BACKLOG B-1804).

The gap this closes: an agent asked for "a texture / a model / a sound"
has to know WHICH external tool to call, with WHAT prompt, and what to
do with the result. That knowledge used to live in the lead's head and
in scattered skill docs. A recipe declares it once, in data:

  id / kind / title / when -- what the recipe makes and what it is for
  requires_caps             -- agent_caps vocabulary (B-404); a recipe
                               whose capabilities are missing is still
                               returned, marked unavailable, with the
                               fallback to use instead
  steps                     -- ordered steps; each step names the tool
                               or command (templates with {placeholders}
                               filled from plan parameters)
  prompt_template           -- for generation steps, the full prompt is
                               composed deterministically from elements
                               (string.Template, the B-1327 rule: the
                               engine side composes, the agent does not
                               summarise or rewrite)
  postprocess / import_to / verify / license_notes

Kinds covered: texture (generated image -> PBR, or procedural presets),
image (pixel-art / flat illustration routes with their mandatory
post-processing), model (Meshy/Hi3D -> GLB -> rig-check), sfx (Lumina),
bgm (in-engine music-gen), and prompt-request (when the agent cannot
generate itself: compose the prompt, hand it out, ingest the result).

Usage:
  python3 ai_loop/asset_recipe.py list [--kind texture] [--caps a,b]
  python3 ai_loop/asset_recipe.py show <recipe-id>
  python3 ai_loop/asset_recipe.py plan <kind> [--caps a,b]
                                       [--param key=value ...]
Prints one JSON object {"format": "uzu-asset-recipe/1", ...}.
Standard library only.
"""

import json
import os
import sys
from string import Template

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import agent_caps  # noqa: E402

FORMAT = "uzu-asset-recipe/1"

# Catalog declaration (BACKLOG B-404), read by ai_loop/make_catalog.py:
# this tool needs no capability itself -- it routes by the profile.
CAPABILITIES = {
    "required_capabilities": [],
    "fallback": "Recipes are data: a recipe whose capabilities the "
                "profile lacks is returned marked unavailable, with "
                "the fallback recipe for the same kind named.",
}


class RecipeError(Exception):
    pass


# ------------------------------------------------------------- recipes
# Every tool, path and command below was checked against the tree or
# the workspace tools when this catalog was written (see the B-1804
# iteration record). Placeholders in {braces} are plan parameters.

RECIPES = [
    {
        "id": "texture-pbr-from-image",
        "kind": "texture",
        "title": "PBR texture set from a generated image",
        "when": "A bare model or surface needs albedo/normal/ORM maps "
                "and the agent can generate images.",
        "requires_caps": ["image_gen"],
        "prompt_template": (
            "Seamless tileable texture, top-down flat view, no objects, "
            "no perspective, no shadows at the edges: $subject, "
            "$material_detail, even diffuse lighting, high detail, "
            "game texture, PBR base colour only"),
        "steps": [
            {"do": "generate the base image with the agent's image tool "
                   "using prompt_template (compose it in full; do not "
                   "summarise)",
             "tool": "agent image generation (image_gen)"},
            {"do": "estimate PBR maps from the single image",
             "command": "python3 ~/workspace/tools/pbr-ify/pbr_ify.py "
                        "{image} --out {work_dir}"},
            {"do": "build the material in the project",
             "command": "uzu.py picture {project} pbrmake make "
                        "--in {image} --out res://materials/{name}"},
        ],
        "postprocess": "pbr-ify produces normal/height/roughness/AO "
                       "estimates from the single image; treat them as "
                       "estimates, not ground truth.",
        "import_to": "res://materials/{name}",
        "verify": "look at the material on the model (uzu.py look) and "
                  "check the texture repetition index with ui-quality "
                  "or visual-check on a captured frame.",
        "license_notes": "The generating service's terms govern the "
                         "image; record the source in the project "
                         "credits when the service requires it.",
        "fallback": "texture-procedural-preset",
    },
    {
        "id": "texture-procedural-preset",
        "kind": "texture",
        "title": "Procedural PBR preset texture",
        "when": "No image generation available, or a quick seamless "
                "base texture is enough.",
        "requires_caps": [],
        "steps": [
            {"do": "list the preset names (read from engine_tool.gd)",
             "command": "uzu.py texture-route --preset {preset}"},
            {"do": "assign the preset to matching nodes",
             "command": "uzu.py look {project} pbr --assign "
                        "'{node_glob}:{preset}'"},
        ],
        "postprocess": "None; presets are seamless by construction.",
        "import_to": "materials are created in the project by the look "
                     "command",
        "verify": "uzu.py look screenshot of the assigned surface.",
        "license_notes": "Fully procedural; no external asset, no "
                         "licence burden.",
        "fallback": None,
    },
    {
        "id": "image-pixel-art",
        "kind": "image",
        "title": "Pixel-art sprite / map art via pixel-artify",
        "when": "2D pixel-art look (sprites, map illustrations). The "
                "generated image alone is NOT pixel art: pixels blur "
                "and drift off-grid, so the post-process is mandatory.",
        "requires_caps": ["image_gen"],
        "prompt_template": (
            "Pixel art style illustration, limited palette, crisp "
            "clusters, no anti-aliasing, no gradients: $subject, "
            "$scene_detail, side view, game asset"),
        "steps": [
            {"do": "generate the illustration with the agent's image "
                   "tool using prompt_template in full",
             "tool": "agent image generation (image_gen)"},
            {"do": "snap to a real pixel grid (downscale to the grid, "
                   "then nearest-neighbour upscale)",
             "command": "python3 ~/workspace/tools/pixel-artify/"
                        "pixel_artify.py {image} --out {work_dir}"},
        ],
        "postprocess": "pixel-artify (default grid 320x180). The pass "
                       "criterion is 'every pixel sits on the grid', "
                       "not the colour count.",
        "import_to": "the project's sprite/texture folder, imported "
                     "with nearest-neighbour filtering",
        "verify": "zoom the result: pixels must align to one grid with "
                  "no blended edges (visual-check on a frame using it).",
        "license_notes": "The generating service's terms govern the "
                         "source image.",
        "fallback": "prompt-request-image",
    },
    {
        "id": "image-flat-illustration",
        "kind": "image",
        "title": "Flat 2D illustration via Real-CUGAN cleanup",
        "when": "Flat anime-style 2D illustration (character art, "
                "title art). Generated lines are soft, so the "
                "super-resolution cleanup is mandatory.",
        "requires_caps": ["image_gen"],
        "prompt_template": (
            "Flat anime-style 2D illustration, clean cel shading, "
            "strong outlines: $subject, $scene_detail, game key art"),
        "steps": [
            {"do": "generate the illustration with the agent's image "
                   "tool using prompt_template in full",
             "tool": "agent image generation (image_gen)"},
            {"do": "reconstruct the linework with Real-CUGAN "
                   "(models-se, 2x, denoise 3)",
             "command": "~/workspace/tools/realcugan/"
                        "realcugan-ncnn-vulkan -i {image} -o {out_png} "
                        "-n 3 -s 2"},
        ],
        "postprocess": "Real-CUGAN is the official route for this "
                       "pattern; do not substitute a generic upscaler.",
        "import_to": "the project's art folder",
        "verify": "inspect the outlines at 100%: lines must be single "
                  "and closed, no double-line ghosts.",
        "license_notes": "The generating service's terms govern the "
                         "source image.",
        "fallback": "prompt-request-image",
    },
    {
        "id": "model-3d-generated",
        "kind": "model",
        "title": "3D model from Meshy / Hi3D with GLB extraction",
        "when": "A rigged or static 3D model is needed and no modeller "
                "is in the loop.",
        "requires_caps": ["browser"],
        "steps": [
            {"do": "generate the model on Meshy or Hi3D in the browser "
                   "(Meshy is Cloudflare-blocked from the default "
                   "egress: use the home-PC egress chain described in "
                   "the workspace TOOLS.md before concluding it is "
                   "unreachable)",
             "tool": "browser (Meshy / Hi3D)"},
            {"do": "extract the real GLB from the viewer (Three.js "
                   "scene scan + GLTFExporter); the vertex count must "
                   "match the service's own count",
             "tool": "meshy-extract (workspace vm-browser tooling)"},
            {"do": "validate the rig before any animation work",
             "command": "uzu.py rig-check {model_glb}"},
        ],
        "postprocess": "Decimate / retopologise only if the poly count "
                       "breaks the target budget; keep the extracted "
                       "original untouched as the source of truth.",
        "import_to": "the project's models folder (res://models/)",
        "verify": "rig-check verdict pass (B-1810) for rigged models; "
                  "for static models, a look screenshot in the scene.",
        "license_notes": "Each service's plan governs commercial use "
                         "and redistribution; free tiers differ. Check "
                         "the plan before shipping the model.",
        "fallback": None,
    },
    {
        "id": "sfx-lumina",
        "kind": "sfx",
        "title": "Sound effect from the Lumina SFX library",
        "when": "A concrete sound effect (footsteps, hits, UI, "
                "ambience) is needed. The library is NOT bundled with "
                "the engine: only the sounds a project needs are "
                "placed into it.",
        "requires_caps": [],
        "steps": [
            {"do": "search the library by intent",
             "command": "node ~/workspace/custom-skills/lumina-sfx/"
                        "scripts/search.mjs --intent \"{intent}\" "
                        "--json"},
            {"do": "export the chosen sound (the --id output name is "
                   "required and must use hyphens)",
             "command": "node ~/workspace/custom-skills/lumina-sfx/"
                        "scripts/remix.mjs {sound_id} --id {out_name} "
                        "--format wav --dest {project_sfx_dir}"},
            {"do": "for footsteps, the dedicated generator takes a "
                   "surface and a step pattern",
             "command": "node ~/workspace/custom-skills/lumina-sfx/"
                        "scripts/footsteps.mjs"},
        ],
        "postprocess": "None beyond the remix export; keep the WAV "
                       "as exported.",
        "import_to": "the project's sfx folder",
        "verify": "audio-percept (B-1803) over the project's sound "
                  "folder for loudness balance; check the credits of "
                  "each sound (third-party recordings keep their "
                  "original terms) in the uzu-sfx-credits/1 manifest.",
        "license_notes": "Lumina Open Game Audio License 1.0: free "
                         "to embed and sell in games, no credit "
                         "required; redistributing the sounds AS a "
                         "sample library, or using them as training "
                         "data, is prohibited.",
        "fallback": None,
    },
    {
        "id": "bgm-music-gen",
        "kind": "bgm",
        "title": "Procedural BGM in the engine (music-gen)",
        "when": "Looping background music for a scene (village / "
                "battle / title presets), seed-fixed and offline.",
        "requires_caps": [],
        "steps": [
            {"do": "generate the preset WAVs into the project",
             "command": "uzu.py music-gen {project} --preset "
                        "{preset}"},
            {"do": "or generate every preset",
             "command": "uzu.py music-gen {project} --all"},
        ],
        "postprocess": "None; the generator reports the measured "
                       "loop-seam values per WAV.",
        "import_to": "the project's bgm folder",
        "verify": "the music-gen report's seam jumps (all should be "
                  "well under 0.01) and audio-percept loudness "
                  "against the project's SFX.",
        "license_notes": "Generated in-engine from code; no external "
                         "asset, no licence burden.",
        "fallback": None,
    },
    {
        "id": "prompt-request-image",
        "kind": "image",
        "title": "Compose the prompt, hand it out, ingest the result",
        "when": "The agent cannot generate images itself (no "
                "image_gen, no browser route): the engine composes "
                "the FULL prompt deterministically and another "
                "agent or the human runs it elsewhere.",
        "requires_caps": [],
        "prompt_template": (
            "$style_block: $subject, $scene_detail"),
        "steps": [
            {"do": "file a fixed-mode prompt request; the prompt text "
                   "is composed in full by the requester and must be "
                   "passed on verbatim (never summarised)",
             "tool": "uzu.py prompt-request (uzu-prompt-request/1, "
                     "B-1327)"},
            {"do": "the external side returns the image file as the "
                   "request result",
             "tool": "prompt-request result (file)"},
            {"do": "continue with the post-process of the matching "
                   "image recipe (pixel-artify or Real-CUGAN) once "
                   "the file arrives",
             "tool": "image-pixel-art / image-flat-illustration"},
        ],
        "postprocess": "Determined by the style block (see the two "
                       "image recipes).",
        "import_to": "the project's art folder",
        "verify": "same as the matching image recipe.",
        "license_notes": "Depends on the service the human/agent "
                         "used; record it with the asset.",
        "fallback": None,
    },
]

_KINDS = ("texture", "image", "model", "sfx", "bgm")


def _annotate(recipe, profile):
    missing = [c for c in recipe["requires_caps"] if c not in profile]
    out = dict(recipe)
    out["available"] = not missing
    out["missing_caps"] = missing
    return out


def list_recipes(kind=None, profile=()):
    """All recipes (or one kind), annotated for a capability profile."""
    profile = frozenset(profile)
    return [_annotate(r, profile) for r in RECIPES
            if kind is None or r["kind"] == kind]


def get_recipe(recipe_id, profile=()):
    for r in RECIPES:
        if r["id"] == recipe_id:
            return _annotate(r, frozenset(profile))
    raise RecipeError("unknown recipe id: %s (known: %s)"
                      % (recipe_id, ", ".join(r["id"] for r in RECIPES)))


def _fill(text, params):
    return text.format_map(_Params(params))


class _Params(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def plan(kind, profile=(), params=None):
    """Pick the recipe for a kind under a capability profile and
    compose its prompt and steps with the given parameters.

    Preference order: the first recipe of the kind whose capabilities
    are satisfied; if none is satisfiable, the first recipe, marked
    unavailable, with its fallback named. The composed prompt is
    returned in full -- passing it on verbatim is the B-1327 rule."""
    if kind not in _KINDS:
        raise RecipeError("unknown kind: %s (known: %s)"
                          % (kind, ", ".join(_KINDS)))
    params = params or {}
    profile = frozenset(profile)
    candidates = [r for r in RECIPES if r["kind"] == kind]
    annotated = [_annotate(r, profile) for r in candidates]
    chosen = next((r for r in annotated if r["available"]), annotated[0])
    prompt = None
    if chosen.get("prompt_template"):
        prompt = Template(chosen["prompt_template"]).safe_substitute(
            _TemplateParams(params))
    steps = []
    for step in chosen["steps"]:
        filled = dict(step)
        for key, value in filled.items():
            if isinstance(value, str):
                filled[key] = _fill(value, params)
        steps.append(filled)
    return {"format": FORMAT, "kind": kind, "recipe_id": chosen["id"],
            "available": chosen["available"],
            "missing_caps": chosen["missing_caps"],
            "fallback": chosen["fallback"],
            "profile": sorted(profile),
            "prompt": prompt, "steps": steps,
            "postprocess": chosen["postprocess"],
            "import_to": _fill(chosen["import_to"], params),
            "verify": chosen["verify"],
            "license_notes": chosen["license_notes"],
            "alternatives": [r["id"] for r in annotated
                             if r["id"] != chosen["id"]]}


class _TemplateParams(dict):
    def __missing__(self, key):
        return "$" + key


# ----------------------------------------------------------------- CLI

def _parse_caps(text):
    if not text:
        return ()
    return agent_caps.parse_caps(text)


def _opts(argv):
    params, caps, positional = {}, "", []
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--caps" and i + 1 < len(argv):
            caps = argv[i + 1]
            i += 2
        elif arg == "--param" and i + 1 < len(argv):
            key, _, value = argv[i + 1].partition("=")
            params[key] = value
            i += 2
        elif arg == "--kind" and i + 1 < len(argv):
            params["kind"] = argv[i + 1]
            i += 2
        else:
            positional.append(arg)
            i += 1
    return positional, caps, params


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(json.dumps({"ok": False, "error": "usage: asset_recipe.py "
                          "list|show <id>|plan <kind> [--caps a,b] "
                          "[--param k=v ...]"}))
        return 2
    command, rest = argv[0], argv[1:]
    try:
        positional, caps_text, params = _opts(rest)
        profile = _parse_caps(caps_text)
        if command == "list":
            result = {"format": FORMAT, "profile": sorted(profile),
                      "recipes": list_recipes(params.get("kind"),
                                              profile)}
        elif command == "show" and positional:
            result = {"format": FORMAT,
                      "recipe": get_recipe(positional[0], profile)}
        elif command == "plan" and positional:
            result = plan(positional[0], profile, params)
        else:
            raise RecipeError("usage: list [--kind K] | show <id> | "
                              "plan <kind>")
    except (RecipeError, agent_caps.CapsError, ValueError) as e:
        print(json.dumps({"ok": False, "error": str(e)}))
        return 2
    result = dict(result)
    result.setdefault("ok", True)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
