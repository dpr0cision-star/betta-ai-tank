## The aquarium: camera, underwater lighting, gravel, plants, decor, bubbles and food.
##
## Coordinates: the Python simulation works on a 960x540 "canvas" (pixels, y down).
## Here 1 world unit = 100 canvas pixels, so canvas (px, py) is world (px/100, (540-py)/100)
## on the z = 0 plane, which the camera frames exactly. Bigger z is closer to the glass.
class_name Tank
extends Node3D

const W := 9.6
const H := 5.4
const FLOOR_Y := 0.8          # canvas y 460
const SURFACE_Y := 4.8        # canvas y 60
const BACK_Z := -2.7
const FRONT_Z := 0.6
const FISH_UNIT := 0.015      # one fish-model unit in world units (1.5 canvas px)
const MAX_BUBBLES := 256
const MAX_PELLETS := 64

## Where each unlockable decoration sits (x in canvas px, same as main.py DECOR_X).
const DECOR_X := {"plant": 110, "rock": 840, "moss_ball": 470, "castle": 300, "driftwood": 650}

var camera: Camera3D
var env: Environment
var fish: BettaFish
var bubbles_mm: MultiMesh
var pellets_mm: MultiMesh
var murk: GPUParticles3D
var sponge: MeshInstance3D
var decor := {}
var caustic_lights: Array[SpotLight3D] = []
var time := 0.0
var water_mat: ShaderMaterial

var clean_fog := Color(0.42, 0.62, 0.66)
var dirty_fog := Color(0.30, 0.38, 0.14)


func _ready() -> void:
	_make_camera_and_environment()
	_make_lights()
	_make_backdrop()
	_make_gravel()
	_make_water_surface()
	_make_glass()
	_make_background_plants()
	_make_decor()
	_make_dynamic()
	fish = BettaFish.new()
	add_child(fish)


# ---------------------------------------------------------------------------
# Per-frame state from the simulation
# ---------------------------------------------------------------------------
static func canvas_to_world(px: float, py: float, z: float = 0.0) -> Vector3:
	return Vector3(px / 100.0, (540.0 - py) / 100.0, z)


func set_fish(px: float, py: float, facing: float, vx: float, vy: float, scale_: float, phase: float) -> void:
	var yaw := acos(clampf(facing, -1.0, 1.0))
	var tilt := clampf(-vy * 0.15, -18.0, 18.0) * cos(yaw)
	var b := Basis(Vector3.UP, -yaw) * Basis(Vector3.BACK, deg_to_rad(tilt))
	fish.transform = Transform3D(b.scaled(Vector3.ONE * FISH_UNIT * scale_), canvas_to_world(px, py))
	fish.set_swim(phase)


func set_bubbles(list: Array) -> void:
	var n := mini(list.size(), MAX_BUBBLES)
	for i in n:
		var b: Array = list[i]
		var r := maxf(0.02, float(b[2]) * 0.016)
		var z := float(b[3]) / 100.0 if b.size() > 3 else 0.0
		bubbles_mm.set_instance_transform(i, Transform3D(Basis.from_scale(Vector3.ONE * r), canvas_to_world(b[0], b[1], z)))
	bubbles_mm.visible_instance_count = n


func set_pellets(list: Array) -> void:
	var n := mini(list.size(), MAX_PELLETS)
	for i in n:
		var p: Array = list[i]
		var spin := Basis(Vector3(0.3, 1, 0.2).normalized(), float(i) * 1.7 + time * 0.5)
		pellets_mm.set_instance_transform(i, Transform3D(spin.scaled(Vector3(0.05, 0.04, 0.05)), canvas_to_world(p[0], p[1])))
	pellets_mm.visible_instance_count = n


## dirt: 0 clean .. 1 filthy. Greener, murkier water and floating gunk.
func set_dirt(dirt: float) -> void:
	var c := clean_fog.lerp(dirty_fog, clampf(dirt * 1.1, 0.0, 1.0))
	env.volumetric_fog_albedo = c.lightened(0.35)
	env.volumetric_fog_density = lerpf(0.012, 0.07, dirt)
	env.fog_light_color = c
	env.fog_density = lerpf(0.012, 0.08, dirt)
	murk.amount_ratio = clampf((dirt - 0.15) / 0.85, 0.0, 1.0)
	water_mat.set_shader_parameter("tint", c)


func set_unlocked(names: Array) -> void:
	for k in decor:
		decor[k].visible = names.has(k)


