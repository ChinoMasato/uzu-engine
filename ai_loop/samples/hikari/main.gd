extends Node3D
## 灯りの欠片 (Shards of Light) — U.ZU Engine all-features sample game.
##
## A five-minute HD-2D mini game: dusk falls on a small village, three light
## shards are scattered around it, and the player returns them to the shrine
## lantern. Built entirely from code (no editor GUI), lit by UZULook's HD-2D
## preset, with telemetry checkpoints and a time-of-day progression driven
## by the quest state.

const InputSetup := preload("res://input_setup.gd")
const TouchControls := preload("res://touch_controls.gd")
const FONT := preload("res://art/game_font.ttf")
## The UI's world (B-1307): wafu — parchment frames, dark-brown edges and a
## vermilion accent, for a village of wooden houses, a shrine and paper
## lanterns; its motion is a quiet quart ease-out (no overshoot).
const WORLD := "wafu"

const WORLD_X := 15.5
const WORLD_Z := 11.5
const PLAYER_SPEED := 3.4

## The village layout is generated (B-1508): a UZUWorldGen city (houses,
## streets, plaza, fountain) standing on a UZUWorldGen nature map, with a
## second small nature map whose bowl is the pond. Fixed seeds keep the
## village identical on every run, and the specs are static functions so
## compose_village.gd builds the very same village for walking checks and
## captures. The shrine, its lantern, the crates and the cast stay
## hand-placed below: their positions are the game's fixed conditions.
const CITY_CENTRE := Vector2(-21, -2)
const CITY_EDGE := 26.5 # Half the city size plus half a road width.
const LAND_SEED := 172
const POND_SEED := 61
const CITY_SEED := 1
## The generated village is deterministic, so it is also baked ahead of
## time into a binary scene (bake_world.gd -> res://baked_village.scn)
## and adopted at start when its fingerprint matches the specs below;
## generation at runtime is the fallback, not the normal path. Bump
## WORLD_BUILD_VERSION whenever the build steps change shape (levelling,
## trims, the foundation), so a stale bake can never be served.
const WORLD_BUILD_VERSION := 1
const BAKED_WORLD_PATH := "res://baked_village.scn"
const POND_POS := Vector3(5.5, -0.37, 1.0)
const POND_CENTRE := Vector2(9.5, 4.5)
const POND_WATER_Y := -0.139 # POND_POS.y + the pond spec's water_level * height.

var land_map: Node3D
var pond_map: Node3D
var city_map: Node3D

static func land_spec() -> Dictionary:
	return {
		"size": 256.0, "cell": 4.0, "seed": LAND_SEED, "height": 2.2, "roughness": 0.3,
		"water": false, "snow_line": 2.0, "trees": 2.0, "rocks": 0.4, "grass": 6.0,
		"name": "Land", "position": [0, 0, 0],
	}

static func pond_spec() -> Dictionary:
	return {
		"size": 32.0, "cell": 1.0, "seed": POND_SEED, "height": 0.7, "roughness": 0.35,
		"water_level": 0.33, "snow_line": 2.0, "trees": 0.0, "rocks": 0.0, "grass": 0.0,
		# The pond floor and the water's own colours, chosen so the pond
		# reads as water: with the generator defaults the floor's warm
		# sand, darkened by depth, showed through the teal water as a
		# murky grey-green patch in the middle (owner report, 2026-11-29).
		# A paler floor and a brighter shallow colour keep it clean.
		"sand_color": "#e8dab0", "water_shallow": "#5fb9c9", "water_deep": "#1a4a66",
		"name": "Pond", "position": [POND_POS.x, POND_POS.y, POND_POS.z],
	}

static func city_spec() -> Dictionary:
	return {
		"preset": "village", "size": 48.0, "block": 16.0, "seed": CITY_SEED, "ground": false,
		"name": "Village", "position": [CITY_CENTRE.x, 0, CITY_CENTRE.y],
	}

var player: Sprite3D
## Character animation (owner playtest, 2026-12-02: a single static
## frame sliding across the ground read as cheap). The hero art is one
## 16x24 front-facing frame; art/hero_walk_a.png / hero_walk_b.png are
## the same frame with one leg raised 1 px inside the leg band (rows
## 17..23, split at the centre gap), generated from hero.png. The cycle
## is [stand, step A, stand, step B] and its phase advances with the
## distance actually walked, so the feet cannot slide: one full cycle
## per WALK_CYCLE_METERS, two steps per cycle.
const WALK_CYCLE_METERS := 1.15
var player_frames: Array[Texture2D] = []
var _walk_distance := 0.0
var _walk_frame := -1
var _walking := false
var _facing := 1 # Last horizontal heading (+1 right / -1 left): flip_h.
var npc_sprites: Array = [] # {sprite: Sprite3D, phase: float} for idle sway.
var camera: Camera3D
var sun: DirectionalLight3D
var env: Environment
var lantern_light: OmniLight3D
var lantern_pos := Vector3(0, 0, -9.0)

var shards := 0
## Juice events fired so far (B-1107): the verification reads this back to
## prove UZUJuice actually fired during a playthrough.
var juice_events: Array = []
## Juice on/off for feel measurement (B-1112): the user arg
## "--uzu-no-juice" disables every UZUJuice / UZUUIJuice effect call in
## this file, so the same playthrough can be measured with and without
## them. The game's own record (juice_events) is kept either way, and
## panel visibility ends up the same (see _juice_motion).
var juice_enabled := true
var cleared := false
var play_seconds := 0.0
var sfx_events: Array = [] # Sound firing log (B-1704), mirrors juice_events.
var sound: HikariSound # B-1704: Lumina/SFX wiring (see sound.gd).
var dialogue_lines: Array = []
var lantern_glow := 0.0

var obstacles: Array = [] # {pos: Vector2, r: float}
var interactables: Array = [] # {pos: Vector3, kind: String, id: String, label: String, node: Node3D}
var nearest_interactable: Dictionary = {}

var ui_root: Control
var hud_panel: PanelContainer
var hud_shards: Label
var hud_shard_icons: Array[TextureRect] = [] # One shard icon per shard (B-1315).
var hud_objective: Label
var help_label: Label
var prompt_chip: PanelContainer
var prompt_value: Label
var clear_scrim: ColorRect
var clear_title: Label
var dialogue_panel: Control # A UZUUI talk window (B-1302): name tag + window.
var dialogue_name: Label
var dialogue_text: Label
var dialogue_open := false
var clear_panel: PanelContainer
var clear_text: Label
var touch_controls: TouchControls # Only on touch devices (B-1004).

