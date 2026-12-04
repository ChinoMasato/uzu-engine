extends Node3D
## 3D platformer kit follow camera (B-2406): a Camera3D that trails
## its target from a fixed offset with exponential smoothing -- the
## smooth lerp follow the 2026-12-04 3D quality evaluation scored
## above a rigid child rig. The offset / smoothing numbers are the
## kit defaults and are published as data in
## ai_loop/presets/game/platformer3d.json.
##
## The game script sets "target"; movement stays in world axes, so
## the camera never rotates the input frame, it only watches.

const OFFSET := Vector3(0.0, 8.5, 10.5)
const FOLLOW_LERP := 0.08
const LOOK_HEIGHT := 1.0

var target: Node3D

var _camera: Camera3D


func _ready() -> void:
	_camera = Camera3D.new()
	add_child(_camera)
	_camera.current = true
	if target != null:
		global_position = target.global_position + OFFSET


func _process(_delta: float) -> void:
	if target == null:
		return
	var goal := target.global_position + OFFSET
	global_position = global_position.lerp(goal, FOLLOW_LERP)
	_camera.look_at(target.global_position + Vector3(0.0, LOOK_HEIGHT, 0.0), Vector3.UP)
