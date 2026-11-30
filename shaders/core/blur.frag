#version 330 core

in vec2 vUV;
out vec4 FragColor;

uniform sampler2D uColor;
uniform vec2 uTexel;
uniform vec2 uDirection;

void main() {
    vec2 step = uTexel * uDirection;
    vec3 sum = texture(uColor, vUV).rgb * 0.227027;
    sum += (texture(uColor, vUV + step * 1.384615).rgb + texture(uColor, vUV - step * 1.384615).rgb) * 0.316216;
    sum += (texture(uColor, vUV + step * 3.230769).rgb + texture(uColor, vUV - step * 3.230769).rgb) * 0.070270;
    FragColor = vec4(sum, 1.0);
}
