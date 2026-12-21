## The aquascape, in the "nature aquarium" style of Takashi Amano / ADA:
## a sand path winding back between two mossy stone groups, a green carpet,
## hairgrass, tall grass at the back and (when unlocked) a moss bonsai tree.
## Everything is generated from code with fixed seeds, so it looks the same every run.
class_name Scape
extends RefCounted

const BACK_Z := -2.7
const FRONT_Z := 0.6

var W := 9.6                 # tank width (world units)
var FLOOR_Y := 0.8
var path_x := 4.7
var moss_mat: ShaderMaterial


func _init(width: float = 9.6, floor_y: float = 0.8) -> void:
	W = width
	FLOOR_Y = floor_y
	path_x = W * 0.49
	moss_mat = ShaderMaterial.new()
	moss_mat.shader = load("res://shaders/moss.gdshader")


## Ground height: rises towards the back and into two side banks, dips along the sand path.
func height(x: float, z: float) -> float:
	var back := clampf(-z / 2.7, 0.0, 1.0)
	var path := sand_mask(x, z)
	var bank := smoothstep(0.6, minf(2.6, W * 0.27), absf(x - path_center(z)))
	return FLOOR_Y - 0.06 + back * 0.32 + bank * back * 0.45 - path * 0.06 \
		+ 0.03 * sin(x * 2.1 + z * 1.3) * cos(z * 3.1)


func path_center(z: float) -> float:
	return path_x + sin(z * 1.4 + 0.5) * 0.35


## 1 on the sand path, 0 on the planted soil.
func sand_mask(x: float, z: float) -> float:
	var width := lerpf(1.05, 0.35, clampf(-z / 2.7, 0.0, 1.0))
	return 1.0 - smoothstep(width * 0.75, width, absf(x - path_center(z)))


func floor_mesh() -> MeshInstance3D:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var nx := 220
	var nz := 70
	var x0 := -2.0
	var x1 := W + 2.0
	for j in nz + 1:
		for i in nx + 1:
			var x := lerpf(x0, x1, float(i) / nx)
			var z := lerpf(BACK_Z, FRONT_Z + 0.02, float(j) / nz)
			st.set_color(Color(sand_mask(x, z), 0, 0))
			st.set_uv(Vector2(x, z))
			st.add_vertex(Vector3(x, height(x, z), z))
	for j in nz:
		for i in nx:
			var a := j * (nx + 1) + i
			var b := a + nx + 1
			st.add_index(a)
			st.add_index(a + 1)
			st.add_index(b)
			st.add_index(a + 1)
			st.add_index(b + 1)
			st.add_index(b)
	st.generate_normals()
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/substrate.gdshader")
	mi.material_override = m
	return mi


## The cut-away front of the substrate seen through the front glass.
func substrate_front() -> MeshInstance3D:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var n := 120
	for i in n + 1:
		var x := lerpf(-2.0, W + 2.0, float(i) / n)
		var top := height(x, FRONT_Z + 0.02)
		st.set_uv(Vector2(x, top))
		st.add_vertex(Vector3(x, top, FRONT_Z + 0.02))
		st.set_uv(Vector2(x, -0.5))
		st.add_vertex(Vector3(x, -0.5, FRONT_Z + 0.02))
	for i in n:
		var a := i * 2
		st.add_index(a)
		st.add_index(a + 2)
		st.add_index(a + 1)
		st.add_index(a + 1)
		st.add_index(a + 2)
		st.add_index(a + 3)
	st.generate_normals()
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/substrate.gdshader")
	m.set_shader_parameter("cutaway", true)
	mi.material_override = m
	return mi


