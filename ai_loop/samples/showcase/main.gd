extends Node3D
## ルーメン・フェスト (LUMEN FEST) — a U.ZU Engine feature showcase.
##
## Designed backwards from the engine's feature catalog, not from a
## world: a lantern-spirit crosses one generated valley whose rendering
## is rewritten at every pavilion. The tour, in order:
##
##   Title      UZUPicture (a living relief picture) + the UZUUI
##              "fantasy" world and its motion.
##   Zone A     HD-2D look (UZULook.apply_hd2d), narrowed tilt-shift,
##              god rays, UZUScatter flowers, wind-blown foliage,
##              shader water (UZULook.add_water), dust, add_lamp.
##   Gate A     UZULook.add_lighting_rig + a lens change; the look
##              card is a UZUUI panel in the "wafu" world.
##   Zone B     The retro-anime look by hand: the B-1901 cel shader on
##              the garden statues, stepped motion (12 fps movers,
##              wobble that only advances while you move), cel water
##              (UZUCelWater, B-2102), blob shadows instead of cast
##              shadows, and UZUVfx's laser recipe + the B-2105 cel
##              explosion for the targets.
##   Gate B     The look card is a UZUUI panel in the "fantasy" world.
##   Zone C     Night falls (the sun/environment lerp), the B-1603 +
##              B-1903 film finish fades in (grain, vignette, halation,
##              chromatic aberration, masked bloom + glow), fireflies,
##              festival lanterns, a bonfire. A side alcove switches
##              UZUPaletteDither on: the memory lane.
##   Finale     Custom UZUVfx firework recipes (data, not code),
##              UZUJuice slow motion, a telephoto lens, and the clear
##              panel in the "sf" world with a UZUUIJuice count-up.
##
## Every sound is synthesized by UZUSfx at the moment it plays — the
## project ships no audio files. Movement, the walk cycle and the
## footsteps follow the hikari quality-1 pattern (distance, not time).

const InputSetup := preload("res://input_setup.gd")
const FONT := preload("res://art/game_font.ttf")
const WORLD := "wafu" # The HUD's UZUUI world; cards and title differ.

const WORLD_X := 13.0
const WORLD_Z_MIN := -26.5
const WORLD_Z_MAX := 11.0
const GATE_A_Z := -2.0 # Player clamp line while shrine A is unlit.
const GATE_B_Z := -14.0 # Same, for shrine B.
const PLAYER_SPEED := 3.6
const GRAVITY := 18.0
const JUMP_SPEED := 6.6
const WALK_CYCLE_METERS := 1.15

const LAND_SEED := 77

static func land_spec() -> Dictionary:
	return {
		"size": 160.0, "cell": 2.0, "seed": LAND_SEED, "height": 1.4, "roughness": 0.3,
		"water": false, "snow_line": 2.0, "trees": 1.4, "rocks": 0.5, "grass": 6.0,
		"name": "Land", "position": [0, 0, -8],
	}

var land_map: Node3D
var player: Sprite3D
var shadow_anchor: Node3D # Stays on the ground while the player jumps.
var player_frames: Array[Texture2D] = []
var _walk_distance := 0.0
var _walk_frame := -1
var _walking := false
var _facing := 1
var _jump_offset := 0.0
var _vy := 0.0
var _grounded := true
var npc_sprites: Array = []
var camera: Camera3D
var sun: DirectionalLight3D
var env: Environment

var zone := 0 # 0 = zone A, 1 = zone B, 2 = zone C (by player z).
var wisps := 0
var targets_down := 0
var lanterns := 0
var shrine_a_lit := false
var shrine_b_lit := false
var cleared := false
var play_seconds := 0.0
var juice_events: Array = []
var sfx_events: Array = []
var _sfx_seed := 0

var obstacles: Array = [] # {pos: Vector2, r: float}
var interactables: Array = [] # {pos, kind, id, label, node, ...}
var nearest_interactable: Dictionary = {}
var dialogue_lines: Array = []
var dialogue_open := false

# Zone B movers.
var windmill_blades: Node3D
var _step_accum := 0.0
var _blade_step := 0
var mascot: MeshInstance3D
var mascot_base := Vector3.ZERO
var _hop_step := -1
var targets: Array = [] # {node, pos, alive, phase}
var cel_mats: Array[ShaderMaterial] = [] # Wobble advances only in motion.

# Zone C.
var day_state := {}
var night_state := {
	"sun_rot": Vector3(-29, -65, 0), "sun_color": Color(0.55, 0.65, 0.95), "sun_energy": 0.35,
	"bg": Color(0.07, 0.09, 0.2), "amb": Color(0.3, 0.34, 0.48), "amb_e": 0.5, "glow_i": 0.9,
}
var night_t := 0.0
var night_started := false
var film_mat: ShaderMaterial
var dither_fx: UZUPaletteDither
var in_memory_lane := false
var bonfire_light: OmniLight3D
var _flicker_phase := 0.0

# Finale.
var finale_active := false
var finale_t := 0.0
var finale_fired: Array = []
const FINALE_EVENTS: Array = [
	[0.5, Vector3(-4.5, 9.5, -21.0), Color(1.0, 0.45, 0.35)],
	[1.6, Vector3(4.0, 10.5, -22.5), Color(0.45, 0.75, 1.0)],
	[2.7, Vector3(0.0, 11.0, -19.5), Color(1.0, 0.85, 0.4)],
	[3.8, Vector3(-6.0, 10.0, -23.0), Color(0.6, 1.0, 0.6)],
	[5.2, Vector3(0.0, 12.0, -21.0), Color(1.0, 0.95, 0.75)],
	[6.6, Vector3(2.5, 10.0, -20.0), Color(1.0, 0.6, 0.9)],
]

# UI.
var ui_root: Control
var hud_panel: PanelContainer
var hud_objective: Label
var hud_num: Label
var hud_num_value := 0
var look_value: Label
var help_label: Label
var prompt_chip: PanelContainer
var prompt_value: Label
var dialogue_panel: Control
var dialogue_name: Label
var dialogue_text: Label
var card_root: Control
var current_card: Control
var current_card_world := ""
var card_close_at := -1.0
var clear_panel: PanelContainer
var clear_time_label: Label

var _built := false
var _loading_layer: CanvasLayer
var _loading_text: Label

func _ready() -> void:
	add_to_group("uzu_state")
	InputSetup.setup()
	_build_loading()
	await get_tree().process_frame
	await _build_phased()
	_built = true
	_loading_layer.queue_free()
	UZUTelemetry.checkpoint("start")
	_set_objective("ひかり玉を集めよう")

func _build_loading() -> void:
	_loading_layer = CanvasLayer.new()
	_loading_layer.name = "Loading"
	add_child(_loading_layer)
	_loading_text = Label.new()
	_loading_text.add_theme_font_override("font", FONT)
	_loading_text.add_theme_font_size_override("font_size", 26)
	_loading_text.add_theme_color_override("font_color", Color(0.98, 0.94, 0.85))
	_loading_text.add_theme_color_override("font_shadow_color", Color(0.05, 0.04, 0.03, 0.9))
	_loading_text.add_theme_constant_override("shadow_offset_x", 2)
	_loading_text.add_theme_constant_override("shadow_offset_y", 2)
	_loading_text.set_anchors_preset(Control.PRESET_CENTER)
	_loading_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_loading_text.offset_left = -280
	_loading_text.offset_top = -20
	_loading_text.offset_right = 280
	_loading_text.offset_bottom = 24
	_loading_text.text = "読み込み中…"
	_loading_layer.add_child(_loading_text)

## The build runs in steps over frames behind the progress note (the
## hikari pattern): generation is a few hundred ms, and one synchronous
## block would read as a freeze on the title-to-game cut.
func _build_phased() -> void:
	_loading_text.text = "読み込み中… 谷を生成しています"
	await get_tree().process_frame
	_build_land_and_look()
	_loading_text.text = "読み込み中… 夕日の庭を仕上げています"
	await get_tree().process_frame
	_build_zone_a()
	_build_cast()
	_loading_text.text = "読み込み中… アニメの庭と夜祭を仕上げています"
	await get_tree().process_frame
	_build_zone_b()
	_build_zone_c()
	_build_ui()
	_capture_day_state()

func uzu_state() -> Dictionary:
	var p: Array = []
	if player:
		p = [snappedf(player.global_position.x, 0.01), snappedf(player.global_position.z, 0.01)]
	return {"zone": zone, "wisps": wisps, "targets": targets_down, "lanterns": lanterns, "cleared": cleared, "player": p}

# ---------------------------------------------------------------- world

func _ground_height(x: float, z: float) -> float:
	if land_map:
		var g := UZUWorldGen.height_at(land_map, x, z)
		if not is_nan(g):
			return g
	return 0.0

func _mat(color: Color) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	return m

