#version 330 core

in vec2 vWorldXZ;
out vec4 fragColor;

uniform sampler2D uMask;
uniform vec2 uBoundsMin;
uniform vec2 uBoundsSize;

void main() {
    vec2 uv = (vWorldXZ - uBoundsMin) / uBoundsSize;
    fragColor = texture(uMask, uv);
}
