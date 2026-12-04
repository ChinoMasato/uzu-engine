extends SceneTree
## 3D platformer kit real-play verification driver (B-2406).
##
## Run by platformer_kit3d.verify() as:
##   godot --headless --path <project> -s <project>/platformer_kit3d/playtest3d.gd
##
## It plays the game the way a player would: from the title screen
## (Enter to start), simulated physical key events drive the kit
## player through its real movement / jump physics, and collectibles
## are picked up by body contact only. The driver never writes the
## player's position. Route planning is a breadth-first search over
## the platform graph, using the same jump envelope as the B-2407
## reachability gate -- the 2026-12-04 3D experiment showed a 3D bot
## needs that graph (beelining at the nearest light strands it under
## high items), so the planner ships in the kit instead of being
## reinvented per game. Phases: title start -> fall off the stage
## and respawn -> collect everything in route order -> clear ->
## retry with R. Prints PLAYTEST PASS / PLAYTEST FAIL and exits
## 0 / 1 accordingly.

const COLLECT_REACH := 2.0
const GLOBAL_FRAME_BUDGET := 36000  # 10 minutes of physics at 60 fps
const ITEM_FRAME_BUDGET := 5400

var _game: Node = null
var _player: CharacterBody3D = null
var _items: Array = []
var _platforms: Array = []
var _speed := 6.0
var _jump_speed := 9.0
var _gravity := 22.0
var _max_height := 1.84
var _start := Vector3(0.0, 0.1, 8.0)
var _pressed: Dictionary = {}
var _total_frames := 0
var _falls := 0


func _init() -> void:
	_run()


func _fail(msg: String) -> void:
	_release_all()
	print("PLAYTEST FAIL: ", msg)
	quit(1)


func _pass() -> void:
	_release_all()
	print("PLAYTEST PASS")
	quit(0)


func _set_key(code: Key, down: bool) -> void:
	var cur: bool = bool(_pressed.get(code, false))
	if cur == down:
		return
	_pressed[code] = down
	var ev := InputEventKey.new()
	ev.physical_keycode = code
	ev.pressed = down
	Input.parse_input_event(ev)


func _release_all() -> void:
	for code in _pressed.keys():
		if bool(_pressed[code]):
			_set_key(code, false)


func _wait(frames: int) -> void:
	for i in range(frames):
		await physics_frame
		_total_frames += 1


func _range_at(rise: float) -> float:
	var disc := _jump_speed * _jump_speed - 2.0 * _gravity * rise
	if disc < 0.0:
		return -1.0
	return _speed * (_jump_speed + sqrt(disc)) / _gravity


func _gap(a: Dictionary, b: Dictionary) -> float:
	var dx := maxf(0.0, absf(float(a["x"]) - float(b["x"])) - (float(a["w"]) + float(b["w"])) / 2.0)
	var dz := maxf(0.0, absf(float(a["z"]) - float(b["z"])) - (float(a["d"]) + float(b["d"])) / 2.0)
	return Vector2(dx, dz).length()


func _can_reach(src: Dictionary, dst: Dictionary) -> bool:
	var rise := float(dst["top"]) - float(src["top"])
	if rise > _max_height + 0.001:
		return false
	var reach := _range_at(rise)
	return reach >= 0.0 and _gap(src, dst) <= reach + 0.001


func _next_hop(from_idx: int, to_idx: int) -> int:
	if from_idx == to_idx:
		return to_idx
	var prev: Dictionary = {}
	var visited: Array = [from_idx]
	var queue: Array = [from_idx]
	while not queue.is_empty():
		var cur: int = int(queue.pop_front())
		for nxt in range(_platforms.size()):
			if nxt == cur or visited.has(nxt):
				continue
			if _can_reach(_platforms[cur], _platforms[nxt]):
				prev[nxt] = cur
				visited.append(nxt)
				if nxt == to_idx:
					var node := to_idx
					while int(prev[node]) != from_idx:
						node = int(prev[node])
					return node
				queue.append(nxt)
	return -1


func _hop_distance(from_idx: int, to_idx: int) -> int:
	if from_idx == to_idx:
		return 0
	var dist: Dictionary = {from_idx: 0}
	var queue: Array = [from_idx]
	while not queue.is_empty():
		var cur: int = int(queue.pop_front())
		for nxt in range(_platforms.size()):
			if nxt == cur or dist.has(nxt):
				continue
			if _can_reach(_platforms[cur], _platforms[nxt]):
				dist[nxt] = int(dist[cur]) + 1
				if nxt == to_idx:
					return int(dist[nxt])
				queue.append(nxt)
	return 999


