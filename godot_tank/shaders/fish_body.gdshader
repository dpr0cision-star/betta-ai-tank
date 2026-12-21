// Finley's body: glittering blue scales over a wet, glossy skin.
shader_type spatial;
render_mode cull_back;

#include "res://shaders/fish_common.gdshaderinc"

uniform float phase = 0.0;
uniform float mouth_open = 0.0;
uniform vec3 blue : source_color = vec3(0.03, 0.30, 0.95);
uniform vec3 cyan : source_color = vec3(0.30, 0.85, 1.00);
uniform vec3 navy : source_color = vec3(0.02, 0.05, 0.25);
uniform vec3 gill_red : source_color = vec3(0.45, 0.02, 0.12);
uniform float scale_size = 0.9;

varying vec3 lp;

void vertex() {
	lp = VERTEX;
	VERTEX = fish_wave(VERTEX, phase);
}

void fragment() {
	// Overlapping scales in staggered rows (UV.x along the body, UV.y around it).
	vec2 g = vec2(UV.x * 51.0, UV.y * 52.0) / scale_size;
	float row = floor(g.y);
	g.x += mod(row, 2.0) * 0.5;
	vec2 cell = vec2(floor(g.x), row);
	vec2 f = fract(g) - 0.5;
	f.x += 0.18;                                   // scales overlap towards the tail
	float d = length(f * vec2(1.0, 1.15));
	float edge = smoothstep(0.36, 0.52, d);
	float rnd = hash12(cell + 17.0);

	float upper = smoothstep(-5.0, 6.0, lp.y);
	vec3 col = mix(blue, cyan, clamp(rnd * 0.45 + upper * 0.45 - edge * 0.2, 0.0, 1.0));
	col *= mix(1.0, 0.72, edge);
	col = mix(col, navy, smoothstep(14.0, 26.0, lp.x) * 0.9);             // dark face
	col = mix(col, navy, smoothstep(-2.0, -9.0, lp.y) * 0.35);             // belly shade
	// Gill cover: a thin dark line with a reddish membrane just behind it.
	float gx = 18.0 + 0.018 * lp.y * lp.y;
	col = mix(col, navy * 0.8, (1.0 - smoothstep(0.0, 1.4, abs(lp.x - gx))) * 0.6);
	col = mix(col, gill_red, smoothstep(0.4, 0.0, gx - lp.x) * step(lp.x, gx) * smoothstep(-2.5, 0.0, lp.x - gx) * 0.0);
	// The peduncle blushes red where the fins begin.
	col = mix(col, vec3(0.5, 0.03, 0.12), smoothstep(-11.0, -19.0, lp.x) * 0.55);
	// Mouth line.
	float mouth = (1.0 - smoothstep(0.0, 0.5, abs(lp.y - (-1.6 + lp.x * 0.0)))) * smoothstep(28.0, 30.5, lp.x);
	col = mix(col, vec3(0.01), mouth * (0.7 + 0.3 * mouth_open));

	float glitter = step(0.95, rnd) * (1.0 - edge);
	ALBEDO = col;
	METALLIC = 0.35;
	ROUGHNESS = 0.42 - rnd * 0.15;
	SPECULAR = 0.6;
	CLEARCOAT = 0.35;
	CLEARCOAT_ROUGHNESS = 0.25;
	float fres = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 3.0);
	// Iridescent sheen: teal at grazing angles, plus a few sparkling scales.
	EMISSION = cyan * (glitter * 0.35 + fres * 0.12) + col * 0.04;
}
