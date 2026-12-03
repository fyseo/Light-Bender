#version 330 core

in vec2 vUV;
out vec4 FragColor;

uniform sampler2D uColor;
uniform sampler2D uEdge;
uniform sampler2D uBloom;
uniform float uExposure;
uniform float uBloomStrength;
uniform float uEdgeStrength;
uniform float uVignette;
uniform vec3 uTint;
uniform float uWarn;

// --- HUD (screen space, procedural, no assets) -----------------------------
uniform vec2 uResolution;
uniform vec2 uMouse;        // pixels, GL convention (origin bottom-left)
uniform float uHudExposure; // 0..1
uniform float uHudDash;     // 0..1 dash recharge
uniform float uHudShow;     // 0 = no HUD
uniform float uReticleBlocked;

const vec3 CYAN = vec3(0.21, 0.94, 1.0);
const vec3 AMBER = vec3(1.0, 0.70, 0.36);
const vec3 RED = vec3(1.0, 0.22, 0.10);

float box_mask(vec2 p, vec2 lo, vec2 hi) {
    vec2 s = step(lo, p) * step(p, hi);
    return s.x * s.y;
}

// Interleaved gradient noise (Jimenez). Used only for dithering: the backdrop
// is so dark that an 8-bit framebuffer leaves the smooth fog/water gradient as
// a handful of flat plates with visible contour edges.
float ign(vec2 p) {
    return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715))));
}

void main() {
    vec3 c = texture(uColor, vUV).rgb;
    float edge = texture(uEdge, vUV).r;
    c *= (1.0 - edge * uEdgeStrength);
    c += texture(uBloom, vUV).rgb * uBloomStrength;

    // ACES approximation
    c *= uExposure;
    c = (c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14);
    c = pow(clamp(c, 0.0, 1.0), vec3(1.0 / 2.2));

    c = mix(c, c * uTint, 0.35);

    vec2 uv = vUV - 0.5;
    c *= 1.0 - dot(uv, uv) * uVignette;

    // Dither the tonemapped result by less than one 8-bit step. Masked by
    // luminance so an exactly-black shadowed floor pixel stays at exactly 0
    // (the pure-black contract, RULES B.17). Without this the near-black basin
    // shows quantisation contour plates that read as fake geometry.
    float dither_lum = max(c.r, max(c.g, c.b));
    float dither_mask = smoothstep(0.0, 1.5 / 255.0, dither_lum);
    c += (ign(gl_FragCoord.xy) - 0.5) * (1.0 / 255.0) * dither_mask;

    // Exposure warning: a border-only red pulse. Kept out of the centre so a
    // shadowed floor pixel stays at exactly 0 (the pure-black contract).
    float border = smoothstep(0.30, 0.50, max(abs(uv.x), abs(uv.y)));
    c += vec3(0.40, 0.05, 0.02) * uWarn * border;

    if (uHudShow > 0.5) {
        vec2 px = vUV * uResolution;

        // --- exposure bar, bottom left ------------------------------------
        vec2 barLo = vec2(28.0, 26.0);
        vec2 barHi = barLo + vec2(360.0, 9.0);
        float body = box_mask(px, barLo, barHi);
        float frame = box_mask(px, barLo - 1.5, barHi + 1.5) - body;
        float e = clamp(uHudExposure, 0.0, 1.0);

        vec3 barColor = e < 0.5
            ? mix(RED, AMBER, e / 0.5)
            : mix(AMBER, CYAN, (e - 0.5) / 0.5);

        float filled = step(px.x, barLo.x + (barHi.x - barLo.x) * e) * body;
        c = mix(c, c * 0.25, body);
        c += barColor * filled * 0.95;
        c += vec3(0.55, 0.72, 0.85) * frame * 0.35;

        // --- dash recharge pip, directly under the bar --------------------
        vec2 pipLo = vec2(28.0, 14.0);
        vec2 pipHi = pipLo + vec2(120.0, 3.0);
        float pip = box_mask(px, pipLo, pipHi);
        float pipFill = step(px.x, pipLo.x + (pipHi.x - pipLo.x) * clamp(uHudDash, 0.0, 1.0)) * pip;
        c = mix(c, c * 0.35, pip);
        c += mix(vec3(0.22, 0.30, 0.40), CYAN, step(0.999, uHudDash)) * pipFill;

        // --- cursor reticle ----------------------------------------------
        float d = length(px - uMouse);
        float ring = smoothstep(1.9, 1.1, abs(d - 7.0));
        float dot4 = smoothstep(2.2, 0.6, d);
        vec3 rc = mix(CYAN, RED, clamp(uReticleBlocked, 0.0, 1.0));
        c += rc * (ring * 0.9 + dot4 * 0.7);
    }

    FragColor = vec4(c, 1.0);
}
