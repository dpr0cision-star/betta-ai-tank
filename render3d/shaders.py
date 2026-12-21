"""
render3d/shaders.py
-------------------
All GLSL (OpenGL 3.3 core) used by the renderer.

Frame pipeline (engine.py):
  1. shadow    instanced cubes from the spotlight into a 2048^2 depth map
  2. opaque    instanced cubes -> HDR colour + view-space normals + depth   (MRT)
  3. ssao      hemisphere samples on depth/normals (half resolution) + blur
  4. resolve   colour x AO, water background where nothing was drawn
  5. trans.    translucent fins, bubbles and the water surface, blended on top
  6. bloom     bright pass + separable blur (quarter resolution)
  7. final     bloom add, ACES tonemap, glass edges, vignette, 2D HUD overlay
"""

# ---------------------------------------------------------------------------
# Shared vertex shader for every instanced cube (scene, fish, shadow pass).
# ---------------------------------------------------------------------------
CUBE_VS = """
#version 330
uniform mat4 uViewProj;
uniform mat4 uView;
uniform mat4 uModel;
uniform int  uMode;        // 0 = world-space static/dynamic cubes, 1 = fish (local voxel units)
uniform float uTime;
uniform float uSpeed;      // fish activity: ~1 idle float, ~2.5 thinking/speaking

in vec3 in_vert;           // unit cube corner, -0.5..0.5
in vec3 in_norm;
in vec3 i_pos;
in float i_size;
in vec4 i_color;
in vec4 i_params;          // wave/sway, fin, emissive, baked AO

out vec3 vWorld;
out vec3 vNormal;
out vec3 vViewNormal;
out vec4 vColor;
out vec4 vParams;

void main() {
    vec3 p = i_pos;
    float w = i_params.x;
    if (uMode == 1) {
        // Travelling sine wave from head to tail: lateral (z) swish + vertical flow of the veil.
        float ph = uTime * uSpeed;
        p.z += sin(ph * 5.0 - p.x * 0.16) * 3.4 * w;
        p.y += sin(ph * 3.6 - p.x * 0.11 + 1.3) * 2.6 * w * w;
        // Fins flutter a little extra, more toward their edges.
        p.y += i_params.y * sin(ph * 6.0 - p.x * 0.28 + abs(p.y) * 0.18) * 1.1 * (0.3 + w);
        p.x += i_params.y * sin(ph * 4.5 + p.y * 0.2) * 0.8 * clamp(abs(p.y) / 20.0, 0.0, 1.0);
    } else if (w > 0.0) {
        // Plant sway / floating gunk drift (w = 0 for rigid things).
        p.x += sin(uTime * 1.3 + i_pos.x * 0.020 + i_pos.z * 0.030) * w * 14.0;
        p.z += cos(uTime * 1.1 + i_pos.x * 0.030) * w * 5.0;
        p.y += sin(uTime * 0.7 + i_pos.z * 0.05) * w * 2.0;
    }
    vec4 world = uModel * vec4(p + in_vert * i_size, 1.0);
    vWorld = world.xyz;
    vNormal = normalize(mat3(uModel) * in_norm);
    vViewNormal = mat3(uView) * vNormal;
    vColor = vec4(pow(i_color.rgb, vec3(2.2)), i_color.a);   // sRGB palette -> linear light
    vParams = i_params;
    gl_Position = uViewProj * world;
}
"""

