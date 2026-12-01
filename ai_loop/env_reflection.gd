class_name UZUEnvReflection
extends Node3D
## Environment reflection for a water surface (B-2101).
## The cheap, static-scene alternative to the planar mirror
## (B-729): a ReflectionProbe at the water's centre captures
## the surroundings ONCE (the precompute principle), and a
## metallic quad with a rippling normal map reflects that
## capture. No per-frame scene re-render, so the steady cost
## is a material, not a pass.
##
## The trade is parallax: the capture is taken from one
## point, so reflections smear instead of tracking the view
## exactly. That is the documented character of the method --
## the reflection policy (uzu/reflection/policy) is how a
## project chooses planar (exact, costly) vs env (cheap,
## approximate) vs the B-727 screen-space blend.
##
## Public state for checks: tier ("env"), captures (how
## many times the surroundings have been captured -- 1 in
## normal operation), ripple_phase.

@export var size := Vector2(10.0, 10.0)
@export var tier := "env"

var captures := 0
var ripple_phase := 0.0

var _material: StandardMaterial3D


func _ready() -> void:
	_build()
	captures = 1


func _build() -> void:
	var probe := ReflectionProbe.new()
	probe.name = "EnvCapture"
	probe.update_mode = ReflectionProbe.UPDATE_ONCE
	probe.position = Vector3(0.0, 0.8, 0.0)
	probe.extents = Vector3(size.x * 0.5 + 1.0, 2.5, size.y * 0.5 + 1.0)
	# Never capture layer 2: the water and this quad live
	# there, and a mirror must not reflect itself.
	probe.cull_mask = 0xFFFFF & ~(1 << 1)
	probe.max_distance = 80.0
	add_child(probe)
	_material = StandardMaterial3D.new()
	_material.albedo_color = Color(0.30, 0.45, 0.52)
	_material.metallic = 1.0
	_material.roughness = 0.12
	_material.normal_map = _ripple_normal_map()
	_material.normal_scale = 0.35
	_material.uv1_scale = Vector3(0.25, 0.25, 0.0)
	var quad := MeshInstance3D.new()
	quad.name = "EnvQuad"
	var plane := PlaneMesh.new()
	plane.size = size
	quad.mesh = plane
	quad.material_override = _material
	quad.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	quad.layers = 1 << 1
	add_child(quad)


func _process(delta: float) -> void:
	# Scroll the ripple normals slowly; the reflection itself
	# is the static capture, the motion is only in the ripple.
	ripple_phase += delta
	if _material != null:
		_material.uv1_offset = Vector3(
				ripple_phase * 0.008, ripple_phase * 0.011, 0.0)


func _ripple_normal_map() -> ImageTexture:
	# A tileable ripple normal map from summed sine waves
	# (integer frequencies, so the tile wraps seamlessly),
	# generated once here -- no texture file to ship.
	var n := 128
	var img := Image.create(n, n, false, Image.FORMAT_RGB8)
	for y in n:
		for x in n:
			var u := float(x) / n * TAU
			var v := float(y) / n * TAU
			var dx := (0.6 * cos(u * 3.0 + v * 1.0)
					+ 0.4 * cos(u * 5.0 - v * 2.0 + 1.7))
			var dy := (0.6 * cos(v * 2.0 + u * 1.0 + 0.6)
					+ 0.4 * cos(v * 4.0 + u * 3.0 + 4.2))
			var normal := Vector3(dx * 0.5, dy * 0.5, 1.0).normalized()
			img.set_pixel(x, y, Color(
					normal.x * 0.5 + 0.5,
					normal.y * 0.5 + 0.5,
					normal.z * 0.5 + 0.5))
	return ImageTexture.create_from_image(img)
