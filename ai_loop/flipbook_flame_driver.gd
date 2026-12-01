class_name UZUFlipbookFlameDriver
extends Node3D
## Flipbook flame driver (B-2103): the sprite-animation
## alternative to the B-2001 shader flame. The frames are
## drawn ONCE into an atlas (build_atlas_image -- called by
## the look tool at placement time, which saves
## res://uzu/flame_atlas.png into the project; the
## precompute principle), and playback just steps a frame
## index at a fixed fps, the way 2D sprite games have
## always done it. No per-frame shader noise.
##
## The light flicker keeps the B-2001 driver contract
## (flicker_value / phase as public state, one value driving
## the light), and frame_index is public state too, so a
## check can watch the stepping directly.
##
## If the atlas file is missing at runtime (a project that
## was assembled by hand), the driver rebuilds it in memory
## -- atlas_source says which happened ("file"/"generated").

const ATLAS_PATH := "res://uzu/flame_atlas.png"
const FRAMES := 8
const FRAME_W := 128
const FRAME_H := 192
const FPS := 8.0

@export var base_energy := 2.2
@export var flicker_amount := 0.35
@export var flicker_speed := 9.0

var frame_index := 0
var flicker_value := 1.0
var phase := 0.0
var atlas_source := ""

var _light: OmniLight3D
var _materials: Array[ShaderMaterial] = []
var _accumulator := 0.0


func _ready() -> void:
	_light = get_node_or_null("FlameLight") as OmniLight3D
	for child in get_children():
		var mi := child as MeshInstance3D
		if mi != null and mi.material_override is ShaderMaterial:
			_materials.append(mi.material_override as ShaderMaterial)
	var atlas: Texture2D = load(ATLAS_PATH) as Texture2D
	if atlas != null:
		atlas_source = "file"
	else:
		atlas = ImageTexture.create_from_image(build_atlas_image())
		atlas_source = "generated"
	for mat in _materials:
		mat.set_shader_parameter("atlas", atlas)
		mat.set_shader_parameter("frames", float(FRAMES))
		mat.set_shader_parameter("frame", 0.0)


func _process(delta: float) -> void:
	# The B-2001 flicker, unchanged: light and body breathe
	# from the one value.
	phase += delta * flicker_speed
	var n := 0.6 * sin(phase * 1.7) + 0.4 * sin(phase * 4.3 + 1.7)
	flicker_value = 1.0 + flicker_amount * n
	if _light != null:
		_light.light_energy = base_energy * flicker_value
	# Stepped playback: the index holds, then jumps -- that
	# hold is what makes it read as a flipbook.
	_accumulator += delta
	var step_time := 1.0 / FPS
	while _accumulator >= step_time:
		_accumulator -= step_time
		frame_index = (frame_index + 1) % FRAMES
	for mat in _materials:
		mat.set_shader_parameter("frame", float(frame_index))
		mat.set_shader_parameter("strength", flicker_value)


func build_atlas_image() -> Image:
	# Draw the FRAMES frames side by side. Each frame: a
	# teardrop silhouette whose centre wobbles more toward
	# the tip, coloured core (white-yellow) -> mid (orange)
	# -> edge (red), alpha feathered at the rim. Pure trig,
	# deterministic -- the same inputs always draw the
	# same atlas.
	var img := Image.create(FRAME_W * FRAMES, FRAME_H, false,
			Image.FORMAT_RGBA8)
	img.fill(Color(0, 0, 0, 0))
	for f in FRAMES:
		var p: float = float(f) / float(FRAMES) * TAU
		var height_scale: float = 0.92 + 0.08 * sin(p * 2.0)
		for y in FRAME_H:
			var v: float = 1.0 - float(y) / float(FRAME_H - 1)  # 0 bottom
			var vs: float = clampf(v / height_scale, 0.0, 1.0)
			var half_w: float = 0.52 * pow(1.0 - vs, 0.65) + 0.02
			var centre: float = 0.16 * sin(vs * 5.0 + p + vs * vs * 3.0) * vs
			for x in FRAME_W:
				var u: float = float(x) / float(FRAME_W - 1) * 2.0 - 1.0
				var d: float = absf(u - centre) / maxf(half_w, 0.001)
				if d >= 1.15:
					continue
				var wobble: float = 0.12 * sin(u * 7.0 + vs * 9.0 - p * 2.0)
				var t: float = clampf(d + vs * 0.30 + wobble * d, 0.0, 1.0)
				var col: Color
				if t < 0.45:
					col = Color(1.0, 0.93, 0.72).lerp(
							Color(1.0, 0.55, 0.15), t / 0.45)
				else:
					col = Color(1.0, 0.55, 0.15).lerp(
							Color(0.82, 0.16, 0.03), (t - 0.45) / 0.55)
				var alpha: float = clampf((1.05 - d) / 0.25, 0.0, 1.0)
				alpha *= clampf(vs / 0.04, 0.0, 1.0)  # grounded base
				img.set_pixel(f * FRAME_W + x, y,
						Color(col.r, col.g, col.b, alpha))
	return img