# Time-of-day stages, indexed by shards collected (0..3).
# The sun's elevation stays at 26 degrees or more at every stage: the old
# dusk/night elevations (14 / 10 degrees) stretched every shadow three to
# five times longer than the caster is tall, so the rows of street trees
# and the shrine pillars smeared into parallel bands across the whole
# village (owner report, 2026-11-29; measured: the band pattern follows
# the sun and vanishes with those casters off). The azimuth keeps
# travelling west and the colours keep cooling, so the day still visibly
# ends — the moon simply hangs higher than the old sun did.
var stages: Array = [
	{"sun_rot": Vector3(-38, -30, 0), "sun_color": Color(1.0, 0.78, 0.55), "sun_energy": 1.15, "bg": Color(0.62, 0.55, 0.45), "amb": Color(0.55, 0.52, 0.48), "amb_e": 0.55},
	{"sun_rot": Vector3(-31, -42, 0), "sun_color": Color(1.0, 0.6, 0.38), "sun_energy": 0.95, "bg": Color(0.45, 0.36, 0.38), "amb": Color(0.45, 0.4, 0.45), "amb_e": 0.5},
	{"sun_rot": Vector3(-27, -55, 0), "sun_color": Color(0.85, 0.5, 0.45), "sun_energy": 0.7, "bg": Color(0.28, 0.24, 0.38), "amb": Color(0.36, 34.0 / 100.0, 0.45), "amb_e": 0.48},
	{"sun_rot": Vector3(-29, -65, 0), "sun_color": Color(0.55, 0.65, 0.95), "sun_energy": 0.4, "bg": Color(0.1, 0.12, 0.24), "amb": Color(0.3, 0.34, 0.48), "amb_e": 0.45},
]
var stage_current := {}
var stage_target := {}

## Set when the phased start-up build has finished; _process, physics
## and input stay out of the half-built world until then.
var _built := false
var _loading_layer: CanvasLayer
var _loading_text: Label

func _ready() -> void:
	add_to_group("uzu_state")
	juice_enabled = not OS.get_cmdline_user_args().has("--uzu-no-juice")
	InputSetup.setup()
	# The build is spread over frames behind a progress note instead of
	# one synchronous block: measured on the dev VM, the old _ready did
	# ~1 s of work (village generation ~740 ms, the UI ~210 ms) before
	# the first frame could draw, which reads as a freeze — worst on the
	# single-threaded Web build (owner playtest, 2026-11-21). The steps
	# run the same calls in the same order, so the village, the state
	# hash and the playthrough are unchanged.
	_build_loading()
	await get_tree().process_frame # The loading note draws before the first step.
	await _build_world_phased()
	var report := UZULook.apply_hd2d(self, UZULook.ATMOSPHERE_GOLDEN_HOUR, false)
	print("UZU_SAMPLE look report: ", JSON.stringify(report))
	_tune_tilt_shift()
	_find_sun_and_env()
	_web_perf_tuning()
	await get_tree().process_frame
	_build_ui()
	_setup_tilt_shift_fallback()
	stage_current = stages[0].duplicate()
	stage_target = stages[0].duplicate()
	_apply_stage(stage_current, 1.0)
	sound = HikariSound.new()
	sound.on_play = func(name: String) -> void: sfx_events.append(name)
	add_child(sound)
	sound.set_stage(0)
	_built = true
	_loading_layer.queue_free()
	UZUTelemetry.checkpoint("start")
	_set_objective(HikariLang.t("objective_gather") % 0)

## A plain progress note shown while the village builds in steps. Built
## before anything heavy, updated between steps, freed once the HUD is
## up. (The title screen's own "読み込み中…" covers the scene load that
## happens before this.)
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

## Declared state for the engine's state hash (B-307): what "the same game
## state" means for this game. The AI player / self-play tooling hashes this
## to judge a playthrough mechanically.
func uzu_state() -> Dictionary:
	var p: Array = []
	if player:
		p = [snappedf(player.global_position.x, 0.01), snappedf(player.global_position.z, 0.01)]
	return {"shards": shards, "cleared": cleared, "player": p}

func _process(delta: float) -> void:
	if not _built:
		return
	_update_camera(delta)
	_update_stage(delta)
	_update_interactable()
	_animate_characters()
	if sound:
		var moving := not dialogue_open and Input.get_vector("move_left", "move_right", "move_up", "move_down").length() > 0.0
		sound.set_walking(moving, player.global_position)
	if lantern_glow > 0.0 and lantern_light:
		lantern_light.light_energy = lerpf(lantern_light.light_energy, 2.6, delta * 1.5)

# Gameplay state advances on the fixed physics step, not the render frame:
# the AI player / self-play tooling steps physics frames in lockstep, and a
# fixed step keeps movement (and the state hash) deterministic.
func _physics_process(delta: float) -> void:
	if not _built:
		return # Play time must not run while the world is still building.
	if not cleared:
		play_seconds += delta
	_update_player(delta)

# ---------------------------------------------------------------- world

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

## Builds the generated village in steps over frames (the progress note
## names the step that runs next), then derives the game's obstacle
## circles from what was generated: building and bench footprints from
## the city's collision shapes, street trees from its multimesh, the
## fountain from the plaza place, and the pond from the water's edge on
## the combined nature fields. Finishes with the hand-placed set.
func _build_world_phased() -> void:
	# The baked village first: one scene load instead of the generator
	# steps. Only a missing or stale bake falls through to generating.
	var built: Dictionary = _try_adopt_baked_world()
	if built.is_empty():
		var state := {}
		_loading_text.text = "読み込み中… 地形を作っています"
		while not build_generated_world_step(self, state):
			_loading_text.text = "読み込み中… " + String(state.get("label", ""))
			await get_tree().process_frame
		built = state["result"]
	land_map = built["land"]
	pond_map = built["pond"]
	city_map = built["city"]
	_tune_pond_water()
	_fix_ground_zfight()
	_derive_city_obstacles(built["city_result"])
	_derive_pond_obstacle()
	_build_hand_placed()

## Narrows the water shader's foam band on the pond. The shader lays foam
## wherever the water is thinner than foam_width (0.3 m by default); this
## pond is shallow everywhere (its floor drops only ~0.35 m below the
## surface), so the default sheeted the whole pond in foam and left the
## darkened floor showing through the middle like a stain (owner report,
## 2026-11-29). At 0.07 m the foam stays a shoreline ring, as drawn.
func _tune_pond_water() -> void:
	if pond_map == null:
		return
	var water := pond_map.get_node_or_null(NodePath("Water")) as MeshInstance3D
	if water == null:
		return
	var mat := water.get_surface_override_material(0)
	if mat == null and water.mesh:
		mat = water.mesh.surface_get_material(0)
	var shader_mat := mat as ShaderMaterial
	if shader_mat == null:
		return
	var own := shader_mat.duplicate() as ShaderMaterial
	own.set_shader_parameter("foam_width", 0.07)
	water.set_surface_override_material(0, own)

