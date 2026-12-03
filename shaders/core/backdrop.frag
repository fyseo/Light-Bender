#version 330 core
in vec2 v_uv;
in vec3 v_world_ray;
out vec4 out_col;

uniform float u_time;
uniform vec3 uCameraPos;
uniform vec4 uRoomBounds;   // xmin, xmax, zmin, zmax
uniform float uFogStart;    // 0..1 fraction of room half-extent where fog begins (1 = center)
uniform float uFogEnd;      // units beyond bounds where fog is fully opaque
uniform float uWallFade;    // height (0-1.2) where walls fade into mist; 0 = no fade

const float BASIN_RADIUS = 20.0;
const vec3 ABYSS_COLOR = vec3(0.004, 0.006, 0.010);  // dark endless void
const vec3 MIST_COLOR = vec3(0.040, 0.052, 0.074);    // drifting fog wisps

float hash(vec2 p) {
    return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float value_noise(vec2 p) {
    vec2 cell = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float a = hash(cell);
    float b = hash(cell + vec2(1.0, 0.0));
    float c = hash(cell + vec2(0.0, 1.0));
    float d = hash(cell + vec2(1.0, 1.0));
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

void main() {
    vec3 ray = normalize(v_world_ray);
    float horizon_ray_y = -uCameraPos.y / BASIN_RADIUS;

    // --- world-anchored ground position for this ray ---
    // Project the ray onto the water plane (y=0) to get a true world XZ.
    // Upward rays (sky) are projected at BASIN_RADIUS so they still get fog.
    vec2 ground_xz;
    if (ray.y < -0.001) {
        float d = min(uCameraPos.y / -ray.y, BASIN_RADIUS);
        ground_xz = uCameraPos.xz + ray.xz * d;
    } else {
        ground_xz = uCameraPos.xz + ray.xz * BASIN_RADIUS;
    }

    // Room center and radius in world space
    vec2 room_center = (uRoomBounds.xy + uRoomBounds.zw) * 0.5;
    float room_half = max(uRoomBounds.y - uRoomBounds.x, uRoomBounds.w - uRoomBounds.z) * 0.5;

    // Distance from room center -> fog ramps from inside edge outward
    float dist_from_center = length(ground_xz - room_center);
    float fog_start_d = room_half * (1.0 - uFogStart);  // uFogStart: 0..1 fraction inside bounds
    float fog_end_d = room_half + uFogEnd;              // uFogEnd: units beyond bounds
    float radial_fog = smoothstep(fog_start_d, fog_end_d, dist_from_center);

    // --- fog made of drifting parts: 3 noise octaves combining ---
    // `parts` picks where the lighter mist wisps sit inside the dark abyss,
    // so the fog reads as many small parts combining, not one flat object.
    // Wisps strengthen with distance from the room (world-anchored radial fog).
    vec2 fp = ground_xz * 0.06;
    float n1 = value_noise(fp * 1.0 + vec2(u_time * 0.013, u_time * 0.007));
    float n2 = value_noise(fp * 2.7 + vec2(-u_time * 0.009, u_time * 0.011));
    float n3 = value_noise(fp * 6.3 + vec2(u_time * 0.006, -u_time * 0.008));
    float n4 = value_noise(fp * 13.7 + vec2(u_time * 0.017, u_time * 0.010));
    float parts = smoothstep(0.36, 0.66, n1 * 0.42 + n2 * 0.28 + n3 * 0.20 + n4 * 0.10);
    float wisp = parts * (0.25 + 0.75 * radial_fog);
    vec3 fog_col = mix(ABYSS_COLOR, MIST_COLOR, wisp);
    float fog = clamp(radial_fog * (0.88 + 0.12 * parts), 0.0, 1.0);

    // --- base scene (dim, because fog will swallow most of it) ---
    float sky_mask = smoothstep(horizon_ray_y - 0.012, horizon_ray_y + 0.012, ray.y);
    float sky_t = smoothstep(horizon_ray_y, 0.22, ray.y);
    vec3 sky = mix(vec3(0.012, 0.017, 0.026), vec3(0.030, 0.040, 0.058), sky_t);

    float water_distance = min(uCameraPos.y / max(-ray.y, 0.02), BASIN_RADIUS);
    vec2 water_xz = (uCameraPos + ray * water_distance).xz;
    float wave = sin(water_xz.x * 0.31 + u_time * 0.12)
        * sin(water_xz.y * 0.24 - u_time * 0.09);
    float fresnel = pow(clamp(1.0 - abs(ray.y), 0.0, 1.0), 3.0);
    vec3 water = vec3(0.003, 0.005, 0.009) * (0.94 + wave * 0.06);
    water = mix(water, vec3(0.020, 0.028, 0.042), fresnel * 0.42);
    float horizon_catch = exp(-pow((ray.y - horizon_ray_y) * 80.0, 2.0));
    water += vec3(0.95, 0.65, 0.25) * horizon_catch * (0.018 + 0.006 * wave);

    vec3 color = mix(water, sky, sky_mask);

    // Distant ruins — faint silhouettes, mostly swallowed by fog
    float elevation = ray.y - horizon_ray_y;
    float ruins = 0.0;
    for (int i = 0; i < 6; ++i) {
        float id = float(i);
        float center = hash(vec2(id, 0.0)) - 0.5;
        float width = 0.045 + hash(vec2(id, 1.0)) * 0.075;
        float height = 0.045 + hash(vec2(id, 2.0)) * 0.16;
        float screen_x = v_uv.x * 2.0 - 1.0;
        float body = 1.0 - smoothstep(width, width + 0.025, abs(screen_x - center));
        float bottom = smoothstep(-0.018, 0.008, elevation);
        float top = 1.0 - smoothstep(height, height + 0.018, elevation);
        ruins = max(ruins, body * bottom * top);
    }
    color = mix(color, vec3(0.022, 0.030, 0.042), ruins * 0.6);

    // Apply dark world-anchored fog on top of everything
    color = mix(color, fog_col, fog);

    out_col = vec4(color, 1.0);
}
