class_name UZUFlipbookExplosionDriver
extends Node3D
## Flipbook explosion (B-2106): the sprite-animation
## alternative, on the B-2103 atlas pipeline. The frames
## are drawn ONCE into an atlas (build_atlas_image --
## called by the look tool at placement time, which saves
## res://uzu/explosion_atlas.png into the project), and
## playback steps a frame index on a billboard quad while
## the quad's scale jumps with the index. The light spike
## and the state contract are the B-2002 driver's
## (active / elapsed / progress / shake_amount /
## hitstop_active / last_sfx), plus frame_index and
## atlas_source as public state. Place with
## `look explosion --style flipbook`.

const ATLAS_PATH := "res://uzu/explosion_atlas.png"
const FRAMES := 12
const FRAME_SIZE := 160
const DURATION := 1.93

@export var auto_trigger := false
@export var size_scale := 1.0

var active := false
var elapsed := 0.0
var progress := 0.0
var shake_amount := 0.0
var hitstop_active := false
var last_sfx := ""
var frame_index := 0
var atlas_source := ""

var _quad: MeshInstance3D
var _material: StandardMaterial3D
var _light: OmniLight3D


func _ready() -> void:
	_build()
	if auto_trigger:
		trigger()


func _build() -> void:
	var atlas: Texture2D = load(ATLAS_PATH) as Texture2D
	if atlas != null:
		atlas_source = "file"
	else:
		atlas = ImageTexture.create_from_image(build_atlas_image())
		atlas_source = "generated"
	_material = StandardMaterial3D.new()
	_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_material.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	_material.albedo_texture = atlas
	_material.uv1_scale = Vector3(1.0 / FRAMES, 1.0, 1.0)
	_material.uv1_offset = Vector3(0.0, 0.0, 0.0)
	var quad_mesh := QuadMesh.new()
	quad_mesh.size = Vector2(2.6, 2.6) * size_scale
	quad_mesh.material = _material
	_quad = MeshInstance3D.new()
	_quad.name = "FlipbookQuad"
	_quad.mesh = quad_mesh
	_quad.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_quad.visible = false
	add_child(_quad)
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
	frame_index = 0
	last_sfx = "explosion"
	_quad.visible = true
	_apply_frame()


func _apply_frame() -> void:
	if _material != null:
		_material.uv1_offset = Vector3(
				float(frame_index) / FRAMES, 0.0, 0.0)
	if _quad != null:
		# The sprite jumps bigger with the index (steps, not
		# a smooth zoom): fast growth over the burst frames,
		# then a hold while the smoke frames play.
		var growth: float = clampf(
				0.45 + float(frame_index) * 0.14, 0.45, 1.45)
		_quad.scale = Vector3.ONE * growth


func _process(delta: float) -> void:
	if not active:
		return
	elapsed += delta
	progress = clampf(elapsed / DURATION, 0.0, 1.0)
	hitstop_active = elapsed < 0.05
	shake_amount = 0.55 * maxf(0.0, 1.0 - elapsed / 0.5)
	_light.light_energy = 6.0 * maxf(0.0, 1.0 - elapsed / 0.35)
	var idx: int = mini(FRAMES - 1,
			int(floor(elapsed / DURATION * FRAMES)))
	if idx != frame_index:
		frame_index = idx
		_apply_frame()
	if elapsed >= DURATION:
		active = false
		shake_amount = 0.0
		hitstop_active = false
		_light.light_energy = 0.0
		_quad.visible = false


func build_atlas_image() -> Image:
	# Draw the FRAMES frames side by side. Each frame: a
	# jagged radial burst (white core -> yellow -> orange ->
	# red rim) that grows over the first frames, then breaks
	# up and greys into smoke as holes open and alpha falls.
	# Pure trig, deterministic.
	var img := Image.create(FRAME_SIZE * FRAMES, FRAME_SIZE,
			false, Image.FORMAT_RGBA8)
	img.fill(Color(0, 0, 0, 0))
	for f in FRAMES:
		var q: float = float(f) / float(FRAMES - 1)
		var radius: float = 0.30 + 0.50 * sqrt(minf(q * 1.8, 1.0))
		var smoke_mix: float = clampf((q - 0.55) / 0.45, 0.0, 1.0)
		var hole_threshold: float = 1.2 - 0.55 * smoke_mix
		for y in FRAME_SIZE:
			var v: float = float(y) / float(FRAME_SIZE - 1) * 2.0 - 1.0
			for x in FRAME_SIZE:
				var u: float = float(x) / float(FRAME_SIZE - 1) * 2.0 - 1.0
				var d: float = Vector2(u, v).length()
				var ang: float = atan2(v, u)
				var edge: float = radius * (
						1.0 + 0.16 * sin(ang * 7.0 + float(f) * 1.3)
						+ 0.10 * sin(ang * 13.0 - float(f) * 2.1))
				if d > edge:
					continue
				var t: float = d / maxf(edge, 0.001)
				var col: Color
				if t < 0.35:
					col = Color(1.0, 0.97, 0.88)
				elif t < 0.62:
					col = Color(1.0, 0.80, 0.25)
				elif t < 0.85:
					col = Color(1.0, 0.48, 0.12)
				else:
					col = Color(0.85, 0.20, 0.04)
				var wobble: float = 0.08 * sin(
						u * 9.0 - float(f)) * sin(v * 8.0 + float(f) * 1.7)
				col = Color(
						clampf(col.r + wobble, 0.0, 1.0),
						clampf(col.g + wobble, 0.0, 1.0),
						clampf(col.b + wobble, 0.0, 1.0))
				# Dissolution: a trig "noise" field opens
				# holes as the smoke phase advances.
				var field: float = 0.5 + 0.5 * sin(
						u * 6.0 + float(f) * 0.7) * sin(v * 5.0 - float(f))
				if smoke_mix > 0.0 and field > hole_threshold:
					continue
				col = col.lerp(Color(0.36, 0.34, 0.33), smoke_mix * 0.8)
				var alpha: float = clampf((edge - d) / 0.10, 0.0, 1.0)
				alpha *= 1.0 - 0.65 * smoke_mix
				img.set_pixel(f * FRAME_SIZE + x, y,
						Color(col.r, col.g, col.b, alpha))
	return img
