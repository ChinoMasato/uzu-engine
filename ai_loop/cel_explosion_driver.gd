class_name UZUCelExplosionDriver
extends Node3D
## Cel explosion (B-2105): the anime-style alternative to
## the B-2002 recipe playback. One sphere banded by view
## angle into three flat colours (white core, yellow mid,
## orange rim) grows in quantised steps, shifts its colour
## bands in steps, then collapses in steps while flat debris
## and grey smoke puffs take over. No gradients, no
## continuous scaling -- the stepping IS the style.
##
## The state contract is the B-2002 driver's, unchanged
## (active / elapsed / progress / shake_amount /
## hitstop_active / last_sfx, trigger(), the same recipe
## timings and light spike), plus shell_step so a check can
## read the quantisation directly. Place with
## `look explosion --style cel`.

const DURATION := 1.93

@export var auto_trigger := false
@export var size_scale := 1.0

var active := false
var elapsed := 0.0
var progress := 0.0
var shake_amount := 0.0
var hitstop_active := false
var last_sfx := ""
var shell_step := 0

var _shell: MeshInstance3D
var _shell_material: ShaderMaterial
var _ring: MeshInstance3D
var _ring_material: StandardMaterial3D
var _light: OmniLight3D
var _debris: GPUParticles3D
var _smoke: GPUParticles3D
var _smoke_started := false

# Band colours per phase: [core, mid, outer]. The phases
# swap whole bands at once -- no lerping, that is the point.
const BAND_PHASES := [
	[Color(1.0, 0.98, 0.92), Color(1.0, 0.80, 0.25), Color(1.0, 0.45, 0.10)],
	[Color(1.0, 0.80, 0.25), Color(1.0, 0.45, 0.10), Color(0.85, 0.22, 0.05)],
	[Color(1.0, 0.45, 0.10), Color(0.85, 0.22, 0.05), Color(0.45, 0.16, 0.10)],
]

# One sphere, banded by the view angle: facing the camera
# is the core, the rim is the outer band -- the way a 2D
# anime explosion's concentric circles map onto a ball.
# (Nested opaque spheres would hide the inner bands
# entirely; the bands have to live in the shading.)
const SHELL_SHADER := """
shader_type spatial;
render_mode unshaded, cull_back;
uniform vec3 core_color : source_color = vec3(1.0, 0.98, 0.92);
uniform vec3 mid_color : source_color = vec3(1.0, 0.80, 0.25);
uniform vec3 outer_color : source_color = vec3(1.0, 0.45, 0.10);

void fragment() {
	float f = abs(dot(normalize(NORMAL), normalize(VIEW)));
	f = floor(f * 14.0) / 14.0;
	vec3 col = outer_color;
	if (f > 0.40) {
		col = mid_color;
	}
	if (f > 0.74) {
		col = core_color;
	}
	ALBEDO = col;
}
"""


func _ready() -> void:
	_build()
	if auto_trigger:
		trigger()


func _radial_texture() -> ImageTexture:
	var n := 64
	var img := Image.create(n, n, false, Image.FORMAT_RGBA8)
	var centre := Vector2(n - 1, n - 1) * 0.5
	for y in n:
		for x in n:
			var d: float = Vector2(x, y).distance_to(centre) / (n * 0.5)
			var a: float = clampf(1.0 - d, 0.0, 1.0)
			img.set_pixel(x, y, Color(1, 1, 1, a * a))
	return ImageTexture.create_from_image(img)


func _burst(amount: int, lifetime: float, velocity: float,
		gravity_y: float, draw: Mesh,
		ramp: GradientTexture1D) -> GPUParticles3D:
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
	particles.process_material = process
	particles.draw_pass_1 = draw
	add_child(particles)
	return particles


