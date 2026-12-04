extends Node3D
## 3D platformer kit game root (B-2406): builds a level from the
## level spec (platformer_level_3d.json, format
## uzu-platformer-level-3d/1 -- the same file the 3D reachability
## gate B-2407 checks), spawns the kit player, camera rig and
## collectibles, counts pickups on a HUD, and judges the clear: when
## every collectible is taken it shows the clear time on a centred
## overlay and offers a retry.
##
## The look is applied by default (B-2406): the spec's "look" section
## names a UZULook atmosphere (kit default "golden_hour" -- the
## combination the 2026-12-04 3D experiment won its looks item with:
## one call decides sky, sun, shadows and post). UZULook is a fork
## class, so it is reached only through ClassDB, guarded by
## class_exists: on the U.ZU fork the full finish applies, on stock
## Godot the kit falls back to a small built-in golden-hour
## environment. No kit file names the fork class directly, so every
## part still parses on stock Godot; the dependency lives in this
## one guarded call site.
##
## UI layout (B-2408): the clear message is a full-rect dim panel
## plus a full-rect centred label (the B-2404 pattern), never an
## absolutely positioned panel -- the experiment game shipped a
## clear panel at (952, 564) sized 400x140 in a 1152x648 viewport,
## its time and retry text off-screen. The kit's ui_probe3d.gd
## measures the real control rects for verify's layout step.

const PlayerScript := preload("res://platformer_kit3d/player3d.gd")
const CollectibleScript := preload("res://platformer_kit3d/collectible3d.gd")
const CameraRigScript := preload("res://platformer_kit3d/camera_rig.gd")

# UZULook enum values, mirroring scene/3d/look_preset_3d.h (the
# order is pinned by the kit tests against that header).
const LOOK_QUALITY_IDS := {"high": 0, "standard": 1, "low": 2}
const LOOK_ATMOSPHERE_IDS := {"clear": 0, "humid": 1, "golden_hour": 2, "night": 3}

const DEFAULT_LOOK := {
	"name": "golden_hour",
	"quality": "standard",
	"atmosphere": "golden_hour",
	"clouds": true,
}

const GROUND_COLOR := Color(0.35, 0.5, 0.3)
const PLATFORM_COLOR := Color(0.55, 0.45, 0.35)
const PLAYER_COLOR := Color(0.2, 0.5, 0.95)
const EYE_COLOR := Color(0.05, 0.05, 0.08)

var total := 0
var collected_count := 0
var elapsed := 0.0
var cleared := false
var look_applied := ""
var hud_label: Label
var clear_panel: ColorRect
var clear_label: Label
var player_node: CharacterBody3D


func _ready() -> void:
	var spec := _load_spec()
	_apply_look(spec)
	_build(spec)


func _load_spec() -> Dictionary:
	var path := "res://platformer_level_3d.json"
	if FileAccess.file_exists(path):
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
		if typeof(parsed) == TYPE_DICTIONARY:
			return parsed
	return {
		"physics": {"move_speed": 6.0, "jump_velocity": 9.0, "gravity": 22.0},
		"platforms": [{"x": 0, "z": 0, "w": 24, "d": 24, "top": 0.0, "h": 1.0}],
		"collectibles": [{"x": 0, "y": 0.9, "z": 0}],
		"start_platform": 0,
		"start": {"x": 0, "z": 8},
	}


func _look_of(spec: Dictionary) -> Dictionary:
	var merged := DEFAULT_LOOK.duplicate()
	var over: Dictionary = spec.get("look", {})
	for key in over:
		merged[key] = over[key]
	return merged


func _apply_look(spec: Dictionary) -> void:
	var look := _look_of(spec)
	if ClassDB.class_exists("UZULook"):
		var quality := int(LOOK_QUALITY_IDS.get(str(look.get("quality", "standard")), 1))
		var atmosphere := int(LOOK_ATMOSPHERE_IDS.get(str(look.get("atmosphere", "golden_hour")), 2))
		var clouds := bool(look.get("clouds", true))
		var result: Variant = ClassDB.class_call_static(
			"UZULook", "apply_to_scene", self, quality, atmosphere, clouds)
		look_applied = "uzu_look:%s (%s)" % [str(look.get("name", "")), str(result)]
	else:
		_apply_fallback_environment()
		look_applied = "fallback"


func _apply_fallback_environment() -> void:
	"""Stock-Godot stand-in for the UZULook golden hour: a warm
	procedural sky and a low warm sun, built from plain resources so
	the kit game still reads as dusk, not as the default grey."""
	var sky_material := ProceduralSkyMaterial.new()
	sky_material.sky_top_color = Color(0.25, 0.38, 0.62)
	sky_material.sky_horizon_color = Color(0.98, 0.62, 0.35)
	sky_material.ground_bottom_color = Color(0.16, 0.12, 0.09)
	sky_material.ground_horizon_color = Color(0.98, 0.62, 0.35)
	var sky := Sky.new()
	sky.sky_material = sky_material
	var environment := Environment.new()
	environment.background_mode = Environment.BG_SKY
	environment.sky = sky
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	var world := WorldEnvironment.new()
	world.environment = environment
	add_child(world)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-48.0, -35.0, 0.0)
	sun.light_color = Color(1.0, 0.85, 0.65)
	sun.light_energy = 1.1
	sun.shadow_enabled = true
	add_child(sun)


