## Entry point. Two ways to run:
##  * Started by BettaTank.exe (Python) with --port=N: Python runs Finley's brain, voice, save
##    and swimming, and streams each frame here; this window draws it and sends clicks/chat back.
##  * Run on its own (e.g. F5 in the Godot editor): a demo where Finley swims by himself.
##
## The tank is built to the window's shape: landscape, portrait (e.g. a 1080x1920 screen)
## or extra wide (curved ultrawide monitors). F6 switches the window between those shapes.
extends Node3D

const LAYOUTS := ["auto", "landscape", "portrait", "wide"]
const LAYOUT_NAMES := {"auto": "Fit my screen", "landscape": "Landscape 16:9", "portrait": "Portrait 9:16", "wide": "Widescreen 21:9"}
const SETTINGS_PATH := "user://settings.cfg"
const QUALITIES := ["low", "medium", "high"]

var args := {}
var frames := 0
var tank: Tank
var ui: TankUI
var bridge: Bridge
var layout := "auto"
var quality := "medium"
var settings := ConfigFile.new()
var rebuild_in := -1.0
var demo_t := 0.0
var demo_bubbles: Array = []
var unlocked: Array = []


func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		var kv := a.trim_prefix("--").split("=", true, 1)
		args[kv[0]] = kv[1] if kv.size() > 1 else "1"
	if args.has("preview"):
		var p := preload("res://scripts/preview.gd").new()
		add_child(p)
		p.set_view(float(args.get("yaw", "180")), float(args.get("phase", "1.0")))
		return
	settings.load(SETTINGS_PATH)
	layout = str(settings.get_value("view", "layout", "auto"))
	if args.has("layout") and LAYOUTS.has(args["layout"]):
		layout = args["layout"]
	# Quality: last choice (F8), else lighter on cards with less than 12 GB of graphics memory
	# so the AI model fits next to the tank.
	var vram := int(args.get("vram", "0"))
	quality = str(settings.get_value("view", "quality", "low" if (vram > 0 and vram < 12000) else "medium"))
	if args.has("quality") and QUALITIES.has(args["quality"]):
		quality = args["quality"]
	# A pet on a second screen doesn't need more than 60 frames per second.
	Engine.max_fps = 60
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_ENABLED)
	if args.has("fullscreen"):
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)
	else:
		_shape_window()
	ui = TankUI.new()
	add_child(ui)
	ui.action.connect(_on_ui_action)
	_build_tank()
	get_viewport().size_changed.connect(func(): rebuild_in = 0.4)
	if args.has("port"):
		bridge = Bridge.new()
		add_child(bridge)
		bridge.message.connect(_on_message)
		bridge.lost.connect(_on_bridge_lost)
		bridge.connected.connect(_send_canvas)
		bridge.connect_to(int(args["port"]))
		ui.show_toast("Waking Finley up...")
	else:
		unlocked = Tank.DECOR_NAMES.duplicate()
		tank.set_unlocked(unlocked)
		ui.show_toast("Demo mode: start BettaTank to talk to Finley")


# ---------------------------------------------------------------------------
# Window shape and tank size
# ---------------------------------------------------------------------------
## The simulation canvas for the current window: the short side is always 540 px, so
## Finley is the same size in every layout and simply gets more room.
func _canvas_for_window() -> Vector2:
	var s := Vector2(get_window().size)
	var aspect := 16.0 / 9.0 if s.x < 10.0 or s.y < 10.0 else s.x / s.y
	aspect = clampf(aspect, 0.4, 4.0)
	if aspect >= 1.0:
		return Vector2(roundf(540.0 * aspect), 540.0)
	return Vector2(540.0, roundf(540.0 / aspect))


## Resize the (windowed) window to the chosen layout, as big as fits on its screen.
func _shape_window() -> void:
	if DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN or DisplayServer.get_name() == "headless":
		return
	var screen := DisplayServer.window_get_current_screen()
	var area := DisplayServer.screen_get_usable_rect(screen)
	var shapes := {"landscape": 16.0 / 9.0, "portrait": 9.0 / 16.0, "wide": 21.0 / 9.0}
	var aspect: float = shapes.get(layout, float(area.size.x) / maxf(1.0, area.size.y))
	var w := area.size.x * 0.92
	var h := w / aspect
	if h > area.size.y * 0.9:
		h = area.size.y * 0.9
		w = h * aspect
	var win := get_window()
	win.size = Vector2i(int(w), int(h))
	win.position = area.position + (area.size - win.size) / 2


func _build_tank() -> void:
	var c := _canvas_for_window()
	if tank and c.distance_to(tank.canvas) < 4.0 and tank.quality == quality:
		return
	if tank:
		tank.queue_free()
	tank = Tank.new(c.x, c.y, quality)
	add_child(tank)
	ui.tank = tank
	tank.set_unlocked(unlocked)
	_send_canvas()