## Separates the coplanar ground layers that z-fight on the streets
## (owner determination, 2026-11-29: the thin lines on the pond-side
## deck are z-fighting between overlapping polygons). A geometry audit
## of the built village found the fighting pairs:
##   * Roads vs Roads — the street strips cross at exactly y=0.02 with
##     zero gap over ~41 m2 of intersections.
##   * Pond terrain vs Roads — the pond bowl's west rim rises to within
##     4-27 mm of the road plane along the pond-side street and crosses
##     it where the rim crests (around x=5.6, z=6.6-7.9).
## The remedy is geometric and millimetric: east-west road strips ride
## at +20 mm, north-south strips at +14 mm and junction pieces at
## +26 mm, so no two road surfaces share a plane any more; and pond
## terrain vertices under the road footprint are pressed to -40 mm so
## the rim can no longer reach the road plane. Roads are one colour
## and cast no shadow, so the steps themselves are invisible. The
## edits are runtime-only: the baked scene, the world fingerprint,
## the obstacle set and _ground_height (which reads the generator's
## height fields, not these meshes) are all untouched. The roads mesh
## is non-indexed, so every vertex belongs to exactly one triangle
## and per-triangle lifts cannot tear it.
func _fix_ground_zfight() -> void:
	if city_map == null:
		return
	var roads := city_map.get_node_or_null(NodePath("Roads")) as MeshInstance3D
	if roads == null or roads.mesh == null:
		return
	var arrays: Array = roads.mesh.surface_get_arrays(0)
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	if verts.is_empty():
		return
	var idx_v = arrays[Mesh.ARRAY_INDEX]
	var tris: Array = []
	if idx_v != null and (idx_v as PackedInt32Array).size() > 0:
		var idx: PackedInt32Array = idx_v
		for k in range(0, idx.size() - 2, 3):
			tris.append([idx[k], idx[k + 1], idx[k + 2]])
	else:
		for k in range(0, verts.size() - 2, 3):
			tris.append([k, k + 1, k + 2])
	var gt: Transform3D = roads.global_transform
	var raised: PackedVector3Array = verts.duplicate()
	var footprint: Array = [] # world-space triangles of the raised roads
	for t in tris:
		var a: Vector3 = verts[t[0]]
		var b: Vector3 = verts[t[1]]
		var c: Vector3 = verts[t[2]]
		var dx: float = maxf(a.x, maxf(b.x, c.x)) - minf(a.x, minf(b.x, c.x))
		var dz: float = maxf(a.z, maxf(b.z, c.z)) - minf(a.z, minf(b.z, c.z))
		var lift := 0.026 # junction / square pieces ride highest
		if dz > dx * 1.5:
			lift = 0.014 # north-south strip
		elif dx > dz * 1.5:
			lift = 0.020 # east-west strip
		for vi in t:
			raised[vi] = verts[vi] + Vector3(0, lift, 0)
		footprint.append([gt * raised[t[0]], gt * raised[t[1]], gt * raised[t[2]]])
	arrays[Mesh.ARRAY_VERTEX] = raised
	var new_mesh := ArrayMesh.new()
	new_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	new_mesh.surface_set_material(0, roads.mesh.surface_get_material(0))
	roads.mesh = new_mesh
	_press_pond_rim_under_roads(footprint)

## Presses pond-terrain vertices that lie under the road footprint to
## -40 mm (world), so the pond bowl's rim cannot reach the road plane.
## Only vertices covered by a road triangle (dilated by 0.35 m) are
## touched; the open shore keeps its shape.
func _press_pond_rim_under_roads(footprint: Array) -> void:
	if pond_map == null:
		return
	var terrain := pond_map.get_node_or_null(NodePath("Terrain")) as MeshInstance3D
	if terrain == null or terrain.mesh == null:
		return
	var arrays: Array = terrain.mesh.surface_get_arrays(0)
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	if verts.is_empty():
		return
	# Expanded world-space XZ bounds per road triangle, for a fast reject.
	var bounds: Array = []
	for tri in footprint:
		var minx: float = minf(tri[0].x, minf(tri[1].x, tri[2].x)) - 0.35
		var maxx: float = maxf(tri[0].x, maxf(tri[1].x, tri[2].x)) + 0.35
		var minz: float = minf(tri[0].z, minf(tri[1].z, tri[2].z)) - 0.35
		var maxz: float = maxf(tri[0].z, maxf(tri[1].z, tri[2].z)) + 0.35
		bounds.append([minx, maxx, minz, maxz])
	var gt: Transform3D = terrain.global_transform
	var inv: Transform3D = gt.affine_inverse()
	var pressed: PackedVector3Array = verts.duplicate()
	var changed := 0
	for i in verts.size():
		var w: Vector3 = gt * verts[i]
		if w.y <= -0.04:
			continue
		for ti in footprint.size():
			var bd: Array = bounds[ti]
			if w.x < bd[0] or w.x > bd[1] or w.z < bd[2] or w.z > bd[3]:
				continue
			var tri: Array = footprint[ti]
			if _point_in_tri_xz_expanded(w, tri[0], tri[1], tri[2], 0.35):
				w.y = -0.04
				pressed[i] = inv * w
				changed += 1
				break
	if changed == 0:
		return
	arrays[Mesh.ARRAY_VERTEX] = pressed
	var new_mesh := ArrayMesh.new()
	new_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	new_mesh.surface_set_material(0, terrain.mesh.surface_get_material(0))
	terrain.mesh = new_mesh

## 2D point-in-triangle on the XZ plane, with each vertex pushed away
## from the triangle's centroid by `expand` metres first.
func _point_in_tri_xz_expanded(p: Vector3, a3: Vector3, b3: Vector3, c3: Vector3, expand: float) -> bool:
	var cen := Vector2((a3.x + b3.x + c3.x) / 3.0, (a3.z + b3.z + c3.z) / 3.0)
	var a := Vector2(a3.x, a3.z)
	var b := Vector2(b3.x, b3.z)
	var c := Vector2(c3.x, c3.z)
	a += _expand_dir(a, cen) * expand
	b += _expand_dir(b, cen) * expand
	c += _expand_dir(c, cen) * expand
	var p2 := Vector2(p.x, p.z)
	var den: float = (b.y - c.y) * (a.x - c.x) + (c.x - b.x) * (a.y - c.y)
	if absf(den) < 1e-9:
		return false
	var w0: float = ((b.y - c.y) * (p2.x - c.x) + (c.x - b.x) * (p2.y - c.y)) / den
	var w1: float = ((c.y - a.y) * (p2.x - c.x) + (a.x - c.x) * (p2.y - c.y)) / den
	var w2: float = 1.0 - w0 - w1
	return w0 >= 0.0 and w1 >= 0.0 and w2 >= 0.0

func _expand_dir(v: Vector2, cen: Vector2) -> Vector2:
	var d: Vector2 = v - cen
	if d.length() < 1e-6:
		return Vector2.ZERO
	return d.normalized()

