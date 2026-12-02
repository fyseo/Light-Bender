#version 330 core
in vec2 v_uv;
out vec4 out_col;
uniform float u_time;
uniform vec2 u_res;
uniform mat4 uView;
uniform mat4 uProj;
uniform vec3 uCameraPos;

// cheap hash
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

// layered mist
float mist(vec2 uv, float t, float speed, float scale, float alpha) {
    vec2 p = uv * scale + vec2(t * speed, 0.0);
    float n = 0.50 * hash(floor(p)) + 0.25 * hash(floor(p * 2.0)) + 0.12 * hash(floor(p * 4.0));
    return smoothstep(0.45, 0.55, n) * alpha;
}

// water ripple (very subtle)
float water(vec2 uv, float t) {
    float d = 0.0;
    for (int i = 0; i < 3; i++) {
        float f = 1.5 + float(i) * 0.7;
        float s = 0.03 + float(i) * 0.01;
        d += s * sin(f * uv.y + t * 0.15 + hash(vec2(uv.x * 0.1, float(i))) * 6.28);
    }
    return d;
}

// COLD SLATE palette
vec3 palette_sky(float y) {
    // y = 0 horizon .. 1 zenith
    return mix(vec3(0.04, 0.05, 0.07), vec3(0.08, 0.10, 0.14), y);
}
vec3 palette_water(float n) {
    return mix(vec3(0.01, 0.015, 0.02), vec3(0.03, 0.04, 0.06), n);
}
vec3 palette_ruin() { return vec3(0.12, 0.14, 0.17); }
vec3 palette_accent() { return vec3(0.95, 0.65, 0.25); }

void main() {
    float aspect = u_res.x / u_res.y;
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= aspect;

    // horizon at v_uv.y ~= 0.45
    float horizon = 0.45;
    float sky_t = smoothstep(horizon, 1.0, v_uv.y);
    float water_t = smoothstep(0.0, horizon, v_uv.y);

    vec3 sky = palette_sky(sky_t);
    float mist_amt = mist(uv * 0.5, u_time, 0.02, 6.0, 0.18)
                   + mist(uv * 0.2, u_time, 0.05, 3.0, 0.10);
    sky = mix(sky, vec3(0.02, 0.02, 0.03), mist_amt * 0.6);

    // water band
    vec2 wuv = uv;
    wuv.y = (wuv.y - horizon) / (0.0 - horizon);
    float ripple = water(wuv, u_time);
    float water_n = smoothstep(0.0, 1.0, wuv.y + ripple * 0.02);
    vec3 water_col = palette_water(water_n);

    // distant ruins (simple silhouette layer)
    float ruin = 0.0;
    for (int i = 0; i < 5; i++) {
        float x = hash(vec2(float(i), 0.0)) * 2.0 - 1.0;
        float w = 0.15 + hash(vec2(float(i), 1.0)) * 0.1;
        float h = 0.3 + hash(vec2(float(i), 2.0)) * 0.4;
        float d = abs((uv.x - x) * aspect) - w;
        float v = smoothstep(0.0, 0.02, -d) * smoothstep(horizon, horizon + h, v_uv.y);
        ruin = max(ruin, v);
    }
    vec3 ruin_col = palette_ruin();

    vec3 col = mix(water_col, sky, sky_t);
    col = mix(col, ruin_col, ruin * 0.7);

    // faint rim highlight on ruin tops (catches the ambient amber)
    float rim = smoothstep(horizon + 0.35, horizon + 0.37, v_uv.y) * ruin;
    col += palette_accent() * rim * 0.06;

    // vignette
    float vig = 1.0 - 0.35 * length(v_uv);
    col *= vig;

    out_col = vec4(col, 1.0);
}