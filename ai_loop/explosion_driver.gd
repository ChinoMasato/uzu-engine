class_name UZUExplosionDriver
extends Node3D
## Playback driver for the UZUVfx explosion recipe (B-2002;
## the recipe itself is B-1109 and stays the validated source
## of the numbers below). Place with `look explosion`, fire
## from game code with trigger() (or set auto_trigger).
##
## Parts, mirroring the recipe: a flash ball and light spike
## (0.35 s), sparks (42, 0.45 s), debris (14, 0.9 s, gravity),
## a ground ring expanding to radius 3.2 over 0.45 s, smoke
## (14, from 0.08 s, 1.6 s). Shake and hitstop are published
## as state (shake_amount, hitstop_active) for the game's
## camera / time code to consume, and the sfx part is
## published as last_sfx ("explosion") for the audio side --
## the driver renders the visual parts itself.
##
## Public state for checks and game code: active, elapsed,
## progress (0..1 over the recipe duration), shake_amount,
## hitstop_active, last_sfx.

const DURATION := 1.93

@export var auto_trigger := false
@export var size_scale := 1.0

var active := false
var elapsed := 0.0
var progress := 0.0
var shake_amount := 0.0
var hitstop_active := false
var last_sfx := ""

var _flash: MeshInstance3D
var _flash_material: StandardMaterial3D
var _ring: MeshInstance3D
var _ring_material: StandardMaterial3D
var _light: OmniLight3D
var _sparks: GPUParticles3D
var _debris: GPUParticles3D
var _smoke: GPUParticles3D
var _smoke_started := false


func _ready() -> void:
	_build()
	if auto_trigger:
		trigger()


func _billboard_quad(size: float, color: Color) -> QuadMesh:
	var quad := QuadMesh.new()
	quad.size = Vector2(size, size)
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	material.vertex_color_use_as_albedo = true
	quad.material = material
	return quad


func _burst(amount: int, lifetime: float, velocity: float,
		gravity_y: float, draw: Mesh, ramp: GradientTexture1D,
		scale_curve: CurveTexture = null) -> GPUParticles3D:
	var particles := GPUParticles3D.new()
	particles.amount = amount
	particles.lifetime = lifetime
	particles.one_shot = true
	particles.explosiveness = 0.92
	particles.emitting = false
	var process := ParticleProcessMaterial.new()
	process.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_SPHERE
	process.emission_sphere_radius = 0.18 * size_scale
	process.direction = Vector3(0.0, 1.0, 0.0)
	process.spread = 180.0
	process.initial_velocity_min = velocity * 0.55
	process.initial_velocity_max = velocity
	process.gravity = Vector3(0.0, gravity_y, 0.0)
	if ramp != null:
		process.color_ramp = ramp
	if scale_curve != null:
		process.scale_curve = scale_curve
	particles.process_material = process
	particles.draw_pass_1 = draw
	add_child(particles)
	return particles


