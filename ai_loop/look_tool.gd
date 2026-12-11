extends SceneTree
## Agent-facing command line for the U.ZU look (UZULook). Run through ai_loop/look.sh.
##
## Commands (after "--"):
##   apply    --scene res://main.tscn [--quality high|standard|low] [--atmosphere clear|humid|golden_hour|night] [--clouds]
##   rig      --scene res://main.tscn [--atmosphere ...]          adds fill and rim lights
##   lamp     --scene res://main.tscn --position x,y,z [--quality ...]
##   camera   --scene res://main.tscn [--node Path/To/Camera3D] [--lens wide|standard|telephoto] [--shift 0.2] [--eye standing|low]
##   material --kind skin|foliage|foliage_wind|glass|water|lamp --out res://materials/water.tres   (foliage_wind sways, B-720)
##   material --kind water --scene res://main.tscn --node Path/To/MeshInstance3D   assigns it as the material override
##   sprite   --scene res://main.tscn [--node Path/To/Sprite3D] [--normal res://n.png] [--outline 1] [--blob 0.4]
##            makes Sprite3D nodes lit pixel-art sprites (all of them without --node), with an optional blob shadow (B-716)
##   texels   --scene res://main.tscn [--tolerance 0.05]   texel density check of the sprites (B-717): warns on sprites
##            whose world texel size differs from the others' (median) and on blurry (non-nearest) filtering
##   pixel    --scene res://main.tscn [--texel 0.06] [--snap]   pixel discipline preset (B-717): one texel size for all
##            sprites, nearest filtering (also the project default), --snap puts sprites on the texel grid
##   hd2d     --scene res://main.tscn [--atmosphere golden_hour] [--no-camera]   the HD-2D preset in one command (B-722):
##            look + tilt-shift + lit outlined sprites with blob shadows + one texel size + telephoto camera rig
##   particles --scene res://main.tscn --kind dust|fireflies|snow|embers [--position x,y,z] [--extents x,y,z]   sparkle particles (B-718)
##   godrays  --scene res://main.tscn --position x,y,z [--width 3] [--length 8]   fake god rays along the sun's light (B-719)
##   palette  --scene res://main.tscn [--levels 6] [--strength 1] [--scale 1]   palette quantization with ordered dithering (B-721)
##   anime    --scene res://main.tscn --cell Hero* [--paint Ground,House*] [--blob-radius 0] [--stepped 24]
##            (--stepped records the B-1902 stage as uzu_step_fps metadata on the cel nodes)
##            the retro-anime look preset (B-1901): cel nodes get a 3-step toon shader (base colour from the
##            node's material or cel_base/cel_shadow/cel_highlight metadata), an outline, no computed shadow
##            and a blob shadow; paint nodes get fixed (unshaded) lighting. Values declared in look_presets.py.
##   film     --scene res://main.tscn [--glow 0.8] [--grain 0.25] [--vignette 0.3] [--levels 0] [--contrast 0.08]
##            [--halation] [--aberration] [--bloom-masked] (+ per-effect --*-strength/-threshold/-radius, B-1903)
##            the film finish preset (B-1603): environment glow + an animated grain / vignette / colour-depth
##            canvas post chain ("UZUFilmPost"). Values are the fighter measurements declared in look_presets.py.
##   water    --scene res://main.tscn [--position x,y,z] [--size 10,10] [--shallow #339e94] [--deep #04182a] [--clarity 2]
##            [--waves 0.6] [--wave-scale 1.5] [--wave-speed 1] [--swell 0.04] [--foam 0.3] [--refraction 0.03] [--reflection 1]
##            a water surface (B-727): color and see-through by depth, waves, refraction, shore foam, reflections
##   kuwahara --scene res://main.tscn [--radius 3]   the Kuwahara paint filter (B-1904): a full-screen quad
##            ("UZUKuwahara") with a fragment shader copied to res://uzu/kuwahara_fragment.gdshader flattens
##            regions into painterly washes and keeps strong edges. Radius 3 (default) costs +1.4 ms at 1080p
##            on an RTX 4050; radius 4 is over the 2 ms budget. Forward+ verified. Values in look_presets.py.
##   info     lists the options
## Prints one line "UZU_RESULT {json}" with {"ok": bool, ...}; exits 0 on success, 1 on error.

const QUALITIES := {"high": UZULook.QUALITY_HIGH, "standard": UZULook.QUALITY_STANDARD, "low": UZULook.QUALITY_LOW}
const ATMOSPHERES := {"clear": UZULook.ATMOSPHERE_CLEAR, "humid": UZULook.ATMOSPHERE_HUMID, "golden_hour": UZULook.ATMOSPHERE_GOLDEN_HOUR, "night": UZULook.ATMOSPHERE_NIGHT}
const MATERIALS := {"skin": UZULook.MATERIAL_SKIN, "foliage": UZULook.MATERIAL_FOLIAGE, "glass": UZULook.MATERIAL_GLASS, "water": UZULook.MATERIAL_WATER, "lamp": UZULook.MATERIAL_LAMP}
const LENSES := {"wide": UZULook.LENS_WIDE, "standard": UZULook.LENS_STANDARD, "telephoto": UZULook.LENS_TELEPHOTO}
const PARTICLES := {"dust": UZULook.PARTICLES_DUST, "fireflies": UZULook.PARTICLES_FIREFLIES, "snow": UZULook.PARTICLES_SNOW, "embers": UZULook.PARTICLES_EMBERS}
const EYE_LEVELS := {"standing": UZULook.EYE_LEVEL_STANDING, "low": UZULook.EYE_LEVEL_LOW}

# The flame shader (B-2001): value noise scrolling upward eats
# into a teardrop profile; the colour ramps white-yellow at the
# core through orange to a red edge. Unshaded, so it reads in
# every renderer, Compatibility included. The strength uniform
# is driven by UZUFlameDriver together with the kit's light.
const FLIPBOOK_FLAME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, cull_disabled, depth_draw_opaque;
uniform sampler2D atlas;
uniform float frames = 8.0;
uniform float frame = 0.0;
uniform float strength = 1.0;

void fragment() {
	vec2 uv = vec2((UV.x + frame) / frames, UV.y);
	vec4 tex = texture(atlas, uv);
	ALBEDO = tex.rgb * strength;
	ALPHA = tex.a;
}
"""

const FLAME_SHADER := """
shader_type spatial;
render_mode unshaded, blend_mix, cull_disabled, depth_draw_opaque;
uniform float strength = 1.0;
uniform float seed = 0.0;

float fhash(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float fnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	f = f * f * (3.0 - 2.0 * f);
	return mix(mix(fhash(i), fhash(i + vec2(1.0, 0.0)), f.x),
			mix(fhash(i + vec2(0.0, 1.0)), fhash(i + vec2(1.0, 1.0)), f.x), f.y);
}

