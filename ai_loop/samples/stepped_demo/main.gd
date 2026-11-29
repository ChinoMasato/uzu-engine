extends Node3D
## Moves the sources smoothly for the first 1.5 seconds, then
## holds them still, so a check can measure both the stepped
## update intervals (while moving) and the wobble freeze (while
## still). Time is accumulated _process delta; under the fixed-fps
## harness 90 frames == 1.5 s.

var _t := 0.0

func _process(delta: float) -> void:
	_t += delta
	if _t > 1.5:
		return
	var mover := get_node_or_null("SourceMover") as Node3D
	if mover:
		mover.position.x = sin(_t * 2.2) * 1.5
	var spinner := get_node_or_null("PropSource") as Node3D
	if spinner:
		spinner.rotation.y = _t * 1.8
