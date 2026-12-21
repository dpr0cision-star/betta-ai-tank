// The wall behind the back glass: deep blue water fading into the distance.
shader_type spatial;
render_mode unshaded, fog_disabled;
#include "res://shaders/noise.gdshaderinc"

uniform vec3 top_col : source_color = vec3(0.32, 0.55, 0.62);
uniform vec3 bottom_col : source_color = vec3(0.78, 0.86, 0.86);

void fragment() {
	float y = UV.y;
	vec3 col = mix(top_col, bottom_col, smoothstep(0.05, 0.95, y));
	col *= 0.94 + 0.12 * fbm(vec3(UV * vec2(6.0, 3.0), TIME * 0.02));
	ALBEDO = col;
}