func _box(name: String, pos: Vector3, size: Vector3, color: Color, obstacle_r := 0.0) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.name = name
	var mesh := BoxMesh.new()
	mesh.size = size
	mi.mesh = mesh
	mi.set_surface_override_material(0, _mat(color))
	mi.position = pos
	add_child(mi)
	if obstacle_r > 0.0:
		obstacles.append({"pos": Vector2(pos.x, pos.z), "r": obstacle_r})
	return mi

func _sprite(texture_path: String, pos: Vector3) -> Sprite3D:
	var s := Sprite3D.new()
	s.texture = load(texture_path)
	s.pixel_size = 0.06
	s.position = pos
	add_child(s)
	return s

func _build_land_and_look() -> void:
	var rl := UZUWorldGen.generate_nature(self, land_spec())
	land_map = get_node(NodePath(String(rl["node"]))) as Node3D
	# Clearings: the promenade strip, the zone A pond, the festival
	# plaza. Local coords = world coords - land position (0, 0, -8).
	_trim_scatter_rect(land_map, Rect2(-2.3, -19.0, 4.6, 38.0))
	_trim_scatter_disc(land_map, Vector2(8.8, 11.6), 4.4)
	_trim_scatter_disc(land_map, Vector2(0.0, -11.0), 7.5)
	_derive_tree_obstacles()
	# The HD-2D look goes on before the props: god rays read the sun it
	# configures, and the tilt-shift tuning walks its compositor.
	var report := UZULook.apply_hd2d(self, UZULook.ATMOSPHERE_GOLDEN_HOUR, false)
	print("UZU_SHOWCASE look report: ", JSON.stringify(report))
	_tune_tilt_shift()
	_find_sun_and_env()
	_setup_palette_dither()

## Removes a nature map's scattered instances inside rect (holder-local
## XZ), by compacting the multimesh buffers (the hikari pattern).
static func _trim_scatter_rect(holder: Node3D, rect: Rect2) -> void:
	for child in holder.get_children():
		var mmi := child as MultiMeshInstance3D
		if mmi == null or mmi.multimesh == null:
			continue
		var mm := mmi.multimesh
		var kept: Array[Transform3D] = []
		for i in mm.instance_count:
			var t := mm.get_instance_transform(i)
			if not rect.has_point(Vector2(t.origin.x, t.origin.z)):
				kept.append(t)
		if kept.size() == mm.instance_count:
			continue
		for i in kept.size():
			mm.set_instance_transform(i, kept[i])
		mm.instance_count = kept.size()

static func _trim_scatter_disc(holder: Node3D, centre: Vector2, radius: float) -> void:
	for child in holder.get_children():
		var mmi := child as MultiMeshInstance3D
		if mmi == null or mmi.multimesh == null:
			continue
		var mm := mmi.multimesh
		var kept: Array[Transform3D] = []
		for i in mm.instance_count:
			var t := mm.get_instance_transform(i)
			if Vector2(t.origin.x, t.origin.z).distance_to(centre) > radius:
				kept.append(t)
		if kept.size() == mm.instance_count:
			continue
		for i in kept.size():
			mm.set_instance_transform(i, kept[i])
		mm.instance_count = kept.size()

func _derive_tree_obstacles() -> void:
	var trees := land_map.get_node_or_null(NodePath("Trees")) as MultiMeshInstance3D
	if trees == null or trees.multimesh == null:
		return
	var off := land_map.position
	for i in trees.multimesh.instance_count:
		var o := trees.multimesh.get_instance_transform(i).origin + off
		if absf(o.x) <= WORLD_X + 1.0 and o.z >= WORLD_Z_MIN - 1.0 and o.z <= WORLD_Z_MAX + 1.0:
			obstacles.append({"pos": Vector2(o.x, o.z), "r": 0.35})

## The tilt-shift profile narrowed by the hikari quality-1 pass: the
## HD-2D preset's own band leaves only ~22% of the rows sharp.
const TILT_CENTER := 0.55
const TILT_WIDTH := 0.20
const TILT_TRANSITION := 0.12
const TILT_MAX_BLUR := 7.0

func _tune_tilt_shift() -> void:
	for n in find_children("*", "WorldEnvironment", true, false):
		var we := n as WorldEnvironment
		if we == null or we.compositor == null:
			continue
		for fx in we.compositor.compositor_effects:
			var ts := fx as UZUTiltShift
			if ts:
				ts.focus_center = TILT_CENTER
				ts.focus_width = TILT_WIDTH
				ts.transition = TILT_TRANSITION
				ts.max_blur = TILT_MAX_BLUR

func _find_sun_and_env() -> void:
	var stack: Array = [self]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is DirectionalLight3D and sun == null and n.shadow_enabled:
			sun = n
		for c in n.get_children():
			stack.append(c)
	env = get_world_3d().environment
	if env == null:
		var we := get_node_or_null("WorldEnvironment") as WorldEnvironment
		if we:
			env = we.environment

## The palette dither rides the same compositor as the tilt-shift,
## disabled until the player steps into the memory lane (zone C).
func _setup_palette_dither() -> void:
	for n in find_children("*", "WorldEnvironment", true, false):
		var we := n as WorldEnvironment
		if we == null or we.compositor == null:
			continue
		dither_fx = UZUPaletteDither.new()
		dither_fx.levels = 5
		dither_fx.dither_strength = 0.85
		dither_fx.dither_scale = 2
		dither_fx.enabled = false
		we.compositor.compositor_effects.append(dither_fx)
		return

func _capture_day_state() -> void:
	if sun:
		day_state["sun_rot"] = sun.rotation_degrees
		day_state["sun_color"] = sun.light_color
		day_state["sun_energy"] = sun.light_energy
	if env:
		day_state["bg"] = env.background_color
		day_state["amb"] = env.ambient_light_color
		day_state["amb_e"] = env.ambient_light_energy
		day_state["glow_i"] = env.glow_intensity

# ---------------------------------------------------------------- zone A

func _build_zone_a() -> void:
	# The entrance gate: two pillars and a beam on the promenade, with
	# the engine's god-ray shaft falling through it along the sun.
	var gy := _ground_height(0.0, 5.5)
	_box("GatePillarL", Vector3(-1.7, gy + 1.5, 5.5), Vector3(0.4, 3.0, 0.4), Color(0.45, 0.25, 0.2), 0.45)
	_box("GatePillarR", Vector3(1.7, gy + 1.5, 5.5), Vector3(0.4, 3.0, 0.4), Color(0.45, 0.25, 0.2), 0.45)
	_box("GateBeam", Vector3(0, gy + 3.1, 5.5), Vector3(4.2, 0.35, 0.5), Color(0.5, 0.28, 0.22))
	var rays := UZULook.add_god_rays(self, Vector3(0, gy + 0.2, 5.5), 3.0, 8.0)
	if rays:
		rays.name = "GateGodRays"

	# Two kit lamps on the start plaza (UZULook.add_lamp builds the
	# post, the bulb and the configured omni in one call).
	UZULook.add_lamp(self, Vector3(-3.4, _ground_height(-3.4, 6.8), 6.8))
	UZULook.add_lamp(self, Vector3(3.4, _ground_height(3.4, 6.8), 6.8))

	# Air full of dust motes over the whole garden.
	var dust := UZULook.create_particles(UZULook.PARTICLES_DUST, Vector3(16, 2.5, 12))
	dust.position = Vector3(0, _ground_height(0, 4.0) + 1.2, 4.0)
	add_child(dust)

	# The shader pond: depth-tinted water with shore foam and
	# refraction, seated in a ring of stones so its edge always meets
	# scenery. The water level is the sampled terrain minimum + a few
	# cm, so the disc reads as a pond, not a floating sheet.
	var pond_c := Vector2(8.8, 3.6)
	var min_y := 1.0e9
	for dx in range(-3, 4):
		for dz in range(-2, 3):
			min_y = minf(min_y, _ground_height(pond_c.x + dx * 0.9, pond_c.y + dz * 0.9))
	var water := UZULook.add_water(self, Vector3(pond_c.x, min_y + 0.06, pond_c.y), Vector2(6.4, 5.0), {
		"shallow_color": Color(0.45, 0.8, 0.85), "deep_color": Color(0.08, 0.3, 0.45),
		"foam_width": 0.35, "wave_strength": 0.6, "reflection": 0.6,
	})
	water.name = "PondA"
	for k in 8:
		var a := TAU * float(k) / 8.0
		var sx := pond_c.x + cos(a) * 3.5
		var sz := pond_c.y + sin(a) * 2.8
		_box("PondStone%d" % k, Vector3(sx, _ground_height(sx, sz) + 0.18, sz), Vector3(0.55, 0.36, 0.55), Color(0.5, 0.5, 0.52))
	obstacles.append({"pos": pond_c, "r": 3.6})

	# Scattered flowers and pebbles over the terrain (UZUScatter lays
	# them on the surface mesh as one MultiMesh each).
	var terrain := land_map.get_node_or_null(NodePath("Terrain")) as MeshInstance3D
	if terrain:
		var flower := SphereMesh.new()
		flower.radius = 0.09
		flower.height = 0.18
		flower.radial_segments = 6
		flower.rings = 3
		flower.material = _mat(Color(0.95, 0.6, 0.75))
		UZUScatter.scatter(self, terrain, flower, {"density": 0.06, "seed": 5, "max_count": 500, "scale_min": 0.7, "scale_max": 1.4}, "Flowers")
		var pebble := SphereMesh.new()
		pebble.radius = 0.16
		pebble.height = 0.2
		pebble.radial_segments = 6
		pebble.rings = 3
		pebble.material = _mat(Color(0.55, 0.53, 0.5))
		UZUScatter.scatter(self, terrain, pebble, {"density": 0.02, "seed": 9, "max_count": 200}, "Pebbles")

	# Wind-blown grass tufts along the promenade: two crossed quads in
	# the engine's wind foliage material.
	var wind_mat := UZULook.create_wind_foliage_material(0.16, 1.4)
	wind_mat.set_shader_parameter("sway_height", 0.7)
	for spot in [[-2.7, 4.2], [2.7, 2.6], [-2.7, 0.6], [2.7, -0.9], [-2.7, -1.6], [2.7, 6.4]]:
		_tuft(Vector3(spot[0], _ground_height(spot[0], spot[1]), spot[1]), wind_mat)

	# The wisps: shard sprites with a glow and rising embers. Walking
	# into one collects it (see _update_wisps).
	_wisp("wisp_1", Vector3(-4.6, _ground_height(-4.6, 3.2) + 0.55, 3.2))
	_wisp("wisp_2", Vector3(5.4, _ground_height(5.4, 1.2) + 0.55, 1.2))
	_wisp("wisp_3", Vector3(-3.2, _ground_height(-3.2, -1.0) + 0.55, -1.0))

	# Shrine A, beside the gate line. Its crystal lights when the
	# shrine is lit; the omni stays dark until then.
	_shrine("shrine_a", Vector3(0, _ground_height(0, -1.0), -1.0), "祠： 夕日の灯", Color(1.0, 0.8, 0.45))

