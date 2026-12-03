extends SceneTree
## 2D platformer kit real-play verification driver (B-2404).
##
## Run by platformer_kit.verify() as:
##   godot --headless --path <project> -s <project>/platformer_kit/playtest.gd
##
## It plays the game the way a player would: simulated physical key
## events drive the kit player through its real movement / jump physics,
## and collectibles are picked up by body contact only. The driver never
## writes the player's position. The 2026-12-04 quality evaluation
## (exp-uzu-vs-godot-20261203/quality/EVALUATION.md) found the earlier
## experiment's teleport-collect verify passing a level whose 130px
## step exceeded its ~113px jump height -- a game no player could
## finish. This driver is the second, empirical half of the gate: the
## B-2402 reachability check judges the level on paper, this one proves
## it on the physics engine. Prints PLAYTEST PASS / PLAYTEST FAIL and
## exits 0 / 1 accordingly.

const PLAYER_HALF_W := 14.0
const PLAYER_HALF_H := 18.0
const GLOBAL_FRAME_BUDGET := 21600  # 6 minutes of physics at 60 fps
const ITEM_FRAME_BUDGET := 5400

var _game: Node = null
var _player: CharacterBody2D = null
var _items: Array = []
var _spec_items: Array = []
var _platforms: Array = []
var _speed := 240.0
var _jump_speed := 620.0
var _gravity := 1200.0
var _max_height := 160.0
var _pressed: Dictionary = {}
var _total_frames := 0
var _falls := 0
var _last_pos := Vector2.ZERO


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
		if _player != null:
			var pos := _player.global_position
			if _last_pos != Vector2.ZERO and pos.distance_to(_last_pos) > 160.0:
				_falls += 1  # discontinuous move = a kill-plane respawn
			_last_pos = pos


func _range_at(rise: float) -> float:
	var disc := _jump_speed * _jump_speed - 2.0 * _gravity * rise
	if disc < 0.0:
		return -1.0
	return _speed * (_jump_speed + sqrt(disc)) / _gravity


func _can_reach(src: Dictionary, dst: Dictionary) -> bool:
	var rise := float(src["y"]) - float(dst["y"])
	if rise > _max_height + 0.001:
		return false
	var reach := _range_at(rise)
	if reach < 0.0:
		return false
	var gap := maxf(0.0, maxf(float(src["x"]) - (float(dst["x"]) + float(dst["w"])),
			float(dst["x"]) - (float(src["x"]) + float(src["w"]))))
	return gap <= reach + 0.001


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


func _home_platform(item_pos: Vector2) -> int:
	# Prefer a platform the item floats above (rise >= 0: stand on it
	# and jump through the item). A platform above the item can pass
	# the envelope test too (the arc falls past it), but it is never
	# the natural home -- preferring it sent the bot at the wrong
	# platform in the starter level.
	for pass_idx in range(2):
		var best := -1
		var best_dx := 1.0e9
		var best_rise := 1.0e9
		for i in range(_platforms.size()):
			var p: Dictionary = _platforms[i]
			var rise := float(p["y"]) - item_pos.y
			if pass_idx == 0 and rise < -0.001:
				continue
			if rise > _max_height + 0.001:
				continue
			var reach := _range_at(rise)
			if reach < 0.0:
				continue
			var dx := maxf(0.0, maxf(float(p["x"]) - item_pos.x,
					item_pos.x - (float(p["x"]) + float(p["w"]))))
			# The home is the platform the item is over (smallest
			# horizontal offset), not merely the lowest arc that can
			# brush it -- ties in rise are common between neighbours.
			if dx <= reach + 0.001 and (dx < best_dx - 0.001
					or (absf(dx - best_dx) <= 0.001 and rise < best_rise)):
				best = i
				best_dx = dx
				best_rise = rise
		if best >= 0:
			return best
	return -1


func _current_platform() -> int:
	if _player == null or not _player.is_on_floor():
		return -1
	var feet := _player.global_position.y + PLAYER_HALF_H
	for i in range(_platforms.size()):
		var p: Dictionary = _platforms[i]
		if absf(feet - float(p["y"])) <= 8.0 \
				and _player.global_position.x >= float(p["x"]) - 20.0 \
				and _player.global_position.x <= float(p["x"]) + float(p["w"]) + 20.0:
			return i
	return -1