# ---------------------------------------------------------------------------
# Lighting shared by opaque and translucent cubes.
# ---------------------------------------------------------------------------
LIGHTING = """
uniform vec3 uCamPos;
uniform vec3 uLightPos;
uniform vec3 uLightDir;
uniform vec3 uLightColor;
uniform vec3 uAmbient;
uniform vec3 uFillDir;     // soft front fill light (no shadows) so sides facing the glass aren't black
uniform vec3 uFillColor;
uniform vec3 uRimColor;
uniform vec3 uWaterColor;
uniform mat4 uLightVP;
uniform sampler2DShadow uShadowMap;
uniform float uTime;
uniform float uFrontZ;
uniform float uSurfaceY;

vec2 hash2(vec2 p) {
    p = vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)));
    return fract(sin(p) * 43758.5453);
}

// Animated Voronoi caustics: bright where cells meet (F2 - F1 small).
float voronoi(vec2 x, float t) {
    vec2 n = floor(x), f = fract(x);
    float f1 = 8.0, f2 = 8.0;
    for (int j = -1; j <= 1; j++)
    for (int i = -1; i <= 1; i++) {
        vec2 g = vec2(i, j);
        vec2 o = hash2(n + g);
        o = 0.5 + 0.5 * sin(t + 6.2831 * o);
        float d = length(g + o - f);
        if (d < f1) { f2 = f1; f1 = d; } else if (d < f2) { f2 = d; }
    }
    return f2 - f1;
}

float caustics(vec3 wp) {
    vec2 uv = wp.xz * 0.018 + vec2(wp.y * 0.004);
    float c1 = voronoi(uv, uTime * 0.9);
    float c2 = voronoi(uv * 1.7 + 3.1, uTime * 1.3 + 1.0);
    float c = pow(1.0 - smoothstep(0.0, 0.22, c1), 3.0) + 0.6 * pow(1.0 - smoothstep(0.0, 0.18, c2), 3.0);
    return c;
}

float shadowPCF(vec3 wp, vec3 n) {
    vec4 lp = uLightVP * vec4(wp + n * 1.5, 1.0);
    vec3 sc = lp.xyz / lp.w * 0.5 + 0.5;
    if (sc.x < 0.0 || sc.x > 1.0 || sc.y < 0.0 || sc.y > 1.0) return 1.0;
    sc.z -= 0.0015;
    vec2 texel = 1.0 / vec2(textureSize(uShadowMap, 0));
    float s = 0.0;
    // 16-tap Poisson disc, 2.5 texel radius: soft penumbra.
    vec2 disk[16] = vec2[](vec2(-0.94, -0.40), vec2(0.95, -0.77), vec2(-0.09, -0.93), vec2(0.34, 0.29),
                          vec2(-0.92, 0.46), vec2(0.20, -0.32), vec2(0.82, 0.53), vec2(-0.48, -0.15),
                          vec2(0.44, -0.83), vec2(-0.28, 0.67), vec2(0.04, 0.95), vec2(0.69, -0.23),
                          vec2(-0.66, -0.75), vec2(-0.13, 0.20), vec2(0.58, 0.91), vec2(-0.85, 0.05));
    for (int i = 0; i < 16; i++)
        s += texture(uShadowMap, vec3(sc.xy + disk[i] * texel * 2.5, sc.z));
    return s / 16.0;
}

vec3 shade(vec3 albedo, vec3 wp, vec3 n, float ao, float emissive) {
    vec3 L = normalize(uLightPos - wp);
    vec3 V = normalize(uCamPos - wp);
    float spot = smoothstep(0.55, 0.92, dot(-L, normalize(uLightDir)));
    float diff = max(dot(n, L), 0.0);
    float sh = shadowPCF(wp, n);
    float caus = caustics(wp) * (0.25 + 0.75 * max(n.y, 0.0)) * sh;
    vec3 H = normalize(L + V);
    float spec = pow(max(dot(n, H), 0.0), 48.0) * 0.35;
    float rim = pow(1.0 - max(dot(n, V), 0.0), 3.0);

    vec3 col = albedo * ao * (uAmbient * (0.55 + 0.45 * n.y));
    col += albedo * uLightColor * diff * spot * sh * (1.0 + caus * 2.0);
    col += albedo * uFillColor * max(dot(n, normalize(uFillDir)), 0.0) * ao;
    col += uLightColor * spec * spot * sh;
    col += uRimColor * rim * (0.35 + 0.65 * spot) * ao;         // warm rim on voxel edges
    col += albedo * emissive;

    // Water volume: colour fades into the (clean or murky) water with distance.
    float d = max(0.0, uFrontZ - wp.z) + max(0.0, uSurfaceY - wp.y) * 0.15;
    float fog = 1.0 - exp(-d * 0.0026);
    return mix(col, uWaterColor * (0.45 + 0.35 * spot), fog * 0.8);
}
"""