func _send_canvas() -> void:
	if bridge and tank:
		bridge.send({"t": "canvas", "w": tank.canvas.x, "h": tank.canvas.y})


func _cycle_quality() -> void:
	quality = QUALITIES[(QUALITIES.find(quality) + 1) % QUALITIES.size()]
	settings.set_value("view", "quality", quality)
	settings.save(SETTINGS_PATH)
	ui.show_toast("Quality: %s  (F8 for the next)" % quality.capitalize())
	_build_tank()


func _notification(what: int) -> void:
	# Ease off the graphics card while you're using another window.
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		Engine.max_fps = 30
	elif what == NOTIFICATION_APPLICATION_FOCUS_IN:
		Engine.max_fps = 60


func _cycle_layout() -> void:
	layout = LAYOUTS[(LAYOUTS.find(layout) + 1) % LAYOUTS.size()]
	settings.set_value("view", "layout", layout)
	settings.save(SETTINGS_PATH)
	var note := ""
	if DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN:
		note = "  (fullscreen uses your screen's shape; F11 to leave it)"
	ui.show_toast("View: %s%s  (F6 for the next)" % [LAYOUT_NAMES[layout], note])
	_shape_window()
	rebuild_in = 0.3
	if bridge:
		bridge.send({"t": "layout", "layout": layout})


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------
func _on_ui_action(kind: String, data: Dictionary) -> void:
	if kind == "layout":
		_cycle_layout()
		return
	if kind == "quality":
		_cycle_quality()
		return
	if bridge:
		var msg := data.duplicate()
		msg["t"] = kind
		bridge.send(msg)
	elif kind == "chat":
		ui.show_toast("Demo mode: Finley can't hear you without BettaTank running")


func _on_message(msg: Dictionary) -> void:
	match msg.get("t", ""):
		"f":
			_apply_state(msg)
		"title":
			DisplayServer.window_set_title(str(msg.get("text", "AI Betta Tank")))
		"quit":
			get_tree().quit()


func _on_bridge_lost() -> void:
	get_tree().quit()


func _apply_state(s: Dictionary) -> void:
	var f: Array = s.get("fish", [tank.canvas.x / 2.0, 260, 1, 0, 0, 1, 0])
	tank.set_fish(f[0], f[1], f[2], f[3], f[4], f[5], f[6])
	tank.set_bubbles(s.get("bubbles", []))
	tank.set_pellets(s.get("pellets", []))
	tank.set_dirt(float(s.get("dirt", 0.0)))
	tank.set_cleaning(float(s.get("clean", -1.0)))
	if s.has("unlocked"):
		unlocked = s["unlocked"]
		tank.set_unlocked(unlocked)
	ui.apply_state(s)


func _demo_step(delta: float) -> void:
	demo_t += delta
	var cw := tank.canvas.x
	var ch := tank.canvas.y
	var t := demo_t * 0.35
	var x := cw / 2.0 + sin(t) * (cw / 2.0 - 220.0)
	var y := ch * 0.46 + sin(t * 1.7) * (ch * 0.12)
	var vx := cos(t) * (cw / 2.0 - 220.0) * 0.35
	var facing := clampf(vx / 40.0, -1.0, 1.0)
	if args.has("facing"):
		facing = float(args["facing"])
		x = float(args.get("x", str(cw / 2.0)))
		y = float(args.get("y", str(ch * 0.46)))
	if randf() < delta * 4.0:
		demo_bubbles.append([cw - 40.0 + randf_range(-4, 4), ch - 85.0, randf_range(2, 5), -180.0])
	for b in demo_bubbles:
		b[1] -= delta * 50.0
		b[0] += sin(demo_t * 3.0 + b[2]) * delta * 10.0
	demo_bubbles = demo_bubbles.filter(func(b): return b[1] > 64.0)
	_apply_state({"fish": [x, y, facing, vx, 0.0, 1.0, demo_t * 1.4], "bubbles": demo_bubbles,
		"pellets": [], "dirt": float(args.get("dirt", "0")),
		"clean": -1.0, "hunger": 72.0, "cleanliness": 90.0, "xp": 30, "level": 3, "xp_level": 100,
		"name": "Finley", "bubble": args.get("say", ""), "toasts": []})


func _process(delta: float) -> void:
	frames += 1
	if rebuild_in > 0.0:
		rebuild_in -= delta
		if rebuild_in <= 0.0 and tank:
			_build_tank()
	if tank and bridge == null:
		_demo_step(delta)
	if args.has("screenshot") and frames == int(args.get("frames", "8")):
		var img := get_viewport().get_texture().get_image()
		if img:
			img.save_png(args["screenshot"])
		get_tree().quit()
