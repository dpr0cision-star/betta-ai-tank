## On-screen controls: buttons and stat bars at the top, chat bar at the bottom,
## Finley's speech bubble and pop-up messages. Sends actions to main.gd.
class_name TankUI
extends CanvasLayer

signal action(kind: String, data: Dictionary)

var tank: Tank
var root: Control
var chat: LineEdit
var bubble: PanelContainer
var bubble_label: Label
var toast_box: VBoxContainer
var bars := {}
var level_label: Label
var talk_button: Button
var local_toasts: Array = []        # [[text, seconds_left]]
var remote_toasts: Array = []
var bubble_text := ""
var thinking := false
var fish_screen := Vector2.ZERO
var fish_px := Vector2(480, 260)
var fish_scale := 1.0
var think_t := 0.0
var quest_panel: PanelContainer
var quest_title: Label
var quest_list: VBoxContainer
var quest_sig := ""
var quest_auto_opened := false

const BG := Color(0.03, 0.07, 0.12, 0.72)
const ACCENT := Color(0.35, 0.75, 1.0)


func _ready() -> void:
	root = Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)
	_build_top_bar()
	_build_chat_bar()
	_build_bubble()
	_build_quest_panel()
	toast_box = VBoxContainer.new()
	toast_box.set_anchors_preset(Control.PRESET_CENTER_TOP)
	toast_box.position = Vector2(-300, 76)
	toast_box.size = Vector2(600, 10)
	toast_box.alignment = BoxContainer.ALIGNMENT_BEGIN
	toast_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.add_child(toast_box)


func _panel_style(alpha := BG.a, radius := 12) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = Color(BG.r, BG.g, BG.b, alpha)
	s.set_corner_radius_all(radius)
	s.set_content_margin_all(8)
	s.border_color = Color(1, 1, 1, 0.08)
	s.set_border_width_all(1)
	return s


func _button(text: String, cb: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.focus_mode = Control.FOCUS_NONE
	b.add_theme_font_size_override("font_size", 17)
	var normal := _panel_style(0.55, 9)
	normal.bg_color = Color(0.10, 0.22, 0.32, 0.8)
	var hover := normal.duplicate() as StyleBoxFlat
	hover.bg_color = Color(0.16, 0.34, 0.48, 0.9)
	var pressed := normal.duplicate() as StyleBoxFlat
	pressed.bg_color = Color(0.25, 0.55, 0.75, 0.95)
	b.add_theme_stylebox_override("normal", normal)
	b.add_theme_stylebox_override("hover", hover)
	b.add_theme_stylebox_override("pressed", pressed)
	b.pressed.connect(cb)
	return b


func _build_top_bar() -> void:
	var bar := PanelContainer.new()
	bar.add_theme_stylebox_override("panel", _panel_style(0.72, 14))
	bar.set_anchors_preset(Control.PRESET_TOP_WIDE)
	bar.offset_left = 10
	bar.offset_right = -10
	bar.offset_top = 8
	root.add_child(bar)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 8)
	bar.add_child(row)
	row.add_child(_button("Feed  F1", func(): action.emit("feed", {})))
	row.add_child(_button("Clean  F2", func(): action.emit("clean", {})))
	talk_button = _button("Talk  F3", func(): action.emit("talk", {}))
	row.add_child(talk_button)
	row.add_child(_button("Voice  F4", func(): action.emit("accent", {})))
	row.add_child(_button("View  F6", func(): action.emit("layout", {})))
	row.add_child(_button("Quests  F7", func(): quest_panel.visible = not quest_panel.visible))
	var spacer := Control.new()
	spacer.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(spacer)
	for item in [["hunger", "Fed", Color(1.0, 0.6, 0.25)], ["cleanliness", "Clean", Color(0.35, 0.85, 1.0)], ["xp", "XP", Color(0.75, 0.55, 1.0)]]:
		var l := Label.new()
		l.text = item[1]
		l.add_theme_font_size_override("font_size", 15)
		l.add_theme_color_override("font_color", Color(0.8, 0.88, 0.95))
		row.add_child(l)
		var pb := ProgressBar.new()
		pb.custom_minimum_size = Vector2(110, 14)
		pb.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		pb.show_percentage = false
		var bg := StyleBoxFlat.new()
		bg.bg_color = Color(1, 1, 1, 0.12)
		bg.set_corner_radius_all(7)
		var fill := StyleBoxFlat.new()
		fill.bg_color = item[2]
		fill.set_corner_radius_all(7)
		pb.add_theme_stylebox_override("background", bg)
		pb.add_theme_stylebox_override("fill", fill)
		row.add_child(pb)
		bars[item[0]] = pb
	level_label = Label.new()
	level_label.text = "Lv 1"
	level_label.add_theme_font_size_override("font_size", 17)
	level_label.add_theme_color_override("font_color", ACCENT)
	row.add_child(level_label)


