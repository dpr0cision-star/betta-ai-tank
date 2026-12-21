// Seiryu-style stone: jagged grey-blue rock with white veins and moss on the tops.
shader_type spatial;
#include "res://shaders/noise.gdshaderinc"

uniform float seed = 1.0;
varying vec3 objp;

float ridged(vec3 p) {
	return 1.0 - abs(2.0 * fbm(p) - 1.0);
}

vec3 shape(vec3 d) {
	d = normalize(d);
	float n = ridged(d * 1.8 + seed * 3.7) * 0.7 + fbm(d * 6.0 + seed) * 0.3;
	float flat_ = smoothstep(-0.3, -0.7, d.y);          // flat underside so it sits on the ground
	return d * (0.38 + 0.3 * n) * (1.0 - 0.4 * flat_);
}

void vertex() {
	vec3 d = normalize(VERTEX);
	vec3 t1 = normalize(cross(d, abs(d.y) < 0.9 ? vec3(0, 1, 0) : vec3(1, 0, 0)));
	vec3 t2 = cross(d, t1);
	vec3 p = shape(d);
	// Smooth normals from the displaced shape (two nearby samples).
	NORMAL = normalize(cross(shape(d + t1 * 0.01) - p, shape(d + t2 * 0.01) - p));
	if (dot(NORMAL, d) < 0.0) { NORMAL = -NORMAL; }
	VERTEX = p;
	objp = p;
}

void fragment() {
	vec3 facet = normalize(cross(dFdy(VERTEX), dFdx(VERTEX)));
	NORMAL = normalize(mix(NORMAL, facet, 0.35));     // a little crispness on the edges
	vec3 wn = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
	float g = fbm(objp * 7.0 + seed);
	float vein = 1.0 - smoothstep(0.0, 0.06, abs(sin(objp.y * 14.0 + objp.x * 6.0 + g * 9.0)));
	vein *= smoothstep(0.45, 0.6, fbm(objp * 3.0 + seed * 2.0));
	vec3 col = mix(vec3(0.09, 0.10, 0.11), vec3(0.32, 0.33, 0.34), g * g * 1.3);
	col = mix(col, vec3(0.82, 0.82, 0.80), vein * 0.8);
	// Moss and algae where the rock faces up.
	float mossy = smoothstep(0.45, 0.8, wn.y) * smoothstep(0.35, 0.6, fbm(objp * 12.0 + 3.0));
	float fuzz = vnoise(objp * 220.0);
	vec3 moss = mix(vec3(0.07, 0.22, 0.04), vec3(0.28, 0.55, 0.12), fuzz);
	col = mix(col, moss, mossy);
	ALBEDO = col;
	ROUGHNESS = mix(0.7 - 0.2 * g, 1.0, mossy);
	SPECULAR = 0.35;
	BACKLIGHT = moss * mossy * 0.4;
}
