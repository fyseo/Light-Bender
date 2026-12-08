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

    // --- Mode 2: Tight, restrained floor shadow around player base ---------
    // Heavily toned down so it hugs the cape hem rather than creating a big
    // foggy ring. When the player's main body is safe in shadow (uPlayerLit<0.5),
    // any outer edge poking into a lit beam cleanly recedes (`discard`) so the
    // shadow conforms to the light boundary with zero fake orange burning.
    if (uMode == 2) {
        vec2 rel = vWorldPos.xz - uSensePos;
        float ang = atan(rel.y, rel.x);
        float rad = length(rel);

        // Smooth, slow player-local swirl (zero jitter).
        float swirl = _fbm2(vec2(ang * 1.8 + uTime * 0.35, rad * 3.0 - uTime * 0.45));
        float shape = vAO + (swirl - 0.48) * 0.24 - uPlayerDanger * 0.25;

        // Safe in shadow: cleanly clip any outer fringe that crosses into light
        // so the player's shadow molds itself to the dark boundary.
        if (uPlayerLit < 0.5 && litMask > 0.10) {
            discard;
        }
        if (shape < 0.12) {
            discard;
        }

        float rim_band = smoothstep(0.12, 0.34, shape) * (1.0 - smoothstep(0.36, 0.72, shape));
        // Subtle dark slate whisper (toned way down from previous pass).
        vec3 quiet_shadow = vec3(0.0042, 0.0056, 0.0078) * (0.65 + 0.35 * swirl);

        // Only burn when actually taking light damage (uPlayerLit > 0.5).
        float burning = step(0.5, uPlayerLit) * litMask;
        vec3 char_ink = vec3(0.0012, 0.0014, 0.0018);
        vec3 burn_edge = mix(vec3(0.78, 0.28, 0.04), vec3(1.05, 0.72, 0.36), swirl);
        float cut_rim = (1.0 - smoothstep(0.12, 0.20, shape)) * burning;

        vec3 col = mix(quiet_shadow, char_ink, burning) * rim_band * (0.45 + 0.55 * uEmissive)
            + burn_edge * cut_rim * 0.50;

        FragColor = vec4(col, 1.0);
        FragNormalId = vec4(N * 0.5 + 0.5, uId);
        return;
    }

    // --- Mode 3: Ground-blended robed shadow + tattered cape ---------------
    // Uses player-local coordinates for smooth, jitter-free burn noise.
    // - Safe in shadow (uPlayerLit < 0.5): ZERO orange burning even after
    //   spending exposure on bolts/dashes; any cape tip poking into light
    //   recedes cleanly (`discard`) to conform to the shadow boundary.
    // - Taking light damage (uPlayerLit > 0.5): smooth progressive dissolve
    //   from the hem upward with a restrained warm ember edge.
    if (uMode == 3) {
        vec2 local_xz = vWorldPos.xz - uSensePos;
        float fresnel = pow(1.0 - max(dot(N, V), 0.0), 2.8);
        // Smooth player-local noise with slow upward drift (eliminates jitter).
        float n_dissolve = _fbm2(local_xz * 3.2 + vec2(vWorldPos.y * 2.4, -uTime * 0.55));

        bool isBurning = (uPlayerLit > 0.5);

        // If main body is safe in shadow, any outer cape/hem fragment poking
        // into a light beam smoothly recedes so the character shape-shifts into
        // the shadow without turning orange.
        if (!isBurning && litMask > 0.14) {
            discard;
        }

        float height_bias = smoothstep(0.0, 0.65, vWorldPos.y);
        float erode_threshold = isBurning
            ? (uPlayerDanger * 0.64 + litMask * 0.08 - height_bias * 0.14)
            : 0.0;
        if (isBurning && erode_threshold > 0.05 && n_dissolve < erode_threshold) {
            discard;
        }

        // Ground-blend: lower hem (y=0..0.18) melts seamlessly into floor-black.
        float ground_blend = smoothstep(0.008, 0.20, vWorldPos.y);

        // Deep dark ink body (blends naturally into dark shadow floor).
        vec3 ink_core = vec3(0.0007, 0.0009, 0.0014) * (0.45 + 0.55 * vAO) * ground_blend;

        // Restrained pale-ash silhouette rim (readable in shadow, never loud grey).
        vec3 pale_rim = uRimColor * fresnel * 0.016 * ground_blend;

        // Subtle muted ash accent along the tattered cape cuts (`uEmissive`).
        vec3 cape_edge = uRimColor * uEmissive * 0.032;

        // Smooth warm ember edge ONLY when actually burning in light.
        float burn_band = 0.0;
        if (isBurning && erode_threshold > 0.04) {
            burn_band = 1.0 - smoothstep(erode_threshold, erode_threshold + 0.18, n_dissolve);
        }
        float lit_rim = isBurning ? clamp(litMask * fresnel * 0.55, 0.0, 1.0) : 0.0;
        vec3 sear_col = mix(vec3(0.85, 0.30, 0.05), vec3(1.12, 0.78, 0.42), clamp(burn_band * 0.8 + n_dissolve * 0.3, 0.0, 1.0));

        vec3 pcol = ink_core + pale_rim + cape_edge
            + sear_col * (burn_band * 0.75 + lit_rim * 0.16);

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
