#version 330 core

in vec3 vWorldPos;
in vec3 vNormal;
in vec3 vColor;
in float vAO;

layout(location = 0) out vec4 FragColor;
layout(location = 1) out vec4 FragNormalId;

uniform vec3 uBaseColor;
uniform vec3 uLightDir;
uniform vec3 uRimColor;
uniform vec3 uCameraPos;
uniform float uEmissive;
uniform float uId;
uniform int uMode;

uniform vec3 uFloorColor;
uniform vec3 uGridColor;
uniform float uGridScale;
uniform vec3 uFogColor;
uniform float uFogDensity;

// --- D2 lightmap (world-XZ light truth) -----------------------------------
uniform sampler2D uLightmap;
uniform int uUseLightmap;
uniform vec2 uLightmapMin;
uniform vec2 uLightmapSize;
uniform vec3 uLightTint;
uniform float uAmbient;
uniform float uLightStrength;
uniform float uLightAdd;   // warm additive pool, independent of base albedo
uniform float uPenumbra;   // 0..1 tint band, cosmetic only

// Shadow-sense readability: a cool, proximity-only lift on unlit geometry.
uniform vec2 uSensePos;
uniform float uSenseRadius;
uniform float uSenseStrength;
uniform vec3 uSenseColor;
uniform float uWallFade;    // wall top fade height 0..1.2 (0 = no fade)

void main() {
    vec3 N = normalize(vNormal);
    vec3 V = normalize(uCameraPos - vWorldPos);
    vec3 base = uBaseColor * vColor;

    if (uMode == 1) {
        vec2 coord = vWorldPos.xz * uGridScale;
        vec2 grid = abs(fract(coord - 0.5) - 0.5) / fwidth(coord);
        float line = 1.0 - min(min(grid.x, grid.y), 1.0);
        base = mix(uFloorColor, uGridColor, line * 0.7);
    }

    vec3 lamp = vec3(0.0);
    if (uUseLightmap == 1) {
        vec2 uv = (vWorldPos.xz - uLightmapMin) / uLightmapSize;
        lamp = texture(uLightmap, uv).rgb * uLightTint;
    }
    float lampLum = max(max(lamp.r, lamp.g), lamp.b);

    // Shape term keeps flat faces readable inside a lit pool without ever
    // lighting a shadowed pixel (it is multiplied by lampLum).
    float key = 0.72 + 0.28 * max(dot(N, uLightDir), 0.0);
    vec3 lit = base * (uAmbient + lamp * uLightStrength * key);

    float rim = pow(1.0 - max(dot(N, V), 0.0), 3.0) * 0.35;
    vec3 color = lit * vAO + uRimColor * (rim * lampLum);
    color += lamp * uLightAdd;
    color += base * uEmissive;

    // Near the player, lift unlit geometry just enough to read its form. The
    // floor (mode 1) is excluded so shadowed floor stays black; the cue fades
    // with distance and disappears in lamp light. It is cosmetic only.
    if (uMode != 1) {
        float sense_dist = length(vWorldPos.xz - uSensePos);
        float sense_zone = pow(1.0 - smoothstep(uSenseRadius * 0.25, uSenseRadius, sense_dist), 2.0);
        float sense_mask = sense_zone * (1.0 - clamp(lampLum, 0.0, 1.0));
        float sense_form = 0.65 + 0.35 * max(N.y, 0.0);
        color += uSenseColor * uSenseStrength * sense_mask * sense_form;
    }

    // Wall top fade into mist: vertical faces (N.y near 0) near height 1.2
    // fade into the dark backdrop fog color. uWallFade = 0 disables this.
    if (uWallFade > 0.0 && abs(N.y) < 0.15) {
        float wall_top = 1.2;
        float fade_start = wall_top - uWallFade;
        float wall_fade = smoothstep(fade_start, wall_top, vWorldPos.y);
        vec3 fog_color = vec3(0.004, 0.006, 0.010);
        color = mix(color, fog_color, wall_fade);
    }

    // Cosmetic violet penumbra rim around lit pools. Never used for damage.
    color += vec3(0.60, 0.42, 1.0) * uPenumbra * 0.12;

    float dist = length(uCameraPos - vWorldPos);
    float fog = 1.0 - exp(-dist * uFogDensity);
    color = mix(color, uFogColor, clamp(fog, 0.0, 1.0) * lampLum);

    FragColor = vec4(color, 1.0);
    FragNormalId = vec4(N * 0.5 + 0.5, uId);
}
