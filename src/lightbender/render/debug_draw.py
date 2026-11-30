"""World-space line rendering and shadow-system debug geometry."""
from __future__ import annotations

from math import atan2, ceil, cos, radians, sin
from pathlib import Path
from typing import Sequence

import glm
import numpy as np
from OpenGL import GL

from lightbender.engine.fbo import ColorTarget
from lightbender.engine.shader import Shader
from lightbender.render.shadow_volume import Cone, shadow_quads


Color = tuple[float, float, float]
Point3 = tuple[float, float, float]
Segment = tuple[Point3, Point3, Color]


class DebugLines:
    """World-space GL_LINES batch for the F2 overlay."""

    def __init__(self, max_lines: int = 4096) -> None:
        if max_lines < 0:
            raise ValueError("max_lines must be non-negative")
        self.max_lines = int(max_lines)
        self._line_count = 0
        self._vertices = np.empty((self.max_lines * 2, 6), dtype=np.float32)
        shader_dir = Path(__file__).resolve().parents[3] / "shaders" / "debug"
        self._shader = Shader(shader_dir / "line.vert", shader_dir / "line.frag")
        self._vao = int(GL.glGenVertexArrays(1))
        self._vbo = int(GL.glGenBuffers(1))

        GL.glBindVertexArray(self._vao)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self._vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, self._vertices.nbytes, None, GL.GL_DYNAMIC_DRAW)
        stride = 6 * np.dtype(np.float32).itemsize
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(0, 3, GL.GL_FLOAT, GL.GL_FALSE, stride, GL.ctypes.c_void_p(0))
        GL.glEnableVertexAttribArray(1)
        GL.glVertexAttribPointer(1, 3, GL.GL_FLOAT, GL.GL_FALSE, stride, GL.ctypes.c_void_p(3 * 4))
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
        GL.glBindVertexArray(0)

    def clear(self) -> None:
        self._line_count = 0

    def add(self, a, b, color) -> None:
        if self._line_count >= self.max_lines:
            return
        offset = self._line_count * 2
        self._vertices[offset] = (*a, *color)
        self._vertices[offset + 1] = (*b, *color)
        self._line_count += 1

    def draw(self, view, projection) -> None:
        if self._line_count == 0:
            return

        blend_enabled = bool(GL.glIsEnabled(GL.GL_BLEND))
        depth_enabled = bool(GL.glIsEnabled(GL.GL_DEPTH_TEST))
        cull_enabled = bool(GL.glIsEnabled(GL.GL_CULL_FACE))
        blend_src_rgb = int(GL.glGetIntegerv(GL.GL_BLEND_SRC_RGB))
        blend_dst_rgb = int(GL.glGetIntegerv(GL.GL_BLEND_DST_RGB))
        blend_src_alpha = int(GL.glGetIntegerv(GL.GL_BLEND_SRC_ALPHA))
        blend_dst_alpha = int(GL.glGetIntegerv(GL.GL_BLEND_DST_ALPHA))
        previous_program = int(GL.glGetIntegerv(GL.GL_CURRENT_PROGRAM))

        try:
            GL.glDisable(GL.GL_DEPTH_TEST)
            GL.glDisable(GL.GL_CULL_FACE)
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE)

            self._shader.use()
            self._shader.set_mat4("uView", view)
            self._shader.set_mat4("uProj", projection)
            GL.glBindVertexArray(self._vao)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self._vbo)
            used = self._line_count * 2
            data = self._vertices[:used]
            GL.glBufferSubData(GL.GL_ARRAY_BUFFER, 0, data.nbytes, data)
            GL.glDrawArrays(GL.GL_LINES, 0, used)
        finally:
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
            GL.glBindVertexArray(0)
            GL.glUseProgram(previous_program)
            GL.glBlendFuncSeparate(blend_src_rgb, blend_dst_rgb, blend_src_alpha, blend_dst_alpha)
            (GL.glEnable if blend_enabled else GL.glDisable)(GL.GL_BLEND)
            (GL.glEnable if depth_enabled else GL.glDisable)(GL.GL_DEPTH_TEST)
            (GL.glEnable if cull_enabled else GL.glDisable)(GL.GL_CULL_FACE)

    def destroy(self) -> None:
        if self._vbo:
            GL.glDeleteBuffers(1, [self._vbo])
            self._vbo = 0
        if self._vao:
            GL.glDeleteVertexArrays(1, [self._vao])
            self._vao = 0
        if self._shader.program:
            GL.glDeleteProgram(self._shader.program)
            self._shader.program = 0


