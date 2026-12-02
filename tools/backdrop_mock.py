"""Backdrop mood mocks using the game's renderer (no extra deps).

Run:  $env:PYTHONPATH="src"; .\.venv\Scripts\python.exe tools/backdrop_mock.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(r"C:\Users\ysmsb\Desktop\College\Semester 7\ComputerGraphics_ECE4701\Project")
sys.path.insert(0, str(ROOT / "src"))

import moderngl
import numpy as np
from lightbender import config

CAPTURES = ROOT / "captures"
CAPTURES.mkdir(exist_ok=True)

WIDTH, HEIGHT = 1600, 900

QUAD_VERT = """
#version 330 core
in vec2 in_pos;
out vec2 v_uv;
void main() { v_uv = in_pos * 0.5 + 0.5; gl_Position = vec4(in_pos, 0.0, 1.0); }
"""

FRAG = """
#version 330 core
in vec2 v_uv;
out vec4 out_col;
uniform float u_time;
uniform vec2 u_res;
uniform int u_variant;

float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }

float mist(vec2 uv, float t, float speed, float scale, float alpha) {
    vec2 p = uv * scale + vec2(t * speed, 0.0);
    float n = 0.50 * hash(floor(p)) + 0.25 * hash(floor(p * 2.0)) + 0.12 * hash(floor(p * 4.0));
    return smoothstep(0.45, 0.55, n) * alpha;
}
float water(vec2 uv, float t) {
    float d = 0.0;
    for (int i = 0; i < 3; i++) {
        float f = 1.5 + float(i) * 0.7;
        float s = 0.03 + float(i) * 0.01;
        d += s * sin(f * uv.y + t * 0.15 + hash(vec2(uv.x * 0.1, float(i))) * 6.28);
    }
    return d;
}
vec3 palette_sky(int v, float y) {
    if (v == 0) return mix(vec3(0.04, 0.05, 0.07), vec3(0.08, 0.10, 0.14), y);
    if (v == 1) return mix(vec3(0.02, 0.07, 0.07), vec3(0.05, 0.12, 0.14), y);
    if (v == 2) return mix(vec3(0.03, 0.03, 0.03), vec3(0.10, 0.10, 0.10), y);
    return mix(vec3(0.06, 0.04, 0.03), vec3(0.12, 0.08, 0.06), y);
}
vec3 palette_water(int v, float n) {
    if (v == 0) return mix(vec3(0.01, 0.015, 0.02), vec3(0.03, 0.04, 0.06), n);
    if (v == 1) return mix(vec3(0.01, 0.03, 0.03), vec3(0.02, 0.07, 0.08), n);
    if (v == 2) return mix(vec3(0.01, 0.01, 0.01), vec3(0.06, 0.06, 0.06), n);
    return mix(vec3(0.015, 0.01, 0.005), vec3(0.05, 0.03, 0.02), n);
}
vec3 palette_ruin(int v) {
    if (v == 0) return vec3(0.12, 0.14, 0.17);
    if (v == 1) return vec3(0.10, 0.15, 0.15);
    if (v == 2) return vec3(0.18, 0.18, 0.18);
    return vec3(0.18, 0.14, 0.11);
}
vec3 palette_accent(int v) {
    if (v == 0) return vec3(0.95, 0.65, 0.25);
    if (v == 1) return vec3(0.85, 0.55, 0.20);
    if (v == 2) return vec3(0.80, 0.80, 0.90);
    return vec3(0.95, 0.70, 0.30);
}
void main() {
    float aspect = u_res.x / u_res.y;
    vec2 uv = v_uv * 2.0 - 1.0;
    uv.x *= aspect;
    float horizon = 0.45;
    float sky_t = smoothstep(horizon, 1.0, v_uv.y);
    float water_t = smoothstep(0.0, horizon, v_uv.y);
    vec3 sky = palette_sky(u_variant, sky_t);
    float mist_amt = mist(uv * 0.5, u_time, 0.02, 6.0, 0.18) + mist(uv * 0.2, u_time, 0.05, 3.0, 0.10);
    sky = mix(sky, vec3(0.02, 0.02, 0.03), mist_amt * 0.6);
    vec2 wuv = uv;
    wuv.y = (wuv.y - horizon) / (0.0 - horizon);
    float ripple = water(wuv, u_time);
    float water_n = smoothstep(0.0, 1.0, wuv.y + ripple * 0.02);
    vec3 water_col = palette_water(u_variant, water_n);
    float ruin = 0.0;
    for (int i = 0; i < 5; i++) {
        float x = hash(vec2(float(i), 0.0)) * 2.0 - 1.0;
        float w = 0.15 + hash(vec2(float(i), 1.0)) * 0.1;
        float h = 0.3 + hash(vec2(float(i), 2.0)) * 0.4;
        float d = abs((uv.x - x) * aspect) - w;
        float v = smoothstep(0.0, 0.02, -d) * smoothstep(horizon, horizon + h, v_uv.y);
        ruin = max(ruin, v);
    }
    vec3 ruin_col = palette_ruin(u_variant);
    vec3 col = mix(water_col, sky, sky_t);
    col = mix(col, ruin_col, ruin * 0.7);
    float rim = smoothstep(horizon + 0.35, horizon + 0.37, v_uv.y) * ruin;
    col += palette_accent(u_variant) * rim * 0.06;
    float vig = 1.0 - 0.35 * length(v_uv);
    col *= vig;
    out_col = vec4(col, 1.0);
}
"""

def render_variant(variant: int, path: Path):
    # headless GL context via moderngl (already a dependency of the project)
    import glfw
    if not glfw.init():
        raise RuntimeError("glfw init failed")
    glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
    glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
    glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
    glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
    win = glfw.create_window(WIDTH, HEIGHT, "mock", None, None)
    if not win:
        glfw.terminate()
        raise RuntimeError("window create failed")
    glfw.make_context_current(win)

    ctx = moderngl.create_context()
    prog = ctx.program(vertex_shader=QUAD_VERT, fragment_shader=FRAG)
    quad = ctx.buffer(np.array([-1,-1, 1,-1, -1,1, 1,1], dtype='f4'))
    vao = ctx.vertex_array(prog, [(quad, '2f', 'in_pos')])

    prog['u_res'].value = (WIDTH, HEIGHT)
    prog['u_variant'].value = variant
    prog['u_time'].value = 2.0

    ctx.clear(0.0, 0.0, 0.0, 1.0)
    vao.render(moderngl.TRIANGLE_STRIP)

    # read back
    data = ctx.screen.read(components=3, alignment=1)
    from PIL import Image
    img = Image.frombytes('RGB', (WIDTH, HEIGHT), data)
    img = img.transpose(Image.FLIP_TOP_BOTTOM)
    img.save(str(path))
    print(f"  wrote {path.name}")

    vao.release()
    prog.release()
    glfw.destroy_window(win)
    glfw.terminate()


if __name__ == "__main__":
    names = ["cold_slate", "petrol_teal", "near_mono", "warm_dusk"]
    for i, name in enumerate(names):
        render_variant(i, CAPTURES / f"backdrop_mock_{name}.png")
    print("Done. Open captures/backdrop_mock_*.png")
