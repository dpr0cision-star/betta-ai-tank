## Finley: a blue halfmoon betta built from code (no model files to lose).
##
## Units: 1 unit = one "fish unit". The head points to +X, up is +Y, and the body is
## centred near the origin. The node is scaled down by the tank (see main.gd).
## Change the shape with the profile functions below and the colours in
## shaders/fish_body.gdshader and shaders/fish_fin.gdshader.
class_name BettaFish
extends Node3D

const BODY_TAIL_X := -23.0      # caudal peduncle (where the tail fan attaches)
const BODY_NOSE_X := 31.0       # tip of the snout
const FAN_CENTER := Vector2(5.0, 0.0)

var body_mat: ShaderMaterial
var fin_mat: ShaderMaterial
var eye_mat: ShaderMaterial


func _ready() -> void:
	body_mat = ShaderMaterial.new()
	body_mat.shader = load("res://shaders/fish_body.gdshader")
	fin_mat = ShaderMaterial.new()
	fin_mat.shader = load("res://shaders/fish_fin.gdshader")
	eye_mat = ShaderMaterial.new()
	eye_mat.shader = load("res://shaders/fish_eye.gdshader")
	_add_mesh(_build_body(), body_mat)
	_add_mesh(_build_fan(), fin_mat)
	_add_mesh(_build_ventrals(), fin_mat)
	_add_mesh(_build_pectorals(), fin_mat)
	_add_eyes()


## Animation inputs from the simulation: phase = accumulated swim phase, mouth = 0..1.
func set_swim(phase: float, mouth_open: float = 0.0) -> void:
	for m in [body_mat, fin_mat, eye_mat]:
		m.set_shader_parameter("phase", phase)
	body_mat.set_shader_parameter("mouth_open", mouth_open)


func _add_mesh(mesh: Mesh, mat: Material) -> void:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = mat
	add_child(mi)


# ---------------------------------------------------------------------------
# Body profile
# ---------------------------------------------------------------------------
## Half height of the body at x (0 outside the body).
static func half_height(x: float) -> float:
	var u := clampf((x - BODY_TAIL_X) / (BODY_NOSE_X - BODY_TAIL_X), 0.0, 1.0)
	if u < 0.52:
		# Narrow peduncle that pinches to a soft point inside the tail fan.
		return lerpf(3.0, 10.0, smoothstep(0.06, 0.52, u)) * lerpf(0.35, 1.0, smoothstep(0.0, 0.07, u))
	var k := (u - 0.52) / 0.48
	return 10.0 * pow(maxf(0.0, 1.0 - k * k), 0.62)


## Vertical centre of the body at x (the head sits a little low, the back arches).
static func centre_y(x: float) -> float:
	var u := clampf((x - BODY_TAIL_X) / (BODY_NOSE_X - BODY_TAIL_X), 0.0, 1.0)
	return 0.6 * sin(u * PI) - 1.2 * smoothstep(0.75, 1.0, u)


## Half width (thickness) of the body at x.
static func half_width(x: float) -> float:
	var u := clampf((x - BODY_TAIL_X) / (BODY_NOSE_X - BODY_TAIL_X), 0.0, 1.0)
	return half_height(x) * lerpf(0.42, 0.66, smoothstep(0.0, 0.5, u))


func _build_body() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rings := 72
	var seg := 40
	for i in rings + 1:
		var u := float(i) / rings
		# Denser rings near the nose so the snout is round.
		var x := lerpf(BODY_TAIL_X, BODY_NOSE_X, 1.0 - pow(1.0 - u, 1.4))
		var h := maxf(half_height(x), 0.05)
		var w := maxf(half_width(x), 0.05)
		var cy := centre_y(x)
		for j in seg + 1:
			var a := TAU * float(j) / seg
			var ca := cos(a)
			var sa := sin(a)
			# Slightly boxy cross-section (superellipse), flatter belly.
			var e := 2.0 / 2.4
			var yy := signf(ca) * pow(absf(ca), e) * h * (0.92 if ca < 0.0 else 1.0)
			var zz := signf(sa) * pow(absf(sa), e) * w
			st.set_uv(Vector2(u, float(j) / seg))
			st.add_vertex(Vector3(x, cy + yy, zz))
	for i in rings:
		for j in seg:
			var a := i * (seg + 1) + j
			var b := a + seg + 1
			st.add_index(a)
			st.add_index(b)
			st.add_index(a + 1)
			st.add_index(a + 1)
			st.add_index(b)
			st.add_index(b + 1)
	# Cap the peduncle (it hides inside the tail fan).
	var base := (rings + 1) * (seg + 1)
	st.set_uv(Vector2(0, 0))
	st.add_vertex(Vector3(BODY_TAIL_X - 0.3, centre_y(BODY_TAIL_X), 0))
	for j in seg:
		st.add_index(base)
		st.add_index(j)
		st.add_index(j + 1)
	st.generate_normals()
	return st.commit()


## Distance from the fan centre to the body's outline along angle phi (radians).
func _body_radius(phi: float) -> float:
	var d := Vector2(cos(phi), sin(phi))
	var r := 0.0
	while r < 40.0:
		var p := FAN_CENTER + d * r
		if p.x < BODY_TAIL_X or absf(p.y - centre_y(p.x)) > half_height(p.x):
			return r
		r += 0.25
	return r


