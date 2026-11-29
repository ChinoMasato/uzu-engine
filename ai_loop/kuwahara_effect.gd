extends CompositorEffect
class_name UZUKuwahara
## Paint-filter prototype (B-1904): a basic 4-quadrant Kuwahara
## filter as a Forward+ CompositorEffect. For each pixel, the
## quadrant (of four around it) with the lowest colour variance
## wins and its mean colour is written -- flat painterly regions
## with edges kept, the first step toward the anisotropic
## variant. Forward+ only (CompositorEffect does not run in
## Compatibility); `look kuwahara` reports that in its result.
##
## PROTOTYPE under a measurement gate: the backlog item stays
## open until a local RTX 4050 frame-cost measurement at 1080p
## lands in iterations (budget guide 2 ms). Until the gate
## passes this effect is deliberately absent from the MCP
## catalog; apply it through `uzu.py look kuwahara`.
##
## Implementation notes (measured on this engine, 2026-11-30):
## the scene colour texture has neither CAN_COPY_TO nor
## CAN_COPY_FROM usage, so texture_copy cannot move it. The
## filter therefore runs in two compute passes inside one
## callback: pass 0 imageLoads the shared colour view into a
## private snapshot, pass 1 reads the snapshot through a sampler
## and imageStores the filtered result back into the shared
## colour view (the documented CompositorEffect pattern). The
## imageStore layout qualifier must match the colour buffer
## format (rgba16f for Forward+), picked at runtime.
##
## The RenderingDevice is created lazily in the render callback:
## look_tool.gd loads this script under the dummy rendering
## server, where touching the RD in _init would fail.

@export var radius: int = 4

var _rd: RenderingDevice = null
var _shader: RID
var _pipeline: RID
var _format_qualifier := ""

const COMPUTE := """
#version 450
layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;
layout(set = 0, binding = 0) uniform sampler2D source_texture;
layout(%FORMAT%, set = 0, binding = 1) uniform image2D output_image;
layout(%FORMAT%, set = 0, binding = 2) uniform image2D source_image;
layout(push_constant, std430) uniform Params {
	vec2 raster_size;
	float radius;
	float mode;
} params;

void main() {
	ivec2 uv = ivec2(gl_GlobalInvocationID.xy);
	if (uv.x >= int(params.raster_size.x)
			|| uv.y >= int(params.raster_size.y)) {
		return;
	}
	if (params.mode < 0.5) {
		imageStore(output_image, uv, imageLoad(source_image, uv));
		return;
	}
	vec2 texel = 1.0 / params.raster_size;
	vec2 pos = (vec2(uv) + 0.5) * texel;
	int r = int(params.radius);
	vec3 means[4];
	vec3 squares[4];
	int counts[4];
	for (int i = 0; i < 4; i++) {
		means[i] = vec3(0.0);
		squares[i] = vec3(0.0);
		counts[i] = 0;
	}
	for (int y = -r; y <= r; y++) {
		for (int x = -r; x <= r; x++) {
			if (x == 0 || y == 0) {
				continue;
			}
			int q = (x > 0 ? 1 : 0) + (y > 0 ? 2 : 0);
			vec3 c = texture(source_texture,
				pos + vec2(float(x), float(y)) * texel).rgb;
			means[q] += c;
			squares[q] += c * c;
			counts[q] += 1;
		}
	}
	float best = 1e9;
	vec3 colour = texture(source_texture, pos).rgb;
	for (int i = 0; i < 4; i++) {
		if (counts[i] == 0) {
			continue;
		}
		vec3 mean = means[i] / float(counts[i]);
		vec3 varv = abs(squares[i] / float(counts[i]) - mean * mean);
		float v = varv.r + varv.g + varv.b;
		if (v < best) {
			best = v;
			colour = mean;
		}
	}
	imageStore(output_image, uv, vec4(colour, 1.0));
}
"""


func _init() -> void:
	effect_callback_type = EFFECT_CALLBACK_TYPE_POST_OPAQUE


func _ensure_pipeline(format_qualifier: String) -> bool:
	if _rd != null and _format_qualifier == format_qualifier:
		return _pipeline.is_valid()
	_rd = RenderingServer.get_rendering_device()
	if _rd == null:
		return false
	_format_qualifier = format_qualifier
	var source := RDShaderSource.new()
	source.language = RenderingDevice.SHADER_LANGUAGE_GLSL
	source.source_compute = COMPUTE.replace("%FORMAT%", format_qualifier)
	var spirv := _rd.shader_compile_spirv_from_source(source)
	if spirv.compile_error_compute != "":
		push_error("UZUKuwahara: " + spirv.compile_error_compute)
		return false
	_shader = _rd.shader_create_from_spirv(spirv)
	_pipeline = _rd.compute_pipeline_create(_shader)
	return _pipeline.is_valid()


