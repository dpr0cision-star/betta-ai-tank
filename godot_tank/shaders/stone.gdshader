// Castle stonework: offset blocks with mortar lines, a bit of algae low down.
shader_type spatial;
#include "res://shaders/noise.gdshaderinc"

varying vec3 wpos;
varying vec3 wnorm;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnorm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec2 uv = abs(wnorm.x) > 0.6 ? wpos.zy : wpos.xy;
	vec2 b = uv / vec2(0.16, 0.08);
	b.x += mod(floor(b.y), 2.0) * 0.5;
	vec2 f = fract(b);
	float mortar = 1.0 - smoothstep(0.0, 0.06, min(min(f.x, 1.0 - f.x) * 2.0, min(f.y, 1.0 - f.y)));
	float block = n_hash(vec3(floor(b), 2.0));
	float g = fbm(wpos * 14.0);
	vec3 col = mix(vec3(0.30, 0.27, 0.23), vec3(0.48, 0.43, 0.37), block * 0.6 + g * 0.4);
	col = mix(col, vec3(0.16, 0.14, 0.12), mortar * 0.8);
	float algae = smoothstep(1.3, 0.85, wpos.y) * smoothstep(0.45, 0.75, g);
	col = mix(col, vec3(0.10, 0.22, 0.07), algae * 0.6);
	ALBEDO = col;
	ROUGHNESS = 0.85;
	NORMAL_MAP = vec3(0.5 + (g - 0.5) * 0.3, 0.5 + mortar * 0.2, 1.0);
}
