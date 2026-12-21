// The underside of the water surface: a bright, rippling mirror.
shader_type spatial;
render_mode cull_disabled, blend_mix, shadows_disabled;
#include "res://shaders/noise.gdshaderinc"

uniform vec3 tint : source_color = vec3(0.10, 0.32, 0.45);

varying vec3 wp;

void vertex() {
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	VERTEX.y += (sin(wp.x * 3.0 + TIME * 1.4) * sin(wp.z * 2.6 - TIME * 1.1)) * 0.035;
}

void fragment() {
	float n1 = fbm(vec3(wp.xz * 2.0, TIME * 0.25));
	float n2 = fbm(vec3(wp.xz * 5.0 + 3.0, TIME * 0.4));
	float glint = smoothstep(0.66, 0.8, n1 * 0.6 + n2 * 0.5) * 0.6;
	vec3 col = mix(tint * 1.6, vec3(0.75, 0.92, 1.0), glint);
	ALBEDO = vec3(0.0);
	EMISSION = col * (0.6 + 0.4 * n2);
	ALPHA = 0.92;
	ROUGHNESS = 0.1;
}