func _tuft(pos: Vector3, wind_mat: ShaderMaterial) -> void:
	var holder := Node3D.new()
	holder.position = pos
	add_child(holder)
	for rot in [0.0, PI / 2.0]:
		var q := MeshInstance3D.new()
		var quad := QuadMesh.new()
		quad.size = Vector2(0.9, 0.7)
		q.mesh = quad
		q.material_override = wind_mat
		q.position = Vector3(0, 0.35, 0)
		q.rotation.y = rot
		holder.add_child(q)

func _wisp(id: String, pos: Vector3) -> void:
	var s := _sprite("res://art/shard.png", pos)
	s.name = id
	s.pixel_size = 0.05
	var glow := OmniLight3D.new()
	glow.light_color = Color(0.55, 0.9, 1.0)
	glow.light_energy = 0.9
	glow.omni_range = 2.6
	glow.position = pos
	add_child(glow)
	var embers := UZULook.create_particles(UZULook.PARTICLES_EMBERS, Vector3(0.6, 0.9, 0.6))
	embers.position = pos
	add_child(embers)
	interactables.append({"pos": pos, "kind": "wisp", "id": id, "label": "", "node": s, "glow": glow, "sparkles": embers})

## A pavilion shrine: two posts, a beam, a crystal and a dark omni.
## Returns nothing; the crystal + light are found again by name when
## the shrine lights (see _light_shrine).
func _shrine(id: String, pos: Vector3, label: String, crystal_color: Color) -> void:
	_box(id + "PostL", pos + Vector3(-0.8, 0.75, 0), Vector3(0.24, 1.5, 0.24), Color(0.4, 0.24, 0.18), 0.3)
	_box(id + "PostR", pos + Vector3(0.8, 0.75, 0), Vector3(0.24, 1.5, 0.24), Color(0.4, 0.24, 0.18), 0.3)
	_box(id + "Beam", pos + Vector3(0, 1.6, 0), Vector3(2.1, 0.22, 0.3), Color(0.45, 0.26, 0.2))
	var crystal := MeshInstance3D.new()
	crystal.name = id + "Crystal"
	var cm := SphereMesh.new()
	cm.radius = 0.3
	cm.height = 0.6
	cm.radial_segments = 4
	cm.rings = 2
	crystal.mesh = cm
	var cmat := StandardMaterial3D.new()
	cmat.albedo_color = crystal_color * 0.35
	cmat.emission_enabled = true
	cmat.emission = crystal_color
	cmat.emission_energy_multiplier = 0.15
	crystal.set_surface_override_material(0, cmat)
	crystal.position = pos + Vector3(0, 1.05, 0)
	add_child(crystal)
	var omni := OmniLight3D.new()
	omni.name = id + "Light"
	omni.light_color = crystal_color
	omni.light_energy = 0.0
	omni.omni_range = 6.0
	omni.position = pos + Vector3(0, 1.2, 0)
	add_child(omni)
	interactables.append({"pos": pos + Vector3(0, 0.6, 0), "kind": "shrine", "id": id, "label": label, "node": crystal})

func _set_shrine_lit(id: String, color: Color) -> void:
	var crystal := get_node_or_null(NodePath(id + "Crystal")) as MeshInstance3D
	if crystal:
		var cmat := crystal.get_surface_override_material(0) as StandardMaterial3D
		if cmat:
			cmat.albedo_color = color
			cmat.emission_energy_multiplier = 2.2
	var omni := get_node_or_null(NodePath(id + "Light")) as OmniLight3D
	if omni:
		omni.light_energy = 2.4

# ---------------------------------------------------------------- cast

func _build_cast() -> void:
	var flat_normal: Texture2D = load("res://art/flat_normal.png")
	shadow_anchor = Node3D.new()
	shadow_anchor.name = "PlayerShadow"
	add_child(shadow_anchor)
	player = _sprite("res://art/hero.png", Vector3(0, _ground_height(0, 8.6) + 0.72, 8.6))
	player.name = "Player"
	player.add_to_group("uzu_player")
	UZULook.configure_lit_sprite(player, flat_normal, 1.5)
	shadow_anchor.global_position = Vector3(player.global_position.x, _ground_height(player.global_position.x, player.global_position.z), player.global_position.z)
	UZULook.add_blob_shadow(shadow_anchor, 0.5)
	player_frames = [
		load("res://art/hero.png"),
		load("res://art/hero_walk_a.png"),
		load("res://art/hero.png"),
		load("res://art/hero_walk_b.png"),
	]
	_npc("npc_red", Vector3(2.0, _ground_height(2.0, 7.4) + 0.72, 7.4), "案内人ミコ", [
		"ようこそ、ルーメン・フェストへ。ここはエンジンの「見せ方」を歩いて巡る万博だよ。",
		"まず夕日の庭で、ひかり玉を3つ集めて。集めた数だけ、祠に灯がともる資格が得られる。",
		"祠が灯るたび世界の見え方は書き換わる。アニメの庭、フィルムの夜祭…最後は花火だ。行ってらっしゃい。",
	])
	camera = Camera3D.new()
	camera.name = "Camera3D"
	add_child(camera)
	UZULook.configure_camera(camera, UZULook.LENS_WIDE)
	camera.global_position = player.global_position + Vector3(0, 7.2, 9.2)
	camera.look_at(player.global_position + Vector3(0, 0.9, 0), Vector3.UP)

func _npc(texture_name: String, pos: Vector3, npc_name: String, lines: Array) -> void:
	var s := _sprite("res://art/" + texture_name + ".png", pos)
	s.name = "NPC_" + npc_name
	npc_sprites.append({"sprite": s, "phase": float(npc_sprites.size()) * 2.1})
	obstacles.append({"pos": Vector2(pos.x, pos.z), "r": 0.5})
	interactables.append({"pos": pos, "kind": "npc", "id": npc_name, "label": "話す", "node": s, "lines": lines, "npc_name": npc_name})

# ---------------------------------------------------------------- zone B
#
# The retro-anime look, assembled at runtime from the same pieces the
# B-1901 look tool bakes into a scene: the cel toon shader (copied
# verbatim from ai_loop/look_tool.gd's TOON_SHADER), blob shadows
# instead of computed shadows on cel objects, and stepped motion.

