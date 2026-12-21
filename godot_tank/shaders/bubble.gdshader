// Air bubbles: clear in the middle with a bright rim and a sparkle.
shader_type spatial;
render_mode blend_mix, shadows_disabled, cull_back;

void fragment() {
	float rim = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 2.2);
	vec3 n = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
	float spark = smoothstep(0.82, 0.95, dot(n, normalize(vec3(-0.4, 0.8, 0.6))));
	ALBEDO = vec3(0.0);
	EMISSION = vec3(0.75, 0.9, 1.0) * (rim * 0.9 + spark * 2.0);
	ALPHA = clamp(0.04 + rim * 0.75 + spark, 0.0, 1.0);
	SPECULAR = 0.9;
	ROUGHNESS = 0.05;
}
