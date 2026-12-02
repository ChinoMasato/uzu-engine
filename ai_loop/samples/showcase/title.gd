extends Node3D
## Title screen: a U.ZU Picture (one illustration + depth map, turned into
## a lit parallax relief by the engine) under a UZUUI overlay.
##
## The overlay deliberately uses a different UI world than the game HUD:
## the title is "fantasy" (leather and gold), the HUD is "wafu" — the
## kit's worlds are the first feature on the tour, before the game even
## starts. UZUUIWorld opens the plaques with the fantasy world's motion.

const InputSetup := preload("res://input_setup.gd")
const FONT := preload("res://art/game_font.ttf")
const MAIN_SCENE := "res://main.tscn"
const TITLE_WORLD := "fantasy"

var _hint: Control
var _loading_label: Label
var _loading := false

const TITLE_GOLD := Color(0.98, 0.87, 0.58)
const TITLE_OUTLINE := Color(0.09, 0.06, 0.02, 0.95)
const SUBTITLE_COLOR := Color(0.93, 0.90, 0.83)
const HINT_COLOR := Color(0.96, 0.94, 0.89)

func _style_logo_label(l: Label, color: Color, outline_size: int) -> void:
	l.add_theme_color_override("font_color", color)
	l.add_theme_color_override("font_outline_color", TITLE_OUTLINE)
	l.add_theme_constant_override("outline_size", outline_size)
	l.add_theme_color_override("font_shadow_color", Color(0.05, 0.03, 0.01, 0.85))
	l.add_theme_constant_override("shadow_offset_x", 2)
	l.add_theme_constant_override("shadow_offset_y", 3)

func _ready() -> void:
	InputSetup.setup()
	# Fallback: the flat illustration on a quad behind the UZUPicture
	# relief, so the title still shows the art where the picture's
	# shaders do not run.
	var flat := Sprite3D.new()
	flat.texture = load("res://title/art.png")
	flat.pixel_size = 0.0177
	flat.position = Vector3(0, 0, -0.6)
	add_child(flat)

	var layer := CanvasLayer.new()
	add_child(layer)
	var ui_root := Control.new()
	ui_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	ui_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	ui_root.theme = UZUUI.create_world_theme(TITLE_WORLD, {"font": FONT, "font_size": 19})
	layer.add_child(ui_root)

	# Title plaque: the kit's panel, opened by the world's motion below.
	var title_box := VBoxContainer.new()
	title_box.add_theme_constant_override("separation", 2)
	var title_label := UZUUI.make_label("ルーメン・フェスト", "title")
	title_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_style_logo_label(title_label, TITLE_GOLD, 10)
	title_box.add_child(title_label)
	var sub_label := UZUUI.make_label("LUMEN FEST — 光の万博", "body")
	sub_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_style_logo_label(sub_label, SUBTITLE_COLOR, 5)
	title_box.add_child(sub_label)
	var title_panel := UZUUI.make_panel(title_box) as PanelContainer
	title_panel.name = "TitlePlaque"
	title_panel.set_anchors_preset(Control.PRESET_CENTER_TOP)
	title_panel.position = Vector2(-260, 64)
	title_panel.size = Vector2(520, 120)
	ui_root.add_child(title_panel)

	# Start hint plaque, pulsing until pressed.
	var hint_box := VBoxContainer.new()
	var hint_label := UZUUI.make_label("E / Space： はじめる", "body")
	hint_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_style_logo_label(hint_label, HINT_COLOR, 5)
	hint_box.add_child(hint_label)
	_hint = UZUUI.make_panel(hint_box) as PanelContainer
	_hint.name = "Hint"
	_hint.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	_hint.position = Vector2(-170, -110)
	_hint.size = Vector2(340, 52)
	ui_root.add_child(_hint)

	# The world's motion opens both plaques on ready.
	var motion := UZUUIWorld.new()
	motion.name = "WorldMotion"
	motion.world = TITLE_WORLD
	ui_root.add_child(motion)

	_loading_label = Label.new()
	_loading_label.text = "読み込み中…"
	_loading_label.add_theme_font_override("font", FONT)
	_loading_label.add_theme_font_size_override("font_size", 30)
	_loading_label.add_theme_color_override("font_color", Color(0.98, 0.94, 0.85))
	_loading_label.add_theme_color_override("font_shadow_color", Color(0.05, 0.04, 0.03, 0.9))
	_loading_label.add_theme_constant_override("shadow_offset_x", 2)
	_loading_label.add_theme_constant_override("shadow_offset_y", 2)
	_loading_label.set_anchors_preset(Control.PRESET_CENTER)
	_loading_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_loading_label.offset_left = -160
	_loading_label.offset_top = 150
	_loading_label.offset_right = 160
	_loading_label.offset_bottom = 194
	_loading_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_loading_label.visible = false
	layer.add_child(_loading_label)

	# Warm the loader while the title is on screen.
	ResourceLoader.load_threaded_request(MAIN_SCENE)

func _process(_delta: float) -> void:
	if _loading:
		match ResourceLoader.load_threaded_get_status(MAIN_SCENE):
			ResourceLoader.THREAD_LOAD_LOADED:
				var packed := ResourceLoader.load_threaded_get(MAIN_SCENE) as PackedScene
				_loading = false
				if packed:
					get_tree().change_scene_to_packed(packed)
				else:
					get_tree().change_scene_to_file(MAIN_SCENE)
			ResourceLoader.THREAD_LOAD_FAILED, ResourceLoader.THREAD_LOAD_INVALID_RESOURCE:
				_loading = false
				get_tree().change_scene_to_file(MAIN_SCENE)
	elif _hint:
		var pulse := 0.62 + 0.38 * sin(Time.get_ticks_msec() / 420.0)
		_hint.modulate.a = pulse

func _input(event: InputEvent) -> void:
	if _loading:
		return
	var start := event.is_action_pressed("interact") or event.is_action_pressed("jump")
	if event is InputEventScreenTouch and (event as InputEventScreenTouch).pressed:
		start = true
	if event is InputEventMouseButton and (event as InputEventMouseButton).pressed:
		start = true
	if start:
		_loading = true
		UZUSfx.play(self, UZUSfx.generate_preset("blip"))
		if _hint:
			_hint.modulate.a = 1.0
			_hint.visible = false
		_loading_label.visible = true
		if ResourceLoader.load_threaded_get_status(MAIN_SCENE) == ResourceLoader.THREAD_LOAD_INVALID_RESOURCE:
			if ResourceLoader.load_threaded_request(MAIN_SCENE) != OK:
				_loading = false
				get_tree().change_scene_to_file(MAIN_SCENE)
