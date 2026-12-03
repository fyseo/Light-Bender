#version 330 core
in vec2 in_pos;
out vec3 v_world_pos;

uniform mat4 uView;
uniform mat4 uProj;
uniform vec3 uCameraPos;

void main() {
    mat3 camera_to_world = transpose(mat3(uView));
    vec3 right = camera_to_world * vec3(1.0, 0.0, 0.0);
    vec3 up = camera_to_world * vec3(0.0, 1.0, 0.0);
    vec3 forward = camera_to_world * vec3(0.0, 0.0, -1.0);
    float depth = 100.0;
    vec3 world_pos = uCameraPos + forward * depth
        + right * in_pos.x * depth / uProj[0][0]
        + up * in_pos.y * depth / uProj[1][1];

    // Pass the unnormalised world position: normalising per vertex makes the
    // two quad triangles interpolate different direction fields and leaves a
    // visible diagonal seam. The fragment shader normalises per pixel instead.
    v_world_pos = world_pos;
    gl_Position = uProj * uView * vec4(world_pos, 1.0);
}
