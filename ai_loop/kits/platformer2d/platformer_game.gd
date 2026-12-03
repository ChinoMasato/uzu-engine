extends Node2D
## 2D platformer kit game root (B-2401): builds a level from the level
## spec (platformer_level.json, format uzu-platformer-level/1 -- the same
## file the reachability gate B-2402 checks), spawns the kit player and
## collectibles, counts pickups on a HUD, and judges the clear: when every
## collectible is taken it shows the clear time and offers a retry.
##
## Platforms are StaticBody2D with a drawn rectangle; the player start is
## a spot on the spec's start platform with clear headroom (B-2404: the
## quality evaluation found a kit game spawning directly under a
## platform, so the first jump head-bumped). If platformer_level.json is
## missing, a small built-in level is used so the scene still runs.
##
## Presentation defaults (B-2404): a vertical-gradient background (the
## spec's "background" {top, bottom} hex colours, kit defaults in
## platformer_kit.BACKGROUND and presets/game/platformer2d.json), a
## large outlined HUD counter pinned to the top-left, and the clear
## message as a centred overlay on a dim panel -- never a small label
## left wherever platforms happen to be.
##
## Named look and pickup feedback (B-2405): the spec's "look" section
## (kit defaults in platformer_kit.LOOK, published in the same preset)
## fixes the platform body and lit top edge, the player's body with a
## pale belly and dark eyes that face the move direction, the
## collectibles' colours and the clear accent. Collecting an item
## spawns the kit's pickup effect at the item's spot and pops the
## player and the HUD counter -- feedback the game gets by default,
## not by remembering another call.

const PlayerScript := preload("res://platformer_kit/player.gd")
const CollectibleScript := preload("res://platformer_kit/collectible.gd")
const PickupEffectScript := preload("res://platformer_kit/pickup_effect.gd")

const DEFAULT_BACKGROUND := {"top": "#1b2a4a", "bottom": "#3f6d9e"}

const DEFAULT_LOOK := {
	"name": "hikari",
	"platform": "#6b4f35",
	"platform_top": "#c99a5b",
	"player": "#57c8ff",
	"player_belly": "#d8f4ff",
	"player_eye": "#12242f",
	"collectible_core": "#fff3b0",
	"collectible_glow": "#ffd94d",
	"clear_accent": "#ffd94d",
}

var total := 0
var collected_count := 0
var elapsed := 0.0
var cleared := false
var count_label: Label
var clear_label: Label
var clear_panel: ColorRect
var look: Dictionary = {}
var player_node: CharacterBody2D
var player_visual: Node2D
var facing := 1.0
var pop := 0.0
var label_pop := 0.0


func _ready() -> void:
	var spec := _load_spec()
	_build(spec)


func _load_spec() -> Dictionary:
	var path := "res://platformer_level.json"
	if FileAccess.file_exists(path):
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
		if typeof(parsed) == TYPE_DICTIONARY:
			return parsed
	return {
		"physics": {"move_speed": 240.0, "jump_velocity": -620.0, "gravity": 1200.0},
		"platforms": [{"x": 40, "y": 600, "w": 1080}],
		"collectibles": [{"x": 560, "y": 540}],
		"start_platform": 0,
	}


