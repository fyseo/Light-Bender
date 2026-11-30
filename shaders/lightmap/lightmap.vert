#version 330 core

layout (location = 0) in vec2 aWorldXZ;

uniform mat4 uWorldToClip;
out vec2 vWorldXZ;

void main() {
    vWorldXZ = aWorldXZ;
    gl_Position = uWorldToClip * vec4(aWorldXZ.x, aWorldXZ.y, 0.0, 1.0);
}