void fragment() {
	float v = 1.0 - UV.y;
	float rise = TIME * 1.9 + seed * 17.0;
	float n = fnoise(vec2(UV.x * 3.0 + seed * 9.0, v * 2.2 - rise)) * 0.65
			+ fnoise(vec2(UV.x * 7.0 - seed * 5.0, v * 5.0 - rise * 1.7)) * 0.35;
	float sway = (n - 0.5) * 0.45 * v;
	float profile = sin(3.14159 * clamp(UV.x + sway, 0.0, 1.0));
	float body = pow(max(profile, 0.0), 0.8) * pow(1.0 - v, 1.25);
	float intensity = body * (0.75 + 0.6 * n) * strength;
	float alpha = smoothstep(0.16, 0.55, intensity);
	vec3 col = mix(vec3(0.85, 0.18, 0.02), vec3(1.0, 0.48, 0.07), clamp(intensity * 1.7, 0.0, 1.0));
	col = mix(col, vec3(1.0, 0.9, 0.55), clamp((intensity - 0.5) * 2.4, 0.0, 1.0) * (1.0 - v));
	ALBEDO = col * 1.7;
	ALPHA = alpha;
}
"""

# The film finish post shader (B-1603; B-1903 extension uniforms are
# declared here with defaults off and wired by that item). A canvas
# shader over the screen texture, so it works in every renderer,
# Compatibility included.
const FILM_SHADER := """
shader_type canvas_item;
uniform sampler2D screen_texture : hint_screen_texture, repeat_disable, filter_linear;
uniform float grain_amount : hint_range(0.0, 1.0) = 0.25;
uniform float grain_size : hint_range(0.25, 8.0) = 1.0;
uniform float vignette_strength : hint_range(0.0, 1.0) = 0.3;
uniform int color_levels : hint_range(0, 64) = 0;
uniform float contrast : hint_range(0.0, 0.5) = 0.08;
uniform bool halation_enabled = false;
uniform float halation_strength : hint_range(0.0, 2.0) = 0.35;
uniform float halation_threshold : hint_range(0.0, 1.0) = 0.75;
uniform float halation_radius : hint_range(0.0, 0.1) = 0.012;
uniform bool ca_enabled = false;
uniform float ca_strength : hint_range(0.0, 0.05) = 0.0035;
uniform bool bloom_enabled = false;
uniform float bloom_strength : hint_range(0.0, 3.0) = 0.6;
uniform float bloom_threshold : hint_range(0.0, 1.0) = 0.85;
uniform float bloom_radius : hint_range(0.0, 0.1) = 0.02;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

void fragment() {
	vec2 uv = SCREEN_UV;
	vec4 col;
	if (ca_enabled) {
		vec2 d = (uv - 0.5) * ca_strength;
		col = vec4(texture(screen_texture, uv + d).r,
			texture(screen_texture, uv).g,
			texture(screen_texture, uv - d).b, 1.0);
	} else {
		col = texture(screen_texture, uv);
	}
	if (halation_enabled || bloom_enabled) {
		vec3 halo = vec3(0.0);
		vec3 bloom = vec3(0.0);
		for (int i = 0; i < 8; i++) {
			float a = float(i) * 0.785398;
			vec2 off = vec2(cos(a), sin(a));
			if (halation_enabled) {
				vec3 s = texture(screen_texture, uv + off * halation_radius).rgb;
				float l = max(s.r, max(s.g, s.b));
				halo += s * smoothstep(halation_threshold, 1.0, l);
			}
			if (bloom_enabled) {
				vec3 s = texture(screen_texture, uv + off * bloom_radius).rgb;
				float l = max(s.r, max(s.g, s.b));
				bloom += s * smoothstep(bloom_threshold, 1.0, l);
			}
		}
		halo /= 8.0;
		bloom /= 8.0;
		float own = max(col.r, max(col.g, col.b));
		if (halation_enabled) {
			col.rgb += halo * halation_strength * vec3(1.0, 0.35, 0.2)
				* (1.0 - smoothstep(halation_threshold, 1.0, own));
		}
		if (bloom_enabled) {
			float mask = 1.0 - smoothstep(bloom_threshold, bloom_threshold + 0.05, own);
			col.rgb += bloom * bloom_strength * mask;
		}
	}
	if (color_levels > 0) {
		float lv = float(color_levels);
		col.rgb = (floor(col.rgb * lv) + 0.5) / lv;
	}
	if (contrast > 0.0) {
		col.rgb = mix(col.rgb, smoothstep(0.0, 1.0, col.rgb), contrast);
	}
	if (vignette_strength > 0.0) {
		float d = distance(uv, vec2(0.5));
		float v = smoothstep(0.85, 0.35, d);
		col.rgb *= mix(1.0, v, vignette_strength);
	}
	if (grain_amount > 0.0) {
		float g = hash12(floor(uv * vec2(1920.0, 1080.0) / grain_size)
			+ vec2(fract(TIME) * 43.7));
		col.rgb += (g - 0.5) * grain_amount * 0.25;
	}
	COLOR = col;
}
"""


# The cel toon shader (B-1901). Three-step shading in light():
# the NdotL*attenuation level falls into the shadow band, the
# base band or the highlight band, each tinting the asset's own
# base colour (the per-asset 3-colour declaration arrives as the
# shadow/highlight tint uniforms). The outline is a fresnel rim
# folded into the albedo. Wobble uniforms are declared with
# amount 0; B-1902 wires them.
const TOON_SHADER := """
shader_type spatial;
render_mode specular_disabled;
uniform vec3 base_color : source_color = vec3(1.0, 1.0, 1.0);
uniform vec3 shadow_tint : source_color = vec3(0.55, 0.58, 0.75);
uniform vec3 highlight_tint : source_color = vec3(1.15, 1.12, 1.05);
uniform float shadow_threshold : hint_range(0.0, 1.0) = 0.35;
uniform float highlight_threshold : hint_range(0.0, 1.0) = 0.75;
uniform float outline_width : hint_range(0.0, 1.0) = 0.55;
uniform vec3 outline_color : source_color = vec3(0.08, 0.07, 0.1);
uniform float wobble_amount : hint_range(0.0, 1.0) = 0.0;
uniform float wobble_phase = 0.0;

varying float rim_factor;
varying vec3 world_vertex;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

void vertex() {
	world_vertex = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	ALBEDO = base_color;
	ROUGHNESS = 1.0;
	float rim = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
	rim_factor = rim;
	if (rim > 1.0 - outline_width * 0.45) {
		ALBEDO = outline_color;
	}
}

