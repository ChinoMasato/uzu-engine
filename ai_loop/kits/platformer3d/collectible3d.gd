extends Area3D
## 3D platformer kit collectible (B-2406): a glowing orb that emits
## "collected" once when the player body touches it, then removes
## itself. The game script connects the signal to its counter /
## clear judge.
##
## The orb builds its own visuals in code (an emissive sphere plus a
## small OmniLight3D pool of light, the read the 2026-12-04 3D
## quality evaluation credited) and bobs and spins in place. The bob
## moves only the visual child; the pickup sphere (radius 1.0, the
## reach the B-2407 gate's COLLECT_REACH accounts for) never moves,
## so collection judgement and the gate see the same item.
## Colours come from the game script (kit defaults below).

signal collected(item)

const PICKUP_RADIUS := 1.0
const BOB_HEIGHT := 0.15
const BOB_PERIOD := 2.0
const SPIN_SPEED := 1.5
# Emission energy (B-2409): the kit's glow threshold is 1.0 on both
# look paths (only HDR-bright things bloom), so the collectible --
# the stage's bloom subject -- sits above it at 3.5. Published as
# fx_collectible_emission in presets/game/platformer3d.json.
const EMISSION_ENERGY := 3.5

var core_color := Color(1.0, 0.85, 0.3)
var light_color := Color(1.0, 0.8, 0.3)

var _visual: MeshInstance3D
var _t := 0.0
var _phase := 0.0
var _taken := false


func _ready() -> void:
	var shape := CollisionShape3D.new()
	var sphere := SphereShape3D.new()
	sphere.radius = PICKUP_RADIUS
	shape.shape = sphere
	add_child(shape)
	_visual = MeshInstance3D.new()
	var mesh := SphereMesh.new()
	mesh.radius = 0.35
	mesh.height = 0.7
	var mat := StandardMaterial3D.new()
	mat.albedo_color = core_color
	mat.emission_enabled = true
	mat.emission = core_color
	mat.emission_energy_multiplier = EMISSION_ENERGY
	mesh.material = mat
	_visual.mesh = mesh
	add_child(_visual)
	var light := OmniLight3D.new()
	light.light_color = light_color
	light.light_energy = 0.8
	light.omni_range = 3.0
	add_child(light)
	body_entered.connect(_on_body_entered)
	# Desynchronise neighbours: the phase comes from the item's own
	# position, so identical items never bob in lockstep.
	_phase = global_position.x * 0.37 + global_position.z * 0.53


func _process(delta: float) -> void:
	_t += delta
	_visual.position.y = BOB_HEIGHT * sin(TAU * _t / BOB_PERIOD + _phase)
	_visual.rotate_y(SPIN_SPEED * delta)


func _on_body_entered(body: Node3D) -> void:
	if _taken:
		return
	if body is CharacterBody3D:
		_taken = true
		collected.emit(self)
		queue_free()
