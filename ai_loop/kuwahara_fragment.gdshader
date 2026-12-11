// Kuwahara paint filter, fragment version (B-1904).
// A full-screen quad reads the screen texture and, for each pixel,
// writes the mean colour of the quadrant (of four around it) with
// the lowest colour variance. Same algorithm and output as
// kuwahara_effect.gd (the CompositorEffect version: max pixel
// difference 0 on the kuwahara_demo stage), at the same cost.
// Radius 3 is the adopted default: RTX 4050 at 1080p measured
// +1.38 ms (radius 4: +2.39 ms, over the 2 ms budget).
// `uzu.py look <project> kuwahara` copies this file into the
// project as res://uzu/kuwahara_fragment.gdshader.
shader_type spatial;
render_mode unshaded, depth_draw_never, depth_test_disabled, cull_disabled, fog_disabled, shadows_disabled;

uniform sampler2D screen_tex : hint_screen_texture, filter_linear, repeat_disable;
uniform int radius = 3;

void vertex() {
	// Cover the whole screen whatever the camera does.
	POSITION = vec4(VERTEX.xy, 1.0, 1.0);
}

void fragment() {
	vec2 texel = 1.0 / VIEWPORT_SIZE;
	vec2 pos = SCREEN_UV;
	vec3 means[4];
	vec3 squares[4];
	int counts[4];
	for (int i = 0; i < 4; i++) {
		means[i] = vec3(0.0);
		squares[i] = vec3(0.0);
		counts[i] = 0;
	}
	for (int y = -radius; y <= radius; y++) {
		for (int x = -radius; x <= radius; x++) {
			if (x == 0 || y == 0) {
				continue;
			}
			int q = (x > 0 ? 1 : 0) + (y > 0 ? 2 : 0);
			vec3 c = texture(screen_tex, pos + vec2(float(x), float(y)) * texel).rgb;
			means[q] += c;
			squares[q] += c * c;
			counts[q] += 1;
		}
	}
	float best = 1e9;
	vec3 colour = texture(screen_tex, pos).rgb;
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
	ALBEDO = colour;
}
