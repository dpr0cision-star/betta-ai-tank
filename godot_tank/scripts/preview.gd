## Studio preview of Finley on black (like a fish photo). Used by main.gd --preview.
extends Node3D

var fish: BettaFish
var t := 0.0
var yaw := 0.0


func _ready() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.0, 0.0, 0.0)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.25, 0.3, 0.4)
	env.ambient_light_energy = 0.5
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 0.9
	env.glow_enabled = true
	env.glow_intensity = 0.35
	env.glow_bloom = 0.0
	env.glow_hdr_threshold = 1.2
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	var key := DirectionalLight3D.new()
	key.rotation_degrees = Vector3(-50, 25, 0)
	key.light_energy = 2.2
	add_child(key)
	var back := DirectionalLight3D.new()
	back.rotation_degrees = Vector3(-20, 200, 0)     # from behind: lights up the fins
	back.light_energy = 1.0
	back.light_color = Color(1.0, 0.9, 0.85)
	add_child(back)
	var fill := OmniLight3D.new()
	fill.position = Vector3(0.6, 0.3, 1.5)
	fill.omni_range = 5.0
	fill.light_energy = 0.5
	fill.light_color = Color(0.6, 0.8, 1.0)
	add_child(fill)
	var cam := Camera3D.new()
	cam.position = Vector3(0, 0, 3.4)
	cam.fov = 40
	add_child(cam)
	fish = BettaFish.new()
	fish.scale = Vector3.ONE * 0.025
	fish.position = Vector3(0.12, 0.05, 0)
	add_child(fish)


func set_view(new_yaw: float, phase: float) -> void:
	yaw = new_yaw
	fish.rotation_degrees = Vector3(0, yaw, 4)
	fish.set_swim(phase)


func _process(delta: float) -> void:
	t += delta
