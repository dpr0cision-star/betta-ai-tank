## Line-based JSON link to the Python side (core/godot_bridge.py) over localhost TCP.
class_name Bridge
extends Node

signal message(msg: Dictionary)
signal lost
signal connected

var peer := StreamPeerTCP.new()
var buffer := ""
var was_connected := false
var waited := 0.0


func connect_to(port: int) -> void:
	peer.connect_to_host("127.0.0.1", port)


func send(msg: Dictionary) -> void:
	if peer.get_status() == StreamPeerTCP.STATUS_CONNECTED:
		peer.put_data((JSON.stringify(msg) + "\n").to_utf8_buffer())


func _process(delta: float) -> void:
	peer.poll()
	var status := peer.get_status()
	if status == StreamPeerTCP.STATUS_CONNECTED:
		if not was_connected:
			was_connected = true
			send({"t": "hello", "renderer": RenderingServer.get_current_rendering_method(),
				"gpu": RenderingServer.get_video_adapter_name()})
			connected.emit()
		var n := peer.get_available_bytes()
		if n > 0:
			var res := peer.get_data(n)
			if res[0] == OK:
				buffer += (res[1] as PackedByteArray).get_string_from_utf8()
		# Only the newest frame matters; handle every other message in order.
		var latest_frame = null
		while true:
			var i := buffer.find("\n")
			if i < 0:
				break
			var line := buffer.substr(0, i)
			buffer = buffer.substr(i + 1)
			var msg = JSON.parse_string(line)
			if msg is Dictionary:
				if msg.get("t", "") == "f":
					latest_frame = msg
				else:
					message.emit(msg)
		if latest_frame != null:
			message.emit(latest_frame)
	elif status == StreamPeerTCP.STATUS_CONNECTING:
		waited += delta
		if waited > 20.0:
			lost.emit()
	elif was_connected or status == StreamPeerTCP.STATUS_ERROR:
		lost.emit()
