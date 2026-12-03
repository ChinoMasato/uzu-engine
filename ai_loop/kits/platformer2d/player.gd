extends CharacterBody2D
## 2D platformer kit player (B-2401): a CharacterBody2D with left/right
## movement and a jump. Physics numbers are the kit defaults and are
## published as data in ai_loop/presets/game/platformer2d.json; the
## reachability gate (B-2402) reads the same numbers from the level spec,
## so keep the three in agreement when tuning.
##
## Input is read as physical keys (A/D or arrow keys, Space to jump) so
## the kit works in a fresh project with no InputMap setup. Falling below
## kill_y returns the player to start_position (set by the game script).

const SPEED := 240.0
const JUMP_VELOCITY := -620.0
const GRAVITY := 1200.0

var start_position := Vector2.ZERO
var kill_y := 720.0


func _ready() -> void:
	start_position = global_position


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity.y += GRAVITY * delta
	var direction := 0.0
	if Input.is_physical_key_pressed(KEY_A) or Input.is_physical_key_pressed(KEY_LEFT):
		direction -= 1.0
	if Input.is_physical_key_pressed(KEY_D) or Input.is_physical_key_pressed(KEY_RIGHT):
		direction += 1.0
	velocity.x = direction * SPEED
	if Input.is_physical_key_pressed(KEY_SPACE) and is_on_floor():
		velocity.y = JUMP_VELOCITY
	move_and_slide()
	if global_position.y > kill_y:
		global_position = start_position
		velocity = Vector2.ZERO
