#!/usr/bin/env python3
"""Beat-by-beat captures of the showcase game (ルーメン・フェスト).

Runs a copy of the project with a small driver autoload and saves one
PNG per exhibit: the title picture, zone A (HD-2D), the look card,
zone B (anime look), the laser + cel explosion, zone C (film night),
the palette-dither memory lane, the finale fireworks and the clear
panel. The driver steers by calling the game's own functions and
teleports — this is a photo shoot, not a playthrough (the real flow
is verified by verify_playthrough.py).

Rendering is the repo's software path (Xvfb + lavapipe Vulkan, via
ai_loop/uzu.py); the run log lands next to the captures so SCRIPT
ERRORs are visible, not swallowed.

Usage: python3 capture_showcase.py <project-dir> <out-dir>
Exit code 0 when every capture was written.
"""

import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
import uzu  # noqa: E402

DRIVER = r'''
extends Node
## Capture driver for the showcase: installed as an autoload in a
## throwaway copy of the project. Walks the tour's beats by calling
## the game's own functions, saving one PNG per exhibit.

var _frame := 0
var _stage := 0
var _stage_frame := 0
var _out := ""
var _main: Node = null

func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var args := OS.get_cmdline_user_args()
	var i := args.find("--uzu-capture")
	if i >= 0 and i + 1 < args.size():
		_out = args[i + 1]

func _save(name: String) -> void:
	get_viewport().get_texture().get_image().save_png(_out + "/" + name)

func _press_interact() -> void:
	for pressed in [true, false]:
		var ev := InputEventAction.new()
		ev.action = "interact"
		ev.pressed = pressed
		Input.parse_input_event(ev)

func _it(id: String) -> Dictionary:
	for it in _main.interactables:
		if it.get("id") == id:
			return it
	return {}

func _teleport(x: float, z: float) -> void:
	var p: Vector3 = _main.player.global_position
	_main.player.global_position = Vector3(x, p.y, z)

func _process(_delta: float) -> void:
	if _out.is_empty():
		return
	_frame += 1
	_stage_frame += 1
	if _frame > 6000:
		get_tree().quit()
		return
	match _stage:
		0: # Title: let the picture breathe, then start.
			if _stage_frame >= 110:
				_save("title.png")
				_press_interact()
				_stage = 1
				_stage_frame = 0
		1: # Wait for the main scene to finish its phased build.
			var cs := get_tree().current_scene
			if cs != null and cs.name == "Main" and cs.get("_built"):
				_main = cs
				_teleport(5.6, 6.2)
				_stage = 2
				_stage_frame = 0
		2: # Zone A vista (gate, pond, lamps, dust).
			if _stage_frame >= 45:
				_save("zone_a.png")
				for id in ["wisp_1", "wisp_2", "wisp_3"]:
					_main._collect_wisp(_it(id))
				_main._use_shrine(_it("shrine_a"))
				_stage = 3
				_stage_frame = 0
		3: # The wafu look card.
			if _stage_frame >= 40:
				_save("look_card_a.png")
				_teleport(1.8, -6.2)
				_stage = 4
				_stage_frame = 0
		4: # Zone B vista (pedestal, target, statues).
			if _stage_frame >= 45:
				_save("zone_b.png")
				_main._fire_pedestal()
				_stage = 5
				_stage_frame = 0
		5: # Laser + cel explosion mid-burst.
			if _stage_frame >= 42:
				_save("zone_b_laser.png")
				_main.targets_down = 3 # The shoot skips the other two.
				_main._use_shrine(_it("shrine_b"))
				_teleport(0.0, -16.0)
				_stage = 6
				_stage_frame = 0
		6: # Night falls; light the lanterns, then shoot zone C.
			if _main.night_t >= 0.99 and _stage_frame >= 60:
				for id in ["lantern_1", "lantern_2", "lantern_3"]:
					_main._light_lantern(_it(id))
				_stage = 7
				_stage_frame = 0
		7:
			if _stage_frame >= 40:
				_save("zone_c.png")
				_teleport(10.6, -17.2)
				_stage = 8
				_stage_frame = 0
		8: # The memory lane: palette dither on.
			if _stage_frame >= 30:
				_save("memory_lane.png")
				_teleport(0.0, -22.8)
				_main._use_shrine(_it("shrine_c"))
				_stage = 9
				_stage_frame = 0
		9: # Finale: shoot just after the big shell (slow-mo beat).
			if _main.finale_t >= 5.7:
				_save("finale.png")
				_stage = 10
				_stage_frame = 0
		10:
			if _main.cleared and _stage_frame >= 30:
				_save("clear.png")
				get_tree().quit()
'''