func _build_hand_placed() -> void:
	# Shrine at the north edge: two pillars, a beam, and the lantern.
	_box("ShrinePillarL", Vector3(-1.3, 1.5, -9.6), Vector3(0.4, 3.0, 0.4), Color(0.45, 0.25, 0.2), 0.45)
	_box("ShrinePillarR", Vector3(1.3, 1.5, -9.6), Vector3(0.4, 3.0, 0.4), Color(0.45, 0.25, 0.2), 0.45)
	_box("ShrineBeam", Vector3(0, 3.1, -9.6), Vector3(3.6, 0.35, 0.5), Color(0.5, 0.28, 0.22))
	_box("LanternBase", Vector3(0, 0.3, -9.0), Vector3(0.7, 0.6, 0.7), Color(0.5, 0.5, 0.54), 0.8)
	_box("LanternBox", Vector3(0, 0.85, -9.0), Vector3(0.55, 0.5, 0.55), Color(0.85, 0.7, 0.4))
	lantern_light = OmniLight3D.new()
	lantern_light.position = Vector3(0, 1.0, -9.0)
	lantern_light.light_color = Color(1.0, 0.72, 0.38)
	lantern_light.light_energy = 0.0
	lantern_light.omni_range = 7.0
	add_child(lantern_light)
	interactables.append({"pos": lantern_pos, "kind": "lantern", "id": "lantern", "label": HikariLang.t("prompt_lantern"), "node": null})

	# Crates on the pond shore; one shard sits by them.
	var crate_y := _ground_height(7.2, -0.8)
	_box("Crate1", Vector3(7.2, crate_y + 0.5, -0.8), Vector3(1.0, 1.0, 1.0), Color(0.62, 0.48, 0.33), 0.85)
	_box("Crate2", Vector3(7.3, crate_y + 1.45, -0.9), Vector3(0.85, 0.85, 0.85), Color(0.58, 0.44, 0.3), 0.0)

	# Player.
	var flat_normal: Texture2D = load("res://art/flat_normal.png")
	player = _sprite("res://art/hero.png", Vector3(0, _ground_height(0, 4.5) + 0.72, 4.5))
	player.name = "Player"
	UZULook.configure_lit_sprite(player, flat_normal, 1.5)
	UZULook.add_blob_shadow(player, 0.5)
	player_frames = [
		load("res://art/hero.png"),
		load("res://art/hero_walk_a.png"),
		load("res://art/hero.png"),
		load("res://art/hero_walk_b.png"),
	]

	# NPCs.
	_npc("npc_red", Vector3(2.2, _ground_height(2.2, -7.6) + 0.72, -7.6), HikariLang.t("elder_name"), [
		HikariLang.t("elder_1"),
		HikariLang.t("elder_2"),
		HikariLang.t("elder_3")])
	_npc("npc_green", Vector3(6.8, _ground_height(6.8, 2.6) + 0.72, 2.6), HikariLang.t("midori_name"), [
		HikariLang.t("midori_1")])
	_npc("npc_purple", Vector3(-4.6, _ground_height(-4.6, 0.8) + 0.72, 0.8), HikariLang.t("sumire_name"), [
		HikariLang.t("sumire_1"),
		HikariLang.t("sumire_2")])

	# Light shards. The tree shard hides behind the big tree north-west of
	# the shrine — hidden is the design (Sumire's hint says so), but the
	# elder promises "they glow, you'll know them", so its light must leak:
	# a stronger, wider glow offset toward the trunk (the pool spills out
	# from under the canopy and the trunk's rim catches the light) and
	# embers rising past the foliage's edge (owner report, 2026-11-29).
	_shard("shard_tree", Vector3(-5.6, _ground_height(-5.6, -8.3) + 0.55, -8.3), 1.2, 3.2, Vector3(0.3, 0.7, 1.0), Vector3(0.9, 2.8, 0.9), 0.6)
	_shard("shard_pond", Vector3(7.6, _ground_height(7.6, 6.4) + 0.55, 6.4))
	_shard("shard_crate", Vector3(6.1, _ground_height(6.1, 0.6) + 0.55, 0.6))

	camera = Camera3D.new()
	camera.name = "Camera3D"
	camera.fov = 50.0
	add_child(camera)
	camera.global_position = player.global_position + Vector3(0, 7.2, 9.2)
	camera.look_at(player.global_position + Vector3(0, 0.9, 0), Vector3.UP)

## Builds the generated village (B-1508) under parent and returns the
## three map holders with the city's generate result. Shared by the game
## and compose_village.gd, so both build the very same village.
##
## The build runs as steps (build_generated_world_step): the game spreads
## them over frames so starting is a short progress note instead of one
## long freeze (owner playtest, 2026-11-21), while compose_village.gd
## runs the same steps back to back. Step boundaries sit between the
## three generator calls — the expensive parts, measured at roughly
## 300 / 240 / 160 ms on the dev VM — and every step runs the same calls
## in the same order, so the village (fixed seeds) is identical either
## way. state["label"] names the step that runs next, for the progress
## note; state["result"] holds the return value once a step reports done.
static func build_generated_world_step(parent: Node, state: Dictionary) -> bool:
	var step := int(state.get("step", 0))
	if step == 0:
		state["label"] = "池を掘っています"
		var rl := UZUWorldGen.generate_nature(parent, land_spec())
		var land := parent.get_node(NodePath(String(rl["node"]))) as Node3D
		# Level the village by the land itself: the highest terrain under the
		# city tiling becomes y = 0, the city's level, and the land falls away
		# from the streets on every side.
		var peak := -1.0e9
		var gx := CITY_CENTRE.x - CITY_EDGE
		while gx <= CITY_CENTRE.x + CITY_EDGE:
			var gz := CITY_CENTRE.y - CITY_EDGE
			while gz <= CITY_CENTRE.y + CITY_EDGE:
				peak = maxf(peak, UZUWorldGen.height_at(land, gx, gz))
				gz += 1.0
			gx += 1.0
		land.position.y = -peak - 0.05
		# The land's own woods and rocks stay scenery: clear them out of the
		# ground the game is played on (the player's clamp, with a margin).
		_trim_scatter(land, Rect2(-WORLD_X - 2.0, -WORLD_Z - 2.0, 2.0 * WORLD_X + 4.0, 2.0 * WORLD_Z + 4.0))
		state["land"] = land
	if step == 1:
		state["label"] = "村を建てています"
		var rp := UZUWorldGen.generate_nature(parent, pond_spec())
		var pond := parent.get_node(NodePath(String(rp["node"]))) as Node3D
		# The pond map reaches west under the city; cut its terrain at the
		# city's east border, where the land map continues underneath. (The
		# cut is visual only: height_at is analytic and unaffected.)
		_trim_terrain(pond, CITY_CENTRE.x + CITY_EDGE)
		state["pond"] = pond
	if step >= 2:
		var rc := UZUWorldGen.generate_city(parent, city_spec())
		var city := parent.get_node(NodePath(String(rc["node"]))) as Node3D

		# A foundation slab under the tiling, its top just below street
		# level: with ground=false the streets have no floor of their own, so
		# physics walkers (the walking check, any future body) stand on this.
		# It ends where the tiling ends; beyond it, the land is the ground.
		var foundation := MeshInstance3D.new()
		foundation.name = "CityFoundation"
		var fmesh := BoxMesh.new()
		fmesh.size = Vector3(2.0 * CITY_EDGE, 0.5, 2.0 * CITY_EDGE)
		foundation.mesh = fmesh
		var fmat := StandardMaterial3D.new()
		fmat.albedo_color = Color(0.4, 0.34, 0.24)
		foundation.set_surface_override_material(0, fmat)
		foundation.position = Vector3(CITY_CENTRE.x, -0.28, CITY_CENTRE.y)
		parent.add_child(foundation)
		foundation.owner = parent
		var fbody := StaticBody3D.new()
		fbody.name = "CityFoundationBody"
		fbody.position = foundation.position
		var fcs := CollisionShape3D.new()
		var fshape := BoxShape3D.new()
		fshape.size = fmesh.size
		fcs.shape = fshape
		fbody.add_child(fcs)
		parent.add_child(fbody)
		fbody.owner = parent
		fcs.owner = parent
		state["result"] = {"land": state["land"], "pond": state["pond"], "city": city, "city_result": rc}
		return true
	state["step"] = step + 1
	return false

## The synchronous build (compose_village.gd and the checks): the same
## steps run back to back, so the village is the very same.
static func build_generated_world(parent: Node) -> Dictionary:
	var state := {}
	while not build_generated_world_step(parent, state):
		pass
	return state["result"]