## clean_anim: -1 = not cleaning, 0..1 = sponge sweeping across the glass.
func set_cleaning(clean_anim: float) -> void:
	sponge.visible = clean_anim >= 0.0
	if sponge.visible:
		var x := lerpf(-0.6, W + 0.6, clean_anim)
		var y := 2.6 + sin(clean_anim * TAU * 2.0) * 1.3
		sponge.position = Vector3(x, y, FRONT_Z - 0.05)


func _process(delta: float) -> void:
	time += delta
	# Slowly swaying caustic projectors make the light ripple over the gravel.
	for i in caustic_lights.size():
		var l := caustic_lights[i]
		var s := 1.0 if i == 0 else -1.0
		l.rotation = Vector3(deg_to_rad(-90.0) + sin(time * 0.21 + i) * 0.025, s * time * 0.035, cos(time * 0.17 + i * 2.0) * 0.025)


# ---------------------------------------------------------------------------
# Camera, environment, lights
# ---------------------------------------------------------------------------
func _make_camera_and_environment() -> void:
	camera = Camera3D.new()
	camera.fov = 40.0
	camera.position = Vector3(W / 2.0, H / 2.0, (H / 2.0) / tan(deg_to_rad(20.0)))
	camera.near = 0.1
	camera.far = 60.0
	var attrs := CameraAttributesPractical.new()
	attrs.dof_blur_far_enabled = true
	attrs.dof_blur_far_distance = 9.6
	attrs.dof_blur_far_transition = 2.5
	attrs.dof_blur_amount = 0.06
	camera.attributes = attrs
	add_child(camera)

	env = Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.5, 0.65, 0.7)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.6, 0.75, 0.8)
	env.ambient_light_energy = 0.4
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 0.85
	env.ssao_enabled = true
	env.ssao_radius = 0.6
	env.ssao_intensity = 1.6
	env.glow_enabled = true
	env.glow_intensity = 0.5
	env.glow_bloom = 0.04
	env.glow_hdr_threshold = 1.1
	env.fog_enabled = true
	env.fog_light_color = clean_fog
	env.fog_density = 0.012
	env.fog_sky_affect = 0.0
	env.volumetric_fog_enabled = true
	env.volumetric_fog_density = 0.012
	env.volumetric_fog_albedo = clean_fog.lightened(0.35)
	env.volumetric_fog_anisotropy = 0.55
	env.volumetric_fog_length = 24.0
	env.adjustment_enabled = true
	env.adjustment_saturation = 1.12
	env.adjustment_contrast = 1.12
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)


func _caustic_texture(seed_: int) -> NoiseTexture2D:
	var n := FastNoiseLite.new()
	n.noise_type = FastNoiseLite.TYPE_CELLULAR
	n.cellular_return_type = FastNoiseLite.RETURN_DISTANCE2_SUB
	n.cellular_distance_function = FastNoiseLite.DISTANCE_EUCLIDEAN
	n.frequency = 0.035
	n.seed = seed_
	n.fractal_type = FastNoiseLite.FRACTAL_NONE
	n.domain_warp_enabled = true
	n.domain_warp_amplitude = 12.0
	var g := Gradient.new()
	g.offsets = PackedFloat32Array([0.0, 0.06, 0.2, 1.0])
	g.colors = PackedColorArray([Color(1, 1, 1), Color(0.75, 0.85, 0.9), Color(0.28, 0.32, 0.36), Color(0.22, 0.25, 0.3)])
	var tex := NoiseTexture2D.new()
	tex.width = 512
	tex.height = 512
	tex.seamless = true
	tex.noise = n
	tex.color_ramp = g
	return tex


func _make_lights() -> void:
	# The sun above the tank: soft shadows, and it lights the water haze.
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-72, -12, 0)
	sun.light_energy = 1.4
	sun.light_color = Color(1.0, 0.98, 0.94)
	sun.shadow_enabled = true
	sun.light_volumetric_fog_energy = 1.2
	sun.directional_shadow_max_distance = 25.0
	add_child(sun)
	# Two big spotlights through rippled "caustic" patterns: light rays + dancing caustics.
	for i in 2:
		var l := SpotLight3D.new()
		l.position = Vector3(W * (0.3 + 0.4 * i), 9.5, -1.0)
		l.rotation_degrees = Vector3(-90, 0, 0)
		l.spot_range = 14.0
		l.spot_angle = 34.0
		l.spot_attenuation = 0.4
		l.light_energy = 5.0
		l.light_color = Color(0.85, 0.97, 1.0)
		l.light_projector = _caustic_texture(11 + i * 7)
		l.shadow_enabled = true
		l.light_volumetric_fog_energy = 4.0
		add_child(l)
		caustic_lights.append(l)
	# Soft front fill so Finley's colours read from the viewer's side.
	var fill := OmniLight3D.new()
	fill.position = Vector3(W / 2.0, 3.4, 4.0)
	fill.omni_range = 9.0
	fill.light_energy = 0.7
	fill.light_color = Color(0.7, 0.85, 1.0)
	add_child(fill)


