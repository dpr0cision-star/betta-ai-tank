// Shared by the fish shaders: the swimming wave. Head stays still, the tail swishes.
// p is in fish units (head at +x). phase comes from the Python simulation
// (it speeds up while Finley is thinking or talking).
vec3 fish_wave(vec3 p, float phase) {
	float w = pow(clamp((10.0 - p.x) / 54.0, 0.0, 1.0), 1.35);
	p.z += sin(phase * 5.0 - p.x * 0.16) * 3.4 * w;
	p.y += sin(phase * 3.6 - p.x * 0.11 + 1.3) * 2.6 * w * w;
	return p;
}

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}