def shadow_debug_lines(
    cones: Sequence[Cone], casters: Sequence[Sequence[tuple[float, float]]], bounds
) -> list[Segment]:
    """Return cone boundaries/arcs and shadow-quad outlines at ``y=0.35``."""
    result: list[Segment] = []
    cone_color: Color = (0.21, 0.94, 1.0)
    shadow_color: Color = (0.60, 0.42, 1.0)
    height = 0.35

    for cone in cones:
        facing_angle = atan2(cone.facing[1], cone.facing[0])
        half_angle = radians(max(0.0, cone.cone_deg) * 0.5)
        reach = max(0.0, cone.range)

        def point_at(angle: float) -> Point3:
            return (
                float(cone.pos[0] + reach * cos(angle)),
                height,
                float(cone.pos[1] + reach * sin(angle)),
            )

        origin: Point3 = (float(cone.pos[0]), height, float(cone.pos[1]))
        lower, upper = facing_angle - half_angle, facing_angle + half_angle
        result.append((origin, point_at(lower), cone_color))
        result.append((origin, point_at(upper), cone_color))

        # A few short chords keep narrow arcs visibly curved as well as meeting
        # the 15-degree maximum spacing for ordinary cones.
        arc_steps = max(1, ceil((upper - lower) / radians(3.0)))
        previous = point_at(lower)
        for step in range(1, arc_steps + 1):
            current = point_at(lower + (upper - lower) * step / arc_steps)
            result.append((previous, current, cone_color))
            previous = current

        for caster in casters:
            for quad in shadow_quads(caster, cone.pos, bounds):
                points = [(float(x), height, float(z)) for x, z in quad]
                for index in range(4):
                    result.append((points[index], points[(index + 1) % 4], shadow_color))

    return result


def _selftest() -> None:
    import glfw

    from lightbender.render.shadow_volume import Cone

    window = None
    lines = None
    target = None
    try:
        if not glfw.init():
            raise RuntimeError("glfw.init() failed")
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        window = glfw.create_window(256, 256, "Light-Bender debug draw self-test", None, None)
        if window is None:
            raise RuntimeError("could not create hidden OpenGL 3.3 core context")
        glfw.make_context_current(window)

        bounds = (-10.0, 10.0, -10.0, 10.0)
        cone = Cone((-4.0, 0.0), (1.0, 0.0), 50.0, 12.0)
        caster = [(0.0, -1.0), (1.0, -1.0), (1.0, 1.0), (0.0, 1.0)]
        segments = shadow_debug_lines([cone], [caster], bounds)
        assert len(segments) >= 10, f"expected at least 10 segments, got {len(segments)}"

        lines = DebugLines()
        for a, b, color in segments:
            lines.add(a, b, color)

        target = ColorTarget(
            256,
            256,
            internal=GL.GL_RGBA8,
            fmt=GL.GL_RGBA,
            dtype=GL.GL_UNSIGNED_BYTE,
            filter_mode=GL.GL_NEAREST,
        )
        target.bind()
        GL.glDrawBuffer(GL.GL_COLOR_ATTACHMENT0)
        GL.glClearColor(0.0, 0.0, 0.0, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        view = glm.lookAt(glm.vec3(0.0, 50.0, 0.0), glm.vec3(0.0, 0.0, 0.0), glm.vec3(0.0, 0.0, -1.0))
        projection = glm.ortho(-10.0, 10.0, -10.0, 10.0, -50.0, 50.0)
        lines.draw(view, projection)

        GL.glBindTexture(GL.GL_TEXTURE_2D, target.color)
        pixels = np.frombuffer(
            GL.glGetTexImage(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE), dtype=np.uint8
        ).reshape((-1, 4))
        non_black = int(np.count_nonzero(np.any(pixels[:, :3] != 0, axis=1)))
        assert non_black > 200, f"expected more than 200 non-black pixels, got {non_black}"
        error = GL.glGetError()
        assert error == GL.GL_NO_ERROR, f"OpenGL error 0x{int(error):04X}"
        print(f"DEBUGBUILD_TEST_OK segments={len(segments)} pixels={non_black}")
    finally:
        if lines is not None:
            lines.destroy()
        if target is not None:
            GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)
            GL.glDeleteFramebuffers(1, [target.fbo])
            GL.glDeleteTextures(1, [target.color])
        if window is not None:
            glfw.destroy_window(window)
        glfw.terminate()


if __name__ == "__main__":
    try:
        _selftest()
    except Exception as error:
        print(f"DEBUGBUILD_TEST_FAIL: {error}")
        raise SystemExit(1) from error
