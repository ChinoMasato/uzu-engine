#!/usr/bin/env python3
"""Search the U.ZU feature catalog (BACKLOG B-403).

The catalog (ai_loop/catalog.json) is generated from the tools' own
definitions by ai_loop/make_catalog.py: every uzu.py command, MCP tool,
preset, tool script and UZU* engine class with its name, description,
tags and place of implementation. Agents search it to discover what
exists instead of reading every document.

Usage: ai_loop/uzu.py catalog <word> [<word> ...] [--limit N]
       [--caps image_gen,gpu] [--profile caps.json]
       [--compact] [--full]
       (also exposed as the MCP tool "catalog_search")
Every word must match (AND); a word matches when it appears in an
entry's name, description or tags, case-insensitively, with separator
variants absorbed (a hyphenated word also matches its parts appearing
separately). When a multi-word search matches nothing, the search
falls back to partial matches (entries matching the most words win)
and the result says so in a "fallback" field, so an empty-looking
catalog is never a silent misread (BACKLOG B-2501).

Matches are grouped by feature: the cli / mcp / script / preset forms
of one feature collapse into a single representative entry carrying
"forms" and "also" (the other forms' kind+name), because printing
every form cost ~4,500 characters per search in the 2026-12-03
experiment. --full returns the raw ungrouped entries; --compact
returns name + one-line description only. The catalog file itself
still holds every entry; grouping happens on output only.
Prints one JSON line {"ok": bool, ...}; a search with no hits is
still ok.

With a capability profile (BACKLOG B-404: --caps, --profile, or the
UZU_AGENT_CAPS / UZU_AGENT_PROFILE environment), matches are annotated
instead of filtered out: an entry the profile cannot use gains a
"missing_capabilities" list, and its "fallback" says what to use
instead. Without any profile source, the output is unchanged.
Standard library only.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG_PATH = os.path.join(HERE, "catalog.json")
sys.path.insert(0, HERE)

import agent_caps  # noqa: E402


def load_catalog(path=None):
    with open(path or CATALOG_PATH, encoding="utf-8") as f:
        return json.load(f)


def _haystack(entry):
    return " ".join([entry.get("name", ""), entry.get("description", "")] + list(entry.get("tags", []))).lower()


def _unit_matches(unit, haystack):
    """One query word against one entry's text.

    The word itself as a substring, or -- absorbing separator and
    spelling variants -- every token of the word (split on anything
    that is not a letter or digit) appearing in the text, so
    "platformer-kit", "platformer_kit" and "platformer kit" agree.
    """
    if unit in haystack:
        return True
    tokens = [t for t in re.split(r"[^a-z0-9]+", unit) if t]
    return len(tokens) > 1 and all(t in haystack for t in tokens)


def _units(query):
    return [w.lower() for w in query.split() if w]


def search(entries, query):
    """Entries whose name, description or tags contain every query word."""
    words = _units(query)
    if not words:
        return []
    return [e for e in entries if all(_unit_matches(w, _haystack(e)) for w in words)]


def search_partial(entries, query):
    """Ranked partial matches, best first (B-2501 fallback).

    Used only when the AND search found nothing: entries matching the
    most query words win; ties prefer a match in the entry's name,
    then catalog order. Returns (hits, matched_words) or ([], []).
    """
    words = _units(query)
    if len(words) < 2:
        return [], []
    scored = []
    for index, entry in enumerate(entries):
        haystack = _haystack(entry)
        matched = [w for w in words if _unit_matches(w, haystack)]
        if matched:
            name_hit = any(_unit_matches(w, entry.get("name", "").lower()) for w in matched)
            scored.append((-len(matched), 0 if name_hit else 1, index, entry, matched))
    if not scored:
        return [], []
    scored.sort(key=lambda s: (s[0], s[1], s[2]))
    best = -scored[0][0]
    # Only the strongest tier is shown: with several words, entries
    # matching a single common word are noise when better matches
    # exist (e.g. every "*-check" tool for "parse script check").
    tier = [s for s in scored if -s[0] >= best]
    # Within the tier, a word landing in an entry's name is a much
    # stronger signal than one buried in a description; when any
    # entry has it, the description-only matches are dropped.
    named = [s for s in tier if s[1] == 0]
    if named:
        tier = named
    hits = [s[3] for s in tier]
    matched_words = sorted({w for s in tier for w in s[4]})
    return hits, matched_words


# ------------------------------------------------------------ grouping

_KIND_ORDER = {"cli": 0, "command": 1, "mcp": 2, "script": 3, "preset": 4, "class": 5}


def _norm(name):
    return name.lower().replace("-", "_")


def _group_key(entry):
    """Which feature an entry is a form of (B-2501).

    cli / script / preset forms group by their (separator-normalised)
    name; an mcp entry joins the tool it maps to (its subcommand when
    it has one); a command entry groups per owning tool, so engine's
    "check" and look's "check" stay apart; classes stand alone.
    """
    kind = entry.get("kind")
    if kind == "mcp":
        maps = entry.get("maps_to") or {}
        if maps.get("command"):
            return ("cmd", maps.get("tool", ""), _norm(maps["command"]))
        if maps.get("tool"):
            return ("feature", _norm(maps["tool"]))
        return ("feature", _norm(entry.get("name", "")))
    if kind == "command":
        return ("cmd", entry.get("tool", ""), _norm(entry.get("name", "")))
    if kind == "class":
        return ("class", entry.get("name", ""))
    return ("feature", _norm(entry.get("name", "")))


def group_entries(entries):
    """Collapse the forms of each feature into one representative.

    The representative is the most actionable form (cli first: it
    carries the usage line) and gains "forms" (every kind present)
    and "also" (the other forms' kind+name). Single-form features
    pass through untouched.
    """
    groups, order = {}, []
    for entry in entries:
        key = _group_key(entry)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(entry)
    out = []
    for key in order:
        members = groups[key]
        if len(members) == 1:
            out.append(members[0])
            continue
        rep = min(members, key=lambda e: _KIND_ORDER.get(e.get("kind"), 9))
        merged = dict(rep)
        merged["forms"] = sorted({e.get("kind") for e in members}, key=lambda k: _KIND_ORDER.get(k, 9))
        merged["also"] = [{"kind": e.get("kind"), "name": e.get("name")} for e in members if e is not rep]
        out.append(merged)
    return out


def compact_entry(entry):
    """Name + one-line description only (B-2501 --compact)."""
    description = (entry.get("description") or "").split("\n")[0].strip()
    if len(description) > 120:
        description = description[:117] + "..."
    out = {"name": entry.get("name"), "kind": entry.get("kind"), "description": description}
    if "forms" in entry:
        out["forms"] = entry["forms"]
    return out


def annotate(entries, profile):
    """Copies of the entries, each unusable one marked with what it is missing."""
    out = []
    for entry in entries:
        missing = agent_caps.missing_capabilities(entry.get("required_capabilities", []), profile)
        out.append({**entry, "missing_capabilities": missing} if missing else entry)
    return out


def main(argv):
    words, limit = [], 50
    caps_arg, profile_arg = None, None
    compact = full = False
    i = 0
    while i < len(argv):
        if argv[i] == "--compact":
            compact = True
            i += 1
        elif argv[i] == "--full":
            full = True
            i += 1
        elif argv[i] in ("--query", "--limit", "--caps", "--profile") and i + 1 < len(argv):
            if argv[i] == "--query":
                words.append(argv[i + 1])
            elif argv[i] == "--caps":
                caps_arg = argv[i + 1]
            elif argv[i] == "--profile":
                profile_arg = argv[i + 1]
            else:
                try:
                    limit = int(argv[i + 1])
                except ValueError:
                    print(json.dumps({"ok": False, "error": f"--limit needs a number, got {argv[i + 1]!r}"}))
                    return 2
            i += 2
        else:
            words.append(argv[i])
            i += 1
    query = " ".join(words).strip()
    if not query:
        print(json.dumps({"ok": False, "error": "catalog needs a word to search for, e.g. uzu.py catalog juice"}))
        return 2
    try:
        profile, sources = agent_caps.load_profile(caps_arg, profile_arg)
    except agent_caps.CapsError as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        return 2
    try:
        catalog = load_catalog()
    except (OSError, ValueError) as e:
        print(json.dumps({"ok": False, "error": f"cannot read ai_loop/catalog.json ({e}); regenerate it with ai_loop/make_catalog.py"}))
        return 1
    entries = catalog.get("entries", [])
    hits = search(entries, query)
    fallback = None
    if not hits:
        partial, matched_words = search_partial(entries, query)
        if partial:
            hits = partial
            fallback = {
                "mode": "partial",
                "matched_words": matched_words,
                "note": "no entry matched every word; showing the entries matching the most words instead",
            }
    result = {"ok": True, "query": query}
    if fallback:
        result["fallback"] = fallback
    if sources:
        result["profile"] = sorted(profile)
        result["profile_sources"] = sources
        hits = annotate(hits, profile)
    if full:
        result["count"] = len(hits)
        result["matches"] = hits[:limit]
    else:
        grouped = group_entries(hits)
        shown = grouped[:limit]
        if fallback and len(grouped) > 10:
            # A fallback is a hint, not a listing: cap it harder and
            # say how much was held back.
            fallback["more"] = len(grouped) - 10
            shown = grouped[:10]
        result["count"] = len(grouped)
        result["entries_matched"] = len(hits)
        result["matches"] = [compact_entry(e) for e in shown] if compact else shown
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
