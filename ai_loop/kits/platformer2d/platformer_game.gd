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

const PlayerScript := preload("res://platformer_kit/player.gd")
const CollectibleScript := preload("res://platformer_kit/collectible.gd")

const DEFAULT_BACKGROUND := {"top": "#1b2a4a", "bottom": "#3f6d9e"}

var total := 0
var collected_count := 0
var elapsed := 0.0
var cleared := false
var count_label: Label
var clear_label: Label
var clear_panel: ColorRect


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
	var pvisual := Polygon2D.new()
	pvisual.polygon = PackedVector2Array([Vector2(-14, -18), Vector2(14, -18), Vector2(14, 18), Vector2(-14, 18)])
	pvisual.color = Color(0.35, 0.75, 1.0)
	player.add_child(pvisual)
	add_child(player)
	player.start_position = start
	for c in spec.get("collectibles", []):
		var item := Area2D.new()
		item.set_script(CollectibleScript)
		item.position = Vector2(float(c["x"]), float(c["y"]))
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
	clear_label.add_theme_color_override("font_color", Color.WHITE)
	clear_label.add_theme_color_override("font_outline_color", Color(0, 0, 0, 0.85))
	clear_label.add_theme_constant_override("outline_size", 10)
	clear_label.visible = false
	layer.add_child(clear_label)
	_update_count()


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
	visual.color = Color(0.45, 0.4, 0.38)
	body.add_child(visual)
	add_child(body)


func _process(delta: float) -> void:
	if not cleared:
		elapsed += delta
	if cleared and Input.is_physical_key_pressed(KEY_R):
		get_tree().reload_current_scene()


func _on_collected(_item: Node) -> void:
	collected_count += 1
	_update_count()
	if collected_count >= total and total > 0:
		cleared = true
		clear_label.text = "CLEAR!  time: %.1f s\npress R to retry" % elapsed
		clear_panel.visible = true
		clear_label.visible = true


func _update_count() -> void:
	count_label.text = "collected: %d / %d" % [collected_count, total]
