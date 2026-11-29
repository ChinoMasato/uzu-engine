extends Node3D
## The hero walks in place across a small range so captures at
## different frames show a moved cel character (B-1901 sample).

var _t := 0.0

func _process(delta: float) -> void:
	_t += delta
	var hero := get_node_or_null("Hero") as Node3D
	if hero:
		hero.position.x = sin(_t * 0.7) * 1.2
