extends Node
class_name UZUWobbleDriver
## Cel wobble (B-1902): advances the wobble phase of the target's
## toon ShaderMaterial (B-1901) only on frames where the target
## or the camera actually moved -- the redraw-on-move rule of
## hand-painted cels. While everything is still, the phase (and
## therefore the painted distortion) is frozen. `wobble_phase` is
## readable state, so checks can prove the freeze (B-1905 (e)).

@export var target_path: NodePath
@export var amount: float = 0.6
@export var move_epsilon: float = 0.0005

var wobble_phase := 0.0
var _target: Node3D = null
var _material: ShaderMaterial = null
var _last_target_pos := Vector3.INF
var _last_camera_pos := Vector3.INF


func _ready() -> void:
	_target = get_node_or_null(target_path) as Node3D
	if _target != null:
		var gi := _target as GeometryInstance3D
		if gi != null:
			_material = gi.material_override as ShaderMaterial
		if _material != null:
			_material.set_shader_parameter("wobble_amount", amount)
			_material.set_shader_parameter("wobble_phase", 0.0)
		_last_target_pos = _target.global_position


func _process(_delta: float) -> void:
	if _target == null or _material == null:
		return
	var camera := get_viewport().get_camera_3d()
	var camera_pos := camera.global_position if camera != null else Vector3.INF
	var moved := _target.global_position.distance_to(_last_target_pos) > move_epsilon \
		or camera_pos.distance_to(_last_camera_pos) > move_epsilon
	_last_target_pos = _target.global_position
	_last_camera_pos = camera_pos
	if moved:
		wobble_phase += 1.0
		_material.set_shader_parameter("wobble_phase", wobble_phase)
