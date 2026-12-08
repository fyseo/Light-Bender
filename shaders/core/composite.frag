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

// --- Minimalist Monument Valley UI & Reticle (procedural, no assets) -------
uniform vec2 uResolution;
uniform vec2 uMouse;           // pixels, GL convention (origin bottom-left)
uniform float uHudExposure;    // 0..1 (legacy compat)
uniform float uHudDash;        // 0..1 (legacy compat)
uniform float uHudShow;        // 0 = minimal diegetic mode
uniform float uReticleShow;    // 1 = draw cursor reticle
uniform float uReticleBlocked; // 1 = cursor over lit floor
uniform float uReticleInteract;// 0..1 hover/grab/interact pulse
uniform float uReticleHurt;    // 0..1 taking light damage pulse

uniform float uUiVeil;         // 0..1 dark translucent curtain/transition fade
uniform float uUiPromptPulse;  // 0..1 pulsing geometric diamond cue (title/intro)
uniform float uUiPromptY;      // pixel Y for pulsing diamond cue
uniform float uUiPauseBtn;     // 1 = show top-left minimal pause glyph (||)
uniform float uUiPauseHover;   // 0..1 hover on top-left pause glyph
uniform float uUiTopBar;       // 0..1 top pause bar open amount
uniform float uUiTime;

const vec3 ASH = vec3(0.83, 0.86, 0.90);
const vec3 AMBER = vec3(0.95, 0.62, 0.28);
const vec3 RED = vec3(0.96, 0.26, 0.14);

float box_mask(vec2 p, vec2 lo, vec2 hi) {
    vec2 s = step(lo, p) * step(p, hi);
    return s.x * s.y;
}

// Interleaved gradient noise (Jimenez) for near-black backdrop dithering.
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

    // Sub-LSB dither masked by luminance so shadowed floor stays exact 0 (B.17).
    float dither_lum = max(c.r, max(c.g, c.b));
    float dither_mask = smoothstep(0.0, 1.5 / 255.0, dither_lum);
    c += (ign(gl_FragCoord.xy) - 0.5) * (1.0 / 255.0) * dither_mask;

    // Exposure warning: restrained border-only warm pulse.
    float border = smoothstep(0.32, 0.50, max(abs(uv.x), abs(uv.y)));
    c += vec3(0.36, 0.07, 0.02) * uWarn * border;

    vec2 px = vUV * uResolution;

    // --- Dark translucent veil (Title / Level Intro Curtain / Pause / Fade) -
    if (uUiVeil > 0.001) {
        vec3 veil_col = vec3(0.018, 0.022, 0.030);
        c = mix(c, veil_col, clamp(uUiVeil, 0.0, 1.0));
    }

    // --- Subtle pulsing geometric diamond cue (replaces "PRESS ENTER" text) -
    if (uUiPromptPulse > 0.001) {
        vec2 center = vec2(uResolution.x * 0.5, uUiPromptY);
        vec2 dp = abs(px - center);
        float diamond = dp.x + dp.y;
        float breathe = 0.65 + 0.35 * sin(uUiTime * 2.4);
        float outer_ring = smoothstep(1.4, 0.4, abs(diamond - (8.0 + 1.2 * breathe)));
        float inner_dot = smoothstep(3.2, 1.6, diamond);
        // Subtle horizontal hairlines flanking the diamond
        float line_y = smoothstep(1.0, 0.2, abs(px.y - center.y));
        float line_x = step(16.0, dp.x) * (1.0 - smoothstep(42.0, 74.0, dp.x));
        float hair = line_y * line_x * 0.28;
        float cue = clamp(outer_ring * 0.65 + inner_dot * 0.85 + hair, 0.0, 1.0);
        c = mix(c, ASH, cue * uUiPromptPulse * (0.45 + 0.45 * breathe));
    }

    // --- Minimal top pause bar (slides open from top when paused) -----------
    if (uUiTopBar > 0.001) {
        float bar_h = 56.0 * clamp(uUiTopBar, 0.0, 1.0);
        float in_bar = step(uResolution.y - bar_h, px.y);
        c = mix(c, vec3(0.024, 0.030, 0.042), in_bar * 0.88 * uUiTopBar);
        // Crisp 1 px architectural hairline along the bottom of the top bar
        float hairline = smoothstep(1.2, 0.2, abs(px.y - (uResolution.y - bar_h)));
        c = mix(c, ASH * 0.35, hairline * 0.45 * uUiTopBar);
    } else if (uUiPauseBtn > 0.5) {
        // Ultra-minimal top-left pause icon: two tiny vertical bars (||)
        vec2 icon_c = vec2(34.0, uResolution.y - 30.0);
        float b1 = box_mask(px, icon_c + vec2(-5.5, -7.5), icon_c + vec2(-2.5, 7.5));
        float b2 = box_mask(px, icon_c + vec2(2.5, -7.5), icon_c + vec2(5.5, 7.5));
        float glyph = clamp(b1 + b2, 0.0, 1.0);
        float alpha = mix(0.38, 0.85, clamp(uUiPauseHover, 0.0, 1.0));
        c = mix(c, ASH, glyph * alpha);
    }

    // --- Minimal geometric cursor reticle -----------------------------------
    if (uReticleShow > 0.5) {
        float d = length(px - uMouse);
        float hurt_pulse = uReticleHurt * (0.5 + 0.5 * sin(uUiTime * 16.0));
        float r_target = 6.5 + 3.0 * uReticleInteract - 1.8 * hurt_pulse;
        float ring = smoothstep(1.4, 0.5, abs(d - r_target));
        float dot_c = smoothstep(1.9, 0.6, d);
        vec3 base_rc = mix(ASH, AMBER, clamp(uReticleBlocked * 0.85, 0.0, 1.0));
        vec3 rc = mix(base_rc, RED, clamp(uReticleHurt * 0.85, 0.0, 1.0));
        float alpha = 0.55 + 0.30 * uReticleInteract + 0.25 * hurt_pulse;
        c = mix(c, rc, clamp((ring * 0.72 + dot_c * 0.90) * alpha, 0.0, 1.0));
    }

    FragColor = vec4(c, 1.0);
}
