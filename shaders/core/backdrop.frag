#version 330 core
in vec3 v_world_pos;
out vec4 out_col;

uniform float u_time;
uniform vec3 uCameraPos;
uniform vec4 uRoomBounds;   // xmin, xmax, zmin, zmax
uniform float uFogStart;    // units outside the room bounds where water fog begins
uniform float uFogEnd;      // units outside the room bounds where the fog is opaque

const vec3 ABYSS_COLOR = vec3(0.002, 0.003, 0.005);  // dark endless void
const vec3 MIST_COLOR = vec3(0.016, 0.021, 0.030);   // drifting fog wisps
// Average mist colour shared with `geometry.frag` for the wall-edge blend.
// Keep this in sync with `Renderer.mist_color`.
const vec3 FOG_BASE = vec3(0.011, 0.015, 0.021);
const float WATER_MAX_DIST = 90.0;

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float value_noise(vec2 p) {
    vec2 cell = floor(p);
    vec2 f = fract(p);
    f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);  // quintic fade, no grid seams
    float a = hash(cell);
    float b = hash(cell + vec2(1.0, 0.0));
    float c = hash(cell + vec2(0.0, 1.0));
    float d = hash(cell + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

mat2 rot2(float a) {
    float s = sin(a);
    float c = cos(a);
    return mat2(c, -s, s, c);
}

// Fractal noise with per-octave rotation so the cells never line up into a grid.
// Normalised, with the lowest octave weighted down so large value-noise cells
// cannot read as facets or dark holes; the fine high octaves make the grain.
float fbm(vec2 p) {
    float v = 0.0;
    float amp = 0.22;
    float norm = 0.0;
    mat2 m = rot2(0.73);
    for (int i = 0; i < 5; ++i) {
        v += amp * value_noise(p);
        norm += amp;
        p = m * p * 2.03 + vec2(1.7, 9.2);
        amp *= 0.55;
    }
    return v / norm;
}

float rect_sdf(vec2 p, vec2 half_extents) {
    vec2 q = abs(p) - half_extents;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0);
}

void main() {
    vec3 ray = normalize(v_world_pos - uCameraPos);

    // Room frame in world XZ.
    vec2 room_center = (uRoomBounds.xy + uRoomBounds.zw) * 0.5;
    vec2 room_half = vec2(
        uRoomBounds.y - uRoomBounds.x,
        uRoomBounds.w - uRoomBounds.z
    ) * 0.5;

    // --- Level-anchored backdrop plane -----------------------------------
    // The pattern origin is the room centre, not the camera. The plane
    // distance still comes from the camera height, so the perspective is
    // correct, but walking does not translate the grain.
    float water_distance = uCameraPos.y / max(-ray.y, 0.02);
    vec2 water_xz = room_center + ray.xz * min(water_distance, WATER_MAX_DIST);

    // --- Fog grain: many small drifting parts on that plane --------------
    // Rotate the sample away from the room axes, then domain-warp the five
    // octaves. The drift is very slow; the pattern is fixed to the level.
    vec2 fp = vec2(
        water_xz.x * 0.94 + water_xz.y * 0.34,
        water_xz.y * 0.94 - water_xz.x * 0.34
    ) * 2.1;
    float drift = u_time * 0.008;
    vec2 warp = vec2(
        value_noise(fp * 0.5 + 13.0),
        value_noise(fp * 0.5 - 5.0)
    ) - 0.5;
    float parts = pow(
        clamp(fbm(fp + warp * 1.1 + vec2(drift, -drift * 0.6)), 0.0, 1.0),
        1.25
    );
    // Wide colour range so the grain reads as many small parts instead of one
    // flat sheet. Still confined to the near-black palette.
    vec3 fog_col = mix(ABYSS_COLOR, MIST_COLOR, clamp(parts * 1.10, 0.0, 1.0));

    // --- Dark water surface ----------------------------------------------
    // Low-contrast ripple + fine chop, then dissolve into the same fog by
    // `uFogEnd` units outside the room. No dark disc, no bright ring.
    float swell = sin(water_xz.x * 0.21 + u_time * 0.05)
        * cos(water_xz.y * 0.17 - u_time * 0.04);
    float ripple_n = value_noise(water_xz * 2.6 + vec2(u_time * 0.02, -u_time * 0.015));
    float ripple = clamp((ripple_n - 0.5) * 0.5 + 0.5 * swell + 0.5, 0.0, 1.0);
    vec3 water = mix(
        vec3(0.0012, 0.0020, 0.0035),
        vec3(0.0040, 0.0055, 0.0085),
        ripple
    );
    // Fine chop breaks up the low-frequency swell without reading as noise.
    float chop = value_noise(water_xz * 7.0 + vec2(u_time * 0.03, -u_time * 0.02));
    water += vec3(0.0008, 0.0010, 0.0014) * (chop - 0.5);
    float grazing = pow(clamp(1.0 - abs(ray.y), 0.0, 1.0), 3.0);
    water = mix(water, vec3(0.0070, 0.0100, 0.0150), grazing * 0.28);

    float sdf = rect_sdf(water_xz - room_center, room_half);
    float fog_end = max(uFogEnd, uFogStart + 0.25);
    float water_fog = smoothstep(uFogStart, fog_end, sdf);
    vec3 water_col = mix(water, fog_col, water_fog);

    // Sky band: the locked top-down camera rarely shows it, but keep a
    // colour-matched horizon so the backdrop stays valid if the camera changes.
    vec3 sky = mix(fog_col, mix(FOG_BASE, MIST_COLOR, 0.35), smoothstep(0.0, 0.30, ray.y));

    // Both sides are fog_col exactly at the horizon, so this blend is seamless.
    vec3 color = mix(water_col, sky, smoothstep(-0.008, 0.008, ray.y));
    out_col = vec4(color, 1.0);
}