## Fingerprint of everything that decides the generated village: the
## three specs plus the build version of the steps themselves.
## bake_world.gd stamps it on the baked scene; the game adopts the
## scene only when the stamp matches, so a spec or build change can
## never silently serve a stale village.
static func world_fingerprint() -> String:
	var payload := {
		"build": WORLD_BUILD_VERSION,
		"land": land_spec(),
		"pond": pond_spec(),
		"city": city_spec(),
	}
	return JSON.stringify(payload).md5_text()

## Adopts the pre-baked village (bake_world.gd) when one is shipped and
## its fingerprint matches the current specs: the whole generated world
## — terrain, pond, city and its baked navigation mesh — then costs one
## scene load (~10 ms measured on the dev VM) instead of ~700 ms of
## generator calls. Any doubt (no file, stale stamp, broken scene)
## returns {} and the caller generates in steps as before. The returned
## dictionary has the same shape as the build steps' result; the city
## result is reduced to the places, which is all the game reads from it
## (the rest is derived from the city node tree itself).
func _try_adopt_baked_world() -> Dictionary:
	if not ResourceLoader.exists(BAKED_WORLD_PATH):
		return {}
	var packed := load(BAKED_WORLD_PATH) as PackedScene
	if packed == null:
		return {}
	var holder := packed.instantiate() as Node3D
	if holder == null:
		return {}
	if String(holder.get_meta("uzu_baked_fingerprint", "")) != world_fingerprint():
		holder.free()
		return {}
	var land := holder.get_node_or_null(NodePath(String(land_spec()["name"]))) as Node3D
	var pond := holder.get_node_or_null(NodePath(String(pond_spec()["name"]))) as Node3D
	var city := holder.get_node_or_null(NodePath(String(city_spec()["name"]))) as Node3D
	if land == null or pond == null or city == null:
		holder.free()
		return {}
	# Move the generated nodes under the game root, in build order.
	var ordered: Array = []
	for child in holder.get_children():
		ordered.append(child)
	for child in ordered:
		holder.remove_child(child)
		add_child(child)
		child.owner = self
	holder.free()
	var places: Dictionary = {}
	if city.has_meta("uzu_places"):
		places = city.get_meta("uzu_places")
	return {"land": land, "pond": pond, "city": city, "city_result": {"places": places, "baked": true}}

func _derive_city_obstacles(rc: Dictionary) -> void:
	var body := city_map.get_node_or_null(NodePath("CityBody")) as StaticBody3D
	if body:
		for child in body.get_children():
			var cs := child as CollisionShape3D
			if cs == null or not (cs.name.begins_with("Building") or cs.name.begins_with("Bench")):
				continue
			var conv := cs.shape as ConvexPolygonShape3D
			if conv == null:
				continue
			var pts := conv.get_points()
			var c := Vector3.ZERO
			for q in pts:
				c += q
			c = c / pts.size() + cs.position
			var rad := 0.0
			for q in pts:
				rad = maxf(rad, Vector2(q.x + cs.position.x - c.x, q.z + cs.position.z - c.z).length())
			# The movement code adds the player's radius (0.35) back on.
			obstacles.append({"pos": Vector2(c.x + CITY_CENTRE.x, c.z + CITY_CENTRE.y), "r": rad - 0.35})
	var trees := city_map.get_node_or_null(NodePath("StreetTrees")) as MultiMeshInstance3D
	if trees and trees.multimesh:
		for i in trees.multimesh.instance_count:
			var o := trees.multimesh.get_instance_transform(i).origin
			obstacles.append({"pos": Vector2(o.x + CITY_CENTRE.x, o.z + CITY_CENTRE.y), "r": 0.35})
	var places: Dictionary = rc.get("places", {})
	if places.has("plaza"):
		var pp: Array = places["plaza"]["position"]
		# The plaza place sits beside the fountain; the fountain's centre
		# is 4.5 m north of it.
		obstacles.append({"pos": Vector2(pp[0], pp[2] - 4.5), "r": 2.85})

func _derive_pond_obstacle() -> void:
	var pts: Array[Vector2] = []
	var gx := POND_CENTRE.x - 4.2
	while gx <= POND_CENTRE.x + 4.2:
		var gz := POND_CENTRE.y - 4.2
		while gz <= POND_CENTRE.y + 4.2:
			if _nature_height(gx, gz) < POND_WATER_Y:
				pts.append(Vector2(gx, gz))
			gz += 0.6
		gx += 0.6
	if pts.size() < 12:
		obstacles.append({"pos": POND_CENTRE, "r": 2.3})
		return
	var c := Vector2.ZERO
	for q in pts:
		c += q
	c /= pts.size()
	var rad := 0.0
	for q in pts:
		rad = maxf(rad, c.distance_to(q))
	obstacles.append({"pos": c, "r": rad + 0.45 - 0.35})

## The combined nature height at a point (the higher field wins); the
## pond field is trimmed visually at the city border, but east of it the
## analytic field is the visible surface, so this stays exact there.
func _nature_height(x: float, z: float) -> float:
	var g := -1.0e9
	if land_map:
		var a := UZUWorldGen.height_at(land_map, x, z)
		if not is_nan(a):
			g = maxf(g, a)
	if pond_map:
		var b := UZUWorldGen.height_at(pond_map, x, z)
		if not is_nan(b):
			g = maxf(g, b)
	return g

## The ground a character stands on: the city tiling is flat at y = 0;
## outside it, the nature fields.
func _ground_height(x: float, z: float) -> float:
	if absf(x - CITY_CENTRE.x) <= CITY_EDGE and absf(z - CITY_CENTRE.y) <= CITY_EDGE:
		return 0.0
	var g := _nature_height(x, z)
	return g if g > -1.0e8 else 0.0

## Removes a nature map's scattered instances (trees, rocks, grass) whose
## position falls inside rect (x/z, holder-local = game coordinates for
## the land map), by compacting the multimesh buffers.
static func _trim_scatter(holder: Node3D, rect: Rect2) -> void:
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

## Cuts a nature map's terrain mesh west of keep_game_x (faces whose
## centroid is below it are dropped).
static func _trim_terrain(holder: Node3D, keep_game_x: float) -> void:
	var terrain := holder.get_node(NodePath("Terrain")) as MeshInstance3D
	if terrain == null or not (terrain.mesh is ArrayMesh):
		return
	var mesh := terrain.mesh as ArrayMesh
	var arrays := mesh.surface_get_arrays(0)
	var verts: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var normals: PackedVector3Array = arrays[Mesh.ARRAY_NORMAL]
	var colors: PackedColorArray = arrays[Mesh.ARRAY_COLOR]
	var index: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var faces: Array = []
	if index.size() > 0:
		for i in range(0, index.size() - 2, 3):
			faces.append([index[i], index[i + 1], index[i + 2]])
	else:
		for i in range(0, verts.size() - 2, 3):
			faces.append([i, i + 1, i + 2])
	var out_v := PackedVector3Array()
	var out_n := PackedVector3Array()
	var out_c := PackedColorArray()
	var ox := holder.position.x
	for f in faces:
		var cx := (verts[f[0]].x + verts[f[1]].x + verts[f[2]].x) / 3.0 + ox
		if cx < keep_game_x:
			continue
		for k in 3:
			out_v.append(verts[f[k]])
			if normals.size() == verts.size():
				out_n.append(normals[f[k]])
			if colors.size() == verts.size():
				out_c.append(colors[f[k]])
	var new_arrays: Array = []
	new_arrays.resize(Mesh.ARRAY_MAX)
	new_arrays[Mesh.ARRAY_VERTEX] = out_v
	if out_n.size() > 0:
		new_arrays[Mesh.ARRAY_NORMAL] = out_n
	if out_c.size() > 0:
		new_arrays[Mesh.ARRAY_COLOR] = out_c
	var new_mesh := ArrayMesh.new()
	new_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, new_arrays)
	if mesh.get_surface_count() > 0 and mesh.surface_get_material(0) != null:
		new_mesh.surface_set_material(0, mesh.surface_get_material(0))
	terrain.mesh = new_mesh

