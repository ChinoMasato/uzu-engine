extends SceneTree
## 3D platformer kit UI layout probe (B-2408).
##
## Run by platformer_kit3d.verify() as:
##   godot --headless --path <project> -s <project>/platformer_kit3d/ui_probe3d.gd
##
## It measures the real rects of the kit's main UI elements -- the
## title screen's label / info / button, the HUD counter and the
## clear panel / label -- and prints them as UIRECT lines for the
## Python side to judge against the viewport. Text-bearing elements
## also print a UIFONT line with their effective font size, which
## the Python side holds to the B-2303 text-size floor (20px). The 2026-12-04 3D
## quality evaluation found the experiment game's clear panel at
## (952, 564) sized 400x140 in a 1152x648 viewport -- time and retry
## text off-screen -- because production-side verification only ever
## checked a visibility flag and a string. This probe exists so the
## kit's verify looks at placement, not just presence.
##
## The clear state is reached by calling the game's own collected
## handler (layout measurement only; clearability itself is the
## playtest driver's job, which collects by body contact).

const TITLE_ELEMENTS := ["TitleLabel", "InfoLabel", "StartButton"]
const MAIN_ELEMENTS := ["HudLabel"]
const CLEAR_ELEMENTS := ["ClearPanel", "ClearLabel"]


func _init() -> void:
	_run()


func _fail(msg: String) -> void:
	print("UIPROBE FAIL: ", msg)
	quit(1)


func _wait_frames(frames: int) -> void:
	for i in range(frames):
		await process_frame


func _find_named(node: Node, want: String) -> Control:
	if node is Control and node.name == want:
		return node
	for child in node.get_children():
		var found := _find_named(child, want)
		if found != null:
			return found
	return null


func _print_rect(scene_name: String, element: String) -> void:
	var control := _find_named(current_scene, element)
	if control == null:
		print("UIRECT ", scene_name, " ", element, " MISSING")
		return
	var r := control.get_global_rect()
	print("UIRECT %s %s %d %d %d %d" % [scene_name, element,
			int(r.position.x), int(r.position.y), int(r.size.x), int(r.size.y)])
	# B-2303: also report the effective font size of text-bearing
	# elements, so the Python side can hold them to the text-size
	# floor (Norman / Toriyama readability, as a number).
	if control is Label or control is Button:
		print("UIFONT %s %s %d" % [scene_name, element,
				control.get_theme_font_size("font_size")])


func _run() -> void:
	# The layout being judged is the project's declared viewport;
	# verify runs this probe on a real (virtual) display so the
	# window has that size -- a headless window is degenerate and
	# would make every rect meaningless. The window reaches its
	# project size only after the first scene is in, so the size is
	# read after the title screen settles, not at startup.
	change_scene_to_file("res://title.tscn")
	await _wait_frames(15)
	print("UIVIEWPORT %d %d" % [int(root.size.x), int(root.size.y)])
	if current_scene == null:
		_fail("title scene did not load")
		return
	for element in TITLE_ELEMENTS:
		_print_rect("title", element)
	change_scene_to_file("res://main.tscn")
	await _wait_frames(30)
	if current_scene == null:
		_fail("main scene did not load")
		return
	for element in MAIN_ELEMENTS:
		_print_rect("main", element)
	# Force the clear state through the game's own handler so the
	# clear UI takes its real layout, then measure it.
	var items: Array = []
	for child in current_scene.get_children():
		if child is Area3D:
			items.append(child)
	if items.is_empty():
		_fail("no collectibles found in the main scene")
		return
	for item in items:
		current_scene._on_collected(item)
	await _wait_frames(10)
	if not bool(current_scene.get("cleared")):
		_fail("clear state did not trigger through the collected handler")
		return
	for element in CLEAR_ELEMENTS:
		_print_rect("main", element)
	print("UIPROBE DONE")
	quit(0)
