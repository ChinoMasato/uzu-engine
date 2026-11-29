extends Node3D
class_name UZUSteppedMotion
## Stepped motion (B-1902): this node's global transform follows
## its source only on a fixed fps grid (24 for characters, 12 for
## props / VFX, 6 for some VFX), while the source -- and the
## camera -- keep moving at the full frame rate. Attach to the
## node that should step; point `source_path` at the smoothly
## moving node. The stage the node belongs to can also be declared
## without this script: `look anime --stepped 24` records
## uzu_step_fps metadata, and _ready honours it over the export.
##
## `updates` counts the steps taken, so checks can read the
## update interval from state dumps (B-1905 (c) reads this).

@export var fps: float = 24.0
@export var source_path: NodePath

var updates := 0
var _acc := 0.0
var _source: Node3D = null
var _offset := Transform3D.IDENTITY


func _ready() -> void:
	if has_meta("uzu_step_fps"):
		fps = float(get_meta("uzu_step_fps"))
	if not source_path.is_empty():
		_source = get_node_or_null(source_path) as Node3D
	if _source != null:
		# Relative follow: keep the offset this node starts with
		# against the source, so a stepped twin can stand beside
		# its smooth original instead of on top of it.
		_offset = _source.global_transform.affine_inverse() \
			* global_transform


func _process(delta: float) -> void:
	if _source == null or fps <= 0.0:
		return
	_acc += delta
	var interval := 1.0 / fps
	if _acc >= interval:
		_acc = fmod(_acc, interval)
		global_transform = _source.global_transform * _offset
		updates += 1