func _npc(texture_name: String, pos: Vector3, npc_name: String, lines: Array) -> void:
	var s := _sprite("res://art/" + texture_name + ".png", pos)
	s.name = "NPC_" + npc_name
	npc_sprites.append({"sprite": s, "phase": float(npc_sprites.size()) * 2.1})
	obstacles.append({"pos": Vector2(pos.x, pos.z), "r": 0.5})
	interactables.append({"pos": pos, "kind": "npc", "id": npc_name, "label": HikariLang.t("prompt_talk"), "node": s, "lines": lines, "npc_name": npc_name})

## A light shard. The glow light and the ember emitter normally sit on the
## sprite; a shard hidden behind scenery (the tree shard, below) instead
## gets a stronger light offset toward the occluder and a taller ember
## column, so the light betrays it while the body stays hidden.
func _shard(id: String, pos: Vector3, glow_energy := 0.8, glow_range := 2.4, glow_offset := Vector3.ZERO, ember_box := Vector3(0.6, 0.8, 0.6), ember_lift := 0.0) -> void:
	var s := _sprite("res://art/shard.png", pos)
	s.name = id
	s.pixel_size = 0.05
	var glow := OmniLight3D.new()
	glow.light_color = Color(0.55, 0.9, 1.0)
	glow.light_energy = glow_energy
	glow.omni_range = glow_range
	glow.position = pos + glow_offset
	add_child(glow)
	var sparkles := UZULook.create_particles(UZULook.PARTICLES_EMBERS, ember_box)
	sparkles.position = pos + Vector3(0, ember_lift, 0)
	add_child(sparkles)
	interactables.append({"pos": pos, "kind": "shard", "id": id, "label": HikariLang.t("prompt_pickup"), "node": s, "glow": glow, "sparkles": sparkles})

## Web builds run on WebGL through the Compatibility renderer, where the
## full-window resolution and the village-wide shadow map dominate the cost.
## Trim both on web only; the desktop build keeps the full quality.
func _web_perf_tuning() -> void:
	# "editor" exclusion: the AI-player harness runs the editor binary,
	# where has_feature("web") can read true; tuning must apply only to a
	# real Web export. (A runtime directional_shadow_atlas_set_size() here
	# also broke lockstep verification, so the atlas is left alone.)
	if not OS.has_feature("web") or OS.has_feature("editor"):
		return
	get_viewport().scaling_3d_scale = 0.7
	if sun:
		sun.directional_shadow_max_distance = 70.0

# ---------------------------------------------------------------- runtime

## The tilt-shift band profile. apply_hd2d sets the HD-2D preset's values
## on the real effect (centre 0.55 / half-width 0.10 / transition 0.22 /
## 10 px at 1080 lines): the sharp band is then only 20% of the screen
## height and 80% of the rows carry some blur, which in play reads as
## "most of the background is out of focus" (owner playtest, 2026-12-02).
## The sample therefore narrows the effect on both render paths: sharp
## band 35%..75% of the height (40%), a steeper falloff, and a smaller
## radius. _tune_tilt_shift() writes these numbers onto the Forward+
## compositor effect; the Compatibility fallback shader below takes the
## same numbers, so the two paths agree.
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

## The tilt-shift band blur that gives the village its diorama read is a
## CompositorEffect (UZUTiltShift), which needs a RenderingDevice — so in
## the Compatibility renderer (the Web build, the mobile setting) it does
## nothing at all, and the shipped game quietly lost one of its four
## expression experiments (owner report, 2026-11-29). On Compatibility
## only, this fallback draws the same band formula as a screen-texture
## canvas shader under the UI: same centre, width, transition and radius
## as the TILT_* constants above. On Forward+ / Mobile the compositor
## effect runs and this stays out of the way.
const TILT_FALLBACK_SHADER := """
shader_type canvas_item;
uniform sampler2D screen_tex : hint_screen_texture, repeat_disable, filter_linear;
uniform float focus_center = 0.55;
uniform float focus_width = 0.20;
uniform float transition = 0.12;
uniform float max_blur = 7.0;
void fragment() {
	float screen_h = 1.0 / SCREEN_PIXEL_SIZE.y;
	float d = clamp((abs(UV.y - focus_center) - focus_width) / transition, 0.0, 1.0);
	float s = d * d * (3.0 - 2.0 * d);
	float r = max_blur * (screen_h / 1080.0) * s;
	vec3 col = texture(screen_tex, UV).rgb;
	if (r > 0.5) {
		vec2 px = SCREEN_PIXEL_SIZE * r;
		vec3 sum = col;
		sum += texture(screen_tex, UV + vec2(px.x, 0.0)).rgb;
		sum += texture(screen_tex, UV - vec2(px.x, 0.0)).rgb;
		sum += texture(screen_tex, UV + vec2(0.0, px.y)).rgb;
		sum += texture(screen_tex, UV - vec2(0.0, px.y)).rgb;
		sum += texture(screen_tex, UV + px * 0.7).rgb;
		sum += texture(screen_tex, UV - px * 0.7).rgb;
		sum += texture(screen_tex, UV + vec2(px.x, -px.y) * 0.7).rgb;
		sum += texture(screen_tex, UV + vec2(-px.x, px.y) * 0.7).rgb;
		col = sum / 9.0;
	}
	COLOR = vec4(col, 1.0);
}
"""

func _setup_tilt_shift_fallback() -> void:
	if RenderingServer.get_current_rendering_method() != "gl_compatibility":
		return
	var ui_layer := get_node_or_null(NodePath("UI")) as CanvasLayer
	if ui_layer:
		ui_layer.layer = 2 # The HUD must stay crisp above the blur.
	var layer := CanvasLayer.new()
	layer.name = "TiltShiftFallback"
	layer.layer = 1
	add_child(layer)
	var rect := ColorRect.new()
	rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var shader := Shader.new()
	shader.code = TILT_FALLBACK_SHADER
	var mat := ShaderMaterial.new()
	mat.shader = shader
	mat.set_shader_parameter("focus_center", TILT_CENTER)
	mat.set_shader_parameter("focus_width", TILT_WIDTH)
	mat.set_shader_parameter("transition", TILT_TRANSITION)
	mat.set_shader_parameter("max_blur", TILT_MAX_BLUR)
	rect.material = mat
	layer.add_child(rect)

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

