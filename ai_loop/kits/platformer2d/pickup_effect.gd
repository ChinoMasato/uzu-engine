extends Node2D
## 2D platformer kit pickup effect (B-2405): the code-drawn feedback
## burst the game spawns where a collectible was taken -- an expanding
## ring, a fading flash disc and a ring of sparks that drift outward
## and up -- then it frees itself. Pure _draw animation, no textures
## and no fork-only API, so the kit stays plain GDScript that also
## runs on stock Godot (the reason UZUJuice is not used here; see
## platformer_kit.py). It is presentation only: it has no collision
## and never touches the player, the item or the level state.
##
## Lifetime is DURATION, published as pickup_effect_seconds in
## ai_loop/presets/game/platformer2d.json (platformer_kit.LOOK_ANIM).

const DURATION := 0.45
const SPARKS := 8

var core_color := Color.html("#fff3b0")
var glow_color := Color.html("#ffd94d")

var _t := 0.0


func _process(delta: float) -> void:
	_t += delta
	if _t >= DURATION:
		queue_free()
		return
	queue_redraw()


func _draw() -> void:
	var p := clampf(_t / DURATION, 0.0, 1.0)
	var fade := 1.0 - p
	var flash := glow_color
	flash.a = 0.55 * fade
	draw_circle(Vector2.ZERO, 17.0 * (1.0 - 0.4 * p), flash)
	var ring := core_color
	ring.a = fade
	draw_arc(Vector2.ZERO, 6.0 + 36.0 * p, 0.0, TAU, 40, ring, 3.0)
	for i in range(SPARKS):
		var angle := TAU * float(i) / float(SPARKS) + 0.39
		var dir := Vector2(cos(angle), sin(angle))
		var pos := dir * (12.0 + 30.0 * p) + Vector2(0.0, -10.0 * p)
		var spark := glow_color if i % 2 == 0 else core_color
		spark.a = fade
		draw_circle(pos, 3.2 * fade + 0.8, spark)
