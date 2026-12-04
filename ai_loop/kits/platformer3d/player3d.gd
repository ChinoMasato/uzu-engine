extends CharacterBody3D
## 3D platformer kit player (B-2406): a CharacterBody3D with
## ground-plane movement and a jump. Physics numbers are the kit
## defaults and are published as data in
## ai_loop/presets/game/platformer3d.json; the 3D reachability gate
## (B-2407) reads the same numbers from the level spec, so keep the
## three in agreement when tuning.
##
## Movement is in world axes (WASD or arrow keys: W = -Z, S = +Z,
## A = -X, D = +X; Space jumps), read as physical keys so the kit
## works in a fresh project with no InputMap setup. The body faces
## its move direction. Falling below kill_y returns the player to
## spawn_point (set by the game script) and counts the fall. The
## origin is at the feet; the game script hangs the capsule and the
## visual under this node.

const SPEED := 6.0
const JUMP_VELOCITY := 9.0
const GRAVITY := 22.0

var spawn_point := Vector3.ZERO
var kill_y := -6.0
var fall_count := 0
var locked := false


func _ready() -> void:
	spawn_point = global_position


func _physics_process(delta: float) -> void:
	if not is_on_floor():
		velocity.y -= GRAVITY * delta
	var ix := 0.0
	var iz := 0.0
	if not locked:
		if Input.is_physical_key_pressed(KEY_A) or Input.is_physical_key_pressed(KEY_LEFT):
			ix -= 1.0
		if Input.is_physical_key_pressed(KEY_D) or Input.is_physical_key_pressed(KEY_RIGHT):
			ix += 1.0
		if Input.is_physical_key_pressed(KEY_W) or Input.is_physical_key_pressed(KEY_UP):
			iz -= 1.0
		if Input.is_physical_key_pressed(KEY_S) or Input.is_physical_key_pressed(KEY_DOWN):
			iz += 1.0
		if Input.is_physical_key_pressed(KEY_SPACE) and is_on_floor():
			velocity.y = JUMP_VELOCITY
	var direction := Vector3(ix, 0.0, iz)
	if direction.length() > 0.001:
		direction = direction.normalized()
		velocity.x = direction.x * SPEED
		velocity.z = direction.z * SPEED
		var target_yaw := atan2(direction.x, direction.z)
		rotation.y = lerp_angle(rotation.y, target_yaw, 0.25)
	else:
		velocity.x = move_toward(velocity.x, 0.0, SPEED)
		velocity.z = move_toward(velocity.z, 0.0, SPEED)
	move_and_slide()
	if global_position.y < kill_y:
		fall_count += 1
		global_position = spawn_point
		velocity = Vector3.ZERO