func _build() -> void:
	# The banded shell: one sphere, three flat bands.
	var shader := Shader.new()
	shader.code = SHELL_SHADER
	_shell_material = ShaderMaterial.new()
	_shell_material.shader = shader
	_set_band_phase(0)
	var sphere := SphereMesh.new()
	sphere.radius = 1.15 * size_scale
	sphere.height = 2.3 * size_scale
	sphere.radial_segments = 24
	sphere.rings = 12
	sphere.material = _shell_material
	_shell = MeshInstance3D.new()
	_shell.name = "Shell"
	_shell.mesh = sphere
	_shell.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_shell.visible = false
	add_child(_shell)
	# Flat debris chunks.
	var chunk := BoxMesh.new()
	chunk.size = Vector3.ONE * 0.10 * size_scale
	var chunk_material := StandardMaterial3D.new()
	chunk_material.albedo_color = Color(0.25, 0.20, 0.18)
	chunk_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	chunk.material = chunk_material
	_debris = _burst(14, 0.9, 4.5 * size_scale, -9.8, chunk, null)
	_debris.name = "Debris"
	# Grey smoke puffs (soft sprite, flat colour).
	var smoke_gradient := Gradient.new()
	smoke_gradient.set_color(0, Color(0.32, 0.30, 0.29, 0.6))
	smoke_gradient.set_color(1, Color(0.32, 0.30, 0.29, 0.0))
	var smoke_ramp := GradientTexture1D.new()
	smoke_ramp.gradient = smoke_gradient
	var puff := QuadMesh.new()
	puff.size = Vector2(0.95, 0.95) * size_scale
	var puff_material := StandardMaterial3D.new()
	puff_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	puff_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	puff_material.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	puff_material.vertex_color_use_as_albedo = true
	puff_material.albedo_texture = _radial_texture()
	puff.material = puff_material
	_smoke = _burst(12, 1.6, 0.9 * size_scale, 0.35, puff, smoke_ramp)
	_smoke.name = "Smoke"
	# The ground ring, flat and stepped like the shells.
	_ring_material = StandardMaterial3D.new()
	_ring_material.albedo_color = Color(1.0, 0.88, 0.55, 0.0)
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
	# The light spike (same numbers as the recipe driver).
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
	shell_step = 0
	_smoke_started = false
	last_sfx = "explosion"
	_shell.visible = true
	_ring.visible = true
	_debris.restart()
	_smoke.emitting = false


func _process(delta: float) -> void:
	if not active:
		return
	elapsed += delta
	progress = clampf(elapsed / DURATION, 0.0, 1.0)
	hitstop_active = elapsed < 0.05
	shake_amount = 0.55 * maxf(0.0, 1.0 - elapsed / 0.5)
	_light.light_energy = 6.0 * maxf(0.0, 1.0 - elapsed / 0.35)
	_update_shells()
	# Ring: out to the recipe radius over 0.45 s, in 8 steps.
	if elapsed < 0.45:
		var t: float = floor(elapsed / 0.45 * 8.0) / 8.0
		var radius: float = 3.2 * size_scale * (0.15 + 0.85 * t)
		_ring.scale = Vector3(radius, 1.0, radius)
		_ring_material.albedo_color.a = 0.75 * (1.0 - t)
	else:
		_ring.visible = false
	if not _smoke_started and elapsed >= 0.08:
		_smoke_started = true
		_smoke.restart()
	if elapsed >= DURATION:
		active = false
		shake_amount = 0.0
		hitstop_active = false
		_light.light_energy = 0.0
		_ring.visible = false
		_shell.visible = false


func _update_shells() -> void:
	# Growth 0..0.5 s in 6 steps; band shifts at 0.5 and
	# 0.75 s; collapse 0.9..1.1 s in 4 steps; gone after.
	var scale_factor := 0.0
	var phase_idx := 0
	if elapsed < 0.5:
		shell_step = mini(5, int(floor(elapsed / 0.5 * 6.0)))
		scale_factor = (float(shell_step) + 1.0) / 6.0
	elif elapsed < 0.9:
		shell_step = 6
		scale_factor = 1.0
		phase_idx = 1 if elapsed < 0.75 else 2
	elif elapsed < 1.1:
		var down: int = int(floor((elapsed - 0.9) / 0.2 * 4.0))
		shell_step = 7 + down
		scale_factor = 1.0 - float(down + 1) / 5.0
		phase_idx = 2
	else:
		shell_step = 11
	_shell.visible = elapsed < 1.1
	_shell.scale = Vector3.ONE * maxf(scale_factor, 0.001)
	_set_band_phase(phase_idx)


func _set_band_phase(idx: int) -> void:
	if _shell_material == null:
		return
	_shell_material.set_shader_parameter("core_color", BAND_PHASES[idx][0])
	_shell_material.set_shader_parameter("mid_color", BAND_PHASES[idx][1])
	_shell_material.set_shader_parameter("outer_color", BAND_PHASES[idx][2])