# ---------------------------------------------------------------------------
# Static scenery
# ---------------------------------------------------------------------------
func _mat(shader_path: String) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load(shader_path)
	return m


func floor_height(x: float, z: float) -> float:
	return Scape.height(x, z)


func _make_backdrop() -> void:
	var back := MeshInstance3D.new()
	var q := QuadMesh.new()
	q.size = Vector2(W + 8.0, H + 4.0)
	back.mesh = q
	back.position = Vector3(W / 2.0, H / 2.0, BACK_Z - 0.05)
	back.material_override = _mat("res://shaders/backdrop.gdshader")
	add_child(back)


func _make_gravel() -> void:
	var sc := Scape.new()
	add_child(sc.floor_mesh())
	add_child(sc.substrate_front())
	add_child(sc.carpet(3))
	add_child(sc.pebbles(4))


func _make_water_surface() -> void:
	var surf := MeshInstance3D.new()
	var pm := PlaneMesh.new()
	pm.size = Vector2(W + 6.0, FRONT_Z - BACK_Z + 2.0)
	pm.subdivide_width = 64
	pm.subdivide_depth = 24
	surf.mesh = pm
	surf.position = Vector3(W / 2.0, SURFACE_Y, (FRONT_Z + BACK_Z) / 2.0)
	water_mat = _mat("res://shaders/water_surface.gdshader")
	surf.material_override = water_mat
	surf.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(surf)


func _make_glass() -> void:
	var mat := _mat("res://shaders/glass.gdshader")
	for x in [0.0, W]:
		var g := MeshInstance3D.new()
		var b := BoxMesh.new()
		b.size = Vector3(0.06, H + 1.0, FRONT_Z - BACK_Z)
		g.mesh = b
		g.position = Vector3(x, H / 2.0 - 0.2, (FRONT_Z + BACK_Z) / 2.0)
		g.material_override = mat
		g.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(g)
	# Black trim along the top of the tank.
	var trim := MeshInstance3D.new()
	var tb := BoxMesh.new()
	tb.size = Vector3(W + 1.0, 0.18, 0.1)
	trim.mesh = tb
	trim.position = Vector3(W / 2.0, SURFACE_Y + 0.62, FRONT_Z)
	var tm := StandardMaterial3D.new()
	tm.albedo_color = Color(0.03, 0.03, 0.035)
	tm.roughness = 0.35
	trim.material_override = tm
	add_child(trim)


func _make_background_plants() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 5
	var plants := Plants.new()
	var sc := Scape.new()
	# Tall grass along the back glass, thickest behind the stone groups.
	for i in 26:
		var x := rng.randf_range(0.1, W - 0.1)
		if absf(x - Scape.PATH_X) < 0.7:
			continue
		var z := rng.randf_range(BACK_Z + 0.12, BACK_Z + 0.75)
		add_child(plants.vallisneria(Vector3(x, floor_height(x, z), z), rng.randi(), rng.randf_range(2.2, 3.8), 10))
	# The two main stone groups framing the sand path (always there).
	add_child(sc.stone_group(2.2, -1.35, -0.16, 1.25, 21))
	add_child(sc.stone_group(7.3, -1.55, 0.2, 1.05, 22))
	# Hairgrass tufts on the soil in front of the stones.
	for i in 70:
		var z := rng.randf_range(-1.1, 0.35)
		var side := -1.0 if i % 2 == 0 else 1.0
		var x := Scape.path_center(z) + side * rng.randf_range(1.2, 4.4)
		if Scape.sand_mask(x, z) > 0.1:
			continue
		add_child(plants.hairgrass(Vector3(x, floor_height(x, z), z), rng.randi()))


