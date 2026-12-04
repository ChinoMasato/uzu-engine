extends Control
## 3D platformer kit title screen (B-2406): game title, how to play
## and a start button. Enter / Space or the button starts the game.
## The layout is a full-rect CenterContainer with a centred column,
## so every element stays inside the viewport by construction (the
## layout discipline B-2408 verifies).

var _started := false


func _ready() -> void:
	var bg := ColorRect.new()
	bg.color = Color(0.08, 0.11, 0.2)
	bg.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(bg)
	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(center)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 24)
	center.add_child(column)
	var title := Label.new()
	title.name = "TitleLabel"
	title.text = "ひかり集め3D"
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title.add_theme_font_size_override("font_size", 56)
	title.add_theme_color_override("font_color", Color(1.0, 0.9, 0.55))
	column.add_child(title)
	var info := Label.new()
	info.name = "InfoLabel"
	info.text = "光を 10 個集めよう\nWASD / 矢印キーで移動、Space でジャンプ"
	info.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	info.add_theme_font_size_override("font_size", 22)
	info.add_theme_color_override("font_color", Color.WHITE)
	column.add_child(info)
	var button := Button.new()
	button.name = "StartButton"
	button.text = "スタート"
	button.custom_minimum_size = Vector2(240, 60)
	button.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	button.add_theme_font_size_override("font_size", 26)
	button.pressed.connect(_start)
	column.add_child(button)
	button.grab_focus()


func _process(_delta: float) -> void:
	if _started:
		return
	if Input.is_physical_key_pressed(KEY_ENTER) \
			or Input.is_physical_key_pressed(KEY_KP_ENTER) \
			or Input.is_physical_key_pressed(KEY_SPACE):
		_start()


func _start() -> void:
	if _started:
		return
	_started = true
	get_tree().change_scene_to_file("res://main.tscn")
