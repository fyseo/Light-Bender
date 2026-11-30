#version 330 core

in vec2 vUV;
out vec4 FragColor;

uniform sampler2D uColor;
uniform float uThreshold;
uniform float uKnee;

void main() {
    vec3 c = texture(uColor, vUV).rgb;
    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
    float knee = max(uKnee, 1e-4);
    float soft = clamp(l - uThreshold + knee, 0.0, 2.0 * knee);
    soft = soft * soft / (4.0 * knee);
    float contrib = max(soft, l - uThreshold) / max(l, 1e-4);
    FragColor = vec4(c * contrib, 1.0);
}
