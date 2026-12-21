// The tank floor: fine pale sand on the path, dark aqua soil under the plants.
// COLOR.r = 1 on the sand path. UV = world x/z (or x/y on the cut-away front).
shader_type spatial;
#include "res://shaders/noise.gdshaderinc"

uniform bool cutaway = false;
varying vec3 wp;

void vertex() {
	wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float grain = vnoise(wp * 140.0);
	float grain2 = vnoise(wp * 45.0 + 7.0);
	vec3 sand = mix(vec3(0.52, 0.47, 0.38), vec3(0.72, 0.67, 0.58), grain * 0.6 + grain2 * 0.4);
	vec3 soil = mix(vec3(0.05, 0.035, 0.025), vec3(0.20, 0.14, 0.09), grain * 0.7 + grain2 * 0.3);
	float s = cutaway ? 0.0 : smoothstep(0.2, 0.6, COLOR.r + (grain2 - 0.5) * 0.3);
	if (cutaway) {
		// Layers seen through the front glass: soil on top of a sand base.
		soil = mix(soil, sand * 0.8, smoothstep(0.25, 0.15, UV.y));
		soil *= 0.75;
	}
	ALBEDO = mix(soil, sand, s);
	ROUGHNESS = mix(0.95, 0.85, s);
	SPECULAR = 0.3;
	NORMAL_MAP = vec3(0.5 + (grain - 0.5) * 0.5, 0.5 + (grain2 - 0.5) * 0.5, 1.0);
}
