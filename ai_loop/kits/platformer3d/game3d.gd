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
## Visual finish (B-2409): the kit also builds its stage dressing
## by default -- decor3d.gd's silhouette ring / arch / floating
## rocks / lamps with real warm point lights, platform top caps
## with a wet-sheen lip, ambient light motes, a pickup burst
## (pickup_effect3d.gd) and the player's landing squash and dust --
## and unifies the published glow pair on both look paths, because
## the kit's re-evaluation tied plain Godot at 41 points with looks
## carried by the sky alone. The numbers live in
## presets/game/platformer3d.json (post_* / decor_* / fx_*).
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
const DecorScript := preload("res://platformer_kit3d/decor3d.gd")
const PickupEffectScript := preload("res://platformer_kit3d/pickup_effect3d.gd")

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

# Post values (B-2409), published as post_* in
# presets/game/platformer3d.json. The glow pair is unified onto
# whichever environment the look produced, on both paths; the fog
# range builds only the fallback environment (the fork path keeps
# UZULook's own aerial fog -- the kit does not fight it).
const POST_GLOW_THRESHOLD := 1.0
const POST_GLOW_BLOOM := 0.05
const POST_FOG_BEGIN := 15.0
const POST_FOG_END := 48.0
const FOG_COLOR := Color(0.85, 0.55, 0.35)
# The shadow side is lifted by a cool sky fill, never a second key
# light: blue shadow against the warm sun and lamps is the web
# IKEBEROTH signature the kit borrows as a colour-design check.
const FILL_COLOR := Color(0.65, 0.75, 1.0)
const FILL_ENERGY := 0.25
# Platform top caps (B-2409): a thin bright lip with a low
# roughness -- the wet-sheen read -- over the matte body.
const CAP_HEIGHT := 0.06
const CAP_OVERHANG := 0.12
const CAP_ROUGHNESS := 0.32
# The start platform is the stage floor: a full 24 m sheet of the
# step roughness speculars the low sun into a wash (measured in the
# B-2409 screenshots), so its cap stays matter -- the wet sheen
# reads on the steps, where the lamps and items are.
const CAP_ROUGHNESS_GROUND := 0.55
# Ambient light motes (B-2409), published as fx_motes.
const MOTES := 96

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
		_unify_post()
	else:
		_apply_fallback_environment()
		look_applied = "fallback"


func _unify_post() -> void:
	"""Keep the kit's published glow pair on the environment the
	look produced: only HDR-bright things bloom (the post habit the
	golden hour already follows), so the collectibles -- emission
	3.5 since B-2409 -- are the stage's bloom subjects."""
	for node in find_children("*", "WorldEnvironment", true, false):
		var world := node as WorldEnvironment
		if world != null and world.environment != null:
			world.environment.glow_enabled = true
			world.environment.glow_hdr_threshold = POST_GLOW_THRESHOLD
			world.environment.glow_bloom = POST_GLOW_BLOOM


func _apply_fallback_environment() -> void:
	"""Stock-Godot stand-in for the UZULook golden hour: a warm
	procedural sky and a low warm sun, built from plain resources so
	the kit game still reads as dusk, not as the default grey.
	Since B-2409 it also carries the kit's post work the fork path
	gets from the look itself: the unified glow pair, a warm haze
	fog that melts the backdrop decor into the sky colour (the
	air-perspective job; sized for this 30 m stage, not copied from
	any km-scale value), a gentle filmic adjustment, and a cool
	shadowless sky fill so the shadow side reads blue instead of
	crushing to black."""
	var sky_material := ProceduralSkyMaterial.new()
	sky_material.sky_top_color = Color(0.25, 0.38, 0.62)
	sky_material.sky_horizon_color = Color(0.98, 0.62, 0.35)
	sky_material.ground_bottom_color = Color(0.12, 0.12, 0.18)
	sky_material.ground_horizon_color = Color(0.98, 0.62, 0.35)
	var sky := Sky.new()
	sky.sky_material = sky_material
	var environment := Environment.new()
	environment.background_mode = Environment.BG_SKY
	environment.sky = sky
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	environment.adjustment_enabled = true
	environment.adjustment_contrast = 1.05
	environment.adjustment_saturation = 1.08
	environment.glow_enabled = true
	environment.glow_hdr_threshold = POST_GLOW_THRESHOLD
	environment.glow_bloom = POST_GLOW_BLOOM
	environment.fog_enabled = true
	environment.fog_mode = Environment.FOG_MODE_DEPTH
	environment.fog_light_color = FOG_COLOR
	environment.fog_light_energy = 1.0
	environment.fog_depth_begin = POST_FOG_BEGIN
	environment.fog_depth_end = POST_FOG_END
	var world := WorldEnvironment.new()
	world.environment = environment
	add_child(world)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-48.0, -35.0, 0.0)
	sun.light_color = Color(1.0, 0.85, 0.65)
	sun.light_energy = 1.1
	sun.shadow_enabled = true
	add_child(sun)
	var fill := DirectionalLight3D.new()
	fill.rotation_degrees = Vector3(-32.0, 58.0, 0.0)
	fill.light_color = FILL_COLOR
	fill.light_energy = FILL_ENERGY
	fill.shadow_enabled = false
	add_child(fill)


