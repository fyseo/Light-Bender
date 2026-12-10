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
uniform vec3 uInstancePos;   // instance origin in world space
uniform float uExitRadius;   // mode 5: trigger/hole radius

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
uniform float uTime;
uniform float uPlayerDanger; // 0..1 (1 - exposure fraction)
uniform float uPlayerLit;    // 1.0 when player center is taking light damage, else 0.0

float _hash2(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float _noise2(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = _hash2(i);
    float b = _hash2(i + vec2(1.0, 0.0));
    float c = _hash2(i + vec2(0.0, 1.0));
    float d = _hash2(i + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

float _fbm2(vec2 p) {
    float v = 0.0;
    float a = 0.55;
    for (int i = 0; i < 3; ++i) {
        v += a * _noise2(p);
        p = p * 2.07 + vec2(4.1, 7.3);
        a *= 0.5;
    }
    return v;
}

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
    float litMask = clamp(lampLum, 0.0, 1.0);

    // --- Mode 4: dark void shard with a restrained spectral edge -----------
    if (uMode == 4) {
        float grazing = clamp(1.0 - abs(dot(N, V)), 0.0, 1.0);
        float viewEdge = pow(grazing, 0.65);
        float facet = 0.72 + 0.28 * clamp(max(vColor.r, max(vColor.g, vColor.b)), 0.0, 1.0);
        float phase = 0.90 + 0.10 * sin(uTime * 4.0 + dot(vWorldPos.xz, vec2(3.1, 2.3)));
        vec3 voidCore = (vec3(0.0020, 0.0022, 0.0030) + base * 0.04) * facet;
        vec3 spectralEdge = uRimColor * (0.012 + 0.065 * viewEdge) * uEmissive * phase;
        vec3 lightCatch = uRimColor * litMask * 0.012 * uEmissive;
        vec3 color = voidCore + spectralEdge + lightCatch;

        FragColor = vec4(color, 1.0);
        FragNormalId = vec4(N * 0.5 + 0.5, uId);
        return;
    }

    // --- Mode 5: the exit threshold -----------------------------------------
    // The way out is the one place with no light in it. The disc is a cut, not
    // a lamp: the interior sits below the basin, and only a thin ash inlay
    // catches light. It never glows as a beacon; it answers an unlit approach.
    if (uMode == 5) {
        float d = length(vWorldPos.xz - uInstancePos.xz);
        float ring_r = max(uExitRadius * 0.985, 0.01);
        // Hand-cut, not machined: worn stone loses its polish and drifts a few
        // millimetres off a perfect circle, so the inlay never reads as a UI ring.
        float wear = _fbm2(vWorldPos.xz * 1.45);
        float wobble = (wear - 0.5) * 0.014;
        float width = mix(0.007, 0.014, wear);
        float inlay = 1.0 - smoothstep(width, width * 2.0, abs(d - (ring_r + wobble)));
        inlay *= mix(0.35, 1.0, smoothstep(0.24, 0.52, wear));

        // Hole: the darkest thing on the floor. Shadowed floor already
        // tonemaps to zero, so the interior stays near-zero and only the
        // bevel picks up a trace of form inside a lit pool.
        float depth = smoothstep(ring_r * 0.30, ring_r, d);
        vec3 hole = mix(
            vec3(0.0002, 0.0003, 0.0005),
            vec3(0.0010, 0.0012, 0.0017),
            depth
        );

        // Inlay: ash stone, lit by lamps like everything else, but kept dark
        // enough that a beam glints on it instead of turning it into a beacon.
        float key = 0.72 + 0.28 * max(N.y, 0.0);
        vec3 ring_color = base * (0.012 + uAmbient * 0.4 + min(lampLum, 1.0) * 0.38 * key);

        // The same proximity cue the room's stone gets, tuned up for a hairline
        // so it stays findable in shadow without ever reading as a light source.
        float sense_dist = length(vWorldPos.xz - uSensePos);
        float sense_zone = pow(
            1.0 - smoothstep(uSenseRadius * 0.25, uSenseRadius, sense_dist),
            2.0
        );
        ring_color += uSenseColor * uSenseStrength * sense_zone * (1.0 - litMask) * 2.0;

        // App-driven: rises as an unlit player closes in, peaks on entry.
        ring_color += base * uEmissive;

        vec3 col = mix(hole, ring_color, inlay);
        FragColor = vec4(col, 1.0);
        FragNormalId = vec4(N * 0.5 + 0.5, uId);
        return;
    }

    // --- Mode 2: Tight, restrained floor shadow around player base ---------
    // Keep a subdued grounding core under the body, while the outer fringe
    // fades into lit floor instead of cutting off at a hard light boundary.
    if (uMode == 2) {
        vec2 rel = vWorldPos.xz - uSensePos;
        float ang = atan(rel.y, rel.x);
        float rad = length(rel);

        // Smooth, slow player-local swirl (zero jitter).
        float swirl = _fbm2(vec2(ang * 1.8 + uTime * 0.35, rad * 3.0 - uTime * 0.45));
        float shape = vAO + (swirl - 0.48) * 0.24 - uPlayerDanger * 0.25;

        float pool_visibility = 1.0;
        if (uPlayerLit < 0.5) {
            float grounding_core = smoothstep(0.32, 0.56, vAO);
            float light_edge_fade = 1.0 - smoothstep(0.10, 0.68, litMask);
            pool_visibility = max(light_edge_fade, grounding_core * 0.55);
        }
        if (shape < 0.12) {
            discard;
        }

        float rim_band = smoothstep(0.12, 0.34, shape) * (1.0 - smoothstep(0.36, 0.72, shape));
        // Subtle dark slate whisper (toned way down from previous pass).
        vec3 quiet_shadow = vec3(0.0042, 0.0056, 0.0078) * (0.65 + 0.35 * swirl);

        // Fray only when actually taking light damage (uPlayerLit > 0.5).
        float damage_mask = step(0.5, uPlayerLit) * litMask;
        vec3 char_ink = vec3(0.0012, 0.0014, 0.0018);
        vec3 fray_edge = mix(vec3(0.035, 0.025, 0.050), vec3(0.11, 0.065, 0.028), swirl);
        float cut_rim = (1.0 - smoothstep(0.12, 0.20, shape)) * damage_mask;

        vec3 col = mix(quiet_shadow, char_ink, damage_mask) * rim_band
            * (0.45 + 0.55 * uEmissive) * pool_visibility
            + fray_edge * cut_rim * 0.10;

        FragColor = vec4(col, 1.0);
        FragNormalId = vec4(N * 0.5 + 0.5, uId);
        return;
    }

    // --- Mode 3: Ground-blended shadow phantom + broken mantle -------------
    // The body stays visible across light boundaries; only active light
    // damage erodes it progressively from the hem upward.
    if (uMode == 3) {
        vec2 local_xz = vWorldPos.xz - uSensePos;
        float fresnel = pow(1.0 - max(dot(N, V), 0.0), 2.8);
        // Smooth player-local noise with slow upward drift (eliminates jitter).
        float n_dissolve = _fbm2(local_xz * 3.2 + vec2(vWorldPos.y * 2.4, -uTime * 0.55));

        bool isTakingDamage = (uPlayerLit > 0.5);

        float height_bias = smoothstep(0.0, 0.65, vWorldPos.y);
        float erode_threshold = isTakingDamage
            ? (uPlayerDanger * 0.64 + litMask * 0.08 - height_bias * 0.14)
            : 0.0;
        if (isTakingDamage && erode_threshold > 0.05 && n_dissolve < erode_threshold) {
            discard;
        }

        // Ground-blend: lower hem (y=0..0.18) melts seamlessly into floor-black.
        float ground_blend = smoothstep(0.008, 0.20, vWorldPos.y);

        // Deep dark ink body (blends naturally into dark shadow floor).
        vec3 ink_core = vec3(0.0007, 0.0009, 0.0014) * (0.45 + 0.55 * vAO) * ground_blend;

        // Restrained pale-ash silhouette rim (readable in shadow, never loud grey).
        vec3 pale_rim = uRimColor * fresnel * 0.024 * ground_blend;

        // A quiet spectral edge makes the broken mantle read without looking
        // like a cloth cape or a glowing halo.
        vec3 mantle_edge = uRimColor * uEmissive * 0.035;

        // Frayed contour follows the dissolve boundary instead of flickering
        // like fire. Warmth is confined to a narrow trace while taking damage.
        float fray_band = 0.0;
        if (isTakingDamage && erode_threshold > 0.04) {
            fray_band = 1.0 - smoothstep(erode_threshold, erode_threshold + 0.055, n_dissolve);
        }
        vec3 ash_fray = uRimColor * fray_band * 0.018;
        vec3 warm_trace = vec3(0.12, 0.035, 0.008) * fray_band * 0.08;

        vec3 pcol = ink_core + pale_rim + mantle_edge + ash_fray + warm_trace;

        FragColor = vec4(pcol, 1.0);
        FragNormalId = vec4(N * 0.5 + 0.5, uId);
        return;
    }

    // Shape term keeps flat faces readable inside a lit pool without ever
    // lighting a shadowed pixel (it is multiplied by lampLum).
    float key = 0.72 + 0.28 * max(dot(N, uLightDir), 0.0);
    vec3 lit = base * (uAmbient + lamp * uLightStrength * key);

    float rim = pow(1.0 - max(dot(N, V), 0.0), 3.0) * 0.35;
    vec3 color = lit * vAO + uRimColor * (rim * lampLum);
    color += lamp * uLightAdd;
    color += base * uEmissive;

    // Near the player, lift unlit room geometry just enough to read its form.
    // Excluded: floor (mode 1, keeps shadowed floor black) and player meshes
    // (IDs 900..949, so the player stays pure dark ink).
    bool isPlayerShadow = (uId >= 900.0 && uId < 950.0);
    if (uMode != 1 && !isPlayerShadow) {
        float sense_dist = length(vWorldPos.xz - uSensePos);
        float sense_zone = pow(1.0 - smoothstep(uSenseRadius * 0.25, uSenseRadius, sense_dist), 2.0);
        float sense_mask = sense_zone * (1.0 - litMask);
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
