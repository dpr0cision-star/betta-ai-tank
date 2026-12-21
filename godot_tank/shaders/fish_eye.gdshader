// A glossy black betta eye with a thin blue-gold iris ring. The pupil faces local +Z.
shader_type spatial;

uniform float phase = 0.0;
varying vec3 n;

void vertex() {
	n = normalize(VERTEX);
}

void fragment() {
	float d = n.z;
	vec3 col = vec3(0.005);
	float ring = smoothstep(0.35, 0.45, d) * (1.0 - smoothstep(0.55, 0.62, d));
	col = mix(col, vec3(0.10, 0.35, 0.75), ring * 0.8);
	col = mix(col, vec3(0.55, 0.45, 0.15), ring * smoothstep(0.0, 0.5, n.y) * 0.5);
	col = mix(col, vec3(0.02, 0.06, 0.25), 1.0 - smoothstep(0.1, 0.35, d));
	ALBEDO = col;
	ROUGHNESS = 0.04;
	SPECULAR = 0.8;
	CLEARCOAT = 1.0;
	CLEARCOAT_ROUGHNESS = 0.02;
}