func _point_gap(plat: Dictionary, pos: Vector3) -> float:
	var dx := maxf(0.0, absf(pos.x - float(plat["x"])) - float(plat["w"]) / 2.0)
	var dz := maxf(0.0, absf(pos.z - float(plat["z"])) - float(plat["d"]) / 2.0)
	return Vector2(dx, dz).length()


func _home_platform(item_pos: Vector3) -> int:
	# Prefer a platform the item floats over (point gap 0), then the
	# smallest horizontal offset, then the smallest rise -- the same
	# home rule as the 2D driver.
	for pass_idx in range(2):
		var best := -1
		var best_gap := 1.0e9
		var best_rise := 1.0e9
		for i in range(_platforms.size()):
			var p: Dictionary = _platforms[i]
			var gap := _point_gap(p, item_pos)
			if pass_idx == 0 and gap > 0.001:
				continue
			var rise := item_pos.y - float(p["top"]) - COLLECT_REACH
			if rise > _max_height + 0.001:
				continue
			var reach := _range_at(rise)
			if reach < 0.0 or gap > reach + 0.001:
				continue
			if gap < best_gap - 0.001 or (absf(gap - best_gap) <= 0.001 and rise < best_rise):
				best = i
				best_gap = gap
				best_rise = rise
		if best >= 0:
			return best
	return -1


func _current_platform() -> int:
	if _player == null:
		return -1
	var pos := _player.global_position
	var best := -1
	var best_dy := 1.0e9
	for i in range(_platforms.size()):
		var p: Dictionary = _platforms[i]
		if _point_gap(p, pos) > 0.4:
			continue
		var dy := absf(pos.y - float(p["top"]))
		if dy <= 0.45 and dy < best_dy:
			best = i
			best_dy = dy
	return best


func _item_collected(entry: Dictionary) -> bool:
	# is_instance_valid on the raw Variant: a typed Node assignment of
	# a freed instance would itself raise a script error.
	return not is_instance_valid(entry["node"])


func _load_spec() -> void:
	var path := "res://platformer_level_3d.json"
	if FileAccess.file_exists(path):
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
		if typeof(parsed) == TYPE_DICTIONARY:
			var spec: Dictionary = parsed
			var phys: Dictionary = spec.get("physics", {})
			if not phys.is_empty():
				_speed = float(phys.get("move_speed", _speed))
				_jump_speed = float(phys.get("jump_velocity", _jump_speed))
				_gravity = float(phys.get("gravity", _gravity))
			for p in spec.get("platforms", []):
				var pd: Dictionary = p
				_platforms.append({"x": float(pd["x"]), "z": float(pd["z"]),
						"w": float(pd["w"]), "d": float(pd["d"]), "top": float(pd["top"])})
			var start: Dictionary = spec.get("start", {})
			var idx := int(spec.get("start_platform", 0))
			var top := 0.0
			if idx >= 0 and idx < _platforms.size():
				top = float(_platforms[idx]["top"])
			_start = Vector3(float(start.get("x", 0.0)), top + 0.1, float(start.get("z", 8.0)))
	_max_height = _jump_speed * _jump_speed / (2.0 * _gravity)


func _find_player(node: Node) -> CharacterBody3D:
	if node is CharacterBody3D:
		return node
	for child in node.get_children():
		var found := _find_player(child)
		if found != null:
			return found
	return null


