"""ORD-20261213-004 X2: every MCP tool declares an effect class, annotations follow it,
and the --read-only / --no-eval gates hide and refuse what they should. No engine needed:
call_tool is replaced by a recorder, so a refused call is proven never to run."""
import json
import os
import sys
import unittest

AI_LOOP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if AI_LOOP_DIR not in sys.path:
    sys.path.insert(0, AI_LOOP_DIR)

import mcp_server as M


def rpc(method, params=None, mid=1):
    return {"jsonrpc": "2.0", "id": mid, "method": method, "params": params or {}}


class TestMcpEffects(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self._orig = M.call_tool
        M.call_tool = lambda project, name, args: (self.calls.append(name) or
                                                   {"content": [{"type": "text", "text": '{"ok": true}'}], "isError": False})

    def tearDown(self):
        M.call_tool = self._orig

    def listed(self, mode):
        return {t["name"]: t for t in M.handle(".", rpc("tools/list"), mode)["result"]["tools"]}

    def call(self, name, args, mode):
        return M.handle(".", rpc("tools/call", {"name": name, "arguments": args}), mode)

    # --- classification -------------------------------------------------------------
    def test_every_tool_is_classified(self):
        self.assertEqual(M.missing_effects(), [])
        self.assertEqual(sorted(set(M.TOOL_EFFECTS) - set(M.TOOLS)), [], "declarations for tools that do not exist")

    def test_leak_is_caught_and_defaults_to_destructive(self):
        effects = dict(M.TOOL_EFFECTS)
        del effects["scene_tree"]  # deliberately drop one declaration
        self.assertEqual(M.missing_effects(effects=effects), ["scene_tree"])
        saved = M.TOOL_EFFECTS
        try:
            M.TOOL_EFFECTS = effects
            self.assertEqual(M.effect_of("scene_tree"), "destructive")
            self.assertNotIn("scene_tree", self.listed({"read_only": True}))
        finally:
            M.TOOL_EFFECTS = saved

    def test_spec_examples(self):
        for n in ("scene_tree", "node_get", "node_props", "class_list", "catalog_search", "script_check"):
            self.assertEqual(M.effect_of(n), "read", n)
        for n in ("node_add", "node_set", "look_apply", "pbr_presets_apply"):
            self.assertEqual(M.effect_of(n), "undoable_change", n)
        for n in ("node_remove", "node_call", "project_export", "setting_set"):
            self.assertEqual(M.effect_of(n), "destructive", n)
        for n in ("screenshot", "panorama"):  # captures that write files are never read
            self.assertNotEqual(M.effect_of(n), "read", n)
        self.assertTrue(M.is_exec("node_call"))

    # --- annotations -----------------------------------------------------------------
    def test_annotations_follow_the_class(self):
        tools = self.listed({})
        self.assertEqual(len(tools), len(M.TOOLS))
        for name, t in tools.items():
            e = M.effect_of(name)
            self.assertEqual(t["annotations"], {"readOnlyHint": e == "read", "destructiveHint": e == "destructive"}, name)

    # --- read-only gate ----------------------------------------------------------------
    def test_read_only_lists_only_read_tools(self):
        tools = self.listed({"read_only": True})
        self.assertTrue(tools)
        self.assertEqual({M.effect_of(n) for n in tools}, {"read"})
        self.assertEqual(len(tools), sum(M.effect_of(n) == "read" for n in M.TOOLS))

    def test_read_only_refuses_changes_without_running_them(self):
        for name in ("node_set", "node_add", "node_remove", "node_call", "setting_set", "screenshot"):
            r = self.call(name, {"scene": "res://main.tscn", "node": ".", "property": "x", "value": "1"}, {"read_only": True})
            self.assertIn("error", r, name)
            self.assertIn("read-only", r["error"]["message"], name)
        self.assertEqual(self.calls, [])

    def test_read_only_refuses_write_arguments_of_read_tools(self):
        r = self.call("rig_check", {"model": "res://a.glb", "out": "report.json"}, {"read_only": True})
        self.assertIn("error", r)
        r = self.call("idea_generate", {"issue": True}, {"read_only": True})
        self.assertIn("error", r)
        self.assertEqual(self.calls, [])
        r = self.call("rig_check", {"model": "res://a.glb"}, {"read_only": True})
        self.assertNotIn("error", r)
        self.assertEqual(self.calls, ["rig_check"])

    # --- no-eval gate --------------------------------------------------------------------
    def test_no_eval_hides_and_refuses_outside_code(self):
        execs = sorted(n for n in M.TOOLS if M.is_exec(n))
        self.assertIn("node_call", execs)
        tools = self.listed({"no_eval": True})
        for n in execs:
            self.assertNotIn(n, tools)
            self.assertIn("no-eval", self.call(n, {}, {"no_eval": True})["error"]["message"])
        self.assertEqual(self.calls, [])
        self.assertIn("node_set", tools)  # ordinary changes stay
        self.assertNotIn("error", self.call("node_set", {"scene": "s", "node": ".", "property": "p", "value": "1"}, {"no_eval": True}))

    # --- default ----------------------------------------------------------------------
    def test_default_mode_runs_everything_as_before(self):
        for name in ("node_call", "node_remove", "rig_check"):
            self.assertNotIn("error", self.call(name, {"out": "x"}, {}))
        self.assertEqual(self.calls, ["node_call", "node_remove", "rig_check"])
        self.assertEqual(M.handle(".", rpc("tools/call", {"name": "nope"}), {})["error"]["code"], -32602)


if __name__ == "__main__":
    unittest.main()
