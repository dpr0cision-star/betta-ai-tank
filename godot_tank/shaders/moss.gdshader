// Marimo moss ball: soft, fuzzy, deep green.
shader_type spatial;
#include "res://shaders/noise.gdshaderinc"

uniform bool light_moss = false;
varying vec3 objp;

void vertex() {
	objp = VERTEX;
	VERTEX += NORMAL * ((fbm(VERTEX * 7.0) - 0.5) * 0.16 + (vnoise(VERTEX * 60.0) - 0.5) * 0.05);
}

void fragment() {
	float fuzz = vnoise(objp * 160.0);
	float clump = fbm(objp * 18.0);
	vec3 col = mix(vec3(0.04, 0.16, 0.03), vec3(0.20, 0.45, 0.10), clump * 0.7 + fuzz * 0.4);
	if (light_moss) {
		col = mix(vec3(0.12, 0.30, 0.04), vec3(0.42, 0.68, 0.16), clump * 0.6 + fuzz * 0.5);
	}
	vec3 wn = normalize((INV_VIEW_MATRIX * vec4(NORMAL, 0.0)).xyz);
	col *= mix(0.35, 1.05, smoothstep(-0.7, 0.7, wn.y));     // shaded undersides
	ALBEDO = col;
	ROUGHNESS = 1.0;
	SPECULAR = 0.1;
	float rim = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 2.0);
	BACKLIGHT = col * 0.6;
	EMISSION = vec3(0.12, 0.3, 0.08) * rim * 0.25;
	NORMAL = normalize(NORMAL + (vec3(vnoise(objp * 120.0), vnoise(objp * 121.0 + 3.0), vnoise(objp * 119.0 + 7.0)) - 0.5) * 0.9);
}