## Swaps the hero's visible frame. The lit-sprite material holds its own
## copy of the texture (the sprite_texture shader parameter), so both
## the sprite and the material must move together.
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
	if _walking:
		var dir := Vector3(input_vec.x, 0, input_vec.y)
		player.global_position += dir * PLAYER_SPEED * delta
		# The phase follows the distance walked, not the clock: the old
		# time-based hop (abs(sin(t/90 ms)) * 0.05 on the node) ran at its
		# own rate whatever the speed, and lifted the blob shadow with
		# the body. The bounce now lives in the sprite offset (see
		# _animate_characters), so the shadow stays planted.
		_walk_distance += PLAYER_SPEED * delta * input_vec.length()
		var beat := int(_walk_distance / WALK_CYCLE_METERS * 4.0) % 4
		_set_walk_frame(beat)
		if input_vec.x > 0.1:
			_facing = 1
		elif input_vec.x < -0.1:
			_facing = -1
		player.flip_h = _facing < 0
	player.global_position.y = _ground_height(player.global_position.x, player.global_position.z) + 0.72
	var p := player.global_position
	p.x = clampf(p.x, -WORLD_X, WORLD_X)
	p.z = clampf(p.z, -WORLD_Z, WORLD_Z)
	for o in obstacles:
		var op: Vector2 = o["pos"]
		var d := Vector2(p.x, p.z) - op
		var min_d: float = o["r"] + 0.35
		if d.length() < min_d and d.length() > 0.001:
			d = d.normalized() * min_d
			p.x = op.x + d.x
			p.z = op.y + d.y
	player.global_position = p

## Render-frame character life. While walking: a two-beat bounce and a
## slight rock, both locked to the same distance phase as the leg
## frames. While standing: a slow breathing drift. Only the sprites'
## pixel offsets move — node positions (and with them the state hash,
## the camera target and the blob shadows) stay where gameplay put
## them. NPCs only breathe, each on its own phase.
func _animate_characters() -> void:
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

func _update_camera(delta: float) -> void:
	var target := player.global_position + Vector3(0, 7.2, 9.2)
	camera.global_position = camera.global_position.lerp(target, minf(delta * 4.0, 1.0))
	camera.look_at(player.global_position + Vector3(0, 0.9, 0), Vector3.UP)

func _apply_stage(st: Dictionary, _w: float) -> void:
	if sun:
		sun.rotation_degrees = st["sun_rot"]
		sun.light_color = st["sun_color"]
		sun.light_energy = st["sun_energy"]
	if env:
		env.background_color = st["bg"]
		env.ambient_light_color = st["amb"]
		env.ambient_light_energy = st["amb_e"]

func _update_stage(delta: float) -> void:
	var w := minf(delta * 1.2, 1.0)
	for key in ["sun_energy", "amb_e"]:
		stage_current[key] = lerpf(float(stage_current[key]), float(stage_target[key]), w)
	for key in ["sun_color", "bg", "amb"]:
		stage_current[key] = (stage_current[key] as Color).lerp(stage_target[key], w)
	stage_current["sun_rot"] = (stage_current["sun_rot"] as Vector3).lerp(stage_target["sun_rot"], w)
	_apply_stage(stage_current, w)

func _update_interactable() -> void:
	nearest_interactable = {}
	var best := 1.7
	for it in interactables:
		if it["kind"] == "shard" and it["node"] == null:
			continue
		var d: float = player.global_position.distance_to(it["pos"])
		if d < best:
			best = d
			nearest_interactable = it
	var label := ""
	if not dialogue_open and not nearest_interactable.is_empty():
		label = nearest_interactable.get("label", "")
	# The prompt chip carries the key as its caption; the action text (either
	# language, prefix stripped) is its value — and what the touch button
	# mirrors.
	var action := label.trim_prefix("E： ").trim_prefix("E: ")
	prompt_value.text = action
	prompt_chip.visible = not action.is_empty()
	if prompt_chip.visible:
		# Anchor-point offsets, never position: position is parent-space,
		# and the old prompt's position = (-w/2, -128) parked it off-screen
		# — it never once rendered (found in the B-501 UI pass, 2026-11-29;
		# the clear panel had the same bug, fixed there in 2026-11-20).
		prompt_chip.size = prompt_chip.get_combined_minimum_size()
		prompt_chip.offset_left = -prompt_chip.size.x / 2.0
		prompt_chip.offset_right = prompt_chip.size.x / 2.0
		prompt_chip.offset_top = -prompt_chip.size.y - 20
		prompt_chip.offset_bottom = -20
	if touch_controls:
		touch_controls.set_interact_text(action)

func _unhandled_input(event: InputEvent) -> void:
	if not _built:
		return
	if event.is_action_pressed("interact"):
		_do_interact()

## One interact press, from the keyboard, a tap on the title, or the touch
## button (B-1004): advance an open dialogue, else use what is in reach.
func _do_interact() -> void:
	if dialogue_open:
		_advance_dialogue()
		return
	if nearest_interactable.is_empty():
		return
	match nearest_interactable["kind"]:
		"npc":
			_open_dialogue(nearest_interactable["npc_name"], nearest_interactable["lines"])
		"shard":
			_collect_shard(nearest_interactable)
		"lantern":
			_touch_lantern()

## A world-motion panel open/close, or just the end-state visibility
## when juice is disabled (B-1112): the panel ends up shown or hidden
## exactly as the motion would leave it, only without the animation.
func _juice_motion(panel: Control, open: bool) -> void:
	if juice_enabled:
		UZUUIJuice.apply_world_motion(panel, WORLD, open)
	else:
		panel.visible = open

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
	if sound:
		sound.play(&"talk_blip", player.global_position)

func _collect_shard(it: Dictionary) -> void:
	shards += 1
	UZUTelemetry.checkpoint("shard_%d" % shards)
	juice_events.append("pickup")
	if sound:
		sound.play(&"pickup_shard", player.global_position)
	if juice_enabled:
		UZUJuice.impact(player, "pickup")
	if it["node"]:
		(it["node"] as Node).queue_free()
		it["node"] = null
	if it.get("glow"):
		(it["glow"] as Node).queue_free()
	if it.get("sparkles"):
		(it["sparkles"] as Node).queue_free()
	stage_target = stages[mini(shards, 3)].duplicate()
	if sound:
		sound.set_stage(mini(shards, 3))
	hud_shards.text = "%d / 3" % shards
	var icon := hud_shard_icons[shards - 1]
	icon.modulate = Color.WHITE # Collected: the shard lights up.
	if juice_enabled:
		UZUUIJuice.play_motion(icon, "press")
		UZUUIJuice.hover_pulse(hud_panel, 0.6, 0.25)
	if shards >= 3:
		_set_objective(HikariLang.t("objective_return"))
	else:
		_set_objective(HikariLang.t("objective_gather") % shards)

