class_name MangaOverlay
extends Control
## Drawing surface for the line-based manga effects (B-1811).
## MangaDriver sets the state each physics frame and calls
## queue_redraw(); _draw renders speed lines / effect lines as
## deterministic pseudo-random strokes (seeded, so replays match).

var lines_visible := false
var lines_focus := Vector2(0.5, 0.5)  # Normalised screen position.
var lines_count := 24
var lines_length := 0.45  # Fraction of the half-diagonal.
var lines_alpha := 0.0
var lines_seed := 1


func _draw() -> void:
	if not lines_visible or lines_alpha <= 0.01:
		return
	var rect := get_rect()
	var focus := Vector2(lines_focus.x * rect.size.x, lines_focus.y * rect.size.y)
	var rng := RandomNumberGenerator.new()
	rng.seed = lines_seed * 7919 + lines_count
	var max_r := rect.size.length() * 0.5 * (0.6 + lines_length)
	var color := Color(0.05, 0.05, 0.08, lines_alpha)
	for i in lines_count:
		var angle := rng.randf_range(0.0, TAU)
		var dir := Vector2(cos(angle), sin(angle))
		var r0 := max_r * rng.randf_range(0.35, 0.55)
		var r1 := r0 + max_r * rng.randf_range(0.3, 0.6) * lines_length + 12.0
		var width := rng.randf_range(1.5, 3.5)
		draw_line(focus + dir * r0, focus + dir * r1, color, width)
