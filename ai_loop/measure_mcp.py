#!/usr/bin/env python3
"""X0 baseline for the U.ZU MCP server (ORD-20261213-004): the numbers to compare against before saying
anything got lighter.

Deterministic part (same code -> same numbers on every machine):
  initialize response bytes, tools/list response bytes and tool count, for the default mode and for
  --read-only / --no-eval, plus the effect-class counts.
Environment part (depends on the machine; never mix with the above):
  one representative task over MCP -- scene_new -> node_add -> node_set -> scene_tree -> project_validate ->
  screenshot -- with the round trips and the wall time of each, and the OS, Python and engine binary.

Usage: ai_loop/measure_mcp.py [--server <mcp_server.py>] [--no-task] [--out <file.json>]
The engine comes from $GODOT or bin/ like every other tool (ai_loop/uzu.py find_godot). Standard library only.
"""

import json
import os
import platform
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def opt(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def session(server, project, requests, flags=()):
    """Send the requests in one stdio session; return (responses by id, raw response lines by id)."""
    proc = subprocess.run([sys.executable, server, "--project", project, *flags],
                          input="\n".join(json.dumps(r) for r in requests) + "\n", capture_output=True, text=True, timeout=900)
    raw = {}
    for line in proc.stdout.splitlines():
        raw[json.loads(line).get("id")] = line
    return {k: json.loads(v) for k, v in raw.items()}, raw


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "measure", "version": "0"}}}
LIST = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}


def deterministic(server):
    out = {}
    with tempfile.TemporaryDirectory() as project:
        for label, flags in (("default", ()), ("read_only", ("--read-only",)), ("no_eval", ("--no-eval",))):
            res, raw = session(server, project, [INIT, LIST], flags)
            tools = res[2]["result"]["tools"]
            out[label] = {"initialize_bytes": len(raw[1].encode("utf-8")), "tools_list_bytes": len(raw[2].encode("utf-8")),
                          "tools": len(tools)}
    return out


def engine_info():
    sys.path.insert(0, HERE)
    import uzu  # noqa: E402  (find_godot is the one place the binary is chosen)
    try:
        path = uzu.find_godot()
    except Exception as e:  # noqa: BLE001
        return {"binary": None, "error": str(e)}
    try:
        version = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=60).stdout.strip().splitlines()[-1]
    except Exception as e:  # noqa: BLE001
        version = f"unknown ({e})"
    return {"binary": os.path.basename(path), "version": version,
            "build": "debug/editor" if "editor" in os.path.basename(path).lower() else "unknown"}


TASK = [
    ("scene_new", {"scene": "res://main.tscn", "type": "Node3D"}),
    ("node_add", {"scene": "res://main.tscn", "parent": ".", "type": "MeshInstance3D", "name": "Box", "set": '{"mesh": "BoxMesh"}'}),
    ("node_set", {"scene": "res://main.tscn", "node": "Box", "property": "position", "value": "Vector3(0, 1, 0)"}),
    ("scene_tree", {"scene": "res://main.tscn"}),
    ("project_validate", {}),
    ("screenshot", {"out": "shot.png", "frames": "4"}),
]


def task(server):
    with tempfile.TemporaryDirectory() as project:
        with open(os.path.join(project, "project.godot"), "w", encoding="utf-8") as f:
            f.write('config_version=5\n\n[application]\n\nconfig/name="mcp measure"\nrun/main_scene="res://main.tscn"\n')
        steps, total = [], time.perf_counter()
        for i, (name, args) in enumerate(TASK, start=3):
            t = time.perf_counter()
            res, _ = session(server, project, [INIT, {"jsonrpc": "2.0", "id": i, "method": "tools/call",
                                                     "params": {"name": name, "arguments": args}}])
            r = res.get(i, {})
            ok = "result" in r and not r["result"].get("isError")
            steps.append({"tool": name, "ok": ok, "seconds": round(time.perf_counter() - t, 3)})
        return {"round_trips": len(TASK), "steps": steps, "seconds_total": round(time.perf_counter() - total, 3),
                "all_ok": all(s["ok"] for s in steps),
                "note": "one tools/call per round trip; each opens a fresh stdio session (process start included)"}


def main():
    server = os.path.abspath(opt("--server", os.path.join(HERE, "mcp_server.py")))
    report = {"schema": "uzu-mcp-measure/1", "server": os.path.relpath(server, HERE) if server.startswith(HERE) else server,
              "deterministic": deterministic(server)}
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("measured_server", server)
        mcp_server = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mcp_server)
        counts = {}
        for n in mcp_server.TOOLS:
            e = mcp_server.effect_of(n) if hasattr(mcp_server, "effect_of") else "unclassified"
            counts[e] = counts.get(e, 0) + 1
        report["deterministic"]["effects"] = counts
    except Exception as e:  # noqa: BLE001
        report["deterministic"]["effects"] = {"error": str(e)}
    if "--no-task" not in sys.argv:
        report["environment"] = {"os": f"{platform.system()} {platform.release()} ({platform.machine()})",
                                 "python": platform.python_version(), "engine": engine_info()}
        report["environment"]["task"] = task(server) if report["environment"]["engine"].get("binary") else {"skipped": "no engine binary"}
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if opt("--out"):
        with open(opt("--out"), "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
