extends Node2D
## 2D platformer kit game root (B-2401): builds a level from the level
## spec (platformer_level.json, format uzu-platformer-level/1 -- the same
## file the reachability gate B-2402 checks), spawns the kit player and
## collectibles, counts pickups on a HUD, and judges the clear: when every
## collectible is taken it shows the clear time and offers a retry.
##
## Platforms are StaticBody2D with a drawn rectangle; the player start is
## the centre of the spec's start platform. If platformer_level.json is
## missing, a small built-in level is used so the scene still runs.

const PlayerScript := preload("res://platformer_kit/player.gd")
const CollectibleScript := preload("res://platformer_kit/collectible.gd")

var total := 0
var collected_count := 0
var elapsed := 0.0
var cleared := false
var count_label: Label
var clear_label: Label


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
	var platforms: Array = spec.get("platforms", [])
	for p in platforms:
		_add_platform(float(p["x"]), float(p["y"]), float(p["w"]))
	var start_index := int(spec.get("start_platform", 0))
	var start := Vector2(120, 560)
	if start_index >= 0 and start_index < platforms.size():
		var sp: Dictionary = platforms[start_index]
		start = Vector2(float(sp["x"]) + float(sp["w"]) / 2.0, float(sp["y"]) - 40.0)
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
	layer.add_child(count_label)
	clear_label = Label.new()
	clear_label.position = Vector2(360, 240)
	clear_label.visible = false
	layer.add_child(clear_label)
	_update_count()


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
		clear_label.visible = true


func _update_count() -> void:
	count_label.text = "collected: %d / %d" % [collected_count, total]
