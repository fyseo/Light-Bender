#version 330 core
in vec3 v_world_pos;
out vec4 out_col;

uniform float u_time;
uniform vec3 uCameraPos;
uniform vec4 uRoomBounds;   // xmin, xmax, zmin, zmax
uniform float uFogStart;    // 0..1 fraction of room half-extent where fog begins (1 = center)
uniform float uFogEnd;      // units beyond bounds where fog is fully opaque
uniform float uWallFade;    // height (0-1.2) where walls fade into mist; 0 = no fade

const float BASIN_RADIUS = 20.0;
const vec3 ABYSS_COLOR = vec3(0.002, 0.003, 0.005);  // dark endless void
const vec3 MIST_COLOR = vec3(0.016, 0.021, 0.030);    // drifting fog wisps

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
// cannot read as facets; the fine high octaves make the drifting grain.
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

void main() {
    vec3 ray = normalize(v_world_pos - uCameraPos);
    float horizon_ray_y = -uCameraPos.y / BASIN_RADIUS;

    // --- world-anchored reference point (density) ---
    // Project the ray onto the water plane (y=0). Upward rays are projected at
    // BASIN_RADIUS so the radial density ramp still wraps the basin.
    vec2 ground_xz;
    if (ray.y < -0.001) {
        float d = min(uCameraPos.y / -ray.y, BASIN_RADIUS);
        ground_xz = uCameraPos.xz + ray.xz * d;
    } else {
        ground_xz = uCameraPos.xz + ray.xz * BASIN_RADIUS;
    }

    // --- world-anchored sample point (texture) ---
    // Sample the wisp noise on a fixed-height mist layer so the pattern has
    // true parallax: it slides across the view as you walk, instead of riding
    // along with the camera. Up rays hit y=3, down rays hit the water (y=0).
    // Blend the water-plane and mist-layer projections over a narrow band so
    // there is no seam at the horizon.
    float d_down = uCameraPos.y / max(-ray.y, 1e-4);
    float d_up = (3.0 - uCameraPos.y) / max(ray.y, 1e-4);
    float horizon_blend = smoothstep(-0.02, 0.06, ray.y);
    float fog_layer_d = mix(d_down, d_up, horizon_blend);
    // Smooth saturation instead of a hard clamp: a hard clamp would draw a
    // camera-centred basin ring that slides with the player.
    float fog_layer_ds = fog_layer_d / (1.0 + fog_layer_d / BASIN_RADIUS);
    float fog_near_edge = 1.0 - smoothstep(0.62, 1.0, fog_layer_ds / BASIN_RADIUS);
    vec2 fog_sample_xz = uCameraPos.xz + ray.xz * fog_layer_ds;

    // Room center and radius in world space
    vec2 room_center = (uRoomBounds.xy + uRoomBounds.zw) * 0.5;
    float room_half = max(uRoomBounds.y - uRoomBounds.x, uRoomBounds.w - uRoomBounds.z) * 0.5;

    // Distance from room center -> fog ramps from inside edge outward
    float dist_from_center = length(ground_xz - room_center);
    float fog_start_d = room_half * (1.0 - uFogStart);  // uFogStart: 0..1 fraction inside bounds
    float fog_end_d = room_half + uFogEnd;              // uFogEnd: units beyond bounds
    float radial_fog = smoothstep(fog_start_d, fog_end_d, dist_from_center);

    // --- fog made of drifting parts: 5 noise octaves combining ---
    // `parts` picks where the lighter mist wisps sit inside the dark abyss,
    // so the fog reads as many small parts combining, not one flat object.
    // Wisps strengthen with distance from the room (world-anchored radial fog).
    vec2 fp = fog_sample_xz * 0.85;
    // Domain warp bends the noise into wispy strands instead of blobs.
    vec2 warp = vec2(
        value_noise(fp * 0.5 + 11.0),
        value_noise(fp * 0.5 - 7.0)
    ) - 0.5;
    float drift = u_time * 0.011;
    // Keep the raw fBm value: thresholding it makes large flat plates where
    // the noise saturates. Raw values stay continuous, so the mist reads as
    // soft variation rather than cut-out shapes.
    float parts = pow(clamp(fbm(fp + warp * 1.2 + vec2(drift, -drift * 0.7)), 0.0, 1.0), 1.3);
    parts *= mix(0.35, 1.0, fog_near_edge);
    float wisp = parts * (0.10 + 0.90 * radial_fog) * 1.2;
    vec3 fog_col = mix(ABYSS_COLOR, MIST_COLOR, wisp);
    float fog = clamp(radial_fog * (0.90 + 0.10 * parts), 0.0, 1.0);

    // --- base scene: near-black water under a murky sky ---
    float sky_mask = smoothstep(horizon_ray_y - 0.012, horizon_ray_y + 0.012, ray.y);
    float sky_t = smoothstep(horizon_ray_y, 0.22, ray.y);
    vec3 sky = mix(vec3(0.006, 0.008, 0.012), vec3(0.014, 0.018, 0.025), sky_t);

    // World-anchored water: ray/plane intersection at y=0, textured in world XZ
    // so the ripple stays put as the camera moves. Very dark, low contrast; the
    // fog above melts into it near the horizon instead of floating on a gradient.
    float water_distance = uCameraPos.y / max(-ray.y, 0.02);
    float water_ripple_fade = 1.0 - smoothstep(25.0, 70.0, water_distance);
    vec2 water_xz = (uCameraPos + ray * min(water_distance, 80.0)).xz;
    float swell = sin(water_xz.x * 0.21 + u_time * 0.05)
        * cos(water_xz.y * 0.17 - u_time * 0.04);
    float ripple_n = value_noise(water_xz * 2.6 + vec2(u_time * 0.02, -u_time * 0.015));
    float ripple = clamp((ripple_n - 0.5) * 0.5 + 0.5 * swell + 0.5, 0.0, 1.0);
    ripple = mix(0.5, ripple, water_ripple_fade);  // flat far water, no seam
    vec3 water = mix(vec3(0.0012, 0.0020, 0.0035), vec3(0.0040, 0.0052, 0.0080), ripple);
    float grazing = pow(clamp(1.0 - abs(ray.y), 0.0, 1.0), 3.0);
    water = mix(water, vec3(0.008, 0.011, 0.017), grazing * 0.30);
    float horizon_catch = exp(-pow((ray.y - horizon_ray_y) * 90.0, 2.0));
    water += vec3(0.95, 0.65, 0.25) * horizon_catch * (0.005 + 0.002 * swell);

    vec3 color = mix(water, sky, sky_mask);

    // Apply dark world-anchored fog on top of everything
    color = mix(color, fog_col, fog);

    out_col = vec4(color, 1.0);
}
