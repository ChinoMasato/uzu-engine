extends Node2D
## Manga direction demo (B-1811): a runner crosses the screen on
## world time. It accelerates under speed lines, hits an impact
## frame at frame 50 (flash + hit-stop: the runner visibly freezes
## while raw frames keep counting), pops an onomatopoeia and shakes.

@onready var driver: MangaDriver = $Driver
@onready var world: Node2D = $World
@onready var runner: ColorRect = $World/Runner

var _impact_marked := false
var _done_marked := false


func _ready() -> void:
	driver.load_sequence("res://sequence.json", "res://plan.json")


func _physics_process(_delta: float) -> void:
	runner.position.x = 60.0 + float(driver.world_frame) * 6.0
	world.position = driver.shake_offset
	if driver.frame >= 50 and not _impact_marked:
		_impact_marked = true
		UZUTelemetry.checkpoint("impact")
	if driver.frame >= 95 and not _done_marked:
		_done_marked = true
		UZUTelemetry.checkpoint("sequence_done")
