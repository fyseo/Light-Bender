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
uniform float uWallTop;     // world Y of the wall tops
uniform vec4 uRoomBounds;   // xmin, xmax, zmin, zmax
uniform vec3 uMistColor;    // shared backdrop mist colour

void main() {
    vec3 N = normalize(vNormal);
    vec3 V = normalize(uCameraPos - vWorldPos);
    vec3 base = uBaseColor * vColor;

    vec2 room_center = vec2(
        uRoomBounds.x + uRoomBounds.y,
        uRoomBounds.z + uRoomBounds.w
    ) * 0.5;
    vec2 room_half = vec2(
        uRoomBounds.y - uRoomBounds.x,
        uRoomBounds.w - uRoomBounds.z
    ) * 0.5;
    vec2 q = abs(vWorldPos.xz - room_center) - room_half;
    float outside = max(q.x, q.y);

    if (uMode == 1) {
        vec2 coord = vWorldPos.xz * uGridScale;
        vec2 grid = abs(fract(coord - 0.5) - 0.5) / fwidth(coord);
        float line = 1.0 - min(min(grid.x, grid.y), 1.0);
        // Softly dissolve floor grid lines near the perimeter walls so the
        // map edge feels organic. Shadowed floor still tonemaps to 0 (B.17).
        float edge_grid_fade = smoothstep(0.0, 1.6, -outside);
        base = mix(uFloorColor, uGridColor, line * 0.7 * edge_grid_fade);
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

    // Wall-edge blend: perimeter walls (IDs 10..99) dissolve into the basin
    // mist at their tops and exterior faces, and darken slightly at the outer
    // base where stone meets water. Floors (mode 1) stay excluded (B.17);
    // interior puzzle walls, blocks, lamps and the player are never faded.
    if (uMode != 1 && uId >= 10.0 && uId < 100.0 && uWallFade > 0.0) {
        float perimeter_mask = smoothstep(-0.75, -0.05, outside);
        float fade_start = uWallTop - uWallFade;
        float top_fade = smoothstep(fade_start, uWallTop, vWorldPos.y) * perimeter_mask;
        float outer_fade = smoothstep(-0.35, 0.0, outside);
        // Subtle damp-stone darkening near the water line on outer walls.
        float base_damp = (1.0 - smoothstep(0.0, 0.35, vWorldPos.y)) * outer_fade;
        color *= (1.0 - 0.45 * base_damp);
        float wall_fade = clamp(max(top_fade, outer_fade * 0.92), 0.0, 1.0);
        color = mix(color, uMistColor, wall_fade);
    }

    // Cosmetic violet penumbra rim around lit pools. Never used for damage.
    color += vec3(0.60, 0.42, 1.0) * uPenumbra * 0.12;

    float dist = length(uCameraPos - vWorldPos);
    float fog = 1.0 - exp(-dist * uFogDensity);
    color = mix(color, uFogColor, clamp(fog, 0.0, 1.0) * lampLum);

    FragColor = vec4(color, 1.0);
    FragNormalId = vec4(N * 0.5 + 0.5, uId);
}
