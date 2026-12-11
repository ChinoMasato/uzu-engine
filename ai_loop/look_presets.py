"""Look finish presets (BACKLOG B-1603, B-1903): data declarations.

The finish combinations that production games reach for -- glow,
darkened corners, film grain -- measured once on a real title
(fighter: glow 0.8, darkened corners 0.3, film grain 0.25) and
frozen here as data, so the values an agent applies through
`uzu.py look film` are the same values the unit tests pin and
the iterations record cites. The application itself lives in
look_tool.gd (the "film" command); this module is the single
source for the numbers and for the renderer notes the result
JSON carries (what works where).

B-1903 extends the same post chain with halation, chromatic
aberration and masked bloom; their values live here too, under
the "film" preset's "extensions" entry, so one declaration
describes the whole film finish.

Format tag: uzu-look-presets/1. Standard library only.
"""

FORMAT = "uzu-look-presets/1"

# The fighter measurements (B-1603): the three dials that bought
# a filmic read cheaply.
FILM = {
    "glow": {
        "enabled": True,
        "intensity": 0.8,
        "strength": 1.0,
        "bloom": 0.08,
        "threshold": 0.9,
    },
    "vignette": {
        # Darkened corners, as a 0..1 strength.
        "strength": 0.3,
    },
    "grain": {
        # Film grain amount, 0..1; animated (time-varying).
        "amount": 0.25,
        "size": 1.0,
    },
    "color": {
        # Colour depth: posterize to this many levels per channel
        # (0 = off). Contrast: a mild S-curve pivot amount.
        "levels": 0,
        "contrast": 0.08,
    },
}

# B-1903 extensions: each effect individually switchable, all off
# unless the caller turns them on (the film preset stays the
# fighter combination by default).
FILM_EXTENSIONS = {
    "halation": {
        "enabled": False,
        "strength": 0.35,
        "threshold": 0.75,
        "radius": 0.012,
    },
    "chromatic_aberration": {
        "enabled": False,
        "strength": 0.0035,
    },
    "masked_bloom": {
        "enabled": False,
        "strength": 0.6,
        "threshold": 0.85,
        "radius": 0.02,
    },
}

# The retro-anime look (B-1901): the cel/paint split from the
# Orbitales research. Moving things ("cel") get a 3-step toon
# shading from three declared colours per asset, an outline, no
# computed shadow casting (a blob shadow grounds them instead);
# backgrounds ("paint") get fixed lighting -- unshaded, modulated
# by their texture -- because the painted backdrop must not react
# to the scene lights. Stepped motion defaults live here too;
# B-1902 wires them.
ANIME = {
    "cel": {
        # NdotL thresholds splitting base / shadow / highlight.
        "shadow_threshold": 0.35,
        "highlight_threshold": 0.75,
        # The shadow / highlight tints multiply the asset's own
        # base colour (per-asset 3-colour declarations override
        # these through node metadata, see look_tool.gd).
        "shadow_tint": [0.55, 0.58, 0.75],
        "highlight_tint": [1.15, 1.12, 1.05],
        "outline_width": 0.55,
        "outline_color": [0.08, 0.07, 0.1],
        "cast_shadow": False,
        "blob_shadow_radius": 0.0,  # 0 = derive from the node AABB
        "layer": 10,
    },
    "paint": {
        "shading": "unshaded",
        "modulate": [1.0, 0.98, 0.94],
    },
    "stepped_motion": {
        "character_fps": 24,
        "prop_fps": 12,
        "vfx_fps": 6,
    },
}

# The standard glass (B-731): transparency plus a fresnel rim
# plus environment reflection as the base; refraction on the
# renderers that support it, translucency + rim + reflection as
# the Compatibility fallback (the feature simply does not run
# there). Values are for StandardMaterial3D properties.
GLASS = {
    "albedo": [0.88, 0.94, 1.0],
    "alpha": 0.18,
    "roughness": 0.05,
    "metallic": 0.0,
    "specular": 1.0,
    "rim": 0.85,
    "rim_tint": 0.55,
    "refraction_scale": 0.04,
}

# The Kuwahara paint filter (B-1904). The gate value lives here so
# the check that closes the item reads the same number the
# iterations record cites. RTX 4050, 1080p, V-Sync off, 20000
# frames (2026-12-05): radius 4 +2.39 ms (over), radius 3 +1.38 ms,
# radius 2 +0.75 ms; radius 3 adopted (owner decision 2026-12-05).
KUWAHARA = {
    "radius": 3,
    "measured_ms_at_1080p": {"2": 0.75, "3": 1.38, "4": 2.39},
    "quadrants": 4,
    "budget_ms_at_1080p": 2.0,
    "renderer": "forward_plus",
}

