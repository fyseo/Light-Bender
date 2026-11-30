#version 330 core

in vec2 vWorldXZ;
out vec4 fragColor;

uniform vec2 uPos;
uniform vec2 uFacing;
uniform float uConeDeg;
uniform float uRange;

void main() {
    vec2 delta = vWorldXZ - uPos;
    float distanceToLamp = length(delta);
    bool inside = distanceToLamp == 0.0;

    if (!inside && uRange > 0.0 && uConeDeg > 0.0 && distanceToLamp <= uRange) {
        float facingLength = length(uFacing);
        if (facingLength > 0.0) {
            float alignment = dot(delta / distanceToLamp, uFacing / facingLength);
            inside = alignment >= cos(radians(uConeDeg * 0.5));
        }
    }

    fragColor = inside ? vec4(1.0) : vec4(0.0);
}
