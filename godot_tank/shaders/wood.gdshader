// Waterlogged driftwood: long grain, dark cracks, smooth worn highlights.
shader_type spatial;
#include "res://shaders/noise.gdshaderinc"

void fragment() {
	vec2 uv = UV * vec2(18.0, 3.0);
	float grain = fbm(vec3(uv.x, uv.y * 0.15, 0.0) * vec3(1.0, 1.0, 1.0));
	float crack = smoothstep(0.62, 0.7, fbm(vec3(uv.x * 2.0, uv.y * 0.3, 5.0)));
	vec3 col = mix(vec3(0.09, 0.05, 0.03), vec3(0.30, 0.19, 0.11), grain);
	col = mix(col, vec3(0.05, 0.03, 0.02), crack * 0.8);
	ALBEDO = col;
	ROUGHNESS = 0.6 + 0.3 * crack;
	SPECULAR = 0.4;
	NORMAL_MAP = vec3(0.5 + (grain - 0.5) * 0.6, 0.5, 1.0);
}