const TOON_SHADER := """
shader_type spatial;
render_mode specular_disabled;
uniform vec3 base_color : source_color = vec3(1.0, 1.0, 1.0);
uniform vec3 shadow_tint : source_color = vec3(0.55, 0.58, 0.75);
uniform vec3 highlight_tint : source_color = vec3(1.15, 1.12, 1.05);
uniform float shadow_threshold : hint_range(0.0, 1.0) = 0.35;
uniform float highlight_threshold : hint_range(0.0, 1.0) = 0.75;
uniform float outline_width : hint_range(0.0, 1.0) = 0.55;
uniform vec3 outline_color : source_color = vec3(0.08, 0.07, 0.1);
uniform float wobble_amount : hint_range(0.0, 1.0) = 0.0;
uniform float wobble_phase = 0.0;

varying float rim_factor;
varying vec3 world_vertex;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

void vertex() {
	world_vertex = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	ALBEDO = base_color;
	ROUGHNESS = 1.0;
	float rim = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
	rim_factor = rim;
	if (rim > 1.0 - outline_width * 0.45) {
		ALBEDO = outline_color;
	}
}

void light() {
	float level = clamp(dot(NORMAL, LIGHT), -1.0, 1.0) * ATTENUATION;
	if (wobble_amount > 0.0) {
		level += (hash12(floor(world_vertex.xz * 14.0)
				+ floor(world_vertex.yy * 14.0)
				+ wobble_phase) - 0.5) * wobble_amount * 0.35;
	}
	vec3 tint = vec3(1.0);
	float intensity = 0.85;
	if (level < shadow_threshold) {
		tint = shadow_tint;
		intensity = 0.55;
	} else if (level > highlight_threshold) {
		tint = highlight_tint;
		intensity = 1.0;
	}
	DIFFUSE_LIGHT += ALBEDO * tint * LIGHT_COLOR * intensity;
	SPECULAR_LIGHT += vec3(0.0);
}
"""

func _toon_material(base: Color, shadow: Color, highlight: Color) -> ShaderMaterial:
	var shader := Shader.new()
	shader.code = TOON_SHADER
	var mat := ShaderMaterial.new()
	mat.shader = shader
	mat.set_shader_parameter("base_color", base)
	mat.set_shader_parameter("shadow_tint", shadow)
	mat.set_shader_parameter("highlight_tint", highlight)
	mat.set_shader_parameter("wobble_amount", 0.6)
	cel_mats.append(mat)
	return mat

func _cel_box(name: String, pos: Vector3, size: Vector3, mat: ShaderMaterial, obstacle_r := 0.0) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.name = name
	var mesh := BoxMesh.new()
	mesh.size = size
	mi.mesh = mesh
	mi.material_override = mat
	mi.position = pos
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)
	UZULook.add_blob_shadow(mi, size.x * 0.62)
	if obstacle_r > 0.0:
		obstacles.append({"pos": Vector2(pos.x, pos.z), "r": obstacle_r})
	return mi

func _build_zone_b() -> void:
	# Three cel statues guard the garden.
	_cel_box("StatueRed", Vector3(-4.5, _ground_height(-4.5, -5.5) + 0.9, -5.5), Vector3(1.1, 1.8, 1.1),
		_toon_material(Color(0.85, 0.35, 0.3), Color(0.5, 0.3, 0.45), Color(1.1, 0.9, 0.8)), 0.85)
	_cel_box("StatueTeal", Vector3(4.8, _ground_height(4.8, -6.0) + 0.9, -6.0), Vector3(1.1, 1.8, 1.1),
		_toon_material(Color(0.25, 0.65, 0.7), Color(0.3, 0.4, 0.6), Color(0.9, 1.1, 1.05)), 0.85)
	_cel_box("StatueGold", Vector3(0.5, _ground_height(0.5, -11.5) + 0.9, -11.5), Vector3(1.1, 1.8, 1.1),
		_toon_material(Color(0.9, 0.7, 0.25), Color(0.55, 0.4, 0.3), Color(1.15, 1.1, 0.9)), 0.85)

	# The cel pond: flat two-tone water with scrolling foam (B-2102).
	var cel_pond := UZUCelWater.new()
	cel_pond.name = "PondB"
	cel_pond.size = Vector2(5.6, 4.4)
	cel_pond.position = Vector3(-7.6, _ground_height(-7.6, -8.0) + 0.04, -8.0)
	add_child(cel_pond)
	obstacles.append({"pos": Vector2(-7.6, -8.0), "r": 3.1})

	# The windmill: a pole and a four-blade cross whose rotation is
	# quantised to 12 fps in _process (stepped motion, B-1902).
	var mill_base := Vector3(6.5, _ground_height(6.5, -11.0), -11.0)
	var pole := _cel_box("WindmillPole", mill_base + Vector3(0, 1.6, 0), Vector3(0.35, 3.2, 0.35),
		_toon_material(Color(0.6, 0.45, 0.3), Color(0.4, 0.32, 0.35), Color(1.05, 0.98, 0.9)), 0.4)
	pole.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	windmill_blades = Node3D.new()
	windmill_blades.name = "WindmillBlades"
	windmill_blades.position = mill_base + Vector3(0, 3.1, 0.45)
	add_child(windmill_blades)
	var blade_mat := _toon_material(Color(0.95, 0.9, 0.8), Color(0.55, 0.55, 0.65), Color(1.12, 1.1, 1.05))
	for k in 4:
		var blade := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.34, 1.5, 0.06)
		blade.mesh = bm
		blade.material_override = blade_mat
		blade.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var pivot := Node3D.new()
		pivot.rotation.z = TAU * float(k) / 4.0
		blade.position = Vector3(0, 0.85, 0)
		pivot.add_child(blade)
		windmill_blades.add_child(pivot)

	# The mascot: a cel cube that hops in 8 fps steps.
	mascot_base = Vector3(-3.5, _ground_height(-3.5, -10.5) + 0.35, -10.5)
	mascot = _cel_box("Mascot", mascot_base, Vector3(0.7, 0.7, 0.7),
		_toon_material(Color(0.95, 0.55, 0.65), Color(0.55, 0.35, 0.5), Color(1.12, 1.0, 1.0)), 0.55)

	# The firing pedestal and the three floating targets.
	var ped_pos := Vector3(0, _ground_height(0, -7.5), -7.5)
	_box("Pedestal", ped_pos + Vector3(0, 0.5, 0), Vector3(0.7, 1.0, 0.7), Color(0.45, 0.45, 0.5), 0.55)
	var crystal := MeshInstance3D.new()
	crystal.name = "PedestalCrystal"
	var cm := SphereMesh.new()
	cm.radius = 0.22
	cm.height = 0.44
	cm.radial_segments = 4
	cm.rings = 2
	crystal.mesh = cm
	var cmat := StandardMaterial3D.new()
	cmat.albedo_color = Color(0.5, 0.85, 1.0)
	cmat.emission_enabled = true
	cmat.emission = Color(0.45, 0.85, 1.0)
	cmat.emission_energy_multiplier = 1.6
	crystal.set_surface_override_material(0, cmat)
	crystal.position = ped_pos + Vector3(0, 1.25, 0)
	add_child(crystal)
	interactables.append({"pos": ped_pos, "kind": "pedestal", "id": "pedestal", "label": "光線を放つ", "node": crystal})

	_target("target_1", Vector3(-3.0, _ground_height(-3.0, -6.5) + 2.3, -6.5), Color(1.0, 0.5, 0.45))
	_target("target_2", Vector3(2.5, _ground_height(2.5, -9.2) + 2.7, -9.2), Color(0.5, 0.9, 1.0))
	_target("target_3", Vector3(6.0, _ground_height(6.0, -5.0) + 2.1, -5.0), Color(1.0, 0.85, 0.4))

	_shrine("shrine_b", Vector3(0, _ground_height(0, -13.2), -13.2), "祠： アニメの灯", Color(0.55, 0.9, 1.0))

func _target(id: String, pos: Vector3, color: Color) -> void:
	var mi := MeshInstance3D.new()
	mi.name = id
	var sm := SphereMesh.new()
	sm.radius = 0.42
	sm.height = 0.84
	sm.radial_segments = 12
	sm.rings = 6
	mi.mesh = sm
	var mat := StandardMaterial3D.new()
	mat.albedo_color = color
	mat.emission_enabled = true
	mat.emission = color
	mat.emission_energy_multiplier = 0.7
	mi.set_surface_override_material(0, mat)
	mi.position = pos
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)
	targets.append({"node": mi, "pos": pos, "alive": true, "phase": float(targets.size()) * 1.7})

# ---------------------------------------------------------------- zone C

