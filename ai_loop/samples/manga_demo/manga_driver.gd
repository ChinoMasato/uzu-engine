class_name MangaDriver
extends Node
## Engine-side driver for the manga direction kit (B-1811).
##
## Consumes a sequence spec (uzu-manga-sequence/1, see
## ai_loop/manga_direction.py) and its expanded plan
## (uzu-manga-direction/1), and drives the overlay effects frame by
## frame on the physics tick:
##
##   speed-lines / effect-lines : radial strokes on a MangaOverlay
##   impact-frame               : full-screen flash + hit-stop
##   panel-transition           : black bars closing / opening
##   onomatopoeia               : popping text label
##   screen-shake               : deterministic offset on `shake_offset`
##
## Hit-stop contract: on the plan's hitstop frames the world must
## freeze. Consumers advance their world from `world_frame` (which
## does not advance on hitstop frames) instead of counting ticks
## themselves, and apply `shake_offset` to their camera or world
## root. Deterministic: the shake uses a per-frame seed, so a replay
## reproduces the same offsets.

signal effect_started(effect_id: String, frame: int)
signal effect_ended(effect_id: String, frame: int)

var frame := 0  # Raw physics frames since load.
var world_frame := 0  # Frames excluding hit-stop (the world's clock).
var shake_offset := Vector2.ZERO

var _events: Array = []
var _hitstop := {}
var _active := {}

var _layer: CanvasLayer
var _flash: ColorRect
var _overlay: MangaOverlay
var _panels: Array = []
var _label: Label


func load_sequence(sequence_path: String, plan_path: String = "") -> void:
	var seq_text := FileAccess.get_file_as_string(sequence_path)
	var seq: Dictionary = JSON.parse_string(seq_text)
	_events = seq.get("events", [])
	if plan_path != "" and FileAccess.file_exists(plan_path):
		var plan: Dictionary = JSON.parse_string(
			FileAccess.get_file_as_string(plan_path))
		for f in plan.get("hitstop_frames", []):
			_hitstop[int(f)] = true
	else:
		# Derive hit-stop from the sequence itself (same rule as the
		# Python planner: impact frames hold for hitstop_frames).
		for ev in _events:
			if ev.get("effect") == "impact-frame":
				var p: Dictionary = ev.get("params", {})
				var start := int(ev.get("start_frame", 0))
				var hold := int(p.get("hitstop_frames", 0))
				for k in range(start, start + int(p.get("duration_frames", 1)) + hold):
					_hitstop[k] = true
	_build_overlay()


func is_hitstop(f: int) -> bool:
	return _hitstop.has(f)


func _build_overlay() -> void:
	_layer = CanvasLayer.new()
	_layer.layer = 100
	add_child(_layer)
	_overlay = MangaOverlay.new()
	_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_layer.add_child(_overlay)
	for i in 8:
		var strip := ColorRect.new()
		strip.color = Color(0, 0, 0)
		strip.mouse_filter = Control.MOUSE_FILTER_IGNORE
		strip.visible = false
		_layer.add_child(strip)
		_panels.append(strip)
	_flash = ColorRect.new()
	_flash.set_anchors_preset(Control.PRESET_FULL_RECT)
	_flash.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_flash.visible = false
	_layer.add_child(_flash)
	_label = Label.new()
	_label.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_label.visible = false
	_label.add_theme_font_size_override("font_size", 64)
	_label.add_theme_color_override("font_color", Color(0.08, 0.08, 0.1))
	_label.add_theme_color_override("font_outline_color", Color(1, 1, 1))
	_label.add_theme_constant_override("outline_size", 10)
	_layer.add_child(_label)


func _physics_process(_delta: float) -> void:
	frame += 1
	if not is_hitstop(frame):
		world_frame += 1
	_update_effects()


func _update_effects() -> void:
	shake_offset = Vector2.ZERO
	_flash.visible = false
	_overlay.lines_visible = false
	_label.visible = false
	for strip in _panels:
		strip.visible = false
	var now_active := {}
	for ev in _events:
		var effect := String(ev.get("effect", ""))
		var start := int(ev.get("start_frame", 0))
		var p: Dictionary = ev.get("params", {})
		var duration := int(p.get("duration_frames", 1))
		if effect == "impact-frame":
			duration = maxi(duration, 1)
		if frame < start or frame >= start + duration:
			continue
		now_active[effect] = true
		var t := float(frame - start) / float(maxi(duration, 1))
		match effect:
			"impact-frame":
				var col := Color(1, 1, 1) if String(p.get("color", "white")) == "white" else Color(0, 0, 0)
				_flash.color = Color(col.r, col.g, col.b,
					1.0 if frame == start else 1.0 - t)
				_flash.visible = true
			"speed-lines", "effect-lines":
				var region: Array = p.get("region", [0.0, 0.0, 1.0, 1.0])
				_overlay.lines_focus = Vector2(
					float(region[0]) + float(region[2]) * 0.5,
					float(region[1]) + float(region[3]) * 0.5)
				var drive := float(p.get("density", p.get("strength", 0.6)))
				_overlay.lines_count = int(12.0 + drive * 36.0)
				_overlay.lines_length = 0.45
				_overlay.lines_alpha = (0.35 + 0.65 * drive) * sin(PI * clampf(t, 0.0, 1.0))
				_overlay.lines_seed = start
				_overlay.lines_visible = true
			"onomatopoeia":
				_label.text = String(p.get("text", "DON!"))
				var rect: Array = p.get("position", [0.4, 0.4, 0.2, 0.2])
				var vp := get_viewport().get_visible_rect().size
				var center := Vector2(
					(float(rect[0]) + float(rect[2]) * 0.5) * vp.x,
					(float(rect[1]) + float(rect[3]) * 0.5) * vp.y)
				_label.position = center - _label.size * 0.5
				var s_from := float(p.get("scale_from", 0.5))
				var s_to := float(p.get("scale_to", 1.2))
				var pop := s_to
				if t < 0.25:
					pop = lerpf(s_from, s_to * 1.15, t / 0.25)  # Overshoot.
				elif t < 0.5:
					pop = lerpf(s_to * 1.15, s_to, (t - 0.25) / 0.25)
				_label.scale = Vector2.ONE * pop
				_label.rotation = deg_to_rad(-6.0)
				_label.modulate.a = 1.0 if t < 0.75 else 1.0 - (t - 0.75) / 0.25
				_label.visible = true
			"screen-shake":
				var mag := float(p.get("amplitude_px", 8.0)) * (1.0 - t)
				var rng := RandomNumberGenerator.new()
				rng.seed = frame * 31 + 7
				shake_offset = Vector2(rng.randf_range(-mag, mag), rng.randf_range(-mag, mag))
			"panel-transition":
				var count := clampi(int(p.get("panels", 4)), 2, 8)
				var vp2 := get_viewport().get_visible_rect().size
				var strip_w := vp2.x / float(count)
				var envelope := sin(PI * clampf(t, 0.0, 1.0))
				for i in count:
					var strip: ColorRect = _panels[i]
					var cov := clampf(envelope * 1.4 - float(i) * 0.05, 0.0, 1.0)
					strip.position = Vector2(strip_w * float(i), 0)
					strip.size = Vector2(strip_w * cov, vp2.y)
					strip.visible = cov > 0.01
	for effect in now_active:
		if not _active.has(effect):
			effect_started.emit(effect, frame)
	for effect in _active:
		if not now_active.has(effect):
			effect_ended.emit(effect, frame)
	_active = now_active
	_overlay.queue_redraw()
