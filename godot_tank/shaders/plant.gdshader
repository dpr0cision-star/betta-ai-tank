// Aquarium plants: translucent green leaves that sway in the current.
shader_type spatial;
render_mode cull_disabled;

uniform bool broad_leaf = false;
uniform vec3 base_green : source_color = vec3(0.05, 0.22, 0.06);
uniform vec3 tip_green : source_color = vec3(0.30, 0.62, 0.18);

varying float h;
varying vec2 rnd;

void vertex() {
	h = UV.y;
	rnd = UV2;
	float sway = h * h;
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	VERTEX.x += sin(TIME * 0.9 + rnd.x + wp.x * 0.7) * sway * (broad_leaf ? 0.05 : 0.22);
	VERTEX.z += cos(TIME * 0.7 + rnd.x * 1.3) * sway * (broad_leaf ? 0.03 : 0.12);
}

void fragment() {
	vec3 col = mix(base_green, tip_green, smoothstep(0.0, 0.9, h) * (0.6 + 0.4 * rnd.y));
	if (broad_leaf) {
		// Midrib and side veins.
		float across = abs(UV.x - 0.5) * 2.0;
		float rib = 1.0 - smoothstep(0.0, 0.08, across);
		float veins = smoothstep(0.85, 1.0, sin((h * 40.0 - across * 6.0)) * 0.5 + 0.5) * smoothstep(0.1, 0.3, across);
		col = mix(col, col * 1.5 + vec3(0.04, 0.06, 0.0), rib * 0.8 + veins * 0.25);
		col *= 0.85 + 0.15 * across;
	}
	ALBEDO = col;
	ROUGHNESS = 0.55;
	SPECULAR = 0.35;
	BACKLIGHT = col * 0.8;
}