func _image_uniform(binding: int, texture: RID) -> RDUniform:
	var uniform := RDUniform.new()
	uniform.uniform_type = RenderingDevice.UNIFORM_TYPE_IMAGE
	uniform.binding = binding
	uniform.add_id(texture)
	return uniform


func _dispatch(groups_x: int, groups_y: int, uniforms: Array, push: PackedFloat32Array) -> RID:
	var uniform_set := _rd.uniform_set_create(uniforms, _shader, 0)
	var compute_list := _rd.compute_list_begin()
	_rd.compute_list_bind_compute_pipeline(compute_list, _pipeline)
	_rd.compute_list_bind_uniform_set(compute_list, uniform_set, 0)
	_rd.compute_list_set_push_constant(compute_list, push.to_byte_array(), push.size() * 4)
	_rd.compute_list_dispatch(compute_list, groups_x, groups_y, 1)
	_rd.compute_list_end()
	return uniform_set


func _render_callback(callback_type: int, render_data: RenderData) -> void:
	if not enabled or callback_type != effect_callback_type:
		return
	var buffers := render_data.get_render_scene_buffers() as RenderSceneBuffersRD
	if buffers == null:
		return
	var probe_rd := RenderingServer.get_rendering_device()
	if probe_rd == null:
		return
	var probe_format := probe_rd.texture_get_format(buffers.get_color_layer(0)).format
	var qualifier := "rgba16f"
	if probe_format == RenderingDevice.DATA_FORMAT_R8G8B8A8_UNORM \
			or probe_format == RenderingDevice.DATA_FORMAT_R8G8B8A8_SRGB:
		qualifier = "rgba8"
	if not _ensure_pipeline(qualifier):
		return
	var size := buffers.get_internal_size()
	if size.x == 0 or size.y == 0:
		return
	var groups_x := (size.x + 7) / 8
	var groups_y := (size.y + 7) / 8
	for eye in range(buffers.get_view_count()):
		var color_rid := buffers.get_color_layer(eye)
		var view := RDTextureView.new()
		var shared_color := _rd.texture_create_shared(view, color_rid)
		var fmt := _rd.texture_get_format(color_rid)
		var snap_format := RDTextureFormat.new()
		snap_format.format = fmt.format
		snap_format.width = fmt.width
		snap_format.height = fmt.height
		snap_format.usage_bits = RenderingDevice.TEXTURE_USAGE_SAMPLING_BIT \
			| RenderingDevice.TEXTURE_USAGE_STORAGE_BIT
		var snapshot := _rd.texture_create(snap_format, view)
		var sampler := RDSamplerState.new()
		sampler.min_filter = RenderingDevice.SAMPLER_FILTER_LINEAR
		sampler.mag_filter = RenderingDevice.SAMPLER_FILTER_LINEAR
		var sampler_rid := _rd.sampler_create(sampler)
		var sampled := RDUniform.new()
		sampled.uniform_type = RenderingDevice.UNIFORM_TYPE_SAMPLER_WITH_TEXTURE
		sampled.binding = 0
		sampled.add_id(sampler_rid)
		sampled.add_id(snapshot)
		# Pass 0: snapshot the colour buffer (imageLoad, because
		# texture_copy is not permitted on the scene buffers).
		var copy_push := PackedFloat32Array([float(size.x), float(size.y), float(radius), 0.0])
		var copy_set := _dispatch(groups_x, groups_y,
			[sampled, _image_uniform(1, snapshot), _image_uniform(2, shared_color)],
			copy_push)
		# Pass 1: filter from the snapshot into the colour buffer.
		var filter_push := PackedFloat32Array([float(size.x), float(size.y), float(radius), 1.0])
		var filter_set := _dispatch(groups_x, groups_y,
			[sampled, _image_uniform(1, shared_color), _image_uniform(2, snapshot)],
			filter_push)
		_rd.free_rid(copy_set)
		_rd.free_rid(filter_set)
		_rd.free_rid(shared_color)
		_rd.free_rid(snapshot)
		_rd.free_rid(sampler_rid)