func _build_chat_bar() -> void:
	var bar := PanelContainer.new()
	bar.add_theme_stylebox_override("panel", _panel_style(0.75, 14))
	bar.set_anchors_preset(Control.PRESET_BOTTOM_WIDE)
	bar.offset_left = 10
	bar.offset_right = -10
	bar.offset_bottom = -8
	bar.offset_top = -62
	root.add_child(bar)
	var row := HBoxContainer.new()
	bar.add_child(row)
	chat = LineEdit.new()
	chat.placeholder_text = "Say something to Finley and press Enter..."
	chat.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	chat.add_theme_font_size_override("font_size", 18)
	chat.max_length = 300
	var cs := StyleBoxFlat.new()
	cs.bg_color = Color(0, 0, 0, 0.25)
	cs.set_corner_radius_all(9)
	cs.set_content_margin_all(8)
	chat.add_theme_stylebox_override("normal", cs)
	chat.add_theme_stylebox_override("focus", cs)
	# Stay in the box after Enter, so you can keep chatting without clicking it again.
	chat.keep_editing_on_text_submit = true
	chat.text_submitted.connect(_send_chat)
	chat.call_deferred("grab_focus")
	row.add_child(chat)
	row.add_child(_button("Send", func(): _send_chat(chat.text)))


func _build_bubble() -> void:
	bubble = PanelContainer.new()
	var s := StyleBoxFlat.new()
	s.bg_color = Color(0.97, 0.98, 1.0, 0.93)
	s.set_corner_radius_all(16)
	s.set_content_margin_all(12)
	s.shadow_color = Color(0, 0, 0, 0.3)
	s.shadow_size = 6
	bubble.add_theme_stylebox_override("panel", s)
	bubble.mouse_filter = Control.MOUSE_FILTER_IGNORE
	bubble_label = Label.new()
	bubble_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	bubble_label.custom_minimum_size = Vector2(80, 0)
	bubble_label.add_theme_font_size_override("font_size", 19)
	bubble_label.add_theme_color_override("font_color", Color(0.05, 0.1, 0.16))
	bubble.add_child(bubble_label)
	bubble.visible = false
	root.add_child(bubble)


func _send_chat(text: String) -> void:
	text = text.strip_edges()
	if text.is_empty():
		return
	action.emit("chat", {"text": text})
	chat.text = ""
	chat.call_deferred("grab_focus")


func show_toast(text: String, seconds := 4.0) -> void:
	local_toasts.append([text, seconds])
	if local_toasts.size() > 3:
		local_toasts.pop_front()


## Frame state from Python (or the demo).
func apply_state(s: Dictionary) -> void:
	for k in bars:
		if s.has(k):
			var pb: ProgressBar = bars[k]
			pb.max_value = float(s.get("xp_level", 100)) if k == "xp" else 100.0
			pb.value = float(s[k])
	if s.has("level"):
		level_label.text = "Lv %d" % int(s["level"])
	bubble_text = str(s.get("bubble", ""))
	thinking = bool(s.get("thinking", false))
	remote_toasts = s.get("toasts", [])
	talk_button.modulate = Color(1.4, 1.6, 1.0) if s.get("listening", false) else Color.WHITE
	if s.has("quests"):
		_update_quests(s["quests"])
	var f: Array = s.get("fish", [480, 260, 1, 0, 0, 1, 0])
	fish_px = Vector2(f[0], f[1])
	fish_scale = float(f[5])


func _process(delta: float) -> void:
	for t in local_toasts:
		t[1] -= delta
	local_toasts = local_toasts.filter(func(t): return t[1] > 0.0)
	var texts: Array = remote_toasts.duplicate()
	for t in local_toasts:
		texts.append(t[0])
	_sync_toasts(texts)

	think_t += delta
	var text := bubble_text
	if text.is_empty() and thinking:
		text = ".".repeat(1 + int(think_t * 3.0) % 3)
	bubble.visible = not text.is_empty() and tank != null
	if bubble.visible:
		bubble_label.text = text
		var w := clampf(text.length() * 10.0 + 30.0, 60.0, 440.0)
		bubble_label.custom_minimum_size.x = w - 24.0
		bubble.size = Vector2(w, 0)
		bubble.reset_size()
		var head := tank.canvas_to_world(fish_px.x, fish_px.y - 70.0 * fish_scale)
		var p := tank.camera.unproject_position(head)
		var vp := root.get_viewport_rect().size
		bubble.position = Vector2(clampf(p.x - bubble.size.x / 2.0, 10, vp.x - bubble.size.x - 10),
			clampf(p.y - bubble.size.y, 70, vp.y - bubble.size.y - 80))