## The B-1603 film finish + B-1903 extensions, as the look tool
## installs them: an Environment glow plus a full-screen canvas shader
## (grain / vignette / colour levels / contrast, halation, chromatic
## aberration, masked bloom). All strengths start at zero and fade in
## with the night (see _update_night).
const FILM_SHADER := """
shader_type canvas_item;
uniform sampler2D screen_texture : hint_screen_texture, repeat_disable, filter_linear;
uniform float grain_amount : hint_range(0.0, 1.0) = 0.25;
uniform float grain_size : hint_range(0.25, 8.0) = 1.0;
uniform float vignette_strength : hint_range(0.0, 1.0) = 0.3;
uniform int color_levels : hint_range(0, 64) = 0;
uniform float contrast : hint_range(0.0, 0.5) = 0.08;
uniform bool halation_enabled = false;
uniform float halation_strength : hint_range(0.0, 2.0) = 0.35;
uniform float halation_threshold : hint_range(0.0, 1.0) = 0.75;
uniform float halation_radius : hint_range(0.0, 0.1) = 0.012;
uniform bool ca_enabled = false;
uniform float ca_strength : hint_range(0.0, 0.05) = 0.0035;
uniform bool bloom_enabled = false;
uniform float bloom_strength : hint_range(0.0, 3.0) = 0.6;
uniform float bloom_threshold : hint_range(0.0, 1.0) = 0.85;
uniform float bloom_radius : hint_range(0.0, 0.1) = 0.02;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

void fragment() {
	vec2 uv = SCREEN_UV;
	vec4 col;
	if (ca_enabled) {
		vec2 d = (uv - 0.5) * ca_strength;
		col = vec4(texture(screen_texture, uv + d).r,
			texture(screen_texture, uv).g,
			texture(screen_texture, uv - d).b, 1.0);
	} else {
		col = texture(screen_texture, uv);
	}
	if (halation_enabled || bloom_enabled) {
		vec3 halo = vec3(0.0);
		vec3 bloom = vec3(0.0);
		for (int i = 0; i < 8; i++) {
			float a = float(i) * 0.785398;
			vec2 off = vec2(cos(a), sin(a));
			if (halation_enabled) {
				vec3 s = texture(screen_texture, uv + off * halation_radius).rgb;
				float l = max(s.r, max(s.g, s.b));
				halo += s * smoothstep(halation_threshold, 1.0, l);
			}
			if (bloom_enabled) {
				vec3 s = texture(screen_texture, uv + off * bloom_radius).rgb;
				float l = max(s.r, max(s.g, s.b));
				bloom += s * smoothstep(bloom_threshold, 1.0, l);
			}
		}
		halo /= 8.0;
		bloom /= 8.0;
		float own = max(col.r, max(col.g, col.b));
		if (halation_enabled) {
			col.rgb += halo * halation_strength * vec3(1.0, 0.35, 0.2)
				* (1.0 - smoothstep(halation_threshold, 1.0, own));
		}
		if (bloom_enabled) {
			float mask = 1.0 - smoothstep(bloom_threshold, bloom_threshold + 0.05, own);
			col.rgb += bloom * bloom_strength * mask;
		}
	}
	if (color_levels > 0) {
		float lv = float(color_levels);
		col.rgb = (floor(col.rgb * lv) + 0.5) / lv;
	}
	if (contrast > 0.0) {
		col.rgb = mix(col.rgb, smoothstep(0.0, 1.0, col.rgb), contrast);
	}
	if (vignette_strength > 0.0) {
		float d = distance(uv, vec2(0.5));
		float v = smoothstep(0.85, 0.35, d);
		col.rgb *= mix(1.0, v, vignette_strength);
	}
	if (grain_amount > 0.0) {
		float g = hash12(floor(uv * vec2(1920.0, 1080.0) / grain_size)
			+ vec2(fract(TIME) * 43.7));
		col.rgb += (g - 0.5) * grain_amount * 0.25;
	}
	COLOR = col;
}
"""

func _setup_film_post() -> void:
	var layer := CanvasLayer.new()
	layer.name = "FilmPost"
	layer.layer = 50 # Above the world, below the HUD (layer 60).
	add_child(layer)
	var rect := ColorRect.new()
	rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var shader := Shader.new()
	shader.code = FILM_SHADER
	film_mat = ShaderMaterial.new()
	film_mat.shader = shader
	film_mat.set_shader_parameter("grain_amount", 0.0)
	film_mat.set_shader_parameter("vignette_strength", 0.0)
	film_mat.set_shader_parameter("contrast", 0.0)
	film_mat.set_shader_parameter("halation_enabled", true)
	film_mat.set_shader_parameter("halation_strength", 0.0)
	film_mat.set_shader_parameter("ca_enabled", true)
	film_mat.set_shader_parameter("ca_strength", 0.0)
	film_mat.set_shader_parameter("bloom_enabled", true)
	film_mat.set_shader_parameter("bloom_strength", 0.0)
	rect.material = film_mat
	layer.add_child(rect)

func _build_zone_c() -> void:
	_setup_film_post()
	# Festival lanterns: a pole, a paper box that glows when lit, and
	# an omni configured by the engine's lamp settings.
	_lantern("lantern_1", Vector3(-5.5, _ground_height(-5.5, -17.5), -17.5))
	_lantern("lantern_2", Vector3(5.5, _ground_height(5.5, -17.5), -17.5))
	_lantern("lantern_3", Vector3(0, _ground_height(0, -21.5), -21.5))

	# The bonfire at the plaza's heart: logs, embers, and a light the
	# game flickers with two detuned sines (the flame kit's contract).
	var bf_pos := Vector3(3.2, _ground_height(3.2, -19.2), -19.2)
	for k in 3:
		var log := MeshInstance3D.new()
		var cyl := CylinderMesh.new()
		cyl.top_radius = 0.09
		cyl.bottom_radius = 0.09
		cyl.height = 1.1
		log.mesh = cyl
		log.set_surface_override_material(0, _mat(Color(0.35, 0.22, 0.14)))
		log.position = bf_pos + Vector3(0, 0.16, 0)
		log.rotation.z = PI / 2.0
		log.rotation.y = TAU * float(k) / 3.0
		add_child(log)
	var embers := UZULook.create_particles(UZULook.PARTICLES_EMBERS, Vector3(0.8, 1.6, 0.8))
	embers.position = bf_pos + Vector3(0, 0.3, 0)
	add_child(embers)
	bonfire_light = OmniLight3D.new()
	bonfire_light.light_color = Color(1.0, 0.6, 0.3)
	bonfire_light.light_energy = 1.6
	bonfire_light.omni_range = 6.5
	bonfire_light.position = bf_pos + Vector3(0, 0.8, 0)
	add_child(bonfire_light)
	obstacles.append({"pos": Vector2(bf_pos.x, bf_pos.z), "r": 0.9})

	# The memory lane: a stone and a dim lamp on the east side. While
	# the player stands here, the palette dither is on (see _process).
	var stone_pos := Vector3(10.8, _ground_height(10.8, -17.0), -17.0)
	_box("MemoryStone", stone_pos + Vector3(0, 0.55, 0), Vector3(0.8, 1.1, 0.3), Color(0.5, 0.48, 0.45), 0.6)
	UZULook.add_lamp(self, Vector3(9.2, _ground_height(9.2, -15.6), -15.6))

	# The festival shrine: lighting it (with all three lanterns lit)
	# starts the finale.
	_shrine("shrine_c", Vector3(0, _ground_height(0, -24.5), -24.5), "祠： フィナーレ", Color(1.0, 0.9, 0.6))

func _lantern(id: String, pos: Vector3) -> void:
	_box(id + "Pole", pos + Vector3(0, 0.9, 0), Vector3(0.16, 1.8, 0.16), Color(0.3, 0.2, 0.14), 0.35)
	var paper := MeshInstance3D.new()
	paper.name = id + "Paper"
	var bm := BoxMesh.new()
	bm.size = Vector3(0.52, 0.62, 0.52)
	paper.mesh = bm
	var pmat := StandardMaterial3D.new()
	pmat.albedo_color = Color(0.92, 0.85, 0.7)
	pmat.emission_enabled = true
	pmat.emission = Color(1.0, 0.72, 0.38)
	pmat.emission_energy_multiplier = 0.05
	paper.set_surface_override_material(0, pmat)
	paper.position = pos + Vector3(0, 1.85, 0)
	add_child(paper)
	var omni := OmniLight3D.new()
	omni.name = id + "Light"
	omni.position = pos + Vector3(0, 1.85, 0)
	UZULook.configure_lamp(omni)
	omni.light_energy = 0.0
	add_child(omni)
	interactables.append({"pos": pos, "kind": "lantern", "id": id, "label": "灯をともす", "node": paper, "lit": false})

func _set_lantern_lit(it: Dictionary) -> void:
	it["lit"] = true
	var paper := it["node"] as MeshInstance3D
	if paper:
		var pmat := paper.get_surface_override_material(0) as StandardMaterial3D
		if pmat:
			pmat.emission_energy_multiplier = 2.4
	var omni := get_node_or_null(NodePath(String(it["id"]) + "Light")) as OmniLight3D
	if omni:
		omni.light_energy = 2.2
	var fireflies := UZULook.create_particles(UZULook.PARTICLES_FIREFLIES, Vector3(3.5, 1.6, 3.5))
	fireflies.position = (it["pos"] as Vector3) + Vector3(0, 1.4, 0)
	add_child(fireflies)

# ---------------------------------------------------------------- UI