func _build(spec: Dictionary) -> void:
	var platforms: Array = spec.get("platforms", [])
	for i in range(platforms.size()):
		var p: Dictionary = platforms[i]
		var color := GROUND_COLOR if i == int(spec.get("start_platform", 0)) else PLATFORM_COLOR
		_add_platform(p, color)
	var start := _start_position(spec, platforms)
	var player := CharacterBody3D.new()
	player.name = "Player"
	player.set_script(PlayerScript)
	player.position = start
	var pshape := CollisionShape3D.new()
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.4
	capsule.height = 1.7
	pshape.shape = capsule
	pshape.position = Vector3(0.0, 0.85, 0.0)
	player.add_child(pshape)
	player.add_child(_make_player_visual())
	add_child(player)
	player.set("spawn_point", start)
	player_node = player
	for c in spec.get("collectibles", []):
		var cd: Dictionary = c
		var item := Area3D.new()
		item.set_script(CollectibleScript)
		item.position = Vector3(float(cd["x"]), float(cd["y"]), float(cd["z"]))
		item.collected.connect(_on_collected)
		add_child(item)
		total += 1
	var rig := Node3D.new()
	rig.name = "CameraRig"
	rig.set_script(CameraRigScript)
	rig.target = player
	add_child(rig)
	var layer := CanvasLayer.new()
	add_child(layer)
	hud_label = Label.new()
	hud_label.name = "HudLabel"
	hud_label.position = Vector2(24, 16)
	hud_label.add_theme_font_size_override("font_size", 30)
	hud_label.add_theme_color_override("font_color", Color.WHITE)
	hud_label.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.85))
	hud_label.add_theme_constant_override("outline_size", 8)
	layer.add_child(hud_label)
	clear_panel = ColorRect.new()
	clear_panel.name = "ClearPanel"
	clear_panel.color = Color(0, 0, 0, 0.55)
	clear_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	clear_panel.visible = false
	layer.add_child(clear_panel)
	clear_label = Label.new()
	clear_label.name = "ClearLabel"
	clear_label.set_anchors_preset(Control.PRESET_FULL_RECT)
	clear_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	clear_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	clear_label.add_theme_font_size_override("font_size", 40)
	clear_label.add_theme_color_override("font_color", Color(1.0, 0.85, 0.3))
	clear_label.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.85))
	clear_label.add_theme_constant_override("outline_size", 10)
	clear_label.visible = false
	layer.add_child(clear_label)
	_update_hud()


func _start_position(spec: Dictionary, platforms: Array) -> Vector3:
	var start: Dictionary = spec.get("start", {})
	var idx := int(spec.get("start_platform", 0))
	var top := 0.0
	if idx >= 0 and idx < platforms.size():
		top = float(platforms[idx]["top"])
	return Vector3(float(start.get("x", 0.0)), top + 0.1, float(start.get("z", 8.0)))


func _add_platform(p: Dictionary, color: Color) -> void:
	var w := float(p["w"])
	var d := float(p["d"])
	var top := float(p["top"])
	var h := float(p.get("h", 0.6))
	var size := Vector3(w, h, d)
	var center := Vector3(float(p["x"]), top - h / 2.0, float(p["z"]))
	var body := StaticBody3D.new()
	body.position = center
	var mesh_instance := MeshInstance3D.new()
	var mesh := BoxMesh.new()
	mesh.size = size
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	mesh.material = mat
	mesh_instance.mesh = mesh
	body.add_child(mesh_instance)
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = size
	shape.shape = box
	body.add_child(shape)
	add_child(body)


func _make_player_visual() -> MeshInstance3D:
	var mesh_instance := MeshInstance3D.new()
	var mesh := CapsuleMesh.new()
	mesh.radius = 0.4
	mesh.height = 1.7
	var mat := StandardMaterial3D.new()
	mat.albedo_color = PLAYER_COLOR
	mesh.material = mat
	mesh_instance.mesh = mesh
	mesh_instance.position = Vector3(0.0, 0.85, 0.0)
	# Eyes on the facing side (+Z at rest yaw), so the move
	# direction reads on screen -- the detail the 3D evaluation
	# credited on both experiment entries.
	var eye_mat := StandardMaterial3D.new()
	eye_mat.albedo_color = EYE_COLOR
	for side in [-0.16, 0.16]:
		var eye := MeshInstance3D.new()
		var eye_mesh := SphereMesh.new()
		eye_mesh.radius = 0.07
		eye_mesh.height = 0.14
		eye_mesh.material = eye_mat
		eye.mesh = eye_mesh
		eye.position = Vector3(side, 0.4, 0.36)
		mesh_instance.add_child(eye)
	return mesh_instance


func _process(delta: float) -> void:
	if not cleared:
		elapsed += delta
		_update_hud()
	if cleared and Input.is_physical_key_pressed(KEY_R):
		get_tree().reload_current_scene()


func _update_hud() -> void:
	hud_label.text = "ひかり: %d / %d  time: %.1f" % [collected_count, total, elapsed]


func _on_collected(_item: Node) -> void:
	collected_count += 1
	_update_hud()
	if collected_count >= total and total > 0 and not cleared:
		cleared = true
		player_node.set("locked", true)
		clear_label.text = "クリア！ タイム: %.1f 秒\nR キーでリトライ" % elapsed
		clear_panel.visible = true
		clear_label.visible = true