func _sync_toasts(texts: Array) -> void:
	while toast_box.get_child_count() < texts.size():
		var p := PanelContainer.new()
		p.add_theme_stylebox_override("panel", _panel_style(0.8, 10))
		p.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
		var l := Label.new()
		l.add_theme_font_size_override("font_size", 16)
		l.add_theme_color_override("font_color", Color(0.88, 0.95, 1.0))
		p.add_child(l)
		toast_box.add_child(p)
	for i in toast_box.get_child_count():
		var c := toast_box.get_child(i) as PanelContainer
		c.visible = i < texts.size()
		if c.visible:
			(c.get_child(0) as Label).text = str(texts[i])


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		match event.keycode:
			KEY_F1:
				action.emit("feed", {})
			KEY_F2:
				action.emit("clean", {})
			KEY_F3:
				action.emit("talk", {})
			KEY_F4:
				action.emit("accent", {})
			KEY_F6:
				action.emit("layout", {})
			KEY_F8:
				action.emit("quality", {})
			KEY_F7:
				quest_panel.visible = not quest_panel.visible
			KEY_F11:
				_toggle_fullscreen()
			KEY_ESCAPE:
				if not chat.text.is_empty():
					chat.text = ""
				elif DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN:
					_toggle_fullscreen()
				else:
					action.emit("quit", {})
					get_tree().quit()
			_:
				# Typing anywhere goes to the chat box.
				if not chat.has_focus() and event.unicode > 31:
					chat.grab_focus()
					chat.insert_text_at_caret(char(event.unicode))
					get_viewport().set_input_as_handled()
	elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT and tank:
		# Click in the water: drop a pellet right there.
		var origin := tank.camera.project_ray_origin(event.position)
		var dir := tank.camera.project_ray_normal(event.position)
		if absf(dir.z) > 0.001:
			var hit := origin + dir * (-origin.z / dir.z)
			var px := hit.x * 100.0
			var py := tank.canvas.y - hit.y * 100.0
			if py > 60.0 and py < tank.canvas.y - 80.0 and px > 20.0 and px < tank.canvas.x - 20.0:
				action.emit("feed_at", {"x": px})


func _toggle_fullscreen() -> void:
	if DisplayServer.window_get_mode() == DisplayServer.WINDOW_MODE_FULLSCREEN:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_WINDOWED)
	else:
		DisplayServer.window_set_mode(DisplayServer.WINDOW_MODE_FULLSCREEN)


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST:
		action.emit("quit", {})


# ---------------------------------------------------------------------------
# Quest log (the tutorial): what Finley can do, ticked off as you try each thing.
# ---------------------------------------------------------------------------
func _build_quest_panel() -> void:
	quest_panel = PanelContainer.new()
	quest_panel.add_theme_stylebox_override("panel", _panel_style(0.82, 14))
	quest_panel.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	quest_panel.offset_left = -400
	quest_panel.offset_right = -12
	quest_panel.offset_top = 74
	quest_panel.offset_bottom = 74 + 520
	quest_panel.visible = false
	root.add_child(quest_panel)
	var box := VBoxContainer.new()
	quest_panel.add_child(box)
	quest_title = Label.new()
	quest_title.add_theme_font_size_override("font_size", 19)
	quest_title.add_theme_color_override("font_color", ACCENT)
	box.add_child(quest_title)
	var sub := Label.new()
	sub.text = "Try each one to earn XP. F7 hides this."
	sub.add_theme_font_size_override("font_size", 13)
	sub.add_theme_color_override("font_color", Color(0.7, 0.8, 0.88))
	box.add_child(sub)
	var scroll := ScrollContainer.new()
	scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	box.add_child(scroll)
	quest_list = VBoxContainer.new()
	quest_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	quest_list.add_theme_constant_override("separation", 6)
	scroll.add_child(quest_list)


## quests: [[title, hint, done, xp], ...] from core/quests.py
func _update_quests(quests: Array) -> void:
	var sig := JSON.stringify(quests)
	if sig == quest_sig:
		return
	quest_sig = sig
	for c in quest_list.get_children():
		c.queue_free()
	var done := 0
	var next_shown := false
	for q in quests:
		if q[2]:
			done += 1
	# Unfinished quests first (the next one highlighted), finished ones at the bottom.
	var ordered: Array = quests.filter(func(q): return not q[2]) + quests.filter(func(q): return q[2])
	for q in ordered:
		var row := VBoxContainer.new()
		row.add_theme_constant_override("separation", 0)
		var t := Label.new()
		t.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		t.add_theme_font_size_override("font_size", 16)
		if q[2]:
			t.text = "✓  %s" % q[0]
			t.add_theme_color_override("font_color", Color(0.5, 0.85, 0.55))
		else:
			t.text = "%s  %s   +%d XP" % ["▶" if not next_shown else "○", q[0], int(q[3])]
			t.add_theme_color_override("font_color", Color(1, 0.92, 0.6) if not next_shown else Color(0.92, 0.96, 1.0))
		row.add_child(t)
		if not q[2]:
			var h := Label.new()
			h.text = "     " + str(q[1])
			h.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			h.add_theme_font_size_override("font_size", 14)
			h.add_theme_color_override("font_color", Color(0.68, 0.78, 0.86))
			row.add_child(h)
			next_shown = true
		quest_list.add_child(row)
	quest_title.text = "Quest log   %d / %d" % [done, quests.size()]
	# New players see the log until they've done a few quests.
	if not quest_auto_opened:
		quest_auto_opened = true
		quest_panel.visible = done < 3
