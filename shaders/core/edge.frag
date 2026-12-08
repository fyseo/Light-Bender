#version 330 core

in vec2 vUV;
out float FragEdge;

uniform sampler2D uDepth;
uniform sampler2D uNormalId;
uniform vec2 uResolution;
uniform float uNear;
uniform float uFar;
uniform float uThickness;
uniform float uWallFade;

float linear_depth(float d) {
    float z = d * 2.0 - 1.0;
    return (2.0 * uNear * uFar) / (uFar + uNear - z * (uFar - uNear));
}

bool isPlayerEntity(float id) {
    // Exclude player cloak, scarf, tendrils, and wake (IDs 900..949) from
    // harsh black wireframe/facet lines so the shadow figure blends smoothly
    // with the floor and reads as organic living shadow, not an origami cone.
    return (id >= 900.0 && id < 950.0);
}

void main() {
    vec2 texel = (1.0 / uResolution) * uThickness;
    float dC = linear_depth(texture(uDepth, vUV).r);
    vec4 nC = texture(uNormalId, vUV);
    vec3 n0 = nC.xyz * 2.0 - 1.0;
    float e = 0.0;

    bool centerIsWall = (nC.a >= 10.0 && nC.a < 100.0);
    bool centerIsBackdrop = (dC >= uFar * 0.99);
    bool centerIsPlayer = isPlayerEntity(nC.a);
    float mistSoften = clamp(uWallFade / 1.2, 0.0, 1.0);

    vec2 offsets[4] = vec2[4](vec2(1.0, 0.0), vec2(-1.0, 0.0), vec2(0.0, 1.0), vec2(0.0, -1.0));
    for (int i = 0; i < 4; ++i) {
        vec2 uv = vUV + offsets[i] * texel;
        float dN = linear_depth(texture(uDepth, uv).r);
        vec4 nN = texture(uNormalId, uv);
        vec3 n1 = nN.xyz * 2.0 - 1.0;

        if (centerIsPlayer || isPlayerEntity(nN.a)) {
            continue;
        }

        float rel = abs(dC - dN) / max(dC, 0.001);
        float depthEdge = smoothstep(0.012, 0.035, rel);
        float normalEdge = 1.0 - smoothstep(0.80, 0.95, dot(n0, n1));
        float idEdge = step(0.5 / 255.0, abs(nC.a - nN.a));
        float sampleEdge = max(depthEdge, max(normalEdge, idEdge));

        // When wall mist-fading is active, soften the dark outline along the
        // exterior wall-to-backdrop silhouette so mist-blended walls do not
        // show a hard black border floating in the fog.
        bool neighborIsWall = (nN.a >= 10.0 && nN.a < 100.0);
        bool neighborIsBackdrop = (dN >= uFar * 0.99);
        if (mistSoften > 0.0 && ((centerIsWall && neighborIsBackdrop) || (centerIsBackdrop && neighborIsWall))) {
            sampleEdge *= (1.0 - mistSoften);
        }

        e = max(e, sampleEdge);
    }

    FragEdge = e;
}
