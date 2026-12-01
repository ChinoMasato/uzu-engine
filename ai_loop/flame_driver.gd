class_name UZUFlameDriver
extends Node3D
## Flicker driver for a flame kit placed by `look flame`
## (B-2001). One detuned-sine flicker drives both the
## OmniLight3D child's energy and the flame shader's strength
## uniform, so the visible flame and the light it throws
## breathe together instead of pulsing independently.
##
## The current flicker is public state (flicker_value, phase)
## so a check can read it from a state dump instead of
## guessing from pixels alone.

@export var base_energy := 2.2
@export var flicker_amount := 0.35
@export var flicker_speed := 9.0

var flicker_value := 1.0
var phase := 0.0

var _light: OmniLight3D
var _materials: Array[ShaderMaterial] = []


func _ready() -> void:
	_light = get_node_or_null("FlameLight") as OmniLight3D
	for child in get_children():
		var mi := child as MeshInstance3D
		if mi != null and mi.material_override is ShaderMaterial:
			_materials.append(mi.material_override as ShaderMaterial)


func _process(delta: float) -> void:
	phase += delta * flicker_speed
	# Two detuned sines read as an organic flicker, not a pulse.
	var n := 0.6 * sin(phase * 1.7) + 0.4 * sin(phase * 4.3 + 1.7)
	flicker_value = 1.0 + flicker_amount * n
	if _light != null:
		_light.light_energy = base_energy * flicker_value
	for mat in _materials:
		mat.set_shader_parameter("strength", flicker_value)
