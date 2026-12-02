#version 330 core
in vec2 v_uv;
in vec3 v_world_ray;
out vec4 out_col;

uniform float u_time;
uniform vec3 uCameraPos;
uniform vec4 uRoomBounds;   // xmin, xmax, zmin, zmax
uniform float uFogStart;    // distance from bounds where fog begins (u)
uniform float uFogEnd;      // distance from bounds where fog is opaque (u)
uniform float uWallFade;    // height (0-1.2) where walls fade into mist; 0 = no fade

const float BASIN_RADIUS = 20.0;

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

float mist_layer(vec3 ray, float height, float scale, float drift, float strength) {
    if (ray.y >= -0.01) {
        return 0.0;
    }

    float distance = (height - uCameraPos.y) / ray.y;
    if (distance <= 0.0 || distance >= BASIN_RADIUS) {
        return 0.0;
    }

    vec2 world_xz = (uCameraPos + ray * distance).xz;
    vec2 p = world_xz * scale + vec2(u_time * drift, u_time * drift * 0.43);
    float clouds = smoothstep(0.34, 0.72, value_noise(p));
    float distance_fade = 1.0 - distance / BASIN_RADIUS;
    return clouds * strength * distance_fade;
}

void main() {
    vec3 ray = normalize(v_world_ray);
    float horizon_ray_y = -uCameraPos.y / BASIN_RADIUS;
    float sky_mask = smoothstep(horizon_ray_y - 0.012, horizon_ray_y + 0.012, ray.y);

    float sky_t = smoothstep(horizon_ray_y, 0.22, ray.y);
    vec3 sky = mix(
        vec3(0.035, 0.045, 0.065),
        vec3(0.080, 0.100, 0.140),
        sky_t
    );

    float water_distance = min(uCameraPos.y / max(-ray.y, 0.02), BASIN_RADIUS);
    vec2 water_xz = (uCameraPos + ray * water_distance).xz;
    float wave = sin(water_xz.x * 0.31 + u_time * 0.12)
        * sin(water_xz.y * 0.24 - u_time * 0.09);
    float fresnel = pow(clamp(1.0 - abs(ray.y), 0.0, 1.0), 3.0);
    vec3 water = vec3(0.004, 0.007, 0.012) * (0.94 + wave * 0.06);
    water = mix(water, vec3(0.035, 0.045, 0.065), fresnel * 0.42);
    float horizon_catch = exp(-pow((ray.y - horizon_ray_y) * 80.0, 2.0));
    water += vec3(0.95, 0.65, 0.25) * horizon_catch * (0.045 + 0.012 * wave);

    vec3 color = mix(water, sky, sky_mask);

    float elevation = ray.y - horizon_ray_y;
    float ruins = 0.0;
    float rim = 0.0;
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
        float top_edge = smoothstep(height - 0.012, height, elevation)
            * (1.0 - smoothstep(height, height + 0.012, elevation));
        rim = max(rim, body * top_edge);
    }
    color = mix(color, vec3(0.060, 0.080, 0.105), ruins * 0.78);
    color += vec3(0.38, 0.48, 0.60) * rim * 0.045;

    float mist = mist_layer(ray, 2.0, 0.075, 0.018, 0.34);
    mist += mist_layer(ray, 4.5, 0.052, -0.012, 0.28);
    mist += mist_layer(ray, 7.0, 0.036, 0.008, 0.22);
    color = mix(color, vec3(0.105, 0.145, 0.185), clamp(mist, 0.0, 0.55));

    // --- bounds-aware fog: thickens as you go past room bounds ---
    // Reuse water_distance and water_xz computed earlier
    // world_xz = water_xz (already computed at line 60)

    // Distance from room bounds (positive = outside, negative = inside)
    float dx = max(uRoomBounds.x - water_xz.x, water_xz.x - uRoomBounds.y);
    float dz = max(uRoomBounds.z - water_xz.y, water_xz.y - uRoomBounds.w);
    float dist_outside = max(dx, dz);  // 0 inside bounds, >0 outside

    // Fog factor: 0 inside bounds + uFogStart, 1 at uFogEnd outside
    float bounds_fog = smoothstep(uFogStart, uFogEnd, dist_outside);

    // Also add vertical falloff: fog is stronger near water level (y=0)
    // Camera at y~0.9, so ray.y negative = looking down at water
    float vertical_fog = 1.0 - smoothstep(-0.5, 0.0, ray.y);
    vertical_fog *= 0.35;  // max contribution

    float total_fog = clamp(bounds_fog + vertical_fog, 0.0, 1.0);
    color = mix(color, vec3(0.105, 0.145, 0.185), total_fog);

    out_col = vec4(color, 1.0);
}
