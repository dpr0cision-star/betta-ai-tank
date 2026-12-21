## Entry point. Two ways to run:
##  * Started by BettaTank.exe (Python) with --port=N: Python runs Finley's brain, voice, save
##    and swimming, and streams each frame here; this window draws it and sends clicks/chat back.
##  * Run on its own (e.g. F5 in the Godot editor): a demo where Finley swims by himself.
extends Node3D

var args := {}
var frames := 0
var tank: Tank
var ui: TankUI
var bridge: Bridge
var demo_t := 0.0
var demo_bubbles: Array = []
var last_state := {}


func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		var kv := a.trim_prefix("--").split("=", true, 1)
		args[kv[0]] = kv[1] if kv.size() > 1 else "1"
	if args.has("preview"):
		var p := preload("res://scripts/preview.gd").new()
		add_child(p)
		p.set_view(float(args.get("yaw", "180")), float(args.get("phase", "1.0")))
		return
	tank = Tank.new()
	add_child(tank)
	ui = TankUI.new()
	add_child(ui)
	ui.tank = tank
	ui.action.connect(_on_ui_action)
	if args.has("port"):
		bridge = Bridge.new()
		add_child(bridge)
		bridge.message.connect(_on_message)
		bridge.lost.connect(_on_bridge_lost)
		bridge.connect_to(int(args["port"]))
		ui.show_toast("Waking Finley up...")
	else:
		ui.show_toast("Demo mode: start BettaTank to talk to Finley")
		tank.set_unlocked(Tank.DECOR_X.keys())


func _on_ui_action(kind: String, data: Dictionary) -> void:
	if bridge:
		var msg := data.duplicate()
		msg["t"] = kind
		bridge.send(msg)
	elif kind == "chat":
		ui.show_toast("Demo mode: Finley can't hear you without BettaTank running")


func _on_message(msg: Dictionary) -> void:
	match msg.get("t", ""):
		"f":
			last_state = msg
			_apply_state(msg)
		"title":
			DisplayServer.window_set_title(str(msg.get("text", "AI Betta Tank")))
		"quit":
			get_tree().quit()


func _on_bridge_lost() -> void:
	get_tree().quit()


func _apply_state(s: Dictionary) -> void:
	var f: Array = s.get("fish", [480, 260, 1, 0, 0, 1, 0])
	tank.set_fish(f[0], f[1], f[2], f[3], f[4], f[5], f[6])
	tank.set_bubbles(s.get("bubbles", []))
	tank.set_pellets(s.get("pellets", []))
	tank.set_dirt(float(s.get("dirt", 0.0)))
	tank.set_cleaning(float(s.get("clean", -1.0)))
	if s.has("unlocked"):
		tank.set_unlocked(s["unlocked"])
	ui.apply_state(s)


func _demo_step(delta: float) -> void:
	demo_t += delta
	var t := demo_t * 0.35
	var x := 480.0 + sin(t) * 260.0
	var y := 250.0 + sin(t * 1.7) * 50.0
	var vx := cos(t) * 260.0 * 0.35
	var facing := clampf(vx / 40.0, -1.0, 1.0)
	if args.has("facing"):
		facing = float(args["facing"])
		x = float(args.get("x", "480"))
		y = float(args.get("y", "250"))
	if randf() < delta * 4.0:
		demo_bubbles.append([920.0 + randf_range(-4, 4), 455.0, randf_range(2, 5), -180.0])
	for b in demo_bubbles:
		b[1] -= delta * 50.0
		b[0] += sin(demo_t * 3.0 + b[2]) * delta * 10.0
	demo_bubbles = demo_bubbles.filter(func(b): return b[1] > 64.0)
	_apply_state({"fish": [x, y, facing, vx, 0.0, 1.0, demo_t * 1.4], "bubbles": demo_bubbles,
		"pellets": [[300.0, 200.0 + fmod(demo_t * 30.0, 250.0)]], "dirt": float(args.get("dirt", "0")),
		"clean": -1.0, "hunger": 72.0, "cleanliness": 90.0, "xp": 30, "level": 3, "xp_level": 100,
		"name": "Finley", "bubble": args.get("say", ""), "toasts": []})


func _process(delta: float) -> void:
	frames += 1
	if tank and bridge == null:
		_demo_step(delta)
	if args.has("screenshot") and frames == int(args.get("frames", "8")):
		var img := get_viewport().get_texture().get_image()
		if img:
			img.save_png(args["screenshot"])
		get_tree().quit()
