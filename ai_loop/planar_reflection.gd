class_name UZUPlanarReflection
extends Node3D
## Planar reflection for a water surface (B-729). A
## SubViewport with a camera mirrored across this node's
## plane renders the scene; a quad the size of the water
## samples that render projectively, so towers, shores and
## campfires appear in the water as a true mirror image
## instead of the B-727 fake sky blend.
##
## The reflection camera never sees layer 2: `look water
## --reflect` puts the base water and this quad on layer 2,
## so the mirror does not reflect the water itself.
##
## Tiers (the project-wide policy lives in the project
## setting uzu/reflection/policy, written by the look
## command; other consumers -- the B-703b post effect line --
## read the same key):
##   high   full-resolution mirror render
##   medium half resolution
##   low    quarter resolution
##
## Public state for checks: tier, viewport_size, updates
## (how many times the mirror camera has been posed).

const TIER_SCALE := {"high": 1.0, "medium": 0.5, "low": 0.25}

const REFLECTION_SHADER := """
shader_type spatial;
render_mode blend_mix, depth_draw_opaque, cull_disabled;
uniform sampler2D reflection_tex : source_color, filter_linear;
uniform mat4 mirror_matrix;
uniform vec3 water_tint : source_color = vec3(0.1, 0.23, 0.25);
uniform float strength : hint_range(0.0, 1.0) = 0.9;

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec4 clip = mirror_matrix * vec4(world_pos, 1.0);
	vec2 uv = clip.xy / clip.w * 0.5 + 0.5;
	// Viewport textures are stored Y-flipped relative to
	// clip space in Godot's renderers.
	uv.y = 1.0 - uv.y;
	uv += vec2(sin(world_pos.x * 2.1 + TIME * 0.9),
			cos(world_pos.z * 1.7 + TIME * 0.7)) * 0.004;
	vec3 mirrored = texture(reflection_tex, uv).rgb;
	float fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 2.0);
	// A readable floor plus the fresnel rise: at a steep view
	// real water reflects little, but a game mirror that is
	// diluted past recognition is a failed mirror, so the
	// floor sits high and the quad is opaque -- the tint and
	// the strength uniform are the honest dials for turning
	// the effect down.
	float mix_amount = clamp(0.7 + 0.3 * fresnel, 0.0, 1.0) * strength;
	ALBEDO = mix(water_tint, mirrored, mix_amount);
	ALPHA = 1.0;
	ROUGHNESS = 0.08;
	SPECULAR = 0.6;
}
"""

@export var size := Vector2(10.0, 10.0)
@export var tier := "medium"

var viewport_size := Vector2i.ZERO
var updates := 0

var _viewport: SubViewport
var _camera: Camera3D
var _material: ShaderMaterial


func _ready() -> void:
	_build()
	get_tree().root.size_changed.connect(_fit_viewport)
	_fit_viewport()


func _build() -> void:
	_viewport = SubViewport.new()
	_viewport.name = "ReflectionViewport"
	_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_viewport.transparent_bg = false
	add_child(_viewport)
	_camera = Camera3D.new()
	_camera.name = "MirrorCamera"
	# Everything except layer 2 (the water and this quad).
	_camera.cull_mask = 0xFFFFF & ~(1 << 1)
	_viewport.add_child(_camera)
	var shader := Shader.new()
	shader.code = REFLECTION_SHADER
	_material = ShaderMaterial.new()
	_material.shader = shader
	_material.render_priority = 2
	_material.set_shader_parameter("reflection_tex",
			_viewport.get_texture())
	var quad := MeshInstance3D.new()
	quad.name = "ReflectionQuad"
	var plane := PlaneMesh.new()
	plane.size = size
	quad.mesh = plane
	quad.material_override = _material
	quad.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	quad.layers = 1 << 1
	add_child(quad)


func _fit_viewport() -> void:
	var scale_factor: float = TIER_SCALE.get(tier, 0.5)
	var main_size := get_viewport().get_visible_rect().size
	viewport_size = Vector2i(
			maxi(64, int(main_size.x * scale_factor)),
			maxi(64, int(main_size.y * scale_factor)))
	if _viewport != null:
		_viewport.size = viewport_size


func _process(_delta: float) -> void:
	var main_camera := get_viewport().get_camera_3d()
	if main_camera == null or _camera == null:
		return
	var plane_y := global_position.y
	var source := main_camera.global_transform
	if source.origin.y <= plane_y:
		return
	# Reflect the camera across the plane y = plane_y
	# (conjugation by F = diag(1, -1, 1) keeps a proper
	# rotation; the origin mirrors directly).
	var origin := source.origin
	origin.y = 2.0 * plane_y - origin.y
	var b := source.basis
	var mirrored_basis := Basis(
			Vector3(b.x.x, -b.x.y, b.x.z),
			Vector3(-b.y.x, b.y.y, -b.y.z),
			Vector3(b.z.x, -b.z.y, b.z.z))
	_camera.global_transform = Transform3D(mirrored_basis, origin)
	_camera.fov = main_camera.fov
	_camera.near = main_camera.near
	_camera.far = main_camera.far
	_camera.projection = main_camera.projection
	_camera.size = main_camera.size
	var matrix := (_camera.get_camera_projection()
			* Projection(_camera.global_transform.affine_inverse()))
	_material.set_shader_parameter("mirror_matrix", matrix)
	updates += 1
