extends SceneTree
## Standalone applier for the B-1904 Kuwahara prototype.
##
## Deliberately NOT a `look` command: the backlog gate says the
## filter stays out of the catalog until the RTX 4050 frame-cost
## measurement passes, and the catalog is generated from
## look_tool.gd's command branches. When the gate passes, this
## folds into look_tool.gd as a normal command.
##
## Usage (through the editor binary, headless):
##   godot --headless --path <project> --script kuwahara_tool.gd \
##       -- --scene res://main.tscn [--radius 4]
## Prints one line "UZU_RESULT {json}"; exits 0 on success.

func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var result := _run(args)
	print("UZU_RESULT " + JSON.stringify(result))
	quit(0 if result.get("ok", false) else 1)


func _option(args: PackedStringArray, name: String, default: String = "") -> String:
	var i := args.find("--" + name)
	return args[i + 1] if i >= 0 and i + 1 < args.size() else default


func _run(args: PackedStringArray) -> Dictionary:
	var scene_path := _option(args, "scene")
	if scene_path.is_empty():
		return {"ok": false, "error": "needs --scene res://main.tscn"}
	var packed := load(scene_path) as PackedScene
	if packed == null:
		return {"ok": false, "error": "could not load --scene '%s'" % scene_path}
	var root := packed.instantiate(PackedScene.GEN_EDIT_STATE_INSTANCE)
	var envs := root.find_children("*", "WorldEnvironment", true, false)
	if envs.is_empty():
		root.free()
		return {"ok": false, "error": "kuwahara needs a WorldEnvironment in the scene"}
	var env := envs[0] as WorldEnvironment
	if env.compositor == null:
		env.compositor = Compositor.new()
	var script_path: String = (get_script() as Resource).resource_path.get_base_dir() + "/kuwahara_effect.gd"
	var code := FileAccess.get_file_as_string(script_path)
	if code.is_empty():
		root.free()
		return {"ok": false, "error": "could not read kuwahara_effect.gd next to kuwahara_tool.gd"}
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://uzu"))
	var out_file := FileAccess.open("res://uzu/kuwahara_effect.gd", FileAccess.WRITE)
	if out_file == null:
		root.free()
		return {"ok": false, "error": "could not write res://uzu/kuwahara_effect.gd"}
	out_file.store_string(code)
	out_file.close()
	var effect_script := load("res://uzu/kuwahara_effect.gd") as GDScript
	var effect: CompositorEffect = effect_script.new()
	effect.set("radius", _option(args, "radius", "4").to_int())
	var effects := env.compositor.compositor_effects.duplicate()
	effects.append(effect)
	env.compositor.compositor_effects = effects
	var out_packed := PackedScene.new()
	var err := out_packed.pack(root)
	if err == OK:
		err = ResourceSaver.save(out_packed, scene_path)
	root.free()
	if err != OK:
		return {"ok": false, "error": "could not save '%s': %s" % [scene_path, error_string(err)]}
	return {"ok": true, "command": "kuwahara", "scene": scene_path,
		"radius": _option(args, "radius", "4").to_int(),
		"script": "res://uzu/kuwahara_effect.gd",
		"renderer_notes": "Forward+ only: CompositorEffect does not run in Compatibility (present but inert there)",
		"gate": "prototype (B-1904): RTX 4050 1080p frame-cost measurement pending; not in the catalog until the gate passes"}
