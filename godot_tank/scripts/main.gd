extends Node3D

var args := {}
var frames := 0


func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		var kv := a.trim_prefix("--").split("=", true, 1)
		args[kv[0]] = kv[1] if kv.size() > 1 else "1"
	if args.has("preview"):
		var p := preload("res://scripts/preview.gd").new()
		add_child(p)
		p.set_view(float(args.get("yaw", "180")), float(args.get("phase", "1.0")))
		if args.has("hide"):
			for c in p.fish.get_children():
				if c is MeshInstance3D and str(c.get_index()) in args["hide"].split(","):
					c.visible = false


func _process(_delta: float) -> void:
	frames += 1
	if args.has("screenshot") and frames == int(args.get("frames", "8")):
		get_viewport().get_texture().get_image().save_png(args["screenshot"])
		get_tree().quit()
