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

PRESETS = {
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