func _fit(panel: PanelContainer) -> void:
	if panel:
		panel.size = panel.get_combined_minimum_size()

func _build_ui() -> void:
	var layer := CanvasLayer.new()
	layer.name = "UI"
	layer.layer = 60 # Above the film post (50), so the HUD stays crisp.
	add_child(layer)
	ui_root = Control.new()
	ui_root.name = "UIRoot"
	ui_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	ui_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui_root.theme = UZUUI.create_world_theme(WORLD, {"font": FONT, "font_size": 19})
	layer.add_child(ui_root)

	# HUD: the tour's progress, in one of the kit's panels.
	var hud_box := VBoxContainer.new()
	hud_box.add_theme_constant_override("separation", 4)
	hud_panel = UZUUI.make_panel(hud_box) as PanelContainer
	hud_panel.name = "HUD"
	hud_panel.set_anchors_preset(Control.PRESET_TOP_LEFT)
	hud_panel.position = Vector2(16, 12)
	ui_root.add_child(hud_panel)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 10)
	hud_box.add_child(row)
	row.add_child(UZUUI.make_label("ルーメン・フェスト", "heading"))
	hud_num = UZUUI.make_label("0", "heading")
	row.add_child(hud_num)
	hud_objective = UZUUI.make_label("", "body")
	hud_box.add_child(hud_objective)

	# The current look, as the kit's status chip (top right).
	var chip := UZUUI.make_status_chip("ルック", "夕景 HD-2D") as PanelContainer
	chip.name = "LookChip"
	chip.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	chip.position = Vector2(-232, 12)
	chip.size = Vector2(216, 40)
	ui_root.add_child(chip)
	look_value = chip.get_node("Box/Value") as Label

	help_label = UZUUI.make_label("移動： WASD / 矢印　調べる： E　ジャンプ： Space", "caption")
	help_label.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	help_label.position = Vector2(18, -32)
	help_label.size = Vector2(560, 22)
	help_label.add_theme_color_override("font_color", Color(0.98, 0.94, 0.85))
	help_label.add_theme_color_override("font_shadow_color", Color(0.05, 0.04, 0.03, 0.9))
	help_label.add_theme_constant_override("shadow_offset_x", 1)
	help_label.add_theme_constant_override("shadow_offset_y", 1)
	ui_root.add_child(help_label)

	prompt_chip = UZUUI.make_status_chip("E", "") as PanelContainer
	prompt_chip.name = "Prompt"
	prompt_chip.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	prompt_chip.visible = false
	ui_root.add_child(prompt_chip)
	prompt_value = prompt_chip.get_node("Box/Value") as Label

	dialogue_panel = UZUUI.make_talk_window("", "")
	dialogue_panel.name = "Dialogue"
	dialogue_panel.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	dialogue_panel.offset_left = 60
	dialogue_panel.offset_right = -60
	dialogue_panel.offset_top = -152
	dialogue_panel.offset_bottom = -24
	dialogue_panel.visible = false
	ui_root.add_child(dialogue_panel)
	dialogue_name = dialogue_panel.get_node("TagMargin/NameTag/Speaker") as Label
	dialogue_text = dialogue_panel.get_node("Window/Body/Line") as Label

	# Look cards live under their own root: each card's subtree carries
	# its zone's world theme, so one screen can hold two worlds at once.
	card_root = Control.new()
	card_root.name = "CardRoot"
	card_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	card_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(card_root)

	# Clear panel (built now, shown at the finale's end).
	var clear_box := VBoxContainer.new()
	clear_box.add_theme_constant_override("separation", 8)
	var clear_title := UZUUI.make_label("フィナーレ！", "title")
	clear_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	clear_box.add_child(clear_title)
	var clear_body := UZUUI.make_label("3つの灯が、谷の夜を照らした。", "body")
	clear_body.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	clear_box.add_child(clear_body)
	var time_row := HBoxContainer.new()
	time_row.alignment = BoxContainer.ALIGNMENT_CENTER
	time_row.add_theme_constant_override("separation", 6)
	time_row.add_child(UZUUI.make_label("クリアタイム（秒）", "body"))
	clear_time_label = UZUUI.make_label("0", "heading")
	time_row.add_child(clear_time_label)
	clear_box.add_child(time_row)
	clear_panel = UZUUI.make_panel(clear_box) as PanelContainer
	clear_panel.name = "Clear"
	clear_panel.set_anchors_preset(Control.PRESET_CENTER)
	clear_panel.visible = false
	ui_root.add_child(clear_panel)

	var motion := UZUUIWorld.new()
	motion.name = "WorldMotion"
	motion.world = WORLD
	motion.open_on_ready = false
	ui_root.add_child(motion)
	_open_hud()

func _open_hud() -> void:
	await get_tree().process_frame
	if hud_panel:
		_juice_motion(hud_panel, true)

func _juice_motion(panel: Control, open: bool) -> void:
	# The hikari-proven call: the world motion handles visibility.
	UZUUIJuice.apply_world_motion(panel, WORLD, open)

func _set_objective(text: String) -> void:
	hud_objective.text = text
	_fit(hud_panel)

func _set_counter(value: int) -> void:
	UZUUIJuice.count_up(hud_num, hud_num_value, value, 0.6)
	hud_num_value = value

func _set_look_chip(text: String) -> void:
	if look_value:
		look_value.text = text

## A look card: a panel in the zone's own UZUUI world, opened with
## that world's motion. It names the features the player is looking
## at — the showcase labelling its own exhibits.
func _show_look_card(world: String, title: String, lines: Array) -> void:
	_close_card(true)
	var holder := Control.new()
	holder.set_anchors_preset(Control.PRESET_FULL_RECT)
	holder.mouse_filter = Control.MOUSE_FILTER_IGNORE
	holder.theme = UZUUI.create_world_theme(world, {"font": FONT, "font_size": 19})
	card_root.add_child(holder)
	var box := VBoxContainer.new()
	box.add_theme_constant_override("separation", 3)
	var title_label := UZUUI.make_label(title, "heading")
	box.add_child(title_label)
	for line in lines:
		box.add_child(UZUUI.make_label(String(line), "body"))
	var panel := UZUUI.make_panel(box) as PanelContainer
	panel.set_anchors_preset(Control.PRESET_CENTER_TOP)
	panel.position = Vector2(-300, 84)
	panel.size = Vector2(600, 150)
	holder.add_child(panel)
	current_card = holder
	current_card_world = world
	UZUUIJuice.apply_world_motion(panel, world, true)
	card_close_at = Time.get_ticks_msec() / 1000.0 + 6.0

func _close_card(immediate := false) -> void:
	if current_card == null:
		return
	var card := current_card
	current_card = null
	card_close_at = -1.0
	if immediate:
		card.queue_free()
		return
	for c in card.find_children("*", "PanelContainer", true, false):
		UZUUIJuice.apply_world_motion(c as Control, current_card_world, false)
	var tw := get_tree().create_timer(0.45)
	tw.timeout.connect(func() -> void: if is_instance_valid(card): card.queue_free())

# ---------------------------------------------------------------- sound / juice

## Every sound is synthesized on the spot by UZUSfx (no audio files
## in the project) and logged, so verification can hear with numbers.
func _sfx(name: String) -> void:
	_sfx_seed += 1
	UZUSfx.play(self, UZUSfx.generate_preset(name, _sfx_seed))
	sfx_events.append(name)

func _note_sfx(name: String) -> void:
	# For sounds a UZUVfx recipe plays itself (its sfx part): the log
	# still records that the beat was heard.
	sfx_events.append(name)

# ---------------------------------------------------------------- runtime

func _process(delta: float) -> void:
	if not _built:
		return
	_update_camera(delta)
	_update_zone()
	_update_wisps()
	_update_interactable()
	_animate_characters(delta)
	_animate_zone_b(delta)
	_update_night(delta)
	_update_finale(delta)
	if card_close_at > 0.0 and Time.get_ticks_msec() / 1000.0 >= card_close_at:
		_close_card()
	# The bonfire's flicker: two detuned sines, one value driving the
	# light (the flame kit's contract, B-2001).
	if bonfire_light:
		_flicker_phase += delta * 9.0
		var n := 0.6 * sin(_flicker_phase * 1.7) + 0.4 * sin(_flicker_phase * 4.3 + 1.7)
		bonfire_light.light_energy = 1.6 * (1.0 + 0.35 * n)

func _physics_process(delta: float) -> void:
	if not _built:
		return
	if not cleared:
		play_seconds += delta
	_update_player(delta)

func _set_walk_frame(idx: int) -> void:
	if idx == _walk_frame or player_frames.is_empty():
		return
	_walk_frame = idx
	var tex: Texture2D = player_frames[idx]
	player.texture = tex
	var mat := player.material_override as ShaderMaterial
	if mat:
		mat.set_shader_parameter("sprite_texture", tex)

