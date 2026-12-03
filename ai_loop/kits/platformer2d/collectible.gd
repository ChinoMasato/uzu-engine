extends Area2D
## 2D platformer kit collectible (B-2401): an Area2D item that emits
## "collected" once when a body enters, then removes itself. The game
## script connects the signal to its counter / clear judge. Drawn as a
## glowing disc in code so the kit needs no art assets.

signal collected(item)


func _ready() -> void:
	var shape := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = 14.0
	shape.shape = circle
	add_child(shape)
	body_entered.connect(_on_body_entered)
	queue_redraw()


func _draw() -> void:
	draw_circle(Vector2.ZERO, 14.0, Color(1.0, 0.85, 0.3))
	draw_circle(Vector2.ZERO, 8.0, Color(1.0, 0.97, 0.75))


func _on_body_entered(_body: Node2D) -> void:
	collected.emit(self)
	queue_free()
