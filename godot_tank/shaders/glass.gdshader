// Aquarium glass panes: almost invisible, greenish where you look along the edge.
shader_type spatial;
render_mode blend_mix, cull_back, shadows_disabled;

void fragment() {
	float edge = pow(1.0 - clamp(abs(dot(NORMAL, VIEW)), 0.0, 1.0), 2.0);
	ALBEDO = vec3(0.55, 0.8, 0.72);
	ALPHA = 0.05 + 0.4 * edge;
	ROUGHNESS = 0.02;
	SPECULAR = 0.9;
	METALLIC = 0.0;
}