func _update_player(delta: float) -> void:
	if dialogue_open:
		_walking = false
		_set_walk_frame(0)
		return
	var input_vec := Input.get_vector("move_left", "move_right", "move_up", "move_down")
	_walking = input_vec.length() > 0.0
	var pos := player.global_position
	if _walking:
		var dir := Vector3(input_vec.x, 0, input_vec.y)
		pos += dir * PLAYER_SPEED * delta
		_walk_distance += PLAYER_SPEED * delta * input_vec.length()
		var beat := int(_walk_distance / WALK_CYCLE_METERS * 4.0) % 4
		_set_walk_frame(beat)
		if beat != _last_beat:
			_last_beat = beat
			if beat % 2 == 0:
				_sfx_quiet_step()
		if input_vec.x > 0.1:
			_facing = 1
		elif input_vec.x < -0.1:
			_facing = -1
		player.flip_h = _facing < 0
	# Jump: a simple vertical arc on top of the terrain height.
	if _grounded and Input.is_action_just_pressed("jump"):
		_grounded = false
		_vy = JUMP_SPEED
		_sfx("jump")
		UZUJuice.squash(player, -0.18)
		juice_events.append("squash")
	if not _grounded:
		_jump_offset += _vy * delta
		_vy -= GRAVITY * delta
		if _jump_offset <= 0.0:
			_jump_offset = 0.0
			_vy = 0.0
			_grounded = true
			_sfx("land")
			UZUJuice.squash(player, 0.22)
	pos.x = clampf(pos.x, -WORLD_X, WORLD_X)
	pos.z = clampf(pos.z, WORLD_Z_MIN, WORLD_Z_MAX)
	# The pavilion gates: a lit shrine is the only key.
	if not shrine_a_lit:
		pos.z = maxf(pos.z, GATE_A_Z + 0.45)
	if not shrine_b_lit:
		pos.z = maxf(pos.z, GATE_B_Z + 0.45)
	for o in obstacles:
		var op: Vector2 = o["pos"]
		var d := Vector2(pos.x, pos.z) - op
		var min_d: float = o["r"] + 0.35
		if d.length() < min_d and d.length() > 0.001:
			d = d.normalized() * min_d
			pos.x = op.x + d.x
			pos.z = op.y + d.y
	pos.y = _ground_height(pos.x, pos.z) + 0.72 + _jump_offset
	player.global_position = pos
	shadow_anchor.global_position = Vector3(pos.x, _ground_height(pos.x, pos.z) + 0.06, pos.z)

var _last_beat := -1

## Footsteps are UZUSfx "land" played low: a soft tap per half cycle.
func _sfx_quiet_step() -> void:
	_sfx_seed += 1
	var player_node := UZUSfx.play(self, UZUSfx.generate_preset("land", _sfx_seed), 0.05, 1.0, -16.0)
	if player_node:
		sfx_events.append("footstep")

func _animate_characters(delta: float) -> void:
	var t := Time.get_ticks_msec() / 1000.0
	if _walking:
		var cyc := TAU * _walk_distance / WALK_CYCLE_METERS
		player.offset = Vector2(sin(cyc) * 0.6, -absf(sin(cyc)) * 1.1)
	else:
		player.offset = Vector2(0.0, sin(t * TAU / 3.0) * 0.6)
	for e in npc_sprites:
		var s := e["sprite"] as Sprite3D
		if s:
			s.offset = Vector2(0.0, sin(t * TAU / 3.4 + float(e["phase"])) * 0.6)
	# The cel wobble advances only while the player moves (B-1902:
	# the redraw happens when something moves, like traditional anime).
	if _walking:
		for mat in cel_mats:
			mat.set_shader_parameter("wobble_phase", float(mat.get_shader_parameter("wobble_phase")) + delta * 2.2)

## Zone B's stepped movers: the windmill turns at 12 fps, the mascot
## hops at 8 fps, the targets bob at 12 fps. The camera and the player
## stay at full rate — only the exhibits step.
func _animate_zone_b(delta: float) -> void:
	_step_accum += delta
	var step_len := 1.0 / 12.0
	while _step_accum >= step_len:
		_step_accum -= step_len
		_blade_step += 1
		if windmill_blades:
			windmill_blades.rotation.z = float(_blade_step) * (TAU / 24.0)
		for tg in targets:
			if tg["alive"]:
				var node := tg["node"] as MeshInstance3D
				var base: Vector3 = tg["pos"]
				var bob := sin(float(_blade_step) * (TAU / 12.0) * 0.5 + float(tg["phase"])) * 0.16
				node.position = base + Vector3(0, bob, 0)
	var hop_step := int(Time.get_ticks_msec() / 125) # 8 fps.
	if hop_step != _hop_step and mascot:
		_hop_step = hop_step
		var h := absf(sin(float(hop_step) * PI / 4.0)) * 0.34
		mascot.position = mascot_base + Vector3(0, h, 0)

func _update_camera(delta: float) -> void:
	var target := player.global_position + Vector3(0, 7.2, 9.2)
	camera.global_position = camera.global_position.lerp(target, minf(delta * 4.0, 1.0))
	camera.look_at(player.global_position + Vector3(0, 0.9, 0), Vector3.UP)

func _update_zone() -> void:
	var z := player.global_position.z
	zone = 0 if z >= GATE_A_Z else (1 if z >= GATE_B_Z else 2)
	if zone == 2 and not night_started:
		night_started = true
		UZUTelemetry.checkpoint("night")
	# The memory lane switches the palette dither on and off.
	var p := player.global_position
	var in_lane := p.x > 8.2 and p.z < -14.5 and p.z > -19.5
	if in_lane != in_memory_lane:
		in_memory_lane = in_lane
		if dither_fx:
			dither_fx.enabled = in_lane
		_set_look_chip("思い出： パレットディザ" if in_lane else _zone_look_name())

func _zone_look_name() -> String:
	if zone == 0:
		return "夕景 HD-2D"
	if zone == 1:
		return "レトロアニメ"
	return "フィルム夜祭"

## Night falls as a lerp, not a cut: the sun, the ambient and the
## film finish's strengths all travel together over a few seconds.
func _update_night(delta: float) -> void:
	var target := 1.0 if night_started else 0.0
	if absf(night_t - target) < 0.001:
		return
	night_t = move_toward(night_t, target, delta / 3.0)
	if env and night_started and not env.glow_enabled:
		env.glow_enabled = true
	if sun and not day_state.is_empty():
		sun.rotation_degrees = (day_state["sun_rot"] as Vector3).lerp(night_state["sun_rot"], night_t)
		sun.light_color = (day_state["sun_color"] as Color).lerp(night_state["sun_color"], night_t)
		sun.light_energy = lerpf(float(day_state["sun_energy"]), float(night_state["sun_energy"]), night_t)
	if env and not day_state.is_empty():
		env.background_color = (day_state["bg"] as Color).lerp(night_state["bg"], night_t)
		env.ambient_light_color = (day_state["amb"] as Color).lerp(night_state["amb"], night_t)
		env.ambient_light_energy = lerpf(float(day_state["amb_e"]), float(night_state["amb_e"]), night_t)
		env.glow_intensity = lerpf(float(day_state["glow_i"]), float(night_state["glow_i"]), night_t)
	if film_mat:
		film_mat.set_shader_parameter("grain_amount", 0.25 * night_t)
		film_mat.set_shader_parameter("vignette_strength", 0.3 * night_t)
		film_mat.set_shader_parameter("contrast", 0.08 * night_t)
		film_mat.set_shader_parameter("halation_strength", 0.35 * night_t)
		film_mat.set_shader_parameter("ca_strength", 0.0035 * night_t)
		film_mat.set_shader_parameter("bloom_strength", 0.6 * night_t)
	if night_t >= 1.0:
		_set_look_chip(_zone_look_name())

# ---------------------------------------------------------------- interaction

func _update_wisps() -> void:
	for it in interactables:
		if it["kind"] != "wisp" or it["node"] == null:
			continue
		if player.global_position.distance_to(it["pos"]) < 1.35:
			_collect_wisp(it)

func _collect_wisp(it: Dictionary) -> void:
	wisps += 1
	UZUTelemetry.checkpoint("wisp_%d" % wisps)
	juice_events.append("pickup")
	_sfx("coin")
	UZUJuice.impact(player, "pickup")
	(it["node"] as Node).queue_free()
	it["node"] = null
	if it.get("glow"):
		(it["glow"] as Node).queue_free()
	if it.get("sparkles"):
		(it["sparkles"] as Node).queue_free()
	_set_counter(wisps)
	UZUUIJuice.hover_pulse(hud_panel, 0.6, 0.25)
	if wisps >= 3:
		_set_objective("夕日の祠へ行こう")
	else:
		_set_objective("ひかり玉を集めよう（%d / 3）" % wisps)