## A dense carpet of tiny leaves on all the soil (not the sand).
func carpet(seed_: int, density: float = 1.0) -> MultiMeshInstance3D:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_
	var leaf := SphereMesh.new()
	leaf.radius = 1.0
	leaf.height = 2.0
	leaf.radial_segments = 6
	leaf.rings = 3
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/carpet.gdshader")
	leaf.material = m
	var items := []
	var tries := 0
	var want := int(26000.0 * density * (W + 3.2) / 12.8)
	while items.size() < want and tries < want * 3:
		tries += 1
		var x := rng.randf_range(-1.6, W + 1.6)
		var z := rng.randf_range(BACK_Z, FRONT_Z)
		var sand := sand_mask(x, z)
		if sand > rng.randf_range(0.0, 0.6):
			continue
		var s := rng.randf_range(0.022, 0.04)
		var basis := Basis(Vector3.UP, rng.randf() * TAU) * Basis(Vector3.RIGHT, rng.randf_range(-0.5, 0.5))
		basis = basis * Basis.from_scale(Vector3(s * 1.4, s * 0.45, s))
		var y := height(x, z) + s * 0.25 + rng.randf_range(0.0, 0.03)
		items.append([Transform3D(basis, Vector3(x, y, z)), Color(rng.randf(), 0.0, 0.0)])
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = leaf
	mm.instance_count = items.size()
	for i in items.size():
		mm.set_instance_transform(i, items[i][0])
		mm.set_instance_color(i, items[i][1])
	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mmi


## A few clean pebbles along the edges of the sand path.
func pebbles(seed_: int) -> MultiMeshInstance3D:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_
	var mesh := SphereMesh.new()
	mesh.radial_segments = 10
	mesh.rings = 6
	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.roughness = 0.6
	mesh.material = mat
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = mesh
	var n := int(700.0 * W / 9.6)
	mm.instance_count = n
	for i in n:
		var z := rng.randf_range(BACK_Z + 0.4, FRONT_Z)
		var side := -1.0 if rng.randf() < 0.5 else 1.0
		var w := lerpf(1.0, 0.35, clampf(-z / 2.7, 0.0, 1.0))
		var x := path_center(z) + side * w * rng.randf_range(0.55, 1.15)
		var s := rng.randf_range(0.02, 0.06)
		var basis := Basis.from_euler(Vector3(rng.randf() * TAU, rng.randf() * TAU, 0)) * Basis.from_scale(Vector3(s * 1.3, s * 0.7, s))
		mm.set_instance_transform(i, Transform3D(basis, Vector3(x, height(x, z) + s * 0.2, z)))
		var g := rng.randf_range(0.35, 0.75)
		mm.set_instance_color(i, Color(g, g * 0.97, g * 0.92))
	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	return mmi


## A jagged seiryu-style stone: a stretched sphere roughened in rock.gdshader.
func stone(pos: Vector3, size: Vector3, lean: float, seed_: float) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radial_segments = 64
	sm.rings = 32
	mi.mesh = sm
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/rock.gdshader")
	m.set_shader_parameter("seed", seed_)
	mi.material_override = m
	mi.transform = Transform3D(Basis(Vector3.BACK, lean) * Basis(Vector3.UP, seed_ * 2.1) * Basis.from_scale(size), pos)
	return mi


## A fuzzy cushion of moss.
func moss(pos: Vector3, size: Vector3) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radial_segments = 32
	sm.rings = 16
	mi.mesh = sm
	mi.material_override = moss_mat
	mi.scale = size
	mi.position = pos
	return mi