SHOTS = ["title", "zone_a", "look_card_a", "zone_b", "zone_b_laser",
         "zone_c", "memory_lane", "finale", "clear"]


def _ensure_render_env():
    """On machines where lavapipe is not a system install, set
    UZU_LAVAPIPE_ICD to its ICD json: a virtual display is started
    here and Vulkan is pointed at that ICD, so uzu.render_command
    passes the environment through instead of demanding the system
    path. (On the dev VM the ICD lives in a workspace extraction of
    mesa-vulkan-drivers.)"""
    if not sys.platform.startswith("linux"):
        return
    icd = os.environ.get("UZU_LAVAPIPE_ICD")
    if not icd or os.environ.get("DISPLAY"):
        return
    subprocess.Popen(["Xvfb", ":99", "-screen", "0", "1152x648x24"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.environ["DISPLAY"] = ":99"
    os.environ["VK_ICD_FILENAMES"] = icd
    # The extracted ICD names its library by a relative path, so the
    # loader needs the extraction's lib dir on its search path.
    from pathlib import Path
    libdir = Path(icd).parents[3] / "lib" / "x86_64-linux-gnu"
    if libdir.is_dir():
        os.environ["LD_LIBRARY_PATH"] = str(libdir) + os.pathsep + os.environ.get("LD_LIBRARY_PATH", "")
    import time
    time.sleep(1.0)


def main():
    _ensure_render_env()
    project, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    work = tempfile.mkdtemp(prefix="uzu_capture_")
    try:
        game = os.path.join(work, "game")
        shutil.copytree(project, game, ignore=shutil.ignore_patterns(".godot"))
        addon = os.path.join(game, "addons", "uzu_capture")
        os.makedirs(addon, exist_ok=True)
        with open(os.path.join(addon, "driver.gd"), "w", encoding="utf-8") as f:
            f.write(DRIVER)
        cfg = os.path.join(game, "project.godot")
        with open(cfg, encoding="utf-8") as f:
            text = f.read()
        entry = 'UZUCapture="*res://addons/uzu_capture/driver.gd"\n'
        text = text.replace("\n[autoload]\n", "\n[autoload]\n\n" + entry, 1) if "\n[autoload]\n" in text else text + "\n[autoload]\n\n" + entry
        with open(cfg, "w", encoding="utf-8") as f:
            f.write(text)
        subprocess.run([uzu.find_godot(), "--headless", "--path", game, "--import"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
        stage = os.path.join(work, "stage")
        os.makedirs(stage)
        cmd = [uzu.find_godot(), "--path", game, "--fixed-fps", "60", "--resolution", "1152x648"]
        if os.environ.get("UZU_CAPTURE_COMPAT"):
            # Fast evidence path: no Vulkan ICD is exposed, so the engine
            # falls back to the Compatibility (OpenGL) renderer on llvmpipe.
            # Same route the hikari captures used; Forward+ needs a real GPU.
            if "DISPLAY" not in os.environ:
                subprocess.Popen(["Xvfb", ":99", "-screen", "0", "1152x648x24"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                os.environ["DISPLAY"] = ":99"
            cmd, env = cmd + uzu.driver(), dict(os.environ)
        else:
            cmd, env = uzu.render_command(cmd + uzu.driver(), "1152x648")
        cmd += ["--", "--uzu-capture", stage]
        with open(os.path.join(out_dir, "capture_run.log"), "w", encoding="utf-8") as log:
            subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=1200, env=env)
        ok = True
        for name in SHOTS:
            src = os.path.join(stage, name + ".png")
            dst = os.path.join(out_dir, name + ".png")
            if os.path.exists(src):
                shutil.copyfile(src, dst)
                print("wrote", dst)
            else:
                ok = False
                print("MISSING", dst)
        return 0 if ok else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