func _item_collected(entry: Dictionary) -> bool:
	# is_instance_valid on the raw Variant: a typed Node assignment of a
	# freed instance would itself raise a script error.
	return not is_instance_valid(entry["node"])


func _load_spec() -> void:
	var path := "res://platformer_level.json"
	if FileAccess.file_exists(path):
		var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
		if typeof(parsed) == TYPE_DICTIONARY:
			var spec: Dictionary = parsed
			var phys: Dictionary = spec.get("physics", {})
			if not phys.is_empty():
				_speed = float(phys.get("move_speed", _speed))
				_jump_speed = absf(float(phys.get("jump_velocity", -_jump_speed)))
				_gravity = float(phys.get("gravity", _gravity))
			var plats: Array = spec.get("platforms", [])
			for p in plats:
				var pd: Dictionary = p
				_platforms.append({"x": float(pd["x"]), "y": float(pd["y"]), "w": float(pd["w"])})
			var cols: Array = spec.get("collectibles", [])
			for c in cols:
				var cd: Dictionary = c
				_spec_items.append(Vector2(float(cd["x"]), float(cd["y"])))
	_max_height = _jump_speed * _jump_speed / (2.0 * _gravity)


func _sort_items() -> void:
	var start_idx := _current_platform()
	if start_idx < 0:
		start_idx = 0
	_items.sort_custom(func(a, b) -> bool:
		var pa: Vector2 = a["pos"]
		var pb: Vector2 = b["pos"]
		var da := _hop_distance(start_idx, _home_platform(pa))
		var db := _hop_distance(start_idx, _home_platform(pb))
		if da != db:
			return da < db
		return pa.x < pb.x)


func _run() -> void:
	var packed: PackedScene = load("res://main.tscn")
	if packed == null:
		_fail("main.tscn did not load")
		return
	_game = packed.instantiate()
	root.add_child(_game)
	await _wait(30)
	var live_items: Array = []
	for child in _game.get_children():
		if child is CharacterBody2D:
			_player = child
		elif child is Area2D:
			live_items.append(child)
	if _player == null:
		_fail("no player (CharacterBody2D) found in the main scene")
		return
	_load_spec()
	# Targets come from the level spec, matched to live nodes: the
	# player spawns next to a collectible in the starter level and may
	# already have picked it up during the settle wait, so a spec item
	# with no live node simply starts out collected (node = null).
	if not _spec_items.is_empty():
		for pos in _spec_items:
			var match_node: Node = null
			for node in live_items:
				if node.global_position.distance_to(pos) < 3.0:
					match_node = node
					break
			_items.append({"node": match_node, "pos": pos})
	else:
		for node in live_items:
			_items.append({"node": node, "pos": node.global_position})
	if _items.is_empty():
		_fail("no collectibles (Area2D) found in the main scene")
		return
	if _platforms.is_empty():
		_fail("no platform data (platformer_level.json missing or empty)")
		return
	_last_pos = _player.global_position
	_sort_items()
	print("PLAYTEST items=", _items.size(), " platforms=", _platforms.size(),
			" max_jump_height=", snappedf(_max_height, 0.1))
	for entry in _items:
		if _total_frames > GLOBAL_FRAME_BUDGET:
			_fail("frame budget exhausted (collected %d/%d)" % [int(_game.get("collected_count")), _items.size()])
			return
		var ok: bool = await _collect_item(entry)
		if not ok:
			_fail("collectible at %s was not collected in real play (collected %d/%d)"
					% [str(entry["pos"]), int(_game.get("collected_count")), _items.size()])
			return
	for i in range(180):
		if bool(_game.get("cleared")):
			break
		await _wait(1)
	if bool(_game.get("cleared")):
		print("PLAYTEST collected=", int(_game.get("collected_count")), "/", _items.size(),
				" falls=", _falls, " frames=", _total_frames)
		_pass()
	else:
		_fail("all collectibles collected but the clear state did not trigger")