func _build(spec: Dictionary) -> void:
	var platforms: Array = spec.get("platforms", [])
	for i in range(platforms.size()):
		var p: Dictionary = platforms[i]
		var is_ground := i == int(spec.get("start_platform", 0))
		var color := GROUND_COLOR if is_ground else PLATFORM_COLOR
		_add_platform(p, color, is_ground)
	var decor := Node3D.new()
	decor.name = "Decor"
	decor.set_script(DecorScript)
	add_child(decor)
	decor.call("build", spec)
	_add_motes()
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


func _add_platform(p: Dictionary, color: Color, is_ground := false) -> void:
	var w := float(p["w"])
	var d := float(p["d"])
	var top := float(p["top"])
	var h := float(p.get("h", 0.6))
	var size := Vector3(w, h, d)
	var center := Vector3(float(p["x"]), top - h / 2.0, float(p["z"]))
	var body := StaticBody3D.new()
	body.position = center
	# Material by height (B-2409): higher steps read warmer and a
	# little glossier, so the climb has a material rhythm instead of
	# one flat colour on every box.
	var warmth := clampf(top / 3.0, 0.0, 1.0)
	var body_color := color.lerp(Color(0.62, 0.47, 0.33), warmth * 0.5)
	var mesh_instance := MeshInstance3D.new()
	var mesh := BoxMesh.new()
	mesh.size = size
	var mat := StandardMaterial3D.new()
	mat.albedo_color = body_color
	mat.roughness = clampf(0.95 - top * 0.07, 0.68, 0.95)
	mesh.material = mat
	mesh_instance.mesh = mesh
	body.add_child(mesh_instance)
	# Top cap (B-2409): a thin, slightly overhanging lip in a
	# brighter tone with a low roughness -- the wet-sheen read the
	# web IKEBEROTH ground has. Visual only; the physics box below
	# keeps the exact spec size, so the reachability gate and the
	# playtest see the same level as before.
	var cap := MeshInstance3D.new()
	var cap_mesh := BoxMesh.new()
	cap_mesh.size = Vector3(w + CAP_OVERHANG * 2.0, CAP_HEIGHT, d + CAP_OVERHANG * 2.0)
	var cap_mat := StandardMaterial3D.new()
	# The ground cap also stays close to the body colour: at stage
	# scale, the brightened lip washes the whole floor toward cream
	# and the dusk mood goes with it (B-2409 screenshots, round 2).
	cap_mat.albedo_color = body_color.lerp(Color(1.0, 0.9, 0.75), 0.12 if is_ground else 0.28)
	cap_mat.roughness = CAP_ROUGHNESS_GROUND if is_ground else CAP_ROUGHNESS
	cap_mesh.material = cap_mat
	cap.mesh = cap_mesh
	cap.position = Vector3(0.0, h / 2.0 + CAP_HEIGHT / 2.0 - 0.02, 0.0)
	body.add_child(cap)
	var shape := CollisionShape3D.new()
	var box := BoxShape3D.new()
	box.size = size
	shape.shape = box
	body.add_child(shape)
	add_child(body)


func _add_motes() -> void:
	"""Ambient light motes (B-2409): a dust of light drifting over
	the play field, so the air itself reads at dusk. Presentation
	only; the count is published as fx_motes."""
	var motes := GPUParticles3D.new()
	motes.amount = MOTES
	motes.lifetime = 6.0
	motes.preprocess = 6.0
	var process := ParticleProcessMaterial.new()
	process.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	process.emission_box_extents = Vector3(13.0, 3.5, 13.0)
	process.direction = Vector3(0.0, 1.0, 0.0)
	process.spread = 180.0
	process.initial_velocity_min = 0.05
	process.initial_velocity_max = 0.2
	process.gravity = Vector3(0.0, 0.06, 0.0)
	motes.process_material = process
	var dot := SphereMesh.new()
	dot.radius = 0.045
	dot.height = 0.09
	var dot_mat := StandardMaterial3D.new()
	dot_mat.albedo_color = Color(1.0, 0.9, 0.7)
	dot_mat.emission_enabled = true
	dot_mat.emission = Color(1.0, 0.85, 0.55)
	dot_mat.emission_energy_multiplier = 2.0
	dot.material = dot_mat
	motes.draw_pass_1 = dot
	motes.position = Vector3(0.0, 3.0, 0.0)
	motes.visibility_aabb = AABB(Vector3(-16.0, -5.0, -16.0), Vector3(32.0, 12.0, 32.0))
	add_child(motes)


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


func _on_collected(item: Node) -> void:
	if item != null:
		var fx := Node3D.new()
		fx.set_script(PickupEffectScript)
		fx.position = (item as Node3D).global_position
		add_child(fx)
	collected_count += 1
	_update_hud()
	if collected_count >= total and total > 0 and not cleared:
		cleared = true
		player_node.set("locked", true)
		clear_label.text = "クリア！ タイム: %.1f 秒\nR キーでリトライ" % elapsed
		clear_panel.visible = true
		clear_label.visible = true
