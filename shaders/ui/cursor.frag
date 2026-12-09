#version 330 core

// Menu cursor: the same anti-aliased ring + dot the composite pass draws
// in play, replayed over the finished frame so menus keep one cursor shape.

in vec2 vUV;
out vec4 FragColor;

uniform vec2 uResolution;
uniform vec2 uMouse;      // pixels, GL convention (origin bottom-left)
uniform float uInteract;  // 0..1 hover growth
uniform float uBlocked;   // 1 = over lit floor (play only; 0 in menus)
uniform float uHurt;      // 0..1 light-damage pulse
uniform float uTime;

const vec3 ASH = vec3(0.83, 0.86, 0.90);
const vec3 AMBER = vec3(0.95, 0.62, 0.28);
const vec3 RED = vec3(0.96, 0.26, 0.14);

void main() {
    vec2 px = vUV * uResolution;
    float d = length(px - uMouse);
    float hurt_pulse = uHurt * (0.5 + 0.5 * sin(uTime * 16.0));
    float r_target = 6.5 + 3.0 * uInteract - 1.8 * hurt_pulse;
    float ring = smoothstep(1.4, 0.5, abs(d - r_target));
    float dot_c = smoothstep(1.9, 0.6, d);
    vec3 base_rc = mix(ASH, AMBER, clamp(uBlocked * 0.85, 0.0, 1.0));
    vec3 rc = mix(base_rc, RED, clamp(uHurt * 0.85, 0.0, 1.0));
    float alpha = clamp(
        (ring * 0.72 + dot_c * 0.90)
            * (0.55 + 0.30 * uInteract + 0.25 * hurt_pulse),
        0.0,
        1.0
    );
    if (alpha < 0.003) {
        discard;
    }
    FragColor = vec4(rc, alpha);
}