func _build(spec: Dictionary) -> void:
	look = _look_of(spec)
	_add_background(spec)
	var platforms: Array = spec.get("platforms", [])
	for p in platforms:
		_add_platform(float(p["x"]), float(p["y"]), float(p["w"]))
	var start := _pick_start(platforms, int(spec.get("start_platform", 0)))
	var player := CharacterBody2D.new()
	player.set_script(PlayerScript)
	player.position = start
	var pshape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(28, 36)
	pshape.shape = rect
	player.add_child(pshape)
	player_visual = _make_player_visual()
	player.add_child(player_visual)
	add_child(player)
	player.start_position = start
	player_node = player
	for c in spec.get("collectibles", []):
		var item := Area2D.new()
		item.set_script(CollectibleScript)
		item.position = Vector2(float(c["x"]), float(c["y"]))
		item.core_color = _look_color("collectible_core")
		item.glow_color = _look_color("collectible_glow")
		item.collected.connect(_on_collected)
		add_child(item)
		total += 1
	var layer := CanvasLayer.new()
	add_child(layer)
	count_label = Label.new()
	count_label.position = Vector2(16, 12)
	count_label.add_theme_font_size_override("font_size", 28)
	count_label.add_theme_color_override("font_color", Color.WHITE)
	count_label.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.85))
	count_label.add_theme_constant_override("outline_size", 8)
	layer.add_child(count_label)
	clear_panel = ColorRect.new()
	clear_panel.color = Color(0, 0, 0, 0.55)
	clear_panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	clear_panel.visible = false
	layer.add_child(clear_panel)
	clear_label = Label.new()
	clear_label.set_anchors_preset(Control.PRESET_FULL_RECT)
	clear_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	clear_label.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	clear_label.add_theme_font_size_override("font_size", 44)
	clear_label.add_theme_color_override("font_color", _look_color("clear_accent"))
	clear_label.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.85))
	clear_label.add_theme_constant_override("outline_size", 10)
	clear_label.visible = false
	layer.add_child(clear_label)
	_update_count()


func _look_of(spec: Dictionary) -> Dictionary:
	var merged := DEFAULT_LOOK.duplicate()
	var over: Dictionary = spec.get("look", {})
	for key in over:
		merged[key] = over[key]
	return merged


func _look_color(key: String) -> Color:
	return Color.html(str(look.get(key, DEFAULT_LOOK[key])))


func _circle_polygon(centre: Vector2, radius: float, points: int = 12) -> PackedVector2Array:
	var out := PackedVector2Array()
	for i in range(points):
		var a := TAU * float(i) / float(points)
		out.append(centre + Vector2(cos(a), sin(a)) * radius)
	return out


func _make_player_visual() -> Node2D:
	"""The look's player (B-2405): a rounded body in the look's player
	colour, a pale belly patch and two dark eyes toward the facing
	side. Everything hangs under one Node2D so the game can flip it
	with the move direction and pop it on a pickup, presentation only
	-- the collision shape is a sibling and never scales."""
	var root := Node2D.new()
	var body := Polygon2D.new()
	body.polygon = PackedVector2Array([
		Vector2(-11, -17), Vector2(11, -17), Vector2(14, -8), Vector2(14, 10),
		Vector2(10, 17), Vector2(-10, 17), Vector2(-14, 10), Vector2(-14, -8)])
	body.color = _look_color("player")
	root.add_child(body)
	var belly := Polygon2D.new()
	belly.polygon = _circle_polygon(Vector2(1, 7), 6.5)
	belly.scale = Vector2(1.0, 1.25)
	belly.color = _look_color("player_belly")
	root.add_child(belly)
	for ex in [4.5, 11.0]:
		var eye := Polygon2D.new()
		eye.polygon = _circle_polygon(Vector2(ex, -6), 2.6)
		eye.color = _look_color("player_eye")
		root.add_child(eye)
	return root


func _add_background(spec: Dictionary) -> void:
	var bg: Dictionary = spec.get("background", {})
	var top := Color.html(str(bg.get("top", DEFAULT_BACKGROUND["top"])))
	var bottom := Color.html(str(bg.get("bottom", DEFAULT_BACKGROUND["bottom"])))
	var gradient := Gradient.new()
	gradient.set_color(0, top)
	gradient.set_color(1, bottom)
	var texture := GradientTexture2D.new()
	texture.gradient = gradient
	texture.fill_from = Vector2(0.5, 0.0)
	texture.fill_to = Vector2(0.5, 1.0)
	texture.width = 16
	texture.height = 256
	var rect := TextureRect.new()
	rect.texture = texture
	rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	rect.stretch_mode = TextureRect.STRETCH_SCALE
	var layer := CanvasLayer.new()
	layer.layer = -1
	layer.add_child(rect)
	add_child(layer)