func _run() -> void:
	_load_spec()
	change_scene_to_file("res://title.tscn")
	await _wait(30)
	_set_key(KEY_ENTER, true)
	await _wait(5)
	_set_key(KEY_ENTER, false)
	await _wait(30)
	if current_scene == null or current_scene.name != "Main":
		_fail("did not reach the game scene from the title screen")
		return
	_game = current_scene
	_player = _find_player(_game)
	if _player == null:
		_fail("no player (CharacterBody3D) found in the main scene")
		return
	var live_items: Array = []
	for child in _game.get_children():
		if child is Area3D:
			live_items.append(child)
	if live_items.is_empty():
		_fail("no collectibles (Area3D) found in the main scene")
		return
	for node in live_items:
		_items.append({"node": node, "pos": node.global_position})
	if _platforms.is_empty():
		_fail("no platform data (platformer_level_3d.json missing or empty)")
		return
	_falls = int(_player.get("fall_count"))
	print("PLAYTEST items=", _items.size(), " platforms=", _platforms.size(),
			" max_jump_height=", snappedf(_max_height, 0.01))

	# Phase 1: walk +Z off the stage edge and confirm the respawn.
	_set_key(KEY_S, true)
	var guard := 0
	while int(_player.get("fall_count")) <= _falls and guard < 1200:
		await _wait(1)
		guard += 1
	_set_key(KEY_S, false)
	if int(_player.get("fall_count")) <= _falls:
		_fail("player did not fall / respawn at the stage edge")
		return
	await _wait(10)
	if _player.global_position.distance_to(_start) > 2.5:
		_fail("respawn position wrong: %s" % _player.global_position)
		return
	_falls = int(_player.get("fall_count"))
	print("PLAYTEST fall respawn ok")

	# Phase 2: collect everything in route order (hop distance from
	# the start platform, then ground-plane distance).
	var start_idx := _current_platform()
	if start_idx < 0:
		start_idx = 0
	_items.sort_custom(func(a, b) -> bool:
		var pa: Vector3 = a["pos"]
		var pb: Vector3 = b["pos"]
		var da := _hop_distance(start_idx, _home_platform(pa))
		var db := _hop_distance(start_idx, _home_platform(pb))
		if da != db:
			return da < db
		return pa.distance_squared_to(_start) < pb.distance_squared_to(_start))
	for entry in _items:
		if _total_frames > GLOBAL_FRAME_BUDGET:
			_fail("frame budget exhausted (collected %d/%d)" % [int(_game.get("collected_count")), _items.size()])
			return
		var ok: bool = await _collect_item(entry)
		if not ok:
			_fail("collectible at %s was not collected in real play (collected %d/%d)"
					% [str(entry["pos"]), int(_game.get("collected_count")), _items.size()])
			return

	# Phase 3: the clear state, then the retry.
	for i in range(180):
		if bool(_game.get("cleared")):
			break
		await _wait(1)
	if not bool(_game.get("cleared")):
		_fail("all collectibles collected but the clear state did not trigger")
		return
	print("PLAYTEST collected=", int(_game.get("collected_count")), "/", _items.size(),
			" falls=", int(_player.get("fall_count")), " frames=", _total_frames)
	_set_key(KEY_R, true)
	await _wait(5)
	_set_key(KEY_R, false)
	await _wait(60)
	if current_scene == null or current_scene == _game:
		_fail("retry (R) did not reload the game scene")
		return
	_game = current_scene
	_player = _find_player(_game)
	if _player == null or int(_game.get("collected_count")) != 0 or bool(_game.get("cleared")):
		_fail("retry did not reset the game state")
		return
	print("PLAYTEST retry ok")
	_pass()


func _collect_item(entry: Dictionary) -> bool:
	var pos: Vector3 = entry["pos"]
	var start_frames := _total_frames
	var failed_hops := 0
	while _total_frames - start_frames < ITEM_FRAME_BUDGET:
		if _item_collected(entry) or bool(_game.get("cleared")):
			return true
		if int(_player.get("fall_count")) - _falls > 10:
			return false  # repeated falls: this route is not working
		var cur := _current_platform()
		if cur < 0:
			await _wait(1)
			continue
		var home := _home_platform(pos)
		if home < 0:
			return false  # outside the jump envelope on paper already
		if cur == home:
			var done: bool = await _collect_on_platform(entry)
			if done:
				return true
			failed_hops += 1
			if failed_hops >= 4:
				return _item_collected(entry)
		else:
			var nxt := _next_hop(cur, home)
			if nxt < 0:
				nxt = home
			await _hop(nxt)
			if _item_collected(entry):
				return true
			if _current_platform() == cur:
				failed_hops += 1
				if failed_hops >= 6:
					return false
			else:
				failed_hops = 0
	return _item_collected(entry)


func _collect_on_platform(entry: Dictionary) -> bool:
	var pos: Vector3 = entry["pos"]
	for attempt in range(3):
		await _move_toward(pos.x, pos.z, 0.35, 600)
		if _item_collected(entry):
			return true
		# Too high to touch while standing: jump straight up under it.
		if pos.y - _player.global_position.y > COLLECT_REACH:
			_set_key(KEY_SPACE, true)
			await _wait(4)
			_set_key(KEY_SPACE, false)
			var air := false
			var wait_frames := 0
			while wait_frames < 240:
				if _item_collected(entry):
					return true
				if not _player.is_on_floor():
					air = true
				elif air:
					break
				await _wait(1)
				wait_frames += 1
	return _item_collected(entry)


