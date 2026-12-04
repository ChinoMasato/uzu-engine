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

# Landing / movement presentation (B-2409): a squash on landing and
# small dust puffs, visual only -- the physics capsule never scales.
# The dust counts are published as fx_land_dust / fx_step_dust in
# presets/game/platformer3d.json.
const LAND_DUST := 12
const STEP_DUST := 4
const STEP_INTERVAL := 0.28
const SQUASH_SECONDS := 0.18
const SQUASH_DEPTH := 0.25

var spawn_point := Vector3.ZERO
var kill_y := -6.0
var fall_count := 0
var locked := false

var _visual: MeshInstance3D
var _visual_base_y := 0.0
var _squash := 0.0
var _step_timer := 0.0
var _dust_land: GPUParticles3D
var _dust_step: GPUParticles3D


func _ready() -> void:
	spawn_point = global_position
	for child in get_children():
		var mi := child as MeshInstance3D
		if mi != null:
			_visual = mi
			_visual_base_y = mi.position.y
			break
	_dust_land = _make_dust(LAND_DUST, 1.5)
	add_child(_dust_land)
	_dust_step = _make_dust(STEP_DUST, 0.8)
	add_child(_dust_step)


func _make_dust(count: int, speed: float) -> GPUParticles3D:
	var particles := GPUParticles3D.new()
	particles.amount = count
	particles.lifetime = 0.5
	particles.one_shot = true
	particles.explosiveness = 0.9
	particles.local_coords = false
	var process := ParticleProcessMaterial.new()
	process.direction = Vector3(0.0, 1.0, 0.0)
	process.spread = 55.0
	process.initial_velocity_min = speed * 0.6
	process.initial_velocity_max = speed
	process.gravity = Vector3(0.0, -1.2, 0.0)
	process.scale_min = 0.8
	process.scale_max = 1.6
	particles.process_material = process
	var puff := SphereMesh.new()
	puff.radius = 0.09
	puff.height = 0.18
	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.76, 0.65, 0.5, 0.5)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.roughness = 1.0
	puff.material = mat
	particles.draw_pass_1 = puff
	particles.position = Vector3(0.0, 0.12, 0.0)
	particles.emitting = false
	return particles


func _physics_process(delta: float) -> void:
	var was_on_floor := is_on_floor()
	var fall_speed := -velocity.y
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
	if not was_on_floor and is_on_floor() and fall_speed > 3.0:
		_squash = 1.0
		_dust_land.restart()
	if is_on_floor() and not locked and Vector2(velocity.x, velocity.z).length() > 1.0:
		_step_timer += delta
		if _step_timer >= STEP_INTERVAL:
			_step_timer = 0.0
			_dust_step.restart()
	else:
		_step_timer = 0.0
	if global_position.y < kill_y:
		fall_count += 1
		global_position = spawn_point
		velocity = Vector3.ZERO


func _process(delta: float) -> void:
	if _visual == null:
		return
	if _squash > 0.0:
		_squash = maxf(0.0, _squash - delta / SQUASH_SECONDS)
	var p := clampf(1.0 - _squash, 0.0, 1.0)
	var sy := 1.0 - SQUASH_DEPTH * sin(PI * p)
	var sxz := 1.0 + 0.16 * (1.0 - sy)
	_visual.scale = Vector3(sxz, sy, sxz)
	_visual.position.y = _visual_base_y * sy