func _pick_start(platforms: Array, start_index: int) -> Vector2:
	"""Player start: a spot on the start platform with nothing overhead
	within jump reach, so the first jump never head-bumps (B-2404).
	Candidates fan out from the platform centre toward both edges."""
	if start_index < 0 or start_index >= platforms.size():
		return Vector2(120, 560)
	var sp: Dictionary = platforms[start_index]
	var top := float(sp["y"])
	var x0 := float(sp["x"])
	var w := float(sp["w"])
	var offsets: Array = [0.0]
	var step := 40.0
	while step < w / 2.0:
		offsets.append(step)
		offsets.append(-step)
		step += 40.0
	for off in offsets:
		var cx := clampf(x0 + w / 2.0 + float(off), x0 + 20.0, x0 + w - 20.0)
		if _headroom_clear(platforms, start_index, cx, top):
			return Vector2(cx, top - 40.0)
	return Vector2(x0 + w / 2.0, top - 40.0)


func _headroom_clear(platforms: Array, self_index: int, cx: float, top: float) -> bool:
	for j in range(platforms.size()):
		if j == self_index:
			continue
		var p: Dictionary = platforms[j]
		var py := float(p["y"])
		if py < top and py > top - 200.0:
			if cx + 14.0 > float(p["x"]) and cx - 14.0 < float(p["x"]) + float(p["w"]):
				return false
	return true


func _add_platform(x: float, y: float, w: float) -> void:
	var body := StaticBody2D.new()
	body.position = Vector2(x + w / 2.0, y + 10.0)
	var shape := CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(w, 20)
	shape.shape = rect
	body.add_child(shape)
	var visual := Polygon2D.new()
	visual.polygon = PackedVector2Array([Vector2(-w / 2, -10), Vector2(w / 2, -10), Vector2(w / 2, 10), Vector2(-w / 2, 10)])
	visual.color = _look_color("platform")
	body.add_child(visual)
	var top := Polygon2D.new()
	top.polygon = PackedVector2Array([Vector2(-w / 2, -10), Vector2(w / 2, -10), Vector2(w / 2, -5), Vector2(-w / 2, -5)])
	top.color = _look_color("platform_top")
	body.add_child(top)
	add_child(body)


func _process(delta: float) -> void:
	if not cleared:
		elapsed += delta
	if cleared and Input.is_physical_key_pressed(KEY_R):
		get_tree().reload_current_scene()
	_update_presentation(delta)


func _update_presentation(delta: float) -> void:
	"""Facing flip and the pickup pops (B-2405). Visual only: the
	player's collision and physics are never scaled or moved here."""
	if player_node != null and absf(player_node.velocity.x) > 1.0:
		facing = signf(player_node.velocity.x)
	pop = maxf(0.0, pop - delta / 0.25)
	label_pop = maxf(0.0, label_pop - delta / 0.3)
	if player_visual != null:
		player_visual.scale = Vector2(facing * (1.0 + 0.18 * pop), 1.0 - 0.12 * pop)
	if count_label != null:
		var s := 1.0 + 0.3 * label_pop
		count_label.scale = Vector2(s, s)


func _on_collected(item: Node) -> void:
	_spawn_pickup_effect(item.global_position)
	pop = 1.0
	label_pop = 1.0
	collected_count += 1
	_update_count()
	if collected_count >= total and total > 0:
		cleared = true
		clear_label.text = "CLEAR!  time: %.1f s\npress R to retry" % elapsed
		clear_panel.visible = true
		clear_label.visible = true


func _spawn_pickup_effect(at: Vector2) -> void:
	var fx := Node2D.new()
	fx.set_script(PickupEffectScript)
	fx.position = at
	fx.core_color = _look_color("collectible_core")
	fx.glow_color = _look_color("collectible_glow")
	add_child(fx)


func _update_count() -> void:
	count_label.text = "collected: %d / %d" % [collected_count, total]
	count_label.pivot_offset = Vector2(70, 20)