# ---------------------------------------------------------------------------
# The halfmoon fan: dorsal + caudal + anal fins as one veil
# ---------------------------------------------------------------------------
func _fan_radius(deg: float, noise: FastNoiseLite) -> float:
	var r := 36.0 + 14.0 * exp(-pow((deg - 182.0) / 48.0, 2.0)) + 5.0 * smoothstep(200.0, 250.0, deg)
	r += 1.4 * sin(deg_to_rad(deg) * 23.0) + 1.5 * noise.get_noise_1d(deg * 3.0)
	# Tattered lower edge, like a real veil that has been flowing for a while.
	if deg > 212.0 and deg < 286.0:
		var rag := noise.get_noise_1d(deg * 14.0 + 300.0)
		r += maxf(0.0, rag) * 12.0
	return r


func _build_fan() -> ArrayMesh:
	var noise := FastNoiseLite.new()
	noise.seed = 7
	noise.frequency = 0.05
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var spokes := 260
	var rings := 36
	var a0 := 88.0
	var a1 := 286.0
	for i in spokes + 1:
		var deg := lerpf(a0, a1, float(i) / spokes)
		var phi := deg_to_rad(deg)
		var r_in := maxf(_body_radius(phi) - 1.2, 1.0)
		var r_out := _fan_radius(deg, noise)
		# Leading edges of the dorsal and anal fins slope instead of being cut straight.
		var lead := minf(smoothstep(a0, a0 + 34.0, deg), 1.0 - smoothstep(a1 - 26.0, a1, deg))
		r_out = lerpf(r_in + 2.0, r_out, 0.25 + 0.75 * lead)
		# Blue at the base of the dorsal and anal fins, mostly red on the tail.
		var side := 1.0 - smoothstep(150.0, 165.0, deg) + smoothstep(200.0, 215.0, deg)
		var edge_fade := smoothstep(a0, a0 + 5.0, deg) * (1.0 - smoothstep(a1 - 5.0, a1, deg))
		for j in rings + 1:
			var t := float(j) / rings
			var r := lerpf(r_in, r_out, t)
			var p := FAN_CENTER + Vector2(cos(phi), sin(phi)) * r
			# Soft folds in the veil that grow towards the edge.
			var z := (3.4 * pow(t, 1.3) * sin(phi * 9.0 + 0.7) + 2.2 * t * t * sin(phi * 4.0 + 1.9) + 0.6 * t * sin(phi * 23.0)) * edge_fade
			st.set_color(Color(side, 0.0, 0.0, 1.0))
			st.set_uv(Vector2(phi, t))
			st.set_uv2(Vector2(r, 0.0))
			st.add_vertex(Vector3(p.x, p.y, z))
	for i in spokes:
		for j in rings:
			var a := i * (rings + 1) + j
			var b := a + rings + 1
			st.add_index(a)
			st.add_index(b)
			st.add_index(a + 1)
			st.add_index(a + 1)
			st.add_index(b)
			st.add_index(b + 1)
	st.generate_normals()
	return st.commit()


## Two long red streamers under the gills (pelvic fins).
func _build_ventrals() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var n := 28
	var verts := 0
	for side in [-1.0, 1.0]:
		var start := verts
		for i in n + 1:
			var s := float(i) / n
			var c := Vector3(15.0 - 12.0 * s - 3.0 * s * s, -6.5 - 26.0 * s, side * (3.2 + 1.5 * s))
			var w := lerpf(1.8, 0.35, s)
			for k in 2:
				var off := Vector3(w * (1.0 if k == 0 else -1.0), w * 0.35 * (1.0 if k == 0 else -1.0), 0)
				st.set_color(Color(1.0, 1.0, 0.0, 1.0))
				st.set_uv(Vector2(float(k) * 0.05 + 3.0, s))
				st.set_uv2(Vector2(10.0 + 30.0 * s, 0.0))
				st.add_vertex(c + off)
				verts += 1
		for i in n:
			var a := start + i * 2
			st.add_index(a)
			st.add_index(a + 2)
			st.add_index(a + 1)
			st.add_index(a + 1)
			st.add_index(a + 2)
			st.add_index(a + 3)
	st.generate_normals()
	return st.commit()


## Small clear pectoral fins that fan behind the gills.
func _build_pectorals() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var spokes := 16
	var rings := 6
	var verts := 0
	for side in [-1.0, 1.0]:
		var start := verts
		var root := Vector3(15.0, -3.5, side * (half_width(15.0) - 0.4))
		for i in spokes + 1:
			var a := deg_to_rad(lerpf(150.0, 250.0, float(i) / spokes))
			var len := 7.0 + 1.5 * sin(float(i) * 0.9)
			for j in rings + 1:
				var t := float(j) / rings
				var p := root + Vector3(cos(a) * len * t, sin(a) * len * t * 0.8, side * 2.2 * t)
				st.set_color(Color(0.0, 0.0, 1.0, 1.0))
				st.set_uv(Vector2(a, t))
				st.set_uv2(Vector2(len * t, 0.0))
				st.add_vertex(p)
				verts += 1
		for i in spokes:
			for j in rings:
				var a2 := start + i * (rings + 1) + j
				var b := a2 + rings + 1
				st.add_index(a2)
				st.add_index(b)
				st.add_index(a2 + 1)
				st.add_index(a2 + 1)
				st.add_index(b)
				st.add_index(b + 1)
	st.generate_normals()
	return st.commit()


func _add_eyes() -> void:
	var sphere := SphereMesh.new()
	sphere.radius = 2.8
	sphere.height = 5.6
	sphere.radial_segments = 24
	sphere.rings = 12
	for side in [-1.0, 1.0]:
		var mi := MeshInstance3D.new()
		mi.mesh = sphere
		mi.material_override = eye_mat
		mi.position = Vector3(23.5, centre_y(23.5) + 2.4, side * (half_width(23.5) - 1.3))
		# Point the sphere's +Z (the pupil, see fish_eye.gdshader) outwards.
		if side < 0.0:
			mi.rotation_degrees = Vector3(0, 180, 0)
		add_child(mi)