func _collect_item(entry: Dictionary) -> bool:
	var pos: Vector2 = entry["pos"]
	var start_frames := _total_frames
	var start_falls := _falls
	var failed_hops := 0
	while _total_frames - start_frames < ITEM_FRAME_BUDGET:
		if _falls - start_falls > 8:
			return false  # repeated falls: this route is not working
		if _item_collected(entry) or bool(_game.get("cleared")):
			return true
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
	var pos: Vector2 = entry["pos"]
	for attempt in range(3):
		var walk_frames := 0
		while walk_frames < 300:
			if _item_collected(entry):
				return true
			var dx := pos.x - _player.global_position.x
			if absf(dx) <= 16.0:
				break
			_set_key(KEY_D, dx > 0.0)
			_set_key(KEY_A, dx < 0.0)
			await _wait(1)
			walk_frames += 1
		_set_key(KEY_A, false)
		_set_key(KEY_D, false)
		if _item_collected(entry):
			return true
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


func _hop(dst_idx: int) -> void:
	var src_idx := _current_platform()
	if src_idx < 0 or src_idx == dst_idx:
		return
	var src: Dictionary = _platforms[src_idx]
	var dst: Dictionary = _platforms[dst_idx]
	var sx0 := float(src["x"])
	var sx1 := sx0 + float(src["w"])
	var dx0 := float(dst["x"])
	var dx1 := dx0 + float(dst["w"])
	var dir := 0
	var trigger := 0.0
	var stage := -1.0  # x to stand on before the run-up
	if dx0 >= sx1:
		dir = 1
	elif dx1 <= sx0:
		dir = -1
	else:
		var left_stage := dx0 - 60.0
		var right_stage := dx1 + 60.0
		var left_ok := left_stage >= sx0 + 10.0 and left_stage <= sx1 - 10.0
		var right_ok := right_stage >= sx0 + 10.0 and right_stage <= sx1 - 10.0
		var px := _player.global_position.x
		if left_ok and (not right_ok or absf(px - left_stage) <= absf(px - right_stage)):
			dir = 1
		elif right_ok:
			dir = -1
		elif px < (dx0 + dx1) / 2.0:
			dir = 1
		else:
			dir = -1
	var rise := float(src["y"]) - float(dst["y"])
	# Takeoff window: the arc is at height >= rise for travel distances
	# [d_rise, d_fall] after takeoff, so the takeoff point must put
	# dst's near edge inside that window -- and it must lie on src.
	# (Jumping "at the edge" bonks dst's side on high hops; jumping at
	# dst-edge-minus-lead can land past src's end on gap hops.)
	var rise_eff := maxf(rise, 0.0)
	var disc := _jump_speed * _jump_speed - 2.0 * _gravity * rise_eff
	var edge_line := (dx0 - PLAYER_HALF_W) if dir > 0 else (dx1 + PLAYER_HALF_W)
	var feasible := false
	if disc >= 0.0:
		var d_rise := _speed * (_jump_speed - sqrt(disc)) / _gravity
		var d_fall := _range_at(rise_eff)
		var lo := edge_line - d_fall if dir > 0 else edge_line + d_rise
		var hi := edge_line - d_rise if dir > 0 else edge_line + d_fall
		lo = maxf(lo, sx0 + 16.0)
		hi = minf(hi, sx1 - 2.0)
		if lo <= hi:
			trigger = lo + 0.7 * (hi - lo)
			feasible = true
	if not feasible:
		trigger = sx1 - 18.0 if dir > 0 else sx0 + 18.0
	stage = clampf(trigger - dir * 70.0, sx0 + 16.0, sx1 - 16.0)
	if stage >= 0.0:
		var stage_frames := 0
		while stage_frames < 300:
			var dx := stage - _player.global_position.x
			if absf(dx) <= 12.0:
				break
			_set_key(KEY_D, dx > 0.0)
			_set_key(KEY_A, dx < 0.0)
			await _wait(1)
			stage_frames += 1
		_set_key(KEY_A, false)
		_set_key(KEY_D, false)
	var key: Key = KEY_D if dir > 0 else KEY_A
	_set_key(key, true)
	var run_frames := 0
	while run_frames < 360:
		if not _player.is_on_floor():
			break
		var x := _player.global_position.x
		if (dir > 0 and x >= trigger) or (dir < 0 and x <= trigger):
			break
		await _wait(1)
		run_frames += 1
	if _player.is_on_floor():
		_set_key(KEY_SPACE, true)
		await _wait(4)
		_set_key(KEY_SPACE, false)
	var air := false
	var arc_frames := 0
	while arc_frames < 300:
		if not _player.is_on_floor():
			air = true
		elif air:
			break
		await _wait(1)
		arc_frames += 1
	_set_key(key, false)
