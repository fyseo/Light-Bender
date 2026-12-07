#version 330 core
in vec3 v_world_pos;

layout(location = 0) out vec4 out_col;
layout(location = 1) out vec4 out_normal_id;

uniform float u_time;
uniform vec3 uCameraPos;
uniform vec4 uRoomBounds;   // xmin, xmax, zmin, zmax
uniform float uFogStart;    // units outside the room bounds where water fog begins
uniform float uFogEnd;      // units outside the room bounds where the fog is opaque

const vec3 ABYSS_COLOR = vec3(0.002, 0.003, 0.005);  // dark endless void
const vec3 MIST_COLOR = vec3(0.017, 0.023, 0.033);   // cold-slate drifting wisps
// Average mist colour shared with `geometry.frag` for the wall-edge blend.
// Keep this in sync with `Renderer.mist_color`.
const vec3 FOG_BASE = vec3(0.011, 0.015, 0.021);
const float WATER_Y = -0.8;          // sunken basin water plane below y=0 floor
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

    // Room frame in world XZ. uRoomBounds = (xmin, xmax, zmin, zmax).
    vec2 room_center = vec2(
        uRoomBounds.x + uRoomBounds.y,
        uRoomBounds.z + uRoomBounds.w
    ) * 0.5;
    vec2 room_half = vec2(
        uRoomBounds.y - uRoomBounds.x,
        uRoomBounds.w - uRoomBounds.z
    ) * 0.5;

    // --- World-anchored ground & sunken basin planes ----------------------
    // `ground_xz` intersects y = 0 so the fog boundary and primary mist move
    // 1:1 with the map (zero sliding against the floor/walls).
    // `water_xz` intersects y = WATER_Y (< 0) so the drowned basin below has
    // subtle, natural background depth parallax (never faster than the floor).
    float down = max(-ray.y, 0.02);
    float ground_dist = min(uCameraPos.y / down, WATER_MAX_DIST);
    float water_dist = min((uCameraPos.y - WATER_Y) / down, WATER_MAX_DIST);
    vec2 ground_xz = uCameraPos.xz + ray.xz * ground_dist;
    vec2 water_xz = uCameraPos.xz + ray.xz * water_dist;

    // --- Suspended mist: two world-anchored layers ------------------------
    // Layer 1 (y = 0): fine drifting wisps locked 1:1 to the room plane.
    vec2 fp_upper = vec2(
        ground_xz.x * 0.94 + ground_xz.y * 0.34,
        ground_xz.y * 0.94 - ground_xz.x * 0.34
    ) * 0.55;
    float drift = u_time * 0.012;
    vec2 warp = vec2(
        value_noise(fp_upper * 0.5 + 13.0),
        value_noise(fp_upper * 0.5 - 5.0)
    ) - 0.5;
    float upper_mist = pow(
        clamp(fbm(fp_upper + warp * 1.15 + vec2(drift, -drift * 0.6)), 0.0, 1.0),
        1.20
    );

    // Layer 2 (y = WATER_Y): broader, slower basin mist for subtle depth.
    vec2 fp_lower = vec2(
        water_xz.x * 0.86 - water_xz.y * 0.51,
        water_xz.y * 0.86 + water_xz.x * 0.51
    ) * 0.28;
    float lower_mist = pow(
        clamp(fbm(fp_lower + vec2(-drift * 0.45, drift * 0.35)), 0.0, 1.0),
        1.30
    );

    float parts = mix(upper_mist, lower_mist, 0.32);
    vec3 fog_col = mix(ABYSS_COLOR, MIST_COLOR, clamp(parts * 1.15, 0.0, 1.0));

    // --- Mirror-black basin water -----------------------------------------
    // World-anchored ripple + fine chop on the sunken plane, dissolving
    // smoothly into the same fog by `uFogEnd` units outside room bounds.
    float swell = sin(water_xz.x * 0.24 + u_time * 0.06)
        * cos(water_xz.y * 0.19 - u_time * 0.05);
    float ripple_n = value_noise(water_xz * 1.4 + vec2(u_time * 0.025, -u_time * 0.018));
    float ripple = clamp((ripple_n - 0.5) * 0.5 + 0.5 * swell + 0.5, 0.0, 1.0);
    vec3 water = mix(
        vec3(0.0012, 0.0020, 0.0035),
        vec3(0.0042, 0.0058, 0.0090),
        ripple
    );
    float chop = value_noise(water_xz * 4.2 + vec2(u_time * 0.035, -u_time * 0.025));
    water += vec3(0.0008, 0.0011, 0.0016) * (chop - 0.5);
    float grazing = pow(clamp(1.0 - abs(ray.y), 0.0, 1.0), 3.0);
    water = mix(water, vec3(0.0075, 0.0110, 0.0165), grazing * 0.28);

    // Distance outside room bounds on the y=0 map plane.
    float sdf = rect_sdf(ground_xz - room_center, room_half);
    float fog_end = max(uFogEnd, uFogStart + 0.25);
    float water_fog = smoothstep(uFogStart, fog_end, sdf);

    // Soft mist hug right along the room perimeter so the outer walls feel
    // seated inside the basin mist rather than pasted on top of dark water.
    float edge_hug = (1.0 - smoothstep(0.0, 2.2, max(sdf, 0.0))) * smoothstep(-0.35, 0.15, sdf);
    vec3 water_col = mix(water, fog_col, clamp(water_fog + edge_hug * 0.42, 0.0, 1.0));

    // Sky band: the locked top-down camera rarely shows it, but keep a
    // colour-matched horizon so the backdrop stays valid if the camera changes.
    vec3 sky = mix(fog_col, mix(FOG_BASE, MIST_COLOR, 0.35), smoothstep(0.0, 0.30, ray.y));

    vec3 color = mix(water_col, sky, smoothstep(-0.008, 0.008, ray.y));
    out_col = vec4(color, 1.0);
    // Cleanly populate COLOR_ATTACHMENT1 (normal_id) so it is never undefined.
    out_normal_id = vec4(0.5, 1.0, 0.5, 0.0);
}