## A stone group: one tall main stone with smaller companions, moss at the feet.
func stone_group(x: float, z: float, lean: float, scale_: float, seed_: int) -> Node3D:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_
	var root := Node3D.new()
	var y := height(x, z)
	var specs := [[0.0, 0.0, 1.0, 1.0], [0.55, 0.35, 0.62, 0.7], [-0.5, 0.3, 0.5, 0.6], [0.25, 0.6, 0.35, 0.45], [-0.15, -0.45, 0.7, 0.8]]
	for s in specs:
		var px: float = x + s[0] * scale_
		var pz: float = z + s[1] * scale_
		var h: float = 1.9 * scale_ * s[2]
		root.add_child(stone(Vector3(px, height(px, pz) + h * 0.32, pz), Vector3(0.8 * scale_ * s[3], h, 0.6 * scale_ * s[3]),
			lean + rng.randf_range(-0.12, 0.12), rng.randf_range(0.0, 50.0)))
	for i in 9:
		var a := rng.randf() * TAU
		var r := rng.randf_range(0.35, 0.9) * scale_
		var mx := x + cos(a) * r
		var mz := z + sin(a) * r * 0.6
		var ms := rng.randf_range(0.12, 0.26) * scale_
		root.add_child(moss(Vector3(mx, height(mx, mz) + ms * 0.2, mz), Vector3(ms * 1.4, ms * 0.6, ms * 1.2)))
	return root


## A moss bonsai: driftwood trunks with flat, layered moss canopies (like ADA's tree scapes).
func bonsai_tree(x: float, z: float, seed_: int, tall: float = 1.0) -> Node3D:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_
	var root := Node3D.new()
	var bark := ShaderMaterial.new()
	bark.shader = load("res://shaders/wood.gdshader")
	var canopy := ShaderMaterial.new()
	canopy.shader = load("res://shaders/moss.gdshader")
	canopy.set_shader_parameter("light_moss", true)
	var y0 := height(x, z)
	for trunk in 2:
		var base := Vector3(x + (trunk - 0.5) * 0.5, y0 - 0.05, z + trunk * 0.25)
		var top := base + Vector3(rng.randf_range(-0.3, 0.3), (2.5 - trunk * 0.6) * tall, 0)
		root.add_child(_branch(base, top, 0.16 - trunk * 0.03, 0.05, bark))
		var tiers := int(round((6 - trunk) * tall))
		for t in tiers:
			var f := 0.25 + 0.75 * float(t) / (tiers - 1)
			var at := base.lerp(top, f)
			for side in [-1.0, 1.0]:
				if t == tiers - 1 and side > 0:
					continue
				var reach := (1.0 - f * 0.55) * rng.randf_range(0.5, 0.8)
				var tip := at + Vector3(side * reach, rng.randf_range(0.05, 0.25), rng.randf_range(-0.25, 0.25))
				root.add_child(_branch(at, tip, 0.035, 0.012, bark))
				var pad := (0.75 - f * 0.35) * rng.randf_range(0.8, 1.1)
				var mi := moss(tip + Vector3(0, 0.1, 0), Vector3(pad * 1.9, pad * 0.55, pad * 1.3))
				mi.material_override = canopy
				root.add_child(mi)
		var crown := moss(top + Vector3(0, 0.12, 0), Vector3(1.0, 0.42, 0.75))
		crown.material_override = canopy
		root.add_child(crown)
	# A mossy root plate on a flat stone.
	root.add_child(stone(Vector3(x, y0 + 0.05, z + 0.1), Vector3(1.3, 0.28, 0.7), 0.05, 7.0))
	root.add_child(moss(Vector3(x - 0.2, y0 + 0.2, z + 0.15), Vector3(0.6, 0.14, 0.38)))
	return root


func _branch(a: Vector3, b: Vector3, r0: float, r1: float, mat: Material) -> MeshInstance3D:
	var cyl := CylinderMesh.new()
	cyl.bottom_radius = r0
	cyl.top_radius = r1
	cyl.height = a.distance_to(b)
	cyl.radial_segments = 12
	cyl.rings = 6
	var mi := MeshInstance3D.new()
	mi.mesh = cyl
	mi.material_override = mat
	var up := (b - a).normalized()
	var side := up.cross(Vector3.FORWARD)
	if side.length() < 0.1:
		side = up.cross(Vector3.RIGHT)
	side = side.normalized()
	mi.transform = Transform3D(Basis(side, up, side.cross(up)).orthonormalized(), (a + b) / 2.0)
	return mi