PRESETS = {
    "glass": {
        "title": "Standard glass (window / bottle / showcase)",
        "values": GLASS,
        "extensions": {},
        "renderer_notes": {
            "refraction": "FEATURE_REFRACTION runs in Forward+ "
                          "and Mobile; in Compatibility the "
                          "feature is inert and the same material "
                          "reads as translucent + rim + "
                          "reflection (the declared fallback).",
            "rim": "Fresnel rim (FEATURE_RIM) runs in all "
                   "renderers, Compatibility included.",
            "base": "Extends the B-704 MATERIAL_GLASS preset "
                    "(alpha + low roughness) with the rim and "
                    "the refraction; the C++ preset is "
                    "unchanged for compatibility.",
        },
    },
    "kuwahara": {
        "title": "Kuwahara paint filter (radius 3, measured)",
        "values": KUWAHARA,
        "extensions": {},
        "renderer_notes": {
            "renderer": "Measured in Forward+. The look "
                        "command uses a fragment shader on a "
                        "full-screen quad; the CompositorEffect "
                        "version (kuwahara_tool.gd, kept for "
                        "comparison) does not run in "
                        "Compatibility.",
            "gate": "Passed at radius 3 (+1.38 ms at 1080p "
                    "on an RTX 4050, budget 2 ms); radius 4 "
                    "is over budget (B-1904).",
        },
    },
    "anime": {
        "title": "Retro-anime look (cel/paint split)",
        "values": ANIME,
        "extensions": {},
        "renderer_notes": {
            "cel": "Spatial toon shader; all renderers, "
                   "Compatibility included.",
            "paint": "Unshaded standard material; all renderers.",
            "shadows": "Cel nodes cast no computed shadow "
                       "(cast_shadow off); a blob shadow Decal "
                       "grounds them, with the cel layer masked "
                       "out of the Decal (the B-725 lesson).",
            "stepped_motion": "Declared here; the mechanism is "
                              "B-1902.",
        },
    },
    "film": {
        "title": "Film finish (glow + vignette + grain)",
        "values": FILM,
        "extensions": FILM_EXTENSIONS,
        "renderer_notes": {
            "glow": "Environment glow; works in Forward+, Mobile "
                    "and Compatibility.",
            "vignette": "Canvas post shader; all renderers.",
            "grain": "Canvas post shader (animated); all "
                     "renderers.",
            "color": "Canvas post shader; all renderers.",
            "extensions": "Canvas post shader approximations of "
                          "the UZUPostEffect originals; all "
                          "renderers. Masked bloom keeps the "
                          "emissive surface's own pixels "
                          "unchanged and blooms only the "
                          "surround, by construction.",
        },
    },
}


class LookPresetError(ValueError):
    """Raised for unknown presets or out-of-range values."""


def get_preset(name):
    """The declaration for one preset, or LookPresetError."""
    if name not in PRESETS:
        raise LookPresetError(
            "unknown look preset %r (known: %s)"
            % (name, ", ".join(sorted(PRESETS))))
    preset = PRESETS[name]
    return {"format": FORMAT, "name": name,
            "title": preset["title"], "values": preset["values"],
            "extensions": preset["extensions"],
            "renderer_notes": preset["renderer_notes"]}


def film_values(overrides=None):
    """The film preset values with caller overrides applied.

    Overrides is a flat dict with dotted keys ("grain.amount").
    Values are range-checked so a bad dial fails here, in the
    declaration, instead of inside a shader uniform.
    """
    import copy
    values = copy.deepcopy(FILM)
    values["extensions"] = copy.deepcopy(FILM_EXTENSIONS)
    ranges = {
        "glow.intensity": (0.0, 4.0), "glow.strength": (0.0, 4.0),
        "glow.bloom": (0.0, 1.0), "glow.threshold": (0.0, 1.0),
        "vignette.strength": (0.0, 1.0),
        "grain.amount": (0.0, 1.0), "grain.size": (0.25, 8.0),
        "color.levels": (0, 64), "color.contrast": (0.0, 0.5),
        "extensions.halation.strength": (0.0, 2.0),
        "extensions.halation.threshold": (0.0, 1.0),
        "extensions.halation.radius": (0.0, 0.1),
        "extensions.chromatic_aberration.strength": (0.0, 0.05),
        "extensions.masked_bloom.strength": (0.0, 3.0),
        "extensions.masked_bloom.threshold": (0.0, 1.0),
        "extensions.masked_bloom.radius": (0.0, 0.1),
    }
    for key, val in (overrides or {}).items():
        if key.endswith(".enabled"):
            section = values
            for part in key.split(".")[:-1]:
                section = section[part]
            section["enabled"] = bool(val)
            continue
        if key not in ranges:
            raise LookPresetError("unknown film value %r" % key)
        lo, hi = ranges[key]
        if not (lo <= float(val) <= hi):
            raise LookPresetError(
                "film value %s=%r outside [%s, %s]"
                % (key, val, lo, hi))
        section = values
        parts = key.split(".")
        for part in parts[:-1]:
            section = section[part]
        section[parts[-1]] = type(section[parts[-1]])(val) \
            if isinstance(section[parts[-1]], int) else float(val)
    return values
