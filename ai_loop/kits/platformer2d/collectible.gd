extends Area2D
## 2D platformer kit collectible (B-2401): an Area2D item that emits
## "collected" once when a body enters, then removes itself. The game
## script connects the signal to its counter / clear judge.
##
## Look (B-2405): drawn in code as a glowing disc -- a soft halo in the
## glow colour behind a bright core -- that pulses and sways so a row
## of items reads as alive, the point the hand-written experiment game
## won on in the 2026-12-04 quality evaluation. The pulse and sway
## move only the drawn centre and radii; the collision circle never
## moves, so collection judgement and the reachability gate see the
## same item as before. Colours come from the level spec's "look"
## section via the game script (kit defaults below, published in
## ai_loop/presets/game/platformer2d.json and platformer_kit.LOOK);
## the animation numbers are the LOOK_ANIM values in the same places.

signal collected(item)

const PULSE_SCALE := 0.16
const PULSE_PERIOD := 1.1
const SWAY_PX := 3.0

var core_color := Color.html("#fff3b0")
var glow_color := Color.html("#ffd94d")

var _t := 0.0
var _phase := 0.0


func _ready() -> void:
	var shape := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = 14.0
	shape.shape = circle
	add_child(shape)
	body_entered.connect(_on_body_entered)
	# Desynchronise neighbours: the phase comes from the item's own
	# position, so identical items never pulse in lockstep.
	_phase = global_position.x * 0.37 + global_position.y * 0.53
	queue_redraw()


func _process(delta: float) -> void:
	_t += delta
	queue_redraw()


func _pulse() -> float:
	return sin(TAU * _t / PULSE_PERIOD + _phase)


func _draw() -> void:
	var pulse := _pulse()
	var centre := Vector2(0.0, SWAY_PX * pulse)
	var halo_alpha := 0.26 + 0.14 * (0.5 + 0.5 * pulse)
	var halo := glow_color
	halo.a = halo_alpha
	draw_circle(centre, 23.0, halo)
	draw_circle(centre, 14.0 * (1.0 + PULSE_SCALE * pulse), glow_color)
	draw_circle(centre, 8.0, core_color)


func _on_body_entered(_body: Node2D) -> void:
	collected.emit(self)
	queue_free()