func _update_interactable() -> void:
	nearest_interactable = {}
	var best := 2.0
	for it in interactables:
		if it["kind"] == "wisp":
			continue
		if it["kind"] == "lantern" and it.get("lit", false):
			continue
		if it["kind"] == "shrine" and it["id"] == "shrine_a" and shrine_a_lit:
			continue
		if it["kind"] == "shrine" and it["id"] == "shrine_b" and shrine_b_lit:
			continue
		var d: float = player.global_position.distance_to(it["pos"])
		if d < best:
			best = d
			nearest_interactable = it
	var label := ""
	if not dialogue_open and not nearest_interactable.is_empty():
		label = String(nearest_interactable.get("label", ""))
	prompt_value.text = label
	prompt_chip.visible = not label.is_empty()
	if prompt_chip.visible:
		prompt_chip.size = prompt_chip.get_combined_minimum_size()
		prompt_chip.offset_left = -prompt_chip.size.x / 2.0
		prompt_chip.offset_right = prompt_chip.size.x / 2.0
		prompt_chip.offset_top = -prompt_chip.size.y - 20
		prompt_chip.offset_bottom = -20

func _unhandled_input(event: InputEvent) -> void:
	if not _built:
		return
	if event.is_action_pressed("interact"):
		_do_interact()

func _do_interact() -> void:
	if dialogue_open:
		_advance_dialogue()
		return
	if current_card != null:
		_close_card()
		return
	if nearest_interactable.is_empty():
		return
	match nearest_interactable["kind"]:
		"npc":
			_open_dialogue(nearest_interactable["npc_name"], nearest_interactable["lines"])
		"shrine":
			_use_shrine(nearest_interactable)
		"pedestal":
			_fire_pedestal()
		"lantern":
			_light_lantern(nearest_interactable)

func _open_dialogue(speaker: String, lines: Array) -> void:
	dialogue_lines = lines.duplicate()
	dialogue_name.text = speaker
	dialogue_open = true
	_juice_motion(dialogue_panel, true)
	_advance_dialogue()

func _advance_dialogue() -> void:
	if dialogue_lines.is_empty():
		dialogue_open = false
		_juice_motion(dialogue_panel, false)
		return
	dialogue_text.text = dialogue_lines.pop_front()
	_sfx("blip")

func _use_shrine(it: Dictionary) -> void:
	match it["id"]:
		"shrine_a":
			if wisps < 3:
				_open_dialogue("夕日の祠", ["祠はまだ眠っている。ひかり玉が あと %d つ要る。" % (3 - wisps)])
				return
			shrine_a_lit = true
			UZUTelemetry.checkpoint("shrine_a")
			_set_shrine_lit("shrine_a", Color(1.0, 0.8, 0.45))
			_sfx("powerup")
			UZUJuice.kick(0.5)
			juice_events.append("kick")
			UZUJuice.burst3d(self, (it["pos"] as Vector3) + Vector3(0, 0.6, 0), Color(1.0, 0.85, 0.5), 18, 1.2)
			# The three-point rig joins the sun, and the lens steps in.
			UZULook.add_lighting_rig(self, UZULook.ATMOSPHERE_GOLDEN_HOUR)
			_find_sun_and_env()
			UZULook.configure_camera(camera, UZULook.LENS_STANDARD)
			_set_objective("アニメの庭： 台座から的を撃とう")
			_show_look_card("wafu", "第一の灯 — 夕景 HD-2D", [
				"UZULook HD-2D プリセット＋ティルトシフト",
				"ゴッドレイ / 散布 / 風揺れ草 / シェーダの水",
				"三点ライティングと標準レンズが加わった",
			])
		"shrine_b":
			if targets_down < 3:
				_open_dialogue("アニメの祠", ["庭の的が あと %d つ残っている。台座に触れて光線を放とう。" % (3 - targets_down)])
				return
			shrine_b_lit = true
			UZUTelemetry.checkpoint("shrine_b")
			_set_shrine_lit("shrine_b", Color(0.55, 0.9, 1.0))
			_sfx("powerup")
			UZUJuice.kick(0.5)
			juice_events.append("kick")
			UZUJuice.burst3d(self, (it["pos"] as Vector3) + Vector3(0, 0.6, 0), Color(0.55, 0.9, 1.0), 18, 1.2)
			_set_objective("フィルムの夜祭： 灯をともそう")
			_show_look_card("fantasy", "第二の灯 — レトロアニメ", [
				"3段セルシェーディング＋輪郭（B-1901）",
				"ステップモーション 12fps / セル揺れ（B-1902）",
				"セル水（B-2102）とセル爆発（B-2105）",
			])
		"shrine_c":
			if lanterns < 3:
				_open_dialogue("祭の祠", ["屋台の灯が あと %d つ。全部ともしてから、ここへ。" % (3 - lanterns)])
				return
			_start_finale()

func _fire_pedestal() -> void:
	var from := Vector3(0, _ground_height(0, -7.5) + 1.25, -7.5)
	var best: Dictionary = {}
	var best_d := 1.0e9
	for tg in targets:
		if tg["alive"]:
			var d: float = from.distance_to((tg["node"] as MeshInstance3D).global_position)
			if d < best_d:
				best_d = d
				best = tg
	if best.is_empty():
		_open_dialogue("台座", ["もう的は残っていない。庭の祠へ。"])
		return
	var target_node := best["node"] as MeshInstance3D
	var target_pos := target_node.global_position
	UZUVfx.fire_named_between(self, from, target_pos, "laser")
	_note_sfx("laser")
	juice_events.append("laser")
	best["alive"] = false
	await get_tree().create_timer(0.28).timeout
	var boom := UZUCelExplosionDriver.new()
	boom.position = target_pos
	add_child(boom)
	await get_tree().process_frame
	boom.trigger()
	target_node.queue_free()
	targets_down += 1
	UZUTelemetry.checkpoint("target_%d" % targets_down)
	_set_counter(3 + targets_down)
	if targets_down >= 3:
		_set_objective("アニメの祠へ行こう")
	else:
		_set_objective("アニメの庭： 台座から的を撃とう（%d / 3）" % targets_down)

func _light_lantern(it: Dictionary) -> void:
	_set_lantern_lit(it)
	lanterns += 1
	UZUTelemetry.checkpoint("lantern_%d" % lanterns)
	_sfx("powerup")
	UZUJuice.impact(player, "pickup")
	juice_events.append("pickup")
	_set_counter(6 + lanterns)
	if lanterns >= 3:
		_set_objective("祭の祠へ行こう")
	else:
		_set_objective("フィルムの夜祭： 灯をともそう（%d / 3）" % lanterns)

# ---------------------------------------------------------------- finale

func _firework_recipe(color: Color) -> Dictionary:
	return {
		"name": "firework",
		"parts": [
			{"type": "sparks", "count": 46, "color": color, "power": 2.3, "lifetime": 1.15, "size": 0.07},
			{"type": "ring", "radius": 2.8, "duration": 0.5, "color": color},
			{"type": "light", "color": color, "energy": 5.0, "range": 9.0, "duration": 0.5},
			{"type": "sfx", "preset": "explosion"},
		],
	}

func _start_finale() -> void:
	if finale_active or cleared:
		return
	finale_active = true
	finale_t = 0.0
	finale_fired.clear()
	UZUTelemetry.checkpoint("finale")
	UZULook.configure_camera(camera, UZULook.LENS_TELEPHOTO)
	_set_objective("フィナーレ！")
	_show_look_card("sf", "第三の灯 — フィルムの夜祭", [
		"フィルム仕上げ： 粒子・ビネット・ハレーション",
		"色収差＋マスク付きブルーム（B-1903）",
		"花火は UZUVfx のレシピ（データ）で打ち上がる",
	])

func _update_finale(delta: float) -> void:
	if not finale_active or cleared:
		return
	finale_t += delta
	for i in FINALE_EVENTS.size():
		if finale_fired.has(i):
			continue
		var ev: Array = FINALE_EVENTS[i]
		if finale_t >= float(ev[0]):
			finale_fired.append(i)
			UZUVfx.fire(self, ev[1], _firework_recipe(ev[2]))
			_note_sfx("explosion")
			if i == 4:
				# The biggest shell hangs for a breath in slow motion.
				UZUJuice.slowmo(0.25, 1.1)
				juice_events.append("slowmo")
	if finale_t >= 8.2:
		cleared = true
		UZUTelemetry.checkpoint("cleared")
		UZUTelemetry.clear()
		_sfx("powerup")
		_fit(clear_panel)
		clear_panel.offset_left = -clear_panel.size.x / 2.0
		clear_panel.offset_top = -clear_panel.size.y / 2.0
		clear_panel.offset_right = clear_panel.size.x / 2.0
		clear_panel.offset_bottom = clear_panel.size.y / 2.0
		clear_panel.visible = true
		_juice_motion(clear_panel, true)
		UZUUIJuice.count_up(clear_time_label, 0, int(play_seconds), 1.2)
