"""Backdrop variant generator."""
from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(r"C:\Users\ysmsb\Desktop\College\Semester 7\ComputerGraphics_ECE4701\Project")
sys.path.insert(0, str(ROOT / "src"))
import glfw
import moderngl
import numpy as np
from PIL import Image
CAPTURES = ROOT / "captures"
CAPTURES.mkdir(exist_ok=True)
WIDTH, HEIGHT = 1600, 900
QUAD_VERT = """#version 330 core
in vec2 in_pos;
out vec2 v_uv;
uniform mat4 uView;
uniform mat4 uProj;
uniform vec3 uCameraPos;
void main() {
    v_uv = in_pos * 0.5 + 0.5;
    mat3 camera_to_world = transpose(mat3(uView));
    vec3 right = camera_to_world * vec3(1.0, 0.0, 0.0);
    vec3 up = camera_to_world * vec3(0.0, 1.0, 0.0);
    vec3 forward = camera_to_world * vec3(0.0, 0.0, -1.0);
    float depth = 100.0;
    vec3 world_pos = uCameraPos + forward * depth
        + right * in_pos.x * depth / uProj[0][0]
        + up * in_pos.y * depth / uProj[1][1];
    gl_Position = uProj * uView * vec4(world_pos, 1.0);
}"""
MIST_VARIANTS = {
    "ground_hug": """float mist(vec2 uv, float t, float y_world, vec3 light_dir) {
    float density = exp(-abs(y_world) * 0.65) * 0.75;
    vec2 p = uv * 8.0 + vec2(t * 0.015, t * 0.008);
    float n = 0.50 * hash(floor(p)) + 0.30 * hash(floor(p * 2.0)) + 0.20 * hash(floor(p * 4.0));
    return smoothstep(0.25, 0.70, n) * density;
}""",
    "suspended_layers": """float mist(vec2 uv, float t, float y_world, vec3 light_dir) {
    float band0 = exp(-pow((y_world - 0.8) * 1.2, 2.0));
    float band1 = exp(-pow((y_world - 2.7) * 0.8, 2.0));
    float band2 = exp(-pow((y_world - 5.0) * 0.55, 2.0));
    float m = band0 * layer(uv, t, 5.0, 0.02, 0.01) * 0.55;
    m += band1 * layer(uv, t, 3.5, 0.01, 0.015) * 0.50;
    m += band2 * layer(uv, t, 2.5, 0.005, 0.02) * 0.40;
    return clamp(m, 0.0, 0.85);
}
float layer(vec2 uv, float t, float scale, float sx, float sy) {
    vec2 p = uv * scale + vec2(t * sx, t * sy);
    float n = 0.50 * hash(floor(p)) + 0.25 * hash(floor(p * 2.0)) + 0.12 * hash(floor(p * 4.0));
    return smoothstep(0.25, 0.70, n);
}""",
    "reactive_thin": """float mist(vec2 uv, float t, float y_world, vec3 light_dir) {
    vec2 p = uv * 7.0 + vec2(t * 0.01, 0.0);
    float n = 0.50 * hash(floor(p)) + 0.25 * hash(floor(p * 2.0)) + 0.12 * hash(floor(p * 4.0));
    float ribbon = exp(-pow((y_world - 1.2) * 2.8, 2.0));
    return smoothstep(0.30, 0.72, n) * ribbon * 0.34;
}""",
    "volumetric_shafts": """float mist(vec2 uv, float t, float y_world, vec3 light_dir) {
    float density = exp(-abs(y_world) * 0.5) * 0.6;
    vec2 p = uv * 8.0 + vec2(t * 0.012, t * 0.006);
    float n = 0.50 * hash(floor(p)) + 0.25 * hash(floor(p * 2.0)) + 0.12 * hash(floor(p * 4.0));
    float base = smoothstep(0.28, 0.70, n) * density * 0.55;
    float shaft = pow(max(0.0, dot(normalize(uv - vec2(0.0, -0.5)), normalize(light_dir.xz))), 9.0) * 0.45;
    return clamp(base + shaft * density, 0.0, 0.8);
}""",
}
WATER_VARIANTS = {
    "mirror_black": """vec3 water_color(float n, float y_world, vec3 sky_horizon) {
    float fresnel = pow(1.0 - n, 3.0);
    vec3 reflection = mix(sky_horizon, vec3(0.01, 0.01, 0.015), fresnel);
    float rim = smoothstep(0.92, 1.0, n);
    return mix(reflection, vec3(0.95, 0.65, 0.25) * 0.3, rim);
}""",
    "living_surface": """vec3 water_color(float n, float y_world, vec3 sky_horizon) {
    float swell = 0.03 * sin(y_world * 0.5 + u_time * 0.08);
    float ripple = 0.008 * sin(u_time * 2.0 + y_world * 12.0) * sin(u_time * 1.7 + y_world * 9.0);
    float n2 = n + swell + ripple;
    vec3 deep = vec3(0.01, 0.012, 0.015);
    vec3 shallow = vec3(0.03, 0.04, 0.06);
    vec3 col = mix(deep, shallow, n2);
    float spec = pow(max(0.0, 1.0 - n2), 8.0) * 0.4;
    return col + vec3(0.95, 0.65, 0.25) * spec;
}""",
    "deep_opaque": """vec3 water_color(float n, float y_world, vec3 sky_horizon) {
    vec3 abyss = vec3(0.005, 0.008, 0.01);
    vec3 silt = vec3(0.02, 0.025, 0.035);
    float murk = smoothstep(0.1, 0.6, n);
    return mix(abyss, silt, murk);
}""",
    "petrol_sheen": """vec3 water_color(float n, float y_world, vec3 sky_horizon) {
    vec3 deep = vec3(0.01, 0.03, 0.03);
    vec3 shallow = vec3(0.02, 0.07, 0.08);
    float iridescence = 0.05 * sin(y_world * 8.0 + u_time * 0.1);
    vec3 col = mix(deep, shallow, n + iridescence);
    float film = pow(smoothstep(0.85, 1.0, n), 4.0);
    col += vec3(0.1, 0.3, 0.2) * film;
    return col;
}""",
}
FRAG_TEMPLATE = """#version 330 core
in vec2 v_uv;
out vec4 out_col;
uniform float u_time;
uniform vec2 u_res;
uniform mat4 uView;
uniform mat4 uProj;
uniform vec3 uCameraPos;
uniform vec3 uLightDir;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float layer(vec2 uv, float t, float scale, float sx, float sy);
{MIST_FN}
{WATER_FN}
vec3 palette_sky(float y) { return mix(vec3(0.04, 0.05, 0.07), vec3(0.08, 0.10, 0.14), y); }
vec3 palette_ruin() { return vec3(0.12, 0.14, 0.17); }
vec3 palette_accent() { return vec3(0.95, 0.65, 0.25); }
void main() {
    float aspect = u_res.x / u_res.y;
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= aspect;
    float horizon = 0.45;
    float sky_t = smoothstep(horizon, 1.0, v_uv.y);
    float water_t = smoothstep(0.0, horizon, v_uv.y);
    float y_world = (v_uv.y - horizon) * 20.0;
    vec3 sky = palette_sky(sky_t);
    float mist_amt = mist(uv, u_time, y_world, uLightDir);
    sky = mix(sky, vec3(0.15, 0.18, 0.22), mist_amt * 0.55);
    vec2 wuv = uv; wuv.y = (wuv.y - horizon) / (0.0 - horizon);
    float water_n = water_t;
    vec3 water_col = water_color(water_n, y_world, palette_sky(0.0));
    float ruin = 0.0;
    for (int i = 0; i < 5; i++) {
        float x = hash(vec2(float(i), 0.0)) * 2.0 - 1.0;
        float w = 0.15 + hash(vec2(float(i), 1.0)) * 0.1;
        float h = 0.3 + hash(vec2(float(i), 2.0)) * 0.4;
        float d = abs((uv.x - x) * aspect) - w;
        float v = smoothstep(0.0, 0.02, -d) * smoothstep(horizon, horizon + h, v_uv.y);
        ruin = max(ruin, v);
    }
    vec3 ruin_col = palette_ruin();
    vec3 col = mix(water_col, sky, sky_t);
    col = mix(col, ruin_col, ruin * 0.7);
    col = mix(col, vec3(0.12, 0.16, 0.20), mist_amt * 0.35);
    float rim = smoothstep(horizon + 0.35, horizon + 0.37, v_uv.y) * ruin;
    col += palette_accent() * rim * 0.06;
    float vig = 1.0 - 0.35 * length(v_uv);
    col *= vig;
    out_col = vec4(col, 1.0);
}"""
def render_variant(mist_name, water_name, cam_pos, out_path):
    if not glfw.init(): raise RuntimeError("glfw init failed")
    glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
    glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
    glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
    glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
    win = glfw.create_window(WIDTH, HEIGHT, "variant", None, None)
    if not win: glfw.terminate(); raise RuntimeError("window create failed")
    glfw.make_context_current(win)
    ctx = moderngl.create_context()
    mist_fn = MIST_VARIANTS[mist_name]
    water_fn = WATER_VARIANTS[water_name]
    frag = FRAG_TEMPLATE.replace("{MIST_FN}", mist_fn).replace("{WATER_FN}", water_fn)
    prog = ctx.program(vertex_shader=QUAD_VERT, fragment_shader=frag)
    quad = ctx.buffer(np.array([-1,-1, 1,-1, -1,1, 1,1], dtype="f4"))
    vao = ctx.vertex_array(prog, [(quad, "2f", "in_pos")])
    from lightbender.engine.camera import Camera

    import glm

    camera = Camera()
    camera.snap_to(glm.vec3(cam_pos[0], 0.9, cam_pos[1]))
    eye = camera.eye()
    view = camera.view()
    proj = camera.projection(WIDTH / HEIGHT)
    uniforms = {
        "u_time": 2.0,
        "u_res": (float(WIDTH), float(HEIGHT)),
        "uView": tuple(
            float(view[column][row]) for column in range(4) for row in range(4)
        ),
        "uProj": tuple(
            float(proj[column][row]) for column in range(4) for row in range(4)
        ),
        "uCameraPos": (eye.x, eye.y, eye.z),
        "uLightDir": (0.65, 0.2, 0.45),
    }
    for name, value in uniforms.items():
        if name in prog:
            prog[name].value = value
    ctx.clear(0.0, 0.0, 0.0, 1.0)
    vao.render(moderngl.TRIANGLE_STRIP)
    data = ctx.screen.read(components=3, alignment=1)
    img = Image.frombytes("RGB", (WIDTH, HEIGHT), data)
    img = img.transpose(Image.FLIP_TOP_BOTTOM)
    img.save(str(out_path))
    print(f"  wrote {out_path.name}")
    vao.release(); prog.release(); glfw.destroy_window(win); glfw.terminate()
if __name__ == "__main__":
    mist_names = list(MIST_VARIANTS.keys())
    water_names = list(WATER_VARIANTS.keys())
    cameras = [(-6.0, -6.0), (10.0, 10.0), (0.0, 0.0)]
    for mist in mist_names:
        for water in water_names:
            for i, cam in enumerate(cameras):
                name = f"backdrop_var_{mist}_{water}_cam{i}.png"
                render_variant(mist, water, cam, CAPTURES / name)
    print(f"Done. {len(mist_names)*len(water_names)*len(cameras)} images in captures/")