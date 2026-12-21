## Procedural aquarium plants (no model files): tall grass and an Amazon sword plant.
class_name Plants
extends RefCounted

var _mat: ShaderMaterial


func _material() -> ShaderMaterial:
	if _mat == null:
		_mat = ShaderMaterial.new()
		_mat.shader = load("res://shaders/plant.gdshader")
	return _mat


## Vallisneria: a clump of long ribbon leaves that sway in the current.
func vallisneria(base: Vector3, seed_: int, height: float, blades: int) -> MeshInstance3D:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var v := 0
	for b in blades:
		var segs := 16
		var h := height * rng.randf_range(0.6, 1.0)
		var w := rng.randf_range(0.022, 0.04)
		var lean := Vector3(rng.randf_range(-0.5, 0.5), 0, rng.randf_range(-0.3, 0.3))
		var root := Vector3(rng.randf_range(-0.12, 0.12), 0, rng.randf_range(-0.12, 0.12))
		var twist := rng.randf_range(0.0, TAU)
		var ph := rng.randf() * 10.0
		var shade := rng.randf_range(0.0, 1.0)
		for i in segs + 1:
			var s := float(i) / segs
			var c := root + Vector3(0, s * h, 0) + lean * s * s * h * 0.35
			var a := twist + s * 2.5
			var side := Vector3(cos(a), 0, sin(a)) * w * (1.0 - 0.3 * s)
			for k in 2:
				st.set_uv(Vector2(float(k), s))
				st.set_uv2(Vector2(ph, shade))
				st.add_vertex(c + side * (1.0 if k == 0 else -1.0))
		for i in segs:
			var a2 := v + i * 2
			st.add_index(a2)
			st.add_index(a2 + 2)
			st.add_index(a2 + 1)
			st.add_index(a2 + 1)
			st.add_index(a2 + 2)
			st.add_index(a2 + 3)
		v += (segs + 1) * 2
	st.generate_normals()
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	mi.material_override = _material()
	mi.position = base
	return mi


## Amazon sword: a rosette of broad leaves with a midrib, arching outwards.
func sword_plant(base: Vector3, seed_: int) -> MeshInstance3D:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var v := 0
	var leaves := 14
	for l in leaves:
		var yaw := TAU * float(l) / leaves + rng.randf_range(-0.2, 0.2)
		var length := rng.randf_range(1.1, 1.8)
		var lift := rng.randf_range(0.9, 1.35)     # how upright
		var width := rng.randf_range(0.13, 0.19)
		var ph := rng.randf() * 10.0
		var shade := rng.randf_range(0.3, 1.0)
		var segs := 18
		var dir := Vector3(cos(yaw), 0, sin(yaw))
		var right := Vector3(-dir.z, 0, dir.x)
		var pos := Vector3.ZERO
		for i in segs + 1:
			var s := float(i) / segs
			# Stem first, then the blade; the leaf arches over as it grows.
			var pitch := lift * (1.0 - s * 0.9)
			var step := (dir * cos(pitch) + Vector3.UP * sin(pitch)) * length / segs
			var blade := smoothstep(0.18, 0.3, s)
			var ww := width * blade * sin(PI * clampf((s - 0.18) / 0.82, 0.0, 1.0)) + 0.012
			for k in 3:
				var off := float(k - 1)
				var fold := Vector3.UP * (0.025 * blade if k == 1 else 0.0)
				st.set_uv(Vector2(float(k) * 0.5, s))
				st.set_uv2(Vector2(ph, shade))
				st.add_vertex(pos + right * ww * off + fold)
			pos += step
		for i in segs:
			for k in 2:
				var a := v + i * 3 + k
				st.add_index(a)
				st.add_index(a + 3)
				st.add_index(a + 1)
				st.add_index(a + 1)
				st.add_index(a + 3)
				st.add_index(a + 4)
		v += (segs + 1) * 3
	st.generate_normals()
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	var m := _material().duplicate() as ShaderMaterial
	m.set_shader_parameter("broad_leaf", true)
	mi.material_override = m
	mi.position = base
	return mi


## Dwarf hairgrass: a tuft of very fine, short blades.
func hairgrass(base: Vector3, seed_: int) -> MeshInstance3D:
	var mi := vallisneria(base, seed_, 0.42, 34)
	mi.scale = Vector3(0.35, 1.0, 0.35)
	var m := _material().duplicate() as ShaderMaterial
	m.set_shader_parameter("tip_green", Color(0.45, 0.72, 0.2))
	mi.material_override = m
	return mi