OPAQUE_FS = """
#version 330
in vec3 vWorld; in vec3 vNormal; in vec3 vViewNormal; in vec4 vColor; in vec4 vParams;
layout(location = 0) out vec4 fragColor;
layout(location = 1) out vec4 fragNormal;
""" + LIGHTING + """
void main() {
    vec3 n = normalize(vNormal);
    fragColor = vec4(shade(vColor.rgb, vWorld, n, vParams.w, vParams.z), 1.0);
    fragNormal = vec4(normalize(vViewNormal) * 0.5 + 0.5, 1.0);
}
"""

TRANSLUCENT_FS = """
#version 330
in vec3 vWorld; in vec3 vNormal; in vec3 vViewNormal; in vec4 vColor; in vec4 vParams;
out vec4 fragColor;
""" + LIGHTING + """
void main() {
    vec3 n = normalize(vNormal);
    if (!gl_FrontFacing) n = -n;
    vec3 c = shade(vColor.rgb, vWorld, n, vParams.w, vParams.z);
    // Light passing through thin fins: a soft back-lit glow.
    vec3 L = normalize(uLightPos - vWorld);
    c += vColor.rgb * uLightColor * 0.35 * max(dot(-n, L), 0.0);
    fragColor = vec4(c, vColor.a);
}
"""

SHADOW_FS = """
#version 330
void main() {}
"""

# ---------------------------------------------------------------------------
# Water surface seen from below (a single quad).
# ---------------------------------------------------------------------------
SURFACE_VS = """
#version 330
uniform mat4 uViewProj;
in vec3 in_pos;
out vec3 vWorld;
void main() { vWorld = in_pos; gl_Position = uViewProj * vec4(in_pos, 1.0); }
"""

SURFACE_FS = """
#version 330
in vec3 vWorld;
out vec4 fragColor;
uniform vec3 uWaterColor;
uniform float uTime;
float h(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void main() {
    vec2 p = vWorld.xz * 0.03;
    float r = sin(p.x * 2.0 + uTime * 1.4) * sin(p.y * 2.6 - uTime * 1.1)
            + 0.5 * sin(p.x * 5.3 - uTime * 2.1 + p.y * 3.0);
    float glint = smoothstep(0.85, 1.4, r);
    vec3 c = uWaterColor * 1.2 + glint * vec3(0.8, 0.95, 1.0) * 0.9;
    fragColor = vec4(c, 0.18 + glint * 0.35);
}
"""

# ---------------------------------------------------------------------------
# Full-screen passes
# ---------------------------------------------------------------------------
QUAD_VS = """
#version 330
in vec2 in_pos;
out vec2 uv;
void main() { uv = in_pos * 0.5 + 0.5; gl_Position = vec4(in_pos, 0.0, 1.0); }
"""

SSAO_FS = """
#version 330
in vec2 uv;
out float ao;
uniform sampler2D uDepth;
uniform sampler2D uNormal;
uniform mat4 uProj;
uniform mat4 uInvProj;
uniform vec3 uKernel[16];
uniform float uRadius;

vec3 viewPos(vec2 t) {
    float z = texture(uDepth, t).r * 2.0 - 1.0;
    vec4 p = uInvProj * vec4(t * 2.0 - 1.0, z, 1.0);
    return p.xyz / p.w;
}
float rnd(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

void main() {
    float depth = texture(uDepth, uv).r;
    if (depth >= 1.0) { ao = 1.0; return; }
    vec3 P = viewPos(uv);
    vec3 N = normalize(texture(uNormal, uv).xyz * 2.0 - 1.0);
    float a = rnd(gl_FragCoord.xy) * 6.2831;
    vec3 rv = vec3(cos(a), sin(a), 0.0);
    vec3 T = normalize(rv - N * dot(rv, N));
    mat3 TBN = mat3(T, cross(N, T), N);
    float occ = 0.0;
    for (int i = 0; i < 16; i++) {
        vec3 s = P + TBN * uKernel[i] * uRadius;
        vec4 o = uProj * vec4(s, 1.0);
        vec2 st = o.xy / o.w * 0.5 + 0.5;
        float sd = viewPos(st).z;
        float range = smoothstep(0.0, 1.0, uRadius / abs(P.z - sd));
        occ += (sd >= s.z + 0.6 ? 1.0 : 0.0) * range;
    }
    ao = 1.0 - occ / 16.0;
}
"""

