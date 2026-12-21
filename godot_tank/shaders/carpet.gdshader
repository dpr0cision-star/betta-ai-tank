// Carpeting plants (like Monte Carlo / Glossostigma): thousands of tiny bright leaves.
shader_type spatial;
render_mode cull_disabled;

varying float rnd;

void vertex() {
	rnd = COLOR.r;
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	VERTEX.x += sin(TIME * 1.3 + wp.x * 4.0 + wp.z * 3.0) * 0.06;
}

void fragment() {
	vec3 col = mix(vec3(0.05, 0.18, 0.02), vec3(0.26, 0.52, 0.08), rnd);
	ALBEDO = col;
	ROUGHNESS = 0.5;
	SPECULAR = 0.4;
	BACKLIGHT = col * 0.7;
}