void light() {
	float level = clamp(dot(NORMAL, LIGHT), -1.0, 1.0) * ATTENUATION;
	if (wobble_amount > 0.0) {
		level += (hash12(floor(world_vertex.xz * 14.0)
			+ floor(world_vertex.yy * 14.0)
			+ wobble_phase) - 0.5) * wobble_amount * 0.35;
	}
	vec3 tint = vec3(1.0);
	float intensity = 0.85;
	if (level < shadow_threshold) {
		tint = shadow_tint;
		intensity = 0.55;
	} else if (level > highlight_threshold) {
		tint = highlight_tint;
		intensity = 1.0;
	}
	DIFFUSE_LIGHT += ALBEDO * tint * LIGHT_COLOR * intensity;
	SPECULAR_LIGHT += vec3(0.0);
}
"""


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	var result := _run(args)
	print("UZU_RESULT " + JSON.stringify(result))
	quit(0 if result.get("ok", false) else 1)


func _option(args: PackedStringArray, name: String, default: String = "") -> String:
	var i := args.find("--" + name)
	return args[i + 1] if i >= 0 and i + 1 < args.size() else default


# The material for a --kind: a preset, or the wind-swayed foliage (B-720).
func _material(kind: String) -> Material:
	if kind == "foliage_wind":
		return UZULook.create_wind_foliage_material()
	return UZULook.create_material(MATERIALS[kind]) if MATERIALS.has(kind) else null


func _pick(table: Dictionary, args: PackedStringArray, name: String, default: String) -> Variant:
	var key := _option(args, name, default)
	if not table.has(key):
		return null
	return table[key]


func _error(message: String) -> Dictionary:
	return {"ok": false, "error": message}


func _load_scene(path: String) -> Node:
	if path.is_empty():
		return null
	var packed := load(path) as PackedScene
	return packed.instantiate(PackedScene.GEN_EDIT_STATE_INSTANCE) if packed else null


func _save_scene(root: Node, path: String) -> Error:
	var packed := PackedScene.new()
	var err := packed.pack(root)
	if err == OK:
		err = ResourceSaver.save(packed, path)
	return err


func _run(args: PackedStringArray) -> Dictionary:
	if args.is_empty() or args[0] == "info":
		var info := {"ok": true, "particle": PARTICLES.keys(), "commands": ["apply", "hd2d", "particles", "godrays", "water", "palette", "film", "kuwahara", "anime", "glass", "flame", "explosion", "rig", "lamp", "camera", "material", "sprite", "texels", "pixel", "pixel-preset", "shot", "check", "panorama", "bake", "info"], "quality": QUALITIES.keys(), "atmosphere": ATMOSPHERES.keys(), "material": MATERIALS.keys() + ["foliage_wind"], "lens": LENSES.keys(), "eye": EYE_LEVELS.keys()}
		# B-2107: the effect-method table (which method for
		# water / flame / explosion, and what each is for) is
		# declared once in effect_methods.json next to this
		# script and pinned by test_effect_methods.py.
		var methods_path: String = (get_script() as Resource).resource_path.get_base_dir() + "/effect_methods.json"
		var methods_text := FileAccess.get_file_as_string(methods_path)
		if not methods_text.is_empty():
			var parsed = JSON.parse_string(methods_text)
			if parsed is Dictionary:
				info["effect_methods"] = parsed
		return info
	var command := args[0]

	if command == "material" and _option(args, "scene").is_empty():
		var material := _material(_option(args, "kind"))
		var out := _option(args, "out")
		if material == null or out.is_empty():
			return _error("material needs --kind %s and --out res://path.tres (or --scene and --node to assign it)" % "|".join(MATERIALS.keys()))
		DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(out.get_base_dir()))
		var err := ResourceSaver.save(material, out)
		return {"ok": err == OK, "command": command, "saved": out, "error": error_string(err) if err != OK else ""}

	if command == "pixel-preset":
		# B-1212: the project-level pixel-art discipline from
		# AGENTS.md, in one call. No scene is involved; the
		# settings are the project file itself.
		var base := _option(args, "base", "160x90").split("x")
		if base.size() != 2:
			return _error("pixel-preset needs --base WxH (e.g. 160x90)")
		ProjectSettings.set_setting("display/window/size/viewport_width", base[0].to_int())
		ProjectSettings.set_setting("display/window/size/viewport_height", base[1].to_int())
		ProjectSettings.set_setting("display/window/stretch/mode", "viewport")
		ProjectSettings.set_setting("display/window/stretch/scale_mode", "integer")
		ProjectSettings.set_setting("display/window/stretch/aspect", "keep")
		ProjectSettings.set_setting("rendering/textures/canvas_textures/default_texture_filter", 0)
		ProjectSettings.set_setting("rendering/2d/snap/snap_2d_transforms_to_pixel", true)
		ProjectSettings.set_setting("rendering/2d/snap/snap_2d_vertices_to_pixel", true)
		ProjectSettings.set_setting("gui/theme/default_font_antialiasing", 0)
		var perr := ProjectSettings.save()
		if perr != OK:
			return _error("pixel-preset could not save project settings: %s" % error_string(perr))
		return {"ok": true, "command": command, "base": [base[0].to_int(), base[1].to_int()], "settings": {"display/window/stretch/mode": "viewport", "display/window/stretch/scale_mode": "integer", "rendering/textures/canvas_textures/default_texture_filter": 0, "rendering/2d/snap/snap_2d_transforms_to_pixel": true, "rendering/2d/snap/snap_2d_vertices_to_pixel": true, "gui/theme/default_font_antialiasing": 0}, "notes": "Per-texture import stays the project's .import files; keep them Lossless (the Godot default for 2D textures) -- the preset governs filtering, scaling and snapping, and `uzu.py pixel-check` verifies the rendered result."}

	var scene_path := _option(args, "scene")
	var root := _load_scene(scene_path)
	if root == null:
		return _error("could not load --scene '%s'" % scene_path)
	if command == "texels":
		var report := _texels(root, _option(args, "tolerance", "0.05").to_float())
		root.free()
		report["command"] = command
		report["scene"] = scene_path
		return report

	var quality = _pick(QUALITIES, args, "quality", "high")
	var atmosphere = _pick(ATMOSPHERES, args, "atmosphere", "golden_hour" if command == "hd2d" else "clear")
	if quality == null or atmosphere == null:
		root.free()
		return _error("unknown --quality or --atmosphere")

	var done := {}
	match command:
		"apply":
			done = UZULook.apply_to_scene(root, quality, atmosphere, args.has("--clouds"))
		"hd2d":
			done = UZULook.apply_hd2d(root, atmosphere, not args.has("--no-camera"))
			if done.has("camera"):
				done["camera"]["target"] = str(done["camera"]["target"])
		"particles":
			var kind = _pick(PARTICLES, args, "kind", "")
			var ext := _option(args, "extents", "4,2,4").split(",")
			var pos := _option(args, "position", "0,1,0").split(",")
			if kind == null or ext.size() != 3 or pos.size() != 3:
				root.free()
				return _error("particles needs --kind %s (and --position/--extents as x,y,z)" % "|".join(PARTICLES.keys()))
			var particles: GPUParticles3D = UZULook.create_particles(kind, Vector3(ext[0].to_float(), ext[1].to_float(), ext[2].to_float()))
			particles.name = _option(args, "kind").capitalize()
			particles.position = Vector3(pos[0].to_float(), pos[1].to_float(), pos[2].to_float())
			root.add_child(particles, true)
			particles.owner = root
			done = {"node": str(root.get_path_to(particles)), "kind": _option(args, "kind"), "amount": particles.amount}
		"godrays":
			var gp := _option(args, "position").split(",")
			if gp.size() != 3:
				root.free()
				return _error("godrays needs --position x,y,z")
			var rays: MeshInstance3D = UZULook.add_god_rays(root, Vector3(gp[0].to_float(), gp[1].to_float(), gp[2].to_float()), _option(args, "width", "3").to_float(), _option(args, "length", "8").to_float())
			done = {"node": str(root.get_path_to(rays))}
		"water":
			var wp := _option(args, "position", "0,0,0").split(",")
			var ws := _option(args, "size", "10,10").split(",")
			if wp.size() != 3 or ws.size() != 2:
				root.free()
				return _error("water needs --position x,y,z and --size x,z")
			var options := {}
			for flag in ["shallow", "deep"]:
				var text := _option(args, flag)
				if not text.is_empty():
					if not Color.html_is_valid(text):
						root.free()
						return _error("--%s needs a color like #339e94" % flag)
					options[flag + "_color"] = Color.html(text)
			var numbers := {"clarity": "clarity", "waves": "wave_strength", "wave-scale": "wave_scale", "wave-speed": "wave_speed", "swell": "wave_height", "foam": "foam_width", "refraction": "refraction", "reflection": "reflection"}
			for flag in numbers:
				var value := _option(args, flag)
				if not value.is_empty():
					if not value.is_valid_float():
						root.free()
						return _error("--%s needs a number" % flag)
					options[numbers[flag]] = value.to_float()
			# B-2102: --style cel swaps the shader water for
			# the flat anime-look build (no reflection -- that
			# absence is the method's character).
			var style := _option(args, "style", "shader")
			if style != "shader" and style != "cel":
				root.free()
				return _error("water --style needs shader|cel")
			if style == "cel":
				if not _option(args, "reflect").is_empty() and _option(args, "reflect") != "off":
					root.free()
					return _error("--style cel has no reflection; drop --reflect or use the shader water")
				var cel_built := _build_cel_water(root, Vector3(wp[0].to_float(), wp[1].to_float(), wp[2].to_float()), Vector2(ws[0].to_float(), ws[1].to_float()))
				if cel_built.has("error"):
					root.free()
					return _error(str(cel_built["error"]))
				done = {"node": cel_built["node"], "size": [ws[0].to_float(), ws[1].to_float()], "style": "cel"}
			else:
				var water: MeshInstance3D = UZULook.add_water(root, Vector3(wp[0].to_float(), wp[1].to_float(), wp[2].to_float()), Vector2(ws[0].to_float(), ws[1].to_float()), options)
				done = {"node": str(root.get_path_to(water)), "size": [water.mesh.size.x, water.mesh.size.y], "options": options.keys()}
				# B-729: a true planar reflection on top of the
				# water. The tier is the project policy
				# (uzu/reflection/policy) unless --reflect names
				# one; the policy is the shared key other
				# reflection consumers read.
				var reflect := _option(args, "reflect")
				if reflect.is_empty():
					reflect = str(ProjectSettings.get_setting("uzu/reflection/policy", "off"))
				if reflect != "off":
					if not ["low", "medium", "high", "env"].has(reflect):
						root.free()
						return _error("--reflect needs off|low|medium|high|env")
					ProjectSettings.set_setting("uzu/reflection/policy", reflect)
					ProjectSettings.save()
					var built: Dictionary
					if reflect == "env":
						# B-2101: the static-capture alternative.
						built = _build_env_reflection(root, water, Vector3(wp[0].to_float(), wp[1].to_float(), wp[2].to_float()), Vector2(ws[0].to_float(), ws[1].to_float()))
					else:
						built = _build_reflection(root, water, Vector3(wp[0].to_float(), wp[1].to_float(), wp[2].to_float()), Vector2(ws[0].to_float(), ws[1].to_float()), reflect)
					if built.has("error"):
						root.free()
						return _error(str(built["error"]))
					done["reflection"] = built
		"palette":
			var envs := root.find_children("*", "WorldEnvironment", true, false)
			if envs.is_empty():
				root.free()
				return _error("palette needs a WorldEnvironment (run apply first)")
			var env := envs[0] as WorldEnvironment
			if env.compositor == null:
				env.compositor = Compositor.new()
			var palette := UZUPaletteDither.new()
			palette.levels = _option(args, "levels", "6").to_int()
			palette.dither_strength = _option(args, "strength", "1").to_float()
			palette.dither_scale = _option(args, "scale", "1").to_int()
			var effects := env.compositor.compositor_effects.duplicate()
			effects.append(palette)
			env.compositor.compositor_effects = effects
			done = {"levels": palette.levels, "dither_strength": palette.dither_strength, "dither_scale": palette.dither_scale, "effects": effects.size()}
		"anime":
			var cel_patterns := _option(args, "cell").split(",", false)
			var paint_patterns := _option(args, "paint").split(",", false)
			if cel_patterns.is_empty() and paint_patterns.is_empty():
				root.free()
				return _error("anime needs --cell and/or --paint node name patterns (e.g. --cell Hero* --paint Ground,House*)")
			var cel_names := []
			var paint_names := []
			var geos := root.find_children("*", "GeometryInstance3D", true, false)
			for g in geos:
				var gi := g as GeometryInstance3D
				var is_cel := false
				for p in cel_patterns:
					if gi.name.match(p.strip_edges()):
						is_cel = true
				if is_cel:
					var base := Color(1, 1, 1)
					var existing := gi.material_override as StandardMaterial3D
					if existing == null and gi is MeshInstance3D and (gi as MeshInstance3D).mesh != null:
						existing = (gi as MeshInstance3D).mesh.surface_get_material(0) as StandardMaterial3D
					if existing != null:
						base = existing.albedo_color
					if gi.has_meta("cel_base"):
						base = gi.get_meta("cel_base")
					var mat := ShaderMaterial.new()
					var shader := Shader.new()
					shader.code = TOON_SHADER
					mat.shader = shader
					mat.set_shader_parameter("base_color", base)
					mat.set_shader_parameter("shadow_tint", gi.get_meta("cel_shadow") if gi.has_meta("cel_shadow") else Color(0.55, 0.58, 0.75))
					mat.set_shader_parameter("highlight_tint", gi.get_meta("cel_highlight") if gi.has_meta("cel_highlight") else Color(1.15, 1.12, 1.05))
					mat.set_shader_parameter("shadow_threshold", _option(args, "shadow-threshold", "0.35").to_float())
					mat.set_shader_parameter("highlight_threshold", _option(args, "highlight-threshold", "0.75").to_float())
					mat.set_shader_parameter("outline_width", _option(args, "outline", "0.55").to_float())
					gi.material_override = mat
					gi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					gi.layers |= (1 << 9)
					var radius := _option(args, "blob-radius", "0").to_float()
					if radius <= 0.0:
						var aabb := gi.get_aabb()
						radius = clampf(maxf(aabb.size.x, aabb.size.z) * 0.4, 0.2, 3.0)
					var decal := UZULook.add_blob_shadow(gi, radius)
					if decal != null:
						decal.cull_mask &= ~(1 << 9)
					var stepped := _option(args, "stepped")
					if not stepped.is_empty():
						gi.set_meta("uzu_step_fps", stepped.to_float())
					cel_names.append(str(root.get_path_to(gi)))
					continue
				var is_paint := false
				for p in paint_patterns:
					if gi.name.match(p.strip_edges()):
						is_paint = true
				if is_paint:
					var pmat := StandardMaterial3D.new()
					pmat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
					var pexisting := gi.material_override as StandardMaterial3D
					if pexisting == null and gi is MeshInstance3D and (gi as MeshInstance3D).mesh != null:
						pexisting = (gi as MeshInstance3D).mesh.surface_get_material(0) as StandardMaterial3D
					if pexisting != null:
						pmat.albedo_color = Color(pexisting.albedo_color.r * 1.0, pexisting.albedo_color.g * 0.98, pexisting.albedo_color.b * 0.94, pexisting.albedo_color.a)
						pmat.albedo_texture = pexisting.albedo_texture
					gi.material_override = pmat
					paint_names.append(str(root.get_path_to(gi)))
			done = {"cel": cel_names, "paint": paint_names, "renderer_notes": "cel: spatial toon shader (all renderers); paint: unshaded fixed lighting (all renderers); cel nodes cast no computed shadow, blob shadow Decal grounds them with the cel layer masked out"}
		"glass":
			var glass_patterns := _option(args, "node").split(",", false)
			if glass_patterns.is_empty():
				root.free()
				return _error("glass needs --node node name patterns (e.g. --node Window*,Bottle)")
			var gmat := StandardMaterial3D.new()
			gmat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
			gmat.albedo_color = Color(0.88, 0.94, 1.0, _option(args, "alpha", "0.18").to_float())
			gmat.roughness = _option(args, "roughness", "0.05").to_float()
			gmat.metallic = 0.0
			gmat.metallic_specular = 1.0
			gmat.set_feature(BaseMaterial3D.FEATURE_RIM, true)
			gmat.rim = _option(args, "rim", "0.85").to_float()
			gmat.rim_tint = _option(args, "rim-tint", "0.55").to_float()
			gmat.set_feature(BaseMaterial3D.FEATURE_REFRACTION, true)
			gmat.refraction_scale = _option(args, "refraction", "0.04").to_float()
			var glass_names := []
			for g in root.find_children("*", "GeometryInstance3D", true, false):
				var gi := g as GeometryInstance3D
				for p in glass_patterns:
					if gi.name.match(p.strip_edges()):
						gi.material_override = gmat
						glass_names.append(str(root.get_path_to(gi)))
						break
			if glass_names.is_empty():
				root.free()
				return _error("glass matched no geometry nodes: %s" % _option(args, "node"))
			done = {"glass": glass_names, "alpha": gmat.albedo_color.a, "roughness": gmat.roughness, "rim": gmat.rim, "refraction_scale": gmat.refraction_scale, "renderer_notes": "refraction (FEATURE_REFRACTION) runs in Forward+ and Mobile and is inert in Compatibility, where the same material reads as translucent + fresnel rim + reflection; the rim runs in all renderers"}
		"film":
			var envs := root.find_children("*", "WorldEnvironment", true, false)
			if envs.is_empty():
				root.free()
				return _error("film needs a WorldEnvironment (run apply first)")
			var env := (envs[0] as WorldEnvironment).environment
			env.glow_enabled = true
			env.glow_intensity = _option(args, "glow", "0.8").to_float()
			env.glow_strength = _option(args, "glow-strength", "1").to_float()
			env.glow_bloom = _option(args, "bloom", "0.08").to_float()
			var layer := root.get_node_or_null("UZUFilmPost") as CanvasLayer
			if layer == null:
				layer = CanvasLayer.new()
				layer.name = "UZUFilmPost"
				layer.layer = 100
				root.add_child(layer, true)
				layer.owner = root
			var rect := layer.get_node_or_null("FilmRect") as ColorRect
			if rect == null:
				rect = ColorRect.new()
				rect.name = "FilmRect"
				rect.anchor_right = 1.0
				rect.anchor_bottom = 1.0
				rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
				layer.add_child(rect, true)
				rect.owner = root
			var shader := Shader.new()
			shader.code = FILM_SHADER
			var mat := ShaderMaterial.new()
			mat.shader = shader
			mat.set_shader_parameter("grain_amount", _option(args, "grain", "0.25").to_float())
			mat.set_shader_parameter("grain_size", _option(args, "grain-size", "1").to_float())
			mat.set_shader_parameter("vignette_strength", _option(args, "vignette", "0.3").to_float())
			mat.set_shader_parameter("color_levels", _option(args, "levels", "0").to_int())
			mat.set_shader_parameter("contrast", _option(args, "contrast", "0.08").to_float())
			# B-1903 extensions: each individually switchable.
			mat.set_shader_parameter("halation_enabled", args.has("--halation"))
			mat.set_shader_parameter("halation_strength", _option(args, "halation-strength", "0.35").to_float())
			mat.set_shader_parameter("halation_threshold", _option(args, "halation-threshold", "0.75").to_float())
			mat.set_shader_parameter("halation_radius", _option(args, "halation-radius", "0.012").to_float())
			mat.set_shader_parameter("ca_enabled", args.has("--aberration"))
			mat.set_shader_parameter("ca_strength", _option(args, "aberration-strength", "0.0035").to_float())
			mat.set_shader_parameter("bloom_enabled", args.has("--bloom-masked"))
			mat.set_shader_parameter("bloom_strength", _option(args, "bloom-strength", "0.6").to_float())
			mat.set_shader_parameter("bloom_threshold", _option(args, "bloom-threshold", "0.85").to_float())
			mat.set_shader_parameter("bloom_radius", _option(args, "bloom-radius", "0.02").to_float())
			rect.material = mat
			done = {"glow_intensity": env.glow_intensity, "glow_strength": env.glow_strength, "glow_bloom": env.glow_bloom, "grain": _option(args, "grain", "0.25").to_float(), "vignette": _option(args, "vignette", "0.3").to_float(), "levels": _option(args, "levels", "0").to_int(), "contrast": _option(args, "contrast", "0.08").to_float(), "extensions": {"halation": args.has("--halation"), "chromatic_aberration": args.has("--aberration"), "masked_bloom": args.has("--bloom-masked")}, "post_node": "UZUFilmPost/FilmRect", "renderer_notes": "glow: Environment glow (all renderers); grain/vignette/color/extensions: canvas post shader (all renderers, Compatibility included); masked bloom leaves the emissive surface's own pixels unchanged by construction"}
		"kuwahara":
			var kradius := _option(args, "radius", "3")
			if not kradius.is_valid_int() or kradius.to_int() < 1 or kradius.to_int() > 8:
				root.free()
				return _error("kuwahara --radius needs an integer 1..8 (3 is the adopted default)")
			var kbuilt := _build_kuwahara(root, kradius.to_int())
			if kbuilt.has("error"):
				root.free()
				return _error(str(kbuilt["error"]))
			done = kbuilt
		"rig":
			done = UZULook.add_lighting_rig(root, atmosphere)
		"lamp":
			var p := _option(args, "position").split(",")
			if p.size() != 3:
				root.free()
				return _error("lamp needs --position x,y,z")
			done = UZULook.add_lamp(root, Vector3(p[0].to_float(), p[1].to_float(), p[2].to_float()), quality)
		"flame":
			var fp := _option(args, "position", "0,0,0").split(",")
			var fscale := _option(args, "scale", "1")
			if fp.size() != 3 or not fscale.is_valid_float():
				root.free()
				return _error("flame needs --position x,y,z [--scale s] [--name N] [--style shader|flipbook|particles]")
			var fstyle := _option(args, "style", "shader")
			if fstyle != "shader" and fstyle != "flipbook" and fstyle != "particles":
				root.free()
				return _error("flame --style needs shader|flipbook|particles")
			var built := _build_flame(root, Vector3(fp[0].to_float(), fp[1].to_float(), fp[2].to_float()), fscale.to_float(), _option(args, "name", "Flame"), fstyle)
			if built.has("error"):
				root.free()
				return _error(str(built["error"]))
			done = built
		"explosion":
			var ep := _option(args, "position", "0,0.5,0").split(",")
			var escale := _option(args, "scale", "1")
			if ep.size() != 3 or not escale.is_valid_float():
				root.free()
				return _error("explosion needs --position x,y,z [--scale s] [--name N] [--auto] [--style recipe|cel|flipbook]")
			var estyle := _option(args, "style", "recipe")
			if estyle != "recipe" and estyle != "cel" and estyle != "flipbook":
				root.free()
				return _error("explosion --style needs recipe|cel|flipbook")
			var ename := _option(args, "name", "Explosion")
			var old_boom := root.get_node_or_null(ename)
			if old_boom != null:
				root.remove_child(old_boom)
				old_boom.free()
			# The driver, copied into the project (kuwahara pattern).
			# B-2105: --style cel swaps in the toon-shell driver
			# (same state contract and recipe timings).
			# B-2106: --style flipbook swaps in the atlas driver
			# and precomputes its atlas into the project.
			var driver_name := "explosion_driver.gd"
			if estyle == "cel":
				driver_name = "cel_explosion_driver.gd"
			elif estyle == "flipbook":
				driver_name = "flipbook_explosion_driver.gd"
			var driver_source: String = (get_script() as Resource).resource_path.get_base_dir() + "/" + driver_name
			var code := FileAccess.get_file_as_string(driver_source)
			if code.is_empty():
				root.free()
				return _error("explosion driver source not found at " + driver_source)
			if not DirAccess.dir_exists_absolute("res://uzu"):
				DirAccess.make_dir_absolute("res://uzu")
			var out_file := FileAccess.open("res://uzu/" + driver_name, FileAccess.WRITE)
			if out_file == null:
				root.free()
				return _error("could not write res://uzu/" + driver_name)
			out_file.store_string(code)
			out_file.close()
			var driver_script := load("res://uzu/" + driver_name) as Script
			if driver_script == null:
				root.free()
				return _error("copied explosion driver did not load")
			var boom := Node3D.new()
			boom.name = ename
			boom.position = Vector3(ep[0].to_float(), ep[1].to_float(), ep[2].to_float())
			root.add_child(boom)
			boom.owner = root
			boom.set_script(driver_script)
			boom.set("size_scale", escale.to_float())
			boom.set("auto_trigger", args.has("--auto"))
			done = {"node": str(root.get_path_to(boom)), "driver": "res://uzu/" + driver_name, "auto_trigger": args.has("--auto"), "style": estyle, "recipe": "explosion (B-1109 timings; recipe driver or cel driver by --style)"}
			if estyle == "flipbook":
				# Precompute the atlas now and leave it in the
				# project as a file (B-2106, the B-2103 pattern).
				var tmp := Node3D.new()
				tmp.set_script(driver_script)
				var atlas_img := tmp.call("build_atlas_image") as Image
				tmp.free()
				if atlas_img == null or atlas_img.is_empty():
					root.free()
					return _error("flipbook explosion atlas generation failed")
				if atlas_img.save_png("res://uzu/explosion_atlas.png") != OK:
					root.free()
					return _error("could not save res://uzu/explosion_atlas.png")
				done["atlas"] = "res://uzu/explosion_atlas.png"
		"camera":
			var node_path := _option(args, "node")
			var camera: Camera3D = root.get_node_or_null(node_path) as Camera3D if not node_path.is_empty() else null
			if camera == null:
				var found := root.find_children("*", "Camera3D", true, false)
				camera = found[0] as Camera3D if found.size() > 0 else null
			var lens = _pick(LENSES, args, "lens", "standard")
			if camera == null or lens == null:
				root.free()
				return _error("camera needs a Camera3D in the scene (or --node) and a valid --lens")
			UZULook.configure_camera(camera, lens, _option(args, "shift", "0").to_float())
			var eye := _option(args, "eye")
			if not eye.is_empty():
				if not EYE_LEVELS.has(eye):
					root.free()
					return _error("unknown --eye")
				camera.position.y = UZULook.get_eye_height(EYE_LEVELS[eye])
			done = {"camera": str(root.get_path_to(camera)), "fov": UZULook.get_lens_fov(lens), "projection": camera.projection, "height": camera.position.y}
		"material":
			var material := _material(_option(args, "kind"))
			var target := root.get_node_or_null(_option(args, "node")) as GeometryInstance3D
			if material == null or target == null:
				root.free()
				return _error("material needs --kind and --node pointing to a GeometryInstance3D")
			target.material_override = material
			done = {"node": str(root.get_path_to(target)), "material": _option(args, "kind")}
		"sprite":
			var sprites := []
			var node_path := _option(args, "node")
			if not node_path.is_empty():
				var one := root.get_node_or_null(node_path) as Sprite3D
				if one:
					sprites.append(one)
			else:
				sprites = root.find_children("*", "Sprite3D", true, false)
			if sprites.is_empty():
				root.free()
				return _error("sprite needs Sprite3D nodes in the scene (or --node pointing to one)")
			var normal_path := _option(args, "normal")
			var normal: Texture2D = load(normal_path) as Texture2D if not normal_path.is_empty() else null
			if not normal_path.is_empty() and normal == null:
				root.free()
				return _error("could not load --normal '%s'" % normal_path)
			var blob := _option(args, "blob").to_float()
			var names := []
			for s in sprites:
				UZULook.configure_lit_sprite(s, normal, _option(args, "outline", "0").to_float())
				if blob > 0.0 and s.get_node_or_null("BlobShadow") == null:
					UZULook.add_blob_shadow(s, blob)
				names.append(str(root.get_path_to(s)))
			done = {"sprites": names, "outline": _option(args, "outline", "0").to_float(), "blob": blob, "normal": normal_path}
		"pixel":
			var sprites := _sprites(root)
			if sprites.is_empty():
				root.free()
				return _error("pixel needs sprites (Sprite3D or AnimatedSprite3D) in the scene")
			var texel := _option(args, "texel", "0").to_float()
			if texel <= 0.0:
				texel = _median(sprites.map(func(s): return _texel_size(s)))
			for s in sprites:
				# One texel size everywhere: the node's scale is folded into pixel_size.
				s.pixel_size = texel
				s.scale = Vector3.ONE
				s.texture_filter = BaseMaterial3D.TEXTURE_FILTER_NEAREST
				if args.has("--snap"):
					s.position = (s.position / texel).round() * texel
			ProjectSettings.set_setting("rendering/textures/canvas_textures/default_texture_filter", 0)  # Nearest.
			done = {"texel": snappedf(texel, 0.0001), "sprites": sprites.map(func(s): return str(root.get_path_to(s))), "snapped": args.has("--snap"), "texels": _texels(root, 0.05)}
		_:
			root.free()
			return _error("unknown command '%s'" % command)

	var err := _save_scene(root, scene_path)
	root.free()
	if err == OK and command in ["apply", "pixel", "hd2d"]:
		err = ProjectSettings.save()  # The sun's shadow filter quality is a project setting (B-714).
	if err != OK:
		return _error("could not save '%s': %s" % [scene_path, error_string(err)])
	done["ok"] = true
	done["command"] = command
	done["scene"] = scene_path
	return done


func _build_reflection(root: Node, water: MeshInstance3D, pos: Vector3, size: Vector2, tier: String) -> Dictionary:
	# B-729: attach a UZUPlanarReflection over the water. The
	# base water and the reflection quad live on layer 2 so the
	# mirrored camera (which culls layer 2) never reflects the
	# water itself. The driver is copied into the project as
	# res://uzu/planar_reflection.gd (the kuwahara pattern).
	water.layers = 1 << 1
	var existing := root.get_node_or_null("WaterReflection")
	if existing != null:
		root.remove_child(existing)
		existing.free()
	var driver_source: String = (get_script() as Resource).resource_path.get_base_dir() + "/planar_reflection.gd"
	var code := FileAccess.get_file_as_string(driver_source)
	if code.is_empty():
		return {"error": "planar reflection source not found at " + driver_source}
	if not DirAccess.dir_exists_absolute("res://uzu"):
		DirAccess.make_dir_absolute("res://uzu")
	var out_file := FileAccess.open("res://uzu/planar_reflection.gd", FileAccess.WRITE)
	if out_file == null:
		return {"error": "could not write res://uzu/planar_reflection.gd"}
	out_file.store_string(code)
	out_file.close()
	var driver_script := load("res://uzu/planar_reflection.gd") as Script
	if driver_script == null:
		return {"error": "copied planar reflection driver did not load"}
	var node := Node3D.new()
	node.name = "WaterReflection"
	node.position = pos + Vector3(0.0, 0.02, 0.0)
	root.add_child(node)
	node.owner = root
	node.set_script(driver_script)
	node.set("size", size)
	node.set("tier", tier)
	return {"node": str(root.get_path_to(node)), "tier": tier,
		"driver": "res://uzu/planar_reflection.gd",
		"policy_setting": "uzu/reflection/policy"}


func _build_env_reflection(root: Node, water: MeshInstance3D, pos: Vector3, size: Vector2) -> Dictionary:
	# B-2101: attach a UZUEnvReflection over the water -- the
	# static-capture alternative to the planar mirror. Same
	# node name as the planar build so switching the policy
	# replaces the old reflection instead of stacking. The
	# driver is copied into the project (the kuwahara pattern).
	water.layers = 1 << 1
	var existing := root.get_node_or_null("WaterReflection")
	if existing != null:
		root.remove_child(existing)
		existing.free()
	var driver_source: String = (get_script() as Resource).resource_path.get_base_dir() + "/env_reflection.gd"
	var code := FileAccess.get_file_as_string(driver_source)
	if code.is_empty():
		return {"error": "env reflection source not found at " + driver_source}
	if not DirAccess.dir_exists_absolute("res://uzu"):
		DirAccess.make_dir_absolute("res://uzu")
	var out_file := FileAccess.open("res://uzu/env_reflection.gd", FileAccess.WRITE)
	if out_file == null:
		return {"error": "could not write res://uzu/env_reflection.gd"}
	out_file.store_string(code)
	out_file.close()
	var driver_script := load("res://uzu/env_reflection.gd") as Script
	if driver_script == null:
		return {"error": "copied env reflection driver did not load"}
	var node := Node3D.new()
	node.name = "WaterReflection"
	node.position = pos + Vector3(0.0, 0.02, 0.0)
	root.add_child(node)
	node.owner = root
	node.set_script(driver_script)
	node.set("size", size)
	node.set("tier", "env")
	return {"node": str(root.get_path_to(node)), "tier": "env",
		"driver": "res://uzu/env_reflection.gd",
		"policy_setting": "uzu/reflection/policy"}


func _radial_sprite_texture() -> ImageTexture:
	# A soft round sprite for particle draw passes (B-2104):
	# white core fading to a transparent rim, drawn once on
	# the CPU; the particle colour ramp supplies the colour
	# (the material sets vertex_color_use_as_albedo).
	var n := 64
	var img := Image.create(n, n, false, Image.FORMAT_RGBA8)
	var centre := Vector2(n - 1, n - 1) * 0.5
	for y in n:
		for x in n:
			var d: float = Vector2(x, y).distance_to(centre) / (n * 0.5)
			var a: float = clampf(1.0 - d, 0.0, 1.0)
			img.set_pixel(x, y, Color(1, 1, 1, a * a))
	return ImageTexture.create_from_image(img)


func _build_cel_water(root: Node, pos: Vector3, size: Vector2) -> Dictionary:
	# B-2102: attach a UZUCelWater -- the flat anime-look
	# water. The driver is copied into the project (the
	# kuwahara pattern); it builds its quad in _ready.
	var existing := root.get_node_or_null("WaterCel")
	if existing != null:
		root.remove_child(existing)
		existing.free()
	var driver_source: String = (get_script() as Resource).resource_path.get_base_dir() + "/cel_water.gd"
	var code := FileAccess.get_file_as_string(driver_source)
	if code.is_empty():
		return {"error": "cel water source not found at " + driver_source}
	if not DirAccess.dir_exists_absolute("res://uzu"):
		DirAccess.make_dir_absolute("res://uzu")
	var out_file := FileAccess.open("res://uzu/cel_water.gd", FileAccess.WRITE)
	if out_file == null:
		return {"error": "could not write res://uzu/cel_water.gd"}
	out_file.store_string(code)
	out_file.close()
	var driver_script := load("res://uzu/cel_water.gd") as Script
	if driver_script == null:
		return {"error": "copied cel water driver did not load"}
	var node := Node3D.new()
	node.name = "WaterCel"
	node.position = pos
	root.add_child(node)
	node.owner = root
	node.set_script(driver_script)
	node.set("size", size)
	return {"node": str(root.get_path_to(node)),
		"driver": "res://uzu/cel_water.gd"}


func _build_flame(root: Node, pos: Vector3, scale_factor: float, node_name: String, style: String = "shader") -> Dictionary:
	# B-2001 flame kit: crossed quads (the visible flame),
	# the C++ embers, a soft smoke column and a flickering omni
	# light, driven together by a driver (copied into the
	# project as res://uzu/<driver>.gd, the kuwahara pattern).
	# B-2103: --style flipbook swaps the body's shader for a
	# precomputed atlas played back in steps, and the driver
	# for UZUFlipbookFlameDriver (same flicker contract).
	var existing := root.get_node_or_null(node_name)
	if existing != null:
		root.remove_child(existing)
		existing.free()
	var flame := Node3D.new()
	flame.name = node_name
	flame.position = pos
	root.add_child(flame)
	flame.owner = root
	var parts: Array[String] = []
	if style == "particles":
		# B-2104: no quads at all -- the flame body is a
		# particle column (soft radial sprites, colour ramp
		# core->edge, shrinking as they rise). Billboards face
		# the camera from any angle, which is the method's
		# character. The driver stays UZUFlameDriver: its
		# flicker contract covers the light, and the particles
		# supply the motion.
		var body := GPUParticles3D.new()
		body.name = "FlameParticles"
		body.amount = 42
		body.lifetime = 0.6
		body.position = Vector3(0.0, 0.15 * scale_factor, 0.0)
		var proc := ParticleProcessMaterial.new()
		proc.direction = Vector3(0.0, 1.0, 0.0)
		proc.spread = 14.0
		proc.initial_velocity_min = 1.0 * scale_factor
		proc.initial_velocity_max = 1.5 * scale_factor
		proc.gravity = Vector3(0.0, 0.7, 0.0)
		proc.damping_min = 0.3
		proc.damping_max = 0.6
		proc.scale_min = 0.30 * scale_factor
		proc.scale_max = 0.52 * scale_factor
		var shrink := Curve.new()
		shrink.add_point(Vector2(0.0, 0.55))
		shrink.add_point(Vector2(0.3, 1.0))
		shrink.add_point(Vector2(1.0, 0.12))
		var shrink_tex := CurveTexture.new()
		shrink_tex.curve = shrink
		proc.scale_curve = shrink_tex
		var body_gradient := Gradient.new()
		body_gradient.offsets = PackedFloat32Array([0.0, 0.35, 0.75, 1.0])
		body_gradient.colors = PackedColorArray([
				Color(1.0, 0.93, 0.72, 0.9),
				Color(1.0, 0.55, 0.15, 0.85),
				Color(0.85, 0.20, 0.03, 0.5),
				Color(0.60, 0.05, 0.01, 0.0)])
		var body_ramp := GradientTexture1D.new()
		body_ramp.gradient = body_gradient
		proc.color_ramp = body_ramp
		body.process_material = proc
		var puff := QuadMesh.new()
		puff.size = Vector2(0.62, 0.62) * scale_factor
		var puff_material := StandardMaterial3D.new()
		puff_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		puff_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		puff_material.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
		puff_material.vertex_color_use_as_albedo = true
		puff_material.albedo_texture = _radial_sprite_texture()
		puff.material = puff_material
		body.draw_pass_1 = puff
		flame.add_child(body)
		body.owner = root
		parts.append("flame particles")
	else:
		# The visible flame: three crossed quads, one shared material.
		var shader := Shader.new()
		shader.code = FLIPBOOK_FLAME_SHADER if style == "flipbook" else FLAME_SHADER
		var flame_material := ShaderMaterial.new()
		flame_material.shader = shader
		if style != "flipbook":
			var rng := RandomNumberGenerator.new()
			rng.seed = 2001 + int(pos.x * 10.0) + int(pos.z * 100.0)
			flame_material.set_shader_parameter("seed", rng.randf())
		for i in 3:
			var quad := QuadMesh.new()
			quad.size = Vector2(0.95 * scale_factor, 1.35 * scale_factor)
			var mi := MeshInstance3D.new()
			mi.name = "FlameQuad%d" % i
			mi.mesh = quad
			mi.material_override = flame_material
			mi.position = Vector3(0.0, 0.62 * scale_factor, 0.0)
			mi.rotation.y = float(i) * PI / 3.0
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			flame.add_child(mi)
			mi.owner = root
		parts.append("flame quads x3")
	# Sparks: the existing C++ embers, tightly boxed.
	var embers: GPUParticles3D = UZULook.create_particles(UZULook.PARTICLES_EMBERS, Vector3(0.3, 0.7, 0.3) * scale_factor)
	embers.name = "Embers"
	embers.position = Vector3(0.0, 0.35 * scale_factor, 0.0)
	flame.add_child(embers)
	embers.owner = root
	parts.append("embers")
	# Smoke: a slow, soft column that thins as it rises.
	var smoke := GPUParticles3D.new()
	smoke.name = "Smoke"
	smoke.amount = 10
	smoke.lifetime = 3.0
	smoke.position = Vector3(0.0, 1.1 * scale_factor, 0.0)
	var process := ParticleProcessMaterial.new()
	process.direction = Vector3(0.0, 1.0, 0.0)
	process.spread = 10.0
	process.initial_velocity_min = 0.35 * scale_factor
	process.initial_velocity_max = 0.55 * scale_factor
	process.gravity = Vector3(0.0, 0.12, 0.0)
	process.scale_min = 0.4 * scale_factor
	process.scale_max = 0.7 * scale_factor
	var gradient := Gradient.new()
	gradient.set_color(0, Color(0.23, 0.23, 0.25, 0.32))
	gradient.set_color(1, Color(0.23, 0.23, 0.25, 0.0))
	var ramp := GradientTexture1D.new()
	ramp.gradient = gradient
	process.color_ramp = ramp
	smoke.process_material = process
	var smoke_quad := QuadMesh.new()
	smoke_quad.size = Vector2(0.9, 0.9) * scale_factor
	var smoke_material := StandardMaterial3D.new()
	smoke_material.albedo_color = Color(1, 1, 1, 1)
	smoke_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	smoke_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	smoke_material.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	smoke_material.vertex_color_use_as_albedo = true
	# Without a soft texture the draw pass is a hard square
	# (found on the B-2104 oblique shot); the radial sprite
	# makes it a puff. The ramp still supplies colour/alpha.
	smoke_material.albedo_texture = _radial_sprite_texture()
	smoke_quad.material = smoke_material
	smoke.draw_pass_1 = smoke_quad
	flame.add_child(smoke)
	smoke.owner = root
	parts.append("smoke")
	# The light the driver flickers.
	var light := OmniLight3D.new()
	light.name = "FlameLight"
	light.position = Vector3(0.0, 0.85 * scale_factor, 0.0)
	light.light_color = Color(1.0, 0.55, 0.2)
	light.light_energy = 2.2
	light.omni_range = 6.5 * scale_factor
	light.shadow_enabled = false
	flame.add_child(light)
	light.owner = root
	parts.append("light")
	# The driver, copied into the project like the kuwahara effect.
	var driver_name := "flipbook_flame_driver.gd" if style == "flipbook" else "flame_driver.gd"
	var driver_source: String = (get_script() as Resource).resource_path.get_base_dir() + "/" + driver_name
	var code := FileAccess.get_file_as_string(driver_source)
	if code.is_empty():
		return {"error": "flame driver source not found at " + driver_source}
	if not DirAccess.dir_exists_absolute("res://uzu"):
		DirAccess.make_dir_absolute("res://uzu")
	var out_file := FileAccess.open("res://uzu/" + driver_name, FileAccess.WRITE)
	if out_file == null:
		return {"error": "could not write res://uzu/" + driver_name}
	out_file.store_string(code)
	out_file.close()
	var driver_script := load("res://uzu/" + driver_name) as Script
	if driver_script == null:
		return {"error": "copied flame driver did not load"}
	var built := {"node": str(root.get_path_to(flame)), "parts": parts,
		"driver": "res://uzu/" + driver_name}
	if style == "flipbook":
		# Precompute the atlas now and leave it in the project
		# as a file (B-2103): playback at runtime is just an
		# index into this image.
		var tmp := Node3D.new()
		tmp.set_script(driver_script)
		var atlas_img := tmp.call("build_atlas_image") as Image
		tmp.free()
		if atlas_img == null or atlas_img.is_empty():
			return {"error": "flipbook atlas generation failed"}
		if atlas_img.save_png("res://uzu/flame_atlas.png") != OK:
			return {"error": "could not save res://uzu/flame_atlas.png"}
		built["atlas"] = "res://uzu/flame_atlas.png"
		parts.append("atlas")
	flame.set_script(driver_script)
	flame.set("base_energy", 2.2)
	parts.append("driver")
	return built


func _sprites(root: Node) -> Array:
	var found := []
	for type in ["Sprite3D", "AnimatedSprite3D"]:
		found.append_array(root.find_children("*", type, true, false))
	if root is SpriteBase3D:
		found.push_front(root)
	return found


# The world size of one texel: pixel_size times the node's own scale (largest axis).
func _texel_size(sprite: SpriteBase3D) -> float:
	var s := sprite.scale.abs()
	return sprite.pixel_size * max(s.x, s.y, s.z)


func _median(values: Array) -> float:
	var sorted := values.duplicate()
	sorted.sort()
	return sorted[sorted.size() / 2] if not sorted.is_empty() else 0.0


func _texels(root: Node, tolerance: float) -> Dictionary:
	var sprites := _sprites(root)
	var sizes := sprites.map(func(s): return _texel_size(s))
	var reference := _median(sizes)
	var items := []
	var warnings := []
	for i in sprites.size():
		var sprite: SpriteBase3D = sprites[i]
		var path := str(root.get_path_to(sprite))
		var ratio: float = sizes[i] / reference if reference > 0.0 else 1.0
		var filter := sprite.texture_filter
		var nearest := filter in [BaseMaterial3D.TEXTURE_FILTER_NEAREST, BaseMaterial3D.TEXTURE_FILTER_NEAREST_WITH_MIPMAPS, BaseMaterial3D.TEXTURE_FILTER_NEAREST_WITH_MIPMAPS_ANISOTROPIC]
		items.append({"node": path, "texel": snappedf(sizes[i], 0.0001), "ratio": snappedf(ratio, 0.001), "nearest": nearest})
		if absf(ratio - 1.0) > tolerance:
			warnings.append({"kind": "texel_density", "node": path, "message": "%s has texels %.2fx the size of the others (%.4f vs %.4f): its pixels look %s" % [path, ratio, sizes[i], reference, "bigger" if ratio > 1.0 else "smaller"]})
		if not nearest:
			warnings.append({"kind": "blurry_filter", "node": path, "message": "%s uses smooth texture filtering: pixel art blurs (use nearest)" % path})
	return {"ok": warnings.is_empty(), "reference_texel": snappedf(reference, 0.0001), "sprites": items, "warnings": warnings}


# B-1904: the Kuwahara paint filter, fragment version. The shader
# is copied into the project as res://uzu/kuwahara_fragment.gdshader
# (the kuwahara pattern) and drawn on a full-screen quad that reads
# the screen texture. Applying again replaces the earlier quad.
# The CompositorEffect version (kuwahara_effect.gd through
# kuwahara_tool.gd) stays for comparison: same output, same cost.
func _build_kuwahara(root: Node, radius: int) -> Dictionary:
	var source: String = (get_script() as Resource).resource_path.get_base_dir() + "/kuwahara_fragment.gdshader"
	var code := FileAccess.get_file_as_string(source)
	if code.is_empty():
		return {"error": "kuwahara shader source not found at " + source}
	if not DirAccess.dir_exists_absolute("res://uzu"):
		DirAccess.make_dir_absolute("res://uzu")
	var out_file := FileAccess.open("res://uzu/kuwahara_fragment.gdshader", FileAccess.WRITE)
	if out_file == null:
		return {"error": "could not write res://uzu/kuwahara_fragment.gdshader"}
	out_file.store_string(code)
	out_file.close()
	var shader := load("res://uzu/kuwahara_fragment.gdshader") as Shader
	if shader == null:
		return {"error": "copied kuwahara shader did not load"}
	var old := root.get_node_or_null("UZUKuwahara")
	if old != null:
		root.remove_child(old)
		old.free()
	var quad := QuadMesh.new()
	quad.size = Vector2(2.0, 2.0)
	var mat := ShaderMaterial.new()
	mat.shader = shader
	mat.set_shader_parameter("radius", radius)
	var node := MeshInstance3D.new()
	node.name = "UZUKuwahara"
	node.mesh = quad
	node.material_override = mat
	# The vertex shader puts the quad over the whole screen; a huge
	# cull margin keeps it from being frustum-culled.
	node.extra_cull_margin = 16384.0
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(node, true)
	node.owner = root
	return {"node": "UZUKuwahara", "radius": radius,
		"shader": "res://uzu/kuwahara_fragment.gdshader",
		"cost_ms_at_1080p_rtx4050": {"3": 1.38, "2": 0.75, "4": 2.39},
		"budget_ms_at_1080p": 2.0,
		"renderer_notes": "Fragment shader on a full-screen quad (hint_screen_texture); measured in Forward+ on an RTX 4050. The compute version (kuwahara_tool.gd, CompositorEffect) gives the same pixels and stays for comparison."}