func _touch_lantern() -> void:
	if cleared:
		return
	if shards < 3:
		_open_dialogue(HikariLang.t("lantern_name"), [HikariLang.t("lantern_missing") % (3 - shards)])
		return
	cleared = true
	lantern_glow = 1.0
	UZUTelemetry.checkpoint("lantern_lit")
	juice_events.append("lantern")
	if sound:
		sound.play(&"lantern_ignite", lantern_pos + Vector3(0, 1.0, 0))
	if juice_enabled:
		UZUJuice.impact(player, "pickup", 1.5)
		UZUJuice.kick(0.7)
		UZUJuice.burst3d(self, lantern_pos + Vector3(0, 1.0, 0), Color(1.0, 0.8, 0.4), 1.4)
	UZUTelemetry.clear()
	var fireflies := UZULook.create_particles(UZULook.PARTICLES_FIREFLIES, Vector3(9, 2.5, 9))
	fireflies.position = Vector3(0, 1.2, -6.5)
	add_child(fireflies)
	_set_objective(HikariLang.t("objective_cleared"))
	await get_tree().create_timer(1.4).timeout
	# The clear text's first line is the heading; the rest is the body.
	var full := HikariLang.t("clear_text") % [int(play_seconds) / 60, int(play_seconds) % 60]
	var nl := full.find("\n")
	clear_title.text = full.substr(0, nl)
	clear_text.text = full.substr(nl + 1)
	clear_scrim.visible = true
	_fit(clear_panel)
	# Centre on the PRESET_CENTER anchor point via offsets. position is a
	# parent-space coordinate, so position = -size / 2 parked the panel in
	# the top-left corner with half of it off-screen (owner playtest,
	# 2026-11-20; reproduced in captures before this fix).
	clear_panel.offset_left = -clear_panel.size.x / 2.0
	clear_panel.offset_top = -clear_panel.size.y / 2.0
	clear_panel.offset_right = clear_panel.size.x / 2.0
	clear_panel.offset_bottom = clear_panel.size.y / 2.0
	_juice_motion(clear_panel, true)

func _set_objective(text: String) -> void:
	hud_objective.text = text
	_fit(hud_panel)

# ---------------------------------------------------------------- UI
#
# The UI is built with the UZUUI kit (B-1302) in the wafu world theme
# (B-1307): parchment frames with a vermilion accent, the segmented gauge
# for the shards, and the talk window with its name tag and blinking next
# mark. UZUUIWorld (open_on_ready off — the dialogue and clear panels start
# hidden and are opened by hand) gives the frames their moving sheen, and
# UZUUIJuice (B-1304) runs the opens, closes and the gauge count-up.

## A floating panel outside a container keeps the size it is given; fit it
## to its content.
func _fit(panel: PanelContainer) -> void:
	if panel:
		panel.size = panel.get_combined_minimum_size()

## Touch UI (B-1004) shows on touch devices; --uzu-touch-ui (a user arg) or
## the UZU_TOUCH_UI environment variable forces it, so the touch layout can
## be checked on a desktop and in captures.
func _touch_ui_enabled() -> bool:
	if OS.get_cmdline_user_args().has("--uzu-touch-ui"):
		return true
	if OS.get_environment("UZU_TOUCH_UI") == "1":
		return true
	return DisplayServer.is_touchscreen_available()

func _build_ui() -> void:
	var layer := CanvasLayer.new()
	layer.name = "UI"
	add_child(layer)
	ui_root = Control.new()
	ui_root.name = "UIRoot"
	ui_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	ui_root.mouse_filter = Control.MOUSE_FILTER_IGNORE # Clicks fall through to the game.
	ui_root.theme = UZUUI.create_world_theme(WORLD, {"font": FONT, "font_size": 19})
	layer.add_child(ui_root)

	# HUD: shard gauge and the objective, in one of the kit's panels.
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
	row.add_child(UZUUI.make_label(HikariLang.t("hud_title"), "heading"))
	# Shard icons, not a segmented gauge (B-1315): the gauge's segments
	# rendered as tofu blocks in the subset font. Each icon is the shard
	# sprite itself, dimmed until collected.
	var icons := HBoxContainer.new()
	icons.name = "ShardIcons"
	icons.add_theme_constant_override("separation", 4)
	icons.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	row.add_child(icons)
	var shard_tex := load("res://art/shard.png") as Texture2D
	for i in 3:
		var icon := TextureRect.new()
		icon.texture = shard_tex
		icon.custom_minimum_size = Vector2(24, 24)
		icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		icon.modulate = Color(0.3, 0.3, 0.3, 0.6) # Not collected yet: a dim silhouette.
		icons.add_child(icon)
		hud_shard_icons.append(icon)
	hud_shards = UZUUI.make_label("0 / 3", "body")
	row.add_child(hud_shards)
	hud_objective = UZUUI.make_label("", "body")
	hud_box.add_child(hud_objective)

	# The help line floats over the 3D world with no panel behind it, so
	# the kit's caption step carries the type, and the light colour +
	# shadow below (kept from the hand-tuned version) keep it readable
	# against the bright village — the theme's label colours are made
	# for sitting on panels.
	help_label = UZUUI.make_label(HikariLang.t("help"), "caption")
	help_label.set_anchors_preset(Control.PRESET_BOTTOM_LEFT)
	help_label.position = Vector2(18, -32)
	help_label.size = Vector2(480, 22)
	help_label.add_theme_color_override("font_color", Color(0.98, 0.94, 0.85))
	help_label.add_theme_color_override("font_shadow_color", Color(0.05, 0.04, 0.03, 0.9))
	help_label.add_theme_constant_override("shadow_offset_x", 1)
	help_label.add_theme_constant_override("shadow_offset_y", 1)
	ui_root.add_child(help_label)

	# The prompt: the kit's status chip (key caption + action value),
	# centred at the bottom. Its offsets are set per frame in
	# _update_interactable (see there for the off-screen bug this fixes).
	prompt_chip = UZUUI.make_status_chip("E", "") as PanelContainer
	prompt_chip.name = "Prompt"
	prompt_chip.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	prompt_chip.visible = false
	ui_root.add_child(prompt_chip)
	prompt_value = prompt_chip.get_node("Box/Value") as Label

	# Dialogue: the kit's talk window (name tag, framed window, next mark).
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
	# No font-size override here: the talk window's line already carries
	# the kit's body type step (UZUBodyLabel); the old ad-hoc 21px
	# override fought the type scale (B-501 UI pass, 2026-11-29).

	# Clear screen: a dim scrim (UZUUI has no scrim part — make_backdrop
	# is a composed art background, not a dim — so a plain ColorRect
	# fills the gap) and the kit's panel holding a title-step heading
	# over a body-step text, both centred.
	clear_scrim = ColorRect.new()
	clear_scrim.name = "ClearScrim"
	clear_scrim.color = Color(0.02, 0.02, 0.05, 0.55)
	clear_scrim.set_anchors_preset(Control.PRESET_FULL_RECT)
	clear_scrim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	clear_scrim.visible = false
	ui_root.add_child(clear_scrim)
	var clear_box := VBoxContainer.new()
	clear_box.add_theme_constant_override("separation", 10)
	clear_title = UZUUI.make_label("", "title")
	clear_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	clear_box.add_child(clear_title)
	clear_text = UZUUI.make_label("", "body")
	clear_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	clear_box.add_child(clear_text)
	clear_panel = UZUUI.make_panel(clear_box) as PanelContainer
	clear_panel.name = "Clear"
	clear_panel.set_anchors_preset(Control.PRESET_CENTER)
	clear_panel.visible = false
	ui_root.add_child(clear_panel)

	if _touch_ui_enabled():
		touch_controls = TouchControls.new()
		ui_root.add_child(touch_controls)
		touch_controls.interact_pressed.connect(_do_interact)
		help_label.text = "左スティック： 移動　ボタン： 話す・拾う・灯す"

	# The world's motion, without the ready-opening (the HUD opens itself
	# below; dialogue and clear open from the game events).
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
