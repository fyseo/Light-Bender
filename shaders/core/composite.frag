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

    // Exposure warning: a border-only red pulse. Kept out of the centre so a
    // shadowed floor pixel stays at exactly 0 (the pure-black contract).
    float border = smoothstep(0.30, 0.50, max(abs(uv.x), abs(uv.y)));
    c += vec3(0.40, 0.05, 0.02) * uWarn * border;

    FragColor = vec4(c, 1.0);
}