func _build() -> void:
	# Flash ball: the first, brightest beat.
	_flash_material = StandardMaterial3D.new()
	_flash_material.albedo_color = Color(1.0, 0.82, 0.45, 0.95)
	_flash_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_flash_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	var sphere := SphereMesh.new()
	sphere.radius = 0.55 * size_scale
	sphere.height = 1.1 * size_scale
	sphere.material = _flash_material
	_flash = MeshInstance3D.new()
	_flash.name = "Flash"
	_flash.mesh = sphere
	_flash.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_flash.visible = false
	add_child(_flash)
	# Sparks and debris.
	var spark_ramp := GradientTexture1D.new()
	var spark_gradient := Gradient.new()
	spark_gradient.set_color(0, Color(1.0, 0.75, 0.35, 1.0))
	spark_gradient.set_color(1, Color(1.0, 0.4, 0.1, 0.0))
	spark_ramp.gradient = spark_gradient
	_sparks = _burst(42, 0.45, 5.1 * size_scale, -3.0,
			_billboard_quad(0.07 * size_scale, Color(1, 1, 1, 1)),
			spark_ramp)
	_sparks.name = "Sparks"
	var chunk := BoxMesh.new()
	chunk.size = Vector3.ONE * 0.09 * size_scale
	var chunk_material := StandardMaterial3D.new()
	chunk_material.albedo_color = Color(0.45, 0.35, 0.28)
	chunk.material = chunk_material
	_debris = _burst(14, 0.9, 4.5 * size_scale, -9.8, chunk, null)
	_debris.name = "Debris"
	# Smoke: grows and thins over its life.
	var smoke_ramp := GradientTexture1D.new()
	var smoke_gradient := Gradient.new()
	smoke_gradient.set_color(0, Color(0.3, 0.28, 0.26, 0.55))
	smoke_gradient.set_color(1, Color(0.3, 0.28, 0.26, 0.0))
	smoke_ramp.gradient = smoke_gradient
	var grow := Curve.new()
	grow.add_point(Vector2(0.0, 0.5))
	grow.add_point(Vector2(1.0, 1.7))
	var grow_texture := CurveTexture.new()
	grow_texture.curve = grow
	_smoke = _burst(14, 1.6, 0.9 * size_scale, 0.35,
			_billboard_quad(0.85 * size_scale, Color(1, 1, 1, 1)),
			smoke_ramp, grow_texture)
	_smoke.name = "Smoke"
	# The expanding ground ring.
	_ring_material = StandardMaterial3D.new()
	_ring_material.albedo_color = Color(1.0, 0.85, 0.5, 0.0)
	_ring_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_ring_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	var torus := TorusMesh.new()
	torus.inner_radius = 0.93
	torus.outer_radius = 1.0
	torus.rings = 48
	torus.ring_segments = 8
	torus.material = _ring_material
	_ring = MeshInstance3D.new()
	_ring.name = "Ring"
	_ring.mesh = torus
	_ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_ring.visible = false
	add_child(_ring)
	# The light spike.
	_light = OmniLight3D.new()
	_light.name = "BlastLight"
	_light.light_color = Color(1.0, 0.7, 0.35)
	_light.light_energy = 0.0
	_light.omni_range = 6.0 * size_scale
	_light.shadow_enabled = false
	add_child(_light)


func trigger() -> void:
	elapsed = 0.0
	progress = 0.0
	active = true
	_smoke_started = false
	last_sfx = "explosion"
	_flash.visible = true
	_ring.visible = true
	_sparks.restart()
	_debris.restart()
	_smoke.emitting = false


func _process(delta: float) -> void:
	if not active:
		return
	elapsed += delta
	progress = clampf(elapsed / DURATION, 0.0, 1.0)
	hitstop_active = elapsed < 0.05
	shake_amount = 0.55 * maxf(0.0, 1.0 - elapsed / 0.5)
	# Light: the recipe's 6.0 spike decays over 0.35 s.
	_light.light_energy = 6.0 * maxf(0.0, 1.0 - elapsed / 0.35)
	# Flash: grows fast, gone by 0.3 s.
	if elapsed < 0.3:
		var t := elapsed / 0.3
		_flash.scale = Vector3.ONE * (0.4 + 2.1 * t)
		_flash_material.albedo_color.a = 0.95 * (1.0 - t)
	else:
		_flash.visible = false
	# Ring: out to the recipe radius over 0.45 s, fading.
	if elapsed < 0.45:
		var t := elapsed / 0.45
		var radius := 3.2 * size_scale * (0.15 + 0.85 * t)
		_ring.scale = Vector3(radius, 1.0, radius)
		_ring_material.albedo_color.a = 0.75 * (1.0 - t)
	else:
		_ring.visible = false
	# Smoke starts at the recipe's 0.08 s delay.
	if not _smoke_started and elapsed >= 0.08:
		_smoke_started = true
		_smoke.restart()
	if elapsed >= DURATION:
		active = false
		shake_amount = 0.0
		hitstop_active = false
		_light.light_energy = 0.0
		_flash.visible = false
		_ring.visible = false
