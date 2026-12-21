// Finley's fins: a translucent red veil with fine rays and blue streaks at the base.
// COLOR.r = how much blue streaking (dorsal/anal), COLOR.g = ventral streamer,
// COLOR.b = clear pectoral fin. UV = (angle, 0 at the base .. 1 at the edge), UV2.x = radius.
shader_type spatial;
render_mode cull_disabled, depth_prepass_alpha;

#include "res://shaders/fish_common.gdshaderinc"

uniform float phase = 0.0;
uniform vec3 red_deep : source_color = vec3(0.28, 0.0, 0.02);
uniform vec3 red : source_color = vec3(0.66, 0.015, 0.035);
uniform vec3 red_bright : source_color = vec3(1.00, 0.16, 0.10);
uniform vec3 fin_blue : source_color = vec3(0.0, 0.22, 0.95);
uniform vec3 fin_cyan : source_color = vec3(0.15, 0.6, 1.00);
uniform float ray_count = 64.0;

varying float tv;
varying float phi;
varying float rad;
varying vec3 kind;

void vertex() {
	tv = UV.y;
	phi = UV.x;
	rad = UV2.x;
	kind = COLOR.rgb;
	vec3 p = VERTEX;
	// Flutter: ripples run outwards along the veil, strongest at the edge.
	float t = clamp(UV.y, 0.0, 1.0);
	float tt = t * t;
	p.z += sin(phase * 6.0 - p.x * 0.28 + abs(p.y) * 0.18) * 1.3 * tt;
	p.z += sin(phase * 4.0 + phi * 14.0 - rad * 0.2) * 0.9 * tt * t;
	p.y += sin(phase * 4.5 - rad * 0.15) * 0.7 * tt * sign(p.y);
	VERTEX = fish_wave(p, phase);
}

void fragment() {
	// Interpolated values can dip a hair below 0 at the edges; pow() of that is NaN.
	float t = clamp(tv, 0.0, 1.0);
	float a = phi * ray_count + 0.35 * sin(rad * 0.3);
	float ray = 0.5 + 0.5 * cos(a);
	// Rays split in two towards the edge, like a real betta's.
	float ray2 = 0.5 + 0.5 * cos(phi * ray_count * 2.0 + 0.5 * sin(rad * 0.25));
	float rr = mix(ray, max(ray, ray2 * 0.85), smoothstep(0.45, 0.8, t));
	rr = pow(clamp(rr, 0.0, 1.0), 2.2);
	if (kind.g > 0.5) {
		rr = 0.45 + 0.2 * sin(t * 9.0);
	}
	float ray_id = floor(a / 6.2831853 + 0.5);
	float streak_len = 0.28 + 0.4 * hash12(vec2(ray_id, 3.0));

	vec3 col = mix(red_deep, red, clamp(rr * 0.85 + 0.25 * t, 0.0, 1.0));
	col = mix(col, red_bright, rr * smoothstep(0.4, 0.95, t) * 0.45);
	float base_blue = 1.0 - smoothstep(0.06, 0.26, t);
	base_blue *= mix(0.5, 1.0, kind.r);
	float streak = kind.r * smoothstep(0.3, 0.6, ray) * (1.0 - smoothstep(streak_len - 0.1, streak_len, t));
	if (kind.g > 0.5) {
		base_blue = 1.0 - smoothstep(0.05, 0.25, t);
		streak = 0.0;
	}
	col = mix(col, mix(fin_blue, fin_cyan, rr * 0.3), clamp(max(base_blue, streak * 0.9), 0.0, 1.0));

	float alpha = mix(0.97, 0.78, pow(t, 1.5)) * (1.0 - smoothstep(0.97, 1.0, t) * 0.4);
	if (kind.b > 0.5) {
		col = mix(vec3(0.15, 0.45, 0.9), vec3(0.5, 0.75, 1.0), rr);
		alpha = 0.18 + 0.15 * rr;
	}
	ALBEDO = col;
	ALPHA = alpha;
	// Folds facing away from the light get darker, like the creases in a silk veil.
	float crease = 0.45 + 0.55 * pow(abs(NORMAL.z), 1.5);
	ALBEDO = col * crease;
	ROUGHNESS = 0.45;
	SPECULAR = kind.b > 0.5 ? 0.1 : 0.3;
	BACKLIGHT = col * (kind.b > 0.5 ? 0.1 : 0.3);
	EMISSION = col * 0.015 + red_bright * 0.04 * smoothstep(0.88, 1.0, t) * rr;
}
