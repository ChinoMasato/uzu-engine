class_name UZUCelWater
extends Node3D
## Cel water (B-2102): the flat, anime-look alternative to
## the B-727 shader water. Two hard colour tones whose
## boundary drifts with a slow noise, plus foam stripes that
## scroll in from the edges. No reflection, no screen-space
## anything -- unshaded and Compatibility-safe, and the
## lightest of the three water methods. The pair for the
## retro-anime look (B-1901).
##
## Public state for checks: scroll_phase (advances with
## time; the foam and the tone boundary move with it).

const CEL_WATER_SHADER := """
shader_type spatial;
render_mode unshaded, cull_disabled;
uniform vec3 deep_color : source_color = vec3(0.05, 0.25, 0.45);
uniform vec3 light_color : source_color = vec3(0.16, 0.52, 0.66);
uniform vec3 foam_color : source_color = vec3(0.95, 0.98, 1.0);
uniform float scroll_speed = 0.35;

varying vec2 plane_uv;

void vertex() {
	plane_uv = UV;
}

float hash21(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash21(i), hash21(i + vec2(1.0, 0.0)), u.x),
			mix(hash21(i + vec2(0.0, 1.0)),
				hash21(i + vec2(1.0, 1.0)), u.x), u.y);
}

void fragment() {
	// Two flat tones, hard edge, drifting boundary.
	float n = vnoise(plane_uv * 5.0
			+ vec2(TIME * 0.021, TIME * 0.013));
	vec3 col = n > 0.48 ? light_color : deep_color;
	// Foam: stripes in the edge band, scrolling inward,
	// broken up by a second noise so they read as lapping
	// water rather than a barcode.
	float edge = min(min(plane_uv.x, 1.0 - plane_uv.x),
			min(plane_uv.y, 1.0 - plane_uv.y));
	float band = fract(edge * 16.0 - TIME * scroll_speed);
	float foam_mask = step(0.86, band) * step(edge, 0.16)
			* step(0.35, vnoise(plane_uv * 9.0
					+ vec2(0.0, TIME * 0.05)));
	col = mix(col, foam_color, foam_mask);
	ALBEDO = col;
}
"""

@export var size := Vector2(10.0, 10.0)

var scroll_phase := 0.0


func _ready() -> void:
	var shader := Shader.new()
	shader.code = CEL_WATER_SHADER
	var material := ShaderMaterial.new()
	material.shader = shader
	var quad := MeshInstance3D.new()
	quad.name = "CelWaterQuad"
	var plane := PlaneMesh.new()
	plane.size = size
	quad.mesh = plane
	quad.material_override = material
	quad.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(quad)


func _process(delta: float) -> void:
	scroll_phase += delta