func _move_toward(tx: float, tz: float, stop_dist: float, max_frames: int) -> bool:
	var frames := 0
	while frames < max_frames:
		var pos := _player.global_position
		var dx := tx - pos.x
		var dz := tz - pos.z
		if Vector2(dx, dz).length() <= stop_dist:
			break
		_set_key(KEY_D, dx > 0.25)
		_set_key(KEY_A, dx < -0.25)
		_set_key(KEY_S, dz > 0.25)
		_set_key(KEY_W, dz < -0.25)
		await _wait(1)
		frames += 1
	_release_all()
	return Vector2(tx - _player.global_position.x, tz - _player.global_position.z).length() <= stop_dist + 0.35


func _inside(p: Dictionary, x: float, z: float, shrink: float) -> bool:
	return absf(x - float(p["x"])) <= float(p["w"]) / 2.0 - shrink \
			and absf(z - float(p["z"])) <= float(p["d"]) / 2.0 - shrink


func _hop(dst_idx: int) -> void:
	var src_idx := _current_platform()
	if src_idx < 0 or src_idx == dst_idx:
		return
	var src: Dictionary = _platforms[src_idx]
	var dst: Dictionary = _platforms[dst_idx]
	# Stage at the point of src nearest to dst's centre, pulled back
	# toward src's centre so the run-up stays on the platform.
	var near_x := clampf(float(dst["x"]), float(src["x"]) - float(src["w"]) / 2.0,
			float(src["x"]) + float(src["w"]) / 2.0)
	var near_z := clampf(float(dst["z"]), float(src["z"]) - float(src["d"]) / 2.0,
			float(src["z"]) + float(src["d"]) / 2.0)
	var to_centre := Vector2(float(src["x"]) - near_x, float(src["z"]) - near_z)
	if to_centre.length() > 0.01:
		to_centre = to_centre.normalized() * 0.7
	var stage := Vector2(near_x + to_centre.x, near_z + to_centre.y)
	await _move_toward(stage.x, stage.y, 0.3, 600)
	# Run at dst's nearest point; jump when the step's near side is
	# inside the rise window (for a step up) or when the takeoff edge
	# of src is underfoot (for a gap).
	# Run at dst: aim at its centre when the player already stands
	# over dst's footprint (the ground-to-step case, where the
	# nearest point of dst is the player's own position), else at
	# the nearest point of dst.
	var target := Vector2(float(dst["x"]), float(dst["z"]))
	if _point_gap(dst, _player.global_position) > 0.001:
		target = Vector2(
			clampf(_player.global_position.x, float(dst["x"]) - float(dst["w"]) / 2.0,
					float(dst["x"]) + float(dst["w"]) / 2.0),
			clampf(_player.global_position.z, float(dst["z"]) - float(dst["d"]) / 2.0,
					float(dst["z"]) + float(dst["d"]) / 2.0))
	var rise := float(dst["top"]) - float(src["top"])
	var d_rise := 0.0
	if rise > 0.0:
		var disc := _jump_speed * _jump_speed - 2.0 * _gravity * rise
		if disc >= 0.0:
			d_rise = _speed * (_jump_speed - sqrt(disc)) / _gravity
	var jumped := false
	var run_frames := 0
	while run_frames < 600:
		var pos := _player.global_position
		var dx := target.x - pos.x
		var dz := target.y - pos.z
		var dist := Vector2(dx, dz).length()
		if dist <= 0.05:
			break
		var dir := Vector2(dx, dz) / dist
		_set_key(KEY_D, dir.x > 0.35)
		_set_key(KEY_A, dir.x < -0.35)
		_set_key(KEY_S, dir.y > 0.35)
		_set_key(KEY_W, dir.y < -0.35)
		if _player.is_on_floor():
			var ahead_step := Vector2(pos.x, pos.z) + dir * (d_rise + 0.25)
			var ahead_edge := Vector2(pos.x, pos.z) + dir * 0.3
			if (rise > 0.05 and _inside(dst, ahead_step.x, ahead_step.y, -0.01)) \
					or not _inside(src, ahead_edge.x, ahead_edge.y, -0.05):
				_set_key(KEY_SPACE, true)
				await _wait(4)
				_set_key(KEY_SPACE, false)
				jumped = true
				break
		await _wait(1)
		run_frames += 1
	if not jumped and _player.is_on_floor():
		_set_key(KEY_SPACE, true)
		await _wait(4)
		_set_key(KEY_SPACE, false)
	# Ride the arc out with the direction keys still held.
	var air := false
	var arc_frames := 0
	while arc_frames < 300:
		if not _player.is_on_floor():
			air = true
		elif air:
			break
		await _wait(1)
		arc_frames += 1
	_release_all()