BLUR_AO_FS = """
#version 330
in vec2 uv;
out float ao;
uniform sampler2D uTex;
void main() {
    vec2 t = 1.0 / vec2(textureSize(uTex, 0));
    float s = 0.0;
    for (int x = -2; x <= 1; x++) for (int y = -2; y <= 1; y++) s += texture(uTex, uv + vec2(x, y) * t).r;
    ao = s / 16.0;
}
"""

RESOLVE_FS = """
#version 330
in vec2 uv;
out vec4 fragColor;
uniform sampler2D uColor;
uniform sampler2D uAO;
uniform sampler2D uDepth;
uniform vec3 uWaterColor;
uniform vec3 uDeepColor;
void main() {
    float d = texture(uDepth, uv).r;
    if (d >= 1.0) {
        // Background: the far water, brighter where the spotlight hits the top.
        float glow = exp(-pow((uv.x - 0.5) * 2.2, 2.0)) * smoothstep(0.2, 1.0, uv.y);
        fragColor = vec4(mix(uDeepColor, uWaterColor * 1.3, uv.y * 0.7 + glow * 0.4), 1.0);
        return;
    }
    float ao = mix(1.0, texture(uAO, uv).r, 0.9);
    fragColor = vec4(texture(uColor, uv).rgb * ao, 1.0);
}
"""

BRIGHT_FS = """
#version 330
in vec2 uv;
out vec4 fragColor;
uniform sampler2D uTex;
void main() {
    vec3 c = texture(uTex, uv).rgb;
    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
    fragColor = vec4(c * smoothstep(0.95, 1.6, l), 1.0);
}
"""

BLUR_FS = """
#version 330
in vec2 uv;
out vec4 fragColor;
uniform sampler2D uTex;
uniform vec2 uDir;
void main() {
    vec2 t = uDir / vec2(textureSize(uTex, 0));
    float w[5] = float[](0.227, 0.194, 0.121, 0.054, 0.016);
    vec3 c = texture(uTex, uv).rgb * w[0];
    for (int i = 1; i < 5; i++) {
        c += texture(uTex, uv + t * float(i) * 1.5).rgb * w[i];
        c += texture(uTex, uv - t * float(i) * 1.5).rgb * w[i];
    }
    fragColor = vec4(c, 1.0);
}
"""

FINAL_FS = """
#version 330
in vec2 uv;
out vec4 fragColor;
uniform sampler2D uScene;
uniform sampler2D uBloom;
uniform sampler2D uUI;
uniform float uBloomStrength;
uniform float uTime;

vec3 aces(vec3 x) {
    return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}

void main() {
    vec2 st = uv;
    // Thick front glass: refraction + green tint near the left/right edges (IOR ~1.5).
    float edge = min(uv.x, 1.0 - uv.x);
    float band = 1.0 - smoothstep(0.0, 0.03, edge);
    st.x += (uv.x < 0.5 ? 1.0 : -1.0) * band * 0.012;
    // Gentle water shimmer (IOR ~1.33 surface ripples).
    st += vec2(sin(uv.y * 40.0 + uTime * 1.7), cos(uv.x * 34.0 + uTime * 1.3)) * 0.0007;

    vec3 c = texture(uScene, st).rgb + texture(uBloom, st).rgb * uBloomStrength;
    c = aces(c * 1.05);
    c = pow(c, vec3(1.0 / 2.2));
    c = mix(c, c * vec3(0.80, 0.95, 0.88), band);                       // glass edge tint
    // Faint diagonal reflection streak on the glass.
    float streak = smoothstep(0.02, 0.0, abs(uv.x * 0.6 - uv.y + 0.75)) * 0.05
                 + smoothstep(0.012, 0.0, abs(uv.x * 0.6 - uv.y + 0.68)) * 0.03;
    c += streak;
    float vig = smoothstep(1.25, 0.35, length((uv - 0.5) * vec2(1.25, 1.0)));
    c *= mix(0.72, 1.0, vig);

    vec4 ui = texture(uUI, uv);
    fragColor = vec4(mix(c, ui.rgb, ui.a), 1.0);
}
"""
