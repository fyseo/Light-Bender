#version 330 core

in vec2 vUV;
out float FragEdge;

uniform sampler2D uDepth;
uniform sampler2D uNormalId;
uniform vec2 uResolution;
uniform float uNear;
uniform float uFar;
uniform float uThickness;

float linear_depth(float d) {
    float z = d * 2.0 - 1.0;
    return (2.0 * uNear * uFar) / (uFar + uNear - z * (uFar - uNear));
}

void main() {
    vec2 texel = (1.0 / uResolution) * uThickness;
    float dC = linear_depth(texture(uDepth, vUV).r);
    vec4 nC = texture(uNormalId, vUV);
    vec3 n0 = nC.xyz * 2.0 - 1.0;
    float e = 0.0;

    vec2 offsets[4] = vec2[4](vec2(1.0, 0.0), vec2(-1.0, 0.0), vec2(0.0, 1.0), vec2(0.0, -1.0));
    for (int i = 0; i < 4; ++i) {
        vec2 uv = vUV + offsets[i] * texel;
        float dN = linear_depth(texture(uDepth, uv).r);
        vec4 nN = texture(uNormalId, uv);
        vec3 n1 = nN.xyz * 2.0 - 1.0;

        float rel = abs(dC - dN) / max(dC, 0.001);
        float depthEdge = smoothstep(0.012, 0.035, rel);
        float normalEdge = 1.0 - smoothstep(0.80, 0.95, dot(n0, n1));
        float idEdge = step(0.5 / 255.0, abs(nC.a - nN.a));
        e = max(e, max(depthEdge, max(normalEdge, idEdge)));
    }

    FragEdge = e;
}
