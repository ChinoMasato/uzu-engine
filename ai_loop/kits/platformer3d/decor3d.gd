extends Node3D
## 3D platformer kit backdrop decoration (B-2409): the scenery the
## base kit lacked -- a ring of silhouette pillars, one landmark
## arch on the far side, slowly bobbing floating rocks, and lamp
## props whose warm point lights are real light sources inside the
## scene. The lamps carry the web IKEBEROTH look's signature into
## the kit: at dusk the shadow side is blue, and every light that
## reads is a lamp or a fire inside the world. Placement is
## deterministic (seeded from the level spec's "decor" section), so
## screenshots and verification see the same stage every run.
##
## Composition, from the kit's visual-axis notes: the decor is
## arranged, not scattered -- a ring with a height rhythm behind
## and beside the play field, the arch as the landmark on the -Z
## side the camera faces -- and it sits one value step darker than
## the platforms, so the play field stays the brightest read
## (de Jong). The light motivation stays the one low sun; the lamps
## are small warm accents inside that story (Faucher). Budget:
## shared meshes and materials, no shadow casting, no physics
## bodies anywhere, and the only added lights are the lamps'
## short-range points (Karis). Presentation only: nothing here
## touches gameplay state.
##
## The counts and sizes are the kit defaults and are published as
## data in ai_loop/presets/game/platformer3d.json (decor_*).

const PILLAR_COUNT := 10
const RING_RADIUS_MIN := 27.0
const RING_RADIUS_MAX := 33.0
const PILLAR_HEIGHT_MIN := 6.0
const PILLAR_HEIGHT_MAX := 14.0
const ROCK_COUNT := 5
const LAMP_COUNT := 4
const DEFAULT_SEED := 2409

const SILHOUETTE_COLOR := Color(0.23, 0.17, 0.13)
const LAMP_POST_COLOR := Color(0.16, 0.11, 0.08)
const LAMP_HEAD_COLOR := Color(1.0, 0.72, 0.38)
const LAMP_LIGHT_COLOR := Color(1.0, 0.62, 0.3)
const LAMP_LIGHT_ENERGY := 1.2
const LAMP_LIGHT_RANGE := 7.0
# Lamp spots on the ground platform (24 x 24, top 0.0): the four
# corners, clear of the step platforms and the start point.
const LAMP_SPOTS := [Vector2(9.5, 9.5), Vector2(-9.5, 9.5), Vector2(9.5, -9.5), Vector2(-9.5, -9.5)]

var _rocks: Array = []
var _t := 0.0


func build(spec: Dictionary) -> void:
	var decor: Dictionary = spec.get("decor", {})
	if not bool(decor.get("enabled", true)):
		return
	var rng := RandomNumberGenerator.new()
	rng.seed = int(decor.get("seed", DEFAULT_SEED))
	var silhouette := StandardMaterial3D.new()
	silhouette.albedo_color = SILHOUETTE_COLOR
	silhouette.roughness = 0.95
	var pillar_mesh := BoxMesh.new()
	pillar_mesh.size = Vector3.ONE
	pillar_mesh.material = silhouette
	for i in range(PILLAR_COUNT):
		var angle := TAU * float(i) / float(PILLAR_COUNT) + rng.randf_range(-0.07, 0.07)
		var radius := rng.randf_range(RING_RADIUS_MIN, RING_RADIUS_MAX)
		var height := rng.randf_range(PILLAR_HEIGHT_MIN, PILLAR_HEIGHT_MAX)
		var width := rng.randf_range(1.8, 3.2)
		var pillar := MeshInstance3D.new()
		pillar.mesh = pillar_mesh
		pillar.scale = Vector3(width, height, width)
		pillar.position = Vector3(cos(angle) * radius, height / 2.0 - 0.5, sin(angle) * radius)
		pillar.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(pillar)
	_build_arch(silhouette)
	_build_rocks(rng, silhouette)
	_build_lamps()


func _build_arch(mat: Material) -> void:
	var mesh := BoxMesh.new()
	mesh.size = Vector3.ONE
	mesh.material = mat
	for side in [-4.4, 4.4]:
		var leg := MeshInstance3D.new()
		leg.mesh = mesh
		leg.scale = Vector3(1.6, 11.0, 1.6)
		leg.position = Vector3(side, 5.0, -30.0)
		leg.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(leg)
	var beam := MeshInstance3D.new()
	beam.mesh = mesh
	beam.scale = Vector3(10.4, 1.6, 1.8)
	beam.position = Vector3(0.0, 11.3, -30.0)
	beam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(beam)


func _build_rocks(rng: RandomNumberGenerator, mat: Material) -> void:
	var rock_mesh := SphereMesh.new()
	rock_mesh.radial_segments = 7
	rock_mesh.rings = 4
	rock_mesh.material = mat
	for i in range(ROCK_COUNT):
		var angle := TAU * (float(i) + 0.5) / float(ROCK_COUNT) + rng.randf_range(-0.15, 0.15)
		var radius := rng.randf_range(19.0, 25.0)
		var rock := MeshInstance3D.new()
		rock.mesh = rock_mesh
		var s := rng.randf_range(1.3, 2.6)
		rock.scale = Vector3(s, s * 0.62, s * rng.randf_range(0.8, 1.1))
		rock.position = Vector3(cos(angle) * radius, rng.randf_range(4.0, 9.0), sin(angle) * radius)
		rock.rotation.y = rng.randf_range(0.0, TAU)
		rock.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(rock)
		_rocks.append({"node": rock, "base_y": rock.position.y, "phase": float(i) * 1.37})


func _build_lamps() -> void:
	var post_mesh := BoxMesh.new()
	post_mesh.size = Vector3(0.14, 1.6, 0.14)
	var post_mat := StandardMaterial3D.new()
	post_mat.albedo_color = LAMP_POST_COLOR
	post_mat.roughness = 0.9
	post_mesh.material = post_mat
	var head_mesh := BoxMesh.new()
	head_mesh.size = Vector3(0.34, 0.42, 0.34)
	var head_mat := StandardMaterial3D.new()
	head_mat.albedo_color = LAMP_HEAD_COLOR
	head_mat.emission_enabled = true
	head_mat.emission = LAMP_HEAD_COLOR
	head_mat.emission_energy_multiplier = 2.2
	head_mesh.material = head_mat
	for i in range(mini(LAMP_COUNT, LAMP_SPOTS.size())):
		var spot: Vector2 = LAMP_SPOTS[i]
		var lamp := Node3D.new()
		lamp.position = Vector3(spot.x, 0.0, spot.y)
		var post := MeshInstance3D.new()
		post.mesh = post_mesh
		post.position = Vector3(0.0, 0.8, 0.0)
		post.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		lamp.add_child(post)
		var head := MeshInstance3D.new()
		head.mesh = head_mesh
		head.position = Vector3(0.0, 1.85, 0.0)
		head.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		lamp.add_child(head)
		var light := OmniLight3D.new()
		light.position = Vector3(0.0, 1.85, 0.0)
		light.light_color = LAMP_LIGHT_COLOR
		light.light_energy = LAMP_LIGHT_ENERGY
		light.omni_range = LAMP_LIGHT_RANGE
		light.shadow_enabled = false
		lamp.add_child(light)
		add_child(lamp)


func _process(delta: float) -> void:
	_t += delta
	for entry in _rocks:
		var rock: MeshInstance3D = entry["node"]
		rock.position.y = float(entry["base_y"]) + 0.45 * sin(_t * 0.35 + float(entry["phase"]))
