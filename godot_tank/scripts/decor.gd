## The unlockable decorations: rock, moss ball, castle, driftwood. All built from code.
class_name Decor
extends RefCounted


func _mat(path: String) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load(path)
	return m


func rock(base: Vector3) -> Node3D:
	var root := Node3D.new()
	root.position = base
	var shapes := [[Vector3(0, 0.12, 0), Vector3(0.75, 0.48, 0.55), 1.0],
		[Vector3(0.55, 0.02, 0.25), Vector3(0.35, 0.25, 0.3), 2.0],
		[Vector3(-0.45, 0.0, 0.3), Vector3(0.25, 0.16, 0.22), 3.0]]
	for s in shapes:
		var mi := MeshInstance3D.new()
		var sm := SphereMesh.new()
		sm.radial_segments = 48
		sm.rings = 24
		mi.mesh = sm
		mi.position = s[0]
		mi.scale = s[1]
		mi.rotation = Vector3(0, s[2] * 1.3, 0.1 * s[2])
		var m := _mat("res://shaders/rock.gdshader")
		m.set_shader_parameter("seed", s[2])
		mi.material_override = m
		root.add_child(mi)
	return root


func moss_ball(base: Vector3) -> Node3D:
	var mi := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = 0.24
	sm.height = 0.44
	sm.radial_segments = 48
	sm.rings = 24
	mi.mesh = sm
	mi.material_override = _mat("res://shaders/moss.gdshader")
	mi.position = base
	return mi


func castle(base: Vector3) -> Node3D:
	var root := Node3D.new()
	root.position = base
	var stone := _mat("res://shaders/stone.gdshader")
	var dark := StandardMaterial3D.new()
	dark.albedo_color = Color(0.02, 0.02, 0.025)
	dark.roughness = 1.0
	var add := func(mesh: Mesh, pos: Vector3, mat: Material) -> void:
		var mi := MeshInstance3D.new()
		mi.mesh = mesh
		mi.position = pos
		mi.material_override = mat
		root.add_child(mi)
	var keep := BoxMesh.new()
	keep.size = Vector3(1.0, 1.1, 0.7)
	add.call(keep, Vector3(0, 0.55, 0), stone)
	for tx in [-0.6, 0.6]:
		var tower := CylinderMesh.new()
		tower.top_radius = 0.24
		tower.bottom_radius = 0.27
		tower.height = 1.65
		tower.radial_segments = 24
		add.call(tower, Vector3(tx, 0.82, 0.05), stone)
		for i in 8:
			var a := TAU * i / 8.0
			var c := BoxMesh.new()
			c.size = Vector3(0.09, 0.12, 0.09)
			add.call(c, Vector3(tx + cos(a) * 0.22, 1.71, 0.05 + sin(a) * 0.22), stone)
		var window := BoxMesh.new()
		window.size = Vector3(0.07, 0.16, 0.05)
		add.call(window, Vector3(tx, 1.2, 0.3), dark)
	for i in 5:
		var c2 := BoxMesh.new()
		c2.size = Vector3(0.12, 0.12, 0.12)
		add.call(c2, Vector3(-0.4 + i * 0.2, 1.16, 0.29), stone)
	var door := CylinderMesh.new()
	door.top_radius = 0.17
	door.bottom_radius = 0.17
	door.height = 0.06
	add.call(door, Vector3(0, 0.3, 0.34), dark)
	root.get_child(root.get_child_count() - 1).rotation_degrees = Vector3(90, 0, 0)
	var door_low := BoxMesh.new()
	door_low.size = Vector3(0.34, 0.3, 0.06)
	add.call(door_low, Vector3(0, 0.15, 0.34), dark)
	return root


func driftwood(base: Vector3) -> Node3D:
	var root := Node3D.new()
	root.position = base
	var bark := _mat("res://shaders/wood.gdshader")
	# [start, end, radius at start, radius at end]
	var branches := [
		[Vector3(-1.1, 0.05, 0.1), Vector3(0.9, 0.35, -0.2), 0.14, 0.09],
		[Vector3(0.3, 0.22, -0.1), Vector3(0.9, 1.5, -0.3), 0.08, 0.025],
		[Vector3(-0.4, 0.12, 0.05), Vector3(-0.9, 1.1, 0.2), 0.07, 0.02],
		[Vector3(0.85, 0.34, -0.2), Vector3(1.35, 0.9, 0.1), 0.06, 0.02],
		[Vector3(-0.2, 0.7, 0.12), Vector3(-0.35, 1.35, -0.1), 0.035, 0.012],
	]
	for b in branches:
		var a: Vector3 = b[0]
		var e: Vector3 = b[1]
		var cyl := CylinderMesh.new()
		cyl.bottom_radius = b[2]
		cyl.top_radius = b[3]
		cyl.height = a.distance_to(e)
		cyl.radial_segments = 16
		cyl.rings = 8
		var mi := MeshInstance3D.new()
		mi.mesh = cyl
		mi.material_override = bark
		var up := (e - a).normalized()
		var side := up.cross(Vector3.FORWARD).normalized()
		if side.length() < 0.1:
			side = Vector3.RIGHT
		mi.transform = Transform3D(Basis(side, up, side.cross(up)).orthonormalized(), (a + e) / 2.0)
		root.add_child(mi)
	return root
