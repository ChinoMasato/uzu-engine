extends Node3D
## 3D platformer kit pickup effect (B-2409): the feedback burst the
## game spawns where a collectible was taken -- a one-shot particle
## burst, a short point-light flash and an expanding ring that
## fades -- then it frees itself. The 3D counterpart of the 2D
## kit's pickup_effect.gd (B-2405). Presentation only: no physics
## bodies, no gameplay state, plain resources throughout, so it
## also runs on stock Godot.
##
## Lifetime and burst size are the kit defaults and are published
## as data in ai_loop/presets/game/platformer3d.json (fx_*).

const DURATION := 0.45
const BURST_COUNT := 18
const FLASH_SECONDS := 0.3
const FLASH_ENERGY := 2.5

var core_color := Color(1.0, 0.9, 0.55)
var glow_color := Color(1.0, 0.8, 0.3)

var _t := 0.0
var _light: OmniLight3D
var _ring: MeshInstance3D
var _ring_mat: StandardMaterial3D


func _ready() -> void:
	var particles := GPUParticles3D.new()
	particles.amount = BURST_COUNT
	particles.lifetime = DURATION
	particles.one_shot = true
	particles.explosiveness = 1.0
	var process := ParticleProcessMaterial.new()
	process.direction = Vector3(0.0, 1.0, 0.0)
	process.spread = 180.0
	process.initial_velocity_min = 1.6
	process.initial_velocity_max = 3.2
	process.gravity = Vector3(0.0, 2.0, 0.0)
	process.scale_min = 0.7
	process.scale_max = 1.3
	particles.process_material = process
	var spark_mesh := SphereMesh.new()
	spark_mesh.radius = 0.05
	spark_mesh.height = 0.1
	var spark_mat := StandardMaterial3D.new()
	spark_mat.albedo_color = core_color
	spark_mat.emission_enabled = true
	spark_mat.emission = glow_color
	spark_mat.emission_energy_multiplier = 3.0
	spark_mesh.material = spark_mat
	particles.draw_pass_1 = spark_mesh
	add_child(particles)
	particles.emitting = true
	_light = OmniLight3D.new()
	_light.light_color = glow_color
	_light.light_energy = FLASH_ENERGY
	_light.omni_range = 4.5
	_light.shadow_enabled = false
	add_child(_light)
	_ring_mat = StandardMaterial3D.new()
	_ring_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_ring_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_ring_mat.albedo_color = Color(glow_color, 0.85)
	var torus := TorusMesh.new()
	torus.inner_radius = 0.42
	torus.outer_radius = 0.5
	torus.material = _ring_mat
	_ring = MeshInstance3D.new()
	_ring.mesh = torus
	_ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_ring)


func _process(delta: float) -> void:
	_t += delta
	if _t >= DURATION:
		queue_free()
		return
	var p := clampf(_t / DURATION, 0.0, 1.0)
	var s := 0.4 + 2.6 * p
	_ring.scale = Vector3(s, 1.0, s)
	var c := _ring_mat.albedo_color
	c.a = 0.85 * (1.0 - p)
	_ring_mat.albedo_color = c
	_light.light_energy = FLASH_ENERGY * clampf(1.0 - _t / FLASH_SECONDS, 0.0, 1.0)