func _make_decor() -> void:
	var plants := Plants.new()
	var sc := Scape.new()
	var x := float(DECOR_X["plant"]) / 100.0
	decor["plant"] = plants.sword_plant(Vector3(x, floor_height(x, -0.9), -0.9), 3)
	x = float(DECOR_X["rock"]) / 100.0
	decor["rock"] = sc.stone_group(x + 0.2, -0.6, 0.12, 0.55, 23)
	var mx := Scape.path_center(0.15) + 0.25
	decor["moss_ball"] = sc.moss(Vector3(mx, floor_height(mx, 0.15) + 0.06, 0.15), Vector3(0.17, 0.15, 0.17))
	decor["castle"] = sc.bonsai_tree(Scape.path_center(-2.0), -2.0, 8)       # shown as a moss bonsai tree
	var dw := Decor.new()
	x = float(DECOR_X["driftwood"]) / 100.0
	decor["driftwood"] = dw.driftwood(Vector3(x, floor_height(x, -0.9), -0.9))
	for i in 4:
		decor["driftwood"].add_child(sc.moss(Vector3(-0.6 + i * 0.45, 0.3 + 0.06 * i, -0.05), Vector3(0.22, 0.09, 0.16)))
	for k in decor:
		add_child(decor[k])


func _make_dynamic() -> void:
	# Bubbles.
	var bs := SphereMesh.new()
	bs.radius = 1.0
	bs.height = 2.0
	bs.radial_segments = 16
	bs.rings = 8
	bs.material = _mat("res://shaders/bubble.gdshader")
	bubbles_mm = MultiMesh.new()
	bubbles_mm.transform_format = MultiMesh.TRANSFORM_3D
	bubbles_mm.mesh = bs
	bubbles_mm.instance_count = MAX_BUBBLES
	bubbles_mm.visible_instance_count = 0
	var bmi := MultiMeshInstance3D.new()
	bmi.multimesh = bubbles_mm
	bmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(bmi)
	# Food pellets.
	var ps := SphereMesh.new()
	ps.radius = 1.0
	ps.height = 2.0
	ps.radial_segments = 10
	ps.rings = 6
	var pm := StandardMaterial3D.new()
	pm.albedo_color = Color(0.45, 0.24, 0.10)
	pm.roughness = 0.75
	ps.material = pm
	pellets_mm = MultiMesh.new()
	pellets_mm.transform_format = MultiMesh.TRANSFORM_3D
	pellets_mm.mesh = ps
	pellets_mm.instance_count = MAX_PELLETS
	pellets_mm.visible_instance_count = 0
	var pmi := MultiMeshInstance3D.new()
	pmi.multimesh = pellets_mm
	add_child(pmi)
	# Floating gunk when the water is dirty.
	murk = GPUParticles3D.new()
	murk.amount = 600
	murk.lifetime = 12.0
	murk.preprocess = 12.0
	murk.visibility_aabb = AABB(Vector3(-1, -1, -4), Vector3(W + 2, H + 2, 6))
	murk.position = Vector3(W / 2.0, H / 2.0 - 0.2, -1.0)
	var pmat := ParticleProcessMaterial.new()
	pmat.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	pmat.emission_box_extents = Vector3(W / 2.0, 2.0, 1.6)
	pmat.gravity = Vector3(0, -0.01, 0)
	pmat.initial_velocity_min = 0.01
	pmat.initial_velocity_max = 0.05
	pmat.direction = Vector3(0, 1, 0)
	pmat.spread = 180.0
	pmat.turbulence_enabled = true
	pmat.turbulence_noise_strength = 0.4
	pmat.scale_min = 0.6
	pmat.scale_max = 1.6
	murk.process_material = pmat
	var dot := QuadMesh.new()
	dot.size = Vector2(0.025, 0.025)
	var dm := StandardMaterial3D.new()
	dm.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	dm.albedo_color = Color(0.30, 0.32, 0.12, 0.7)
	dm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	dm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	dot.material = dm
	murk.draw_pass_1 = dot
	murk.amount_ratio = 0.0
	add_child(murk)
	# Cleaning sponge.
	sponge = MeshInstance3D.new()
	var sb := BoxMesh.new()
	sb.size = Vector3(0.9, 0.55, 0.22)
	sponge.mesh = sb
	var sm := StandardMaterial3D.new()
	sm.albedo_color = Color(0.95, 0.78, 0.18)
	sm.roughness = 0.95
	sponge.material_override = sm
	sponge.visible = false
	add_child(sponge)
