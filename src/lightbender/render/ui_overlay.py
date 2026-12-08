"""Immediate-mode screen-space shapes for the pause bar and settings panel.

The renderer already owns the composite pass and the text renderer owns
typography. This small module fills the gap between them: crisp filled and
stroked geometry in GL pixel coordinates (origin bottom-left) so icons do not
depend on the 5x7 font. Everything is procedural; no textures or assets.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from OpenGL import GL

from lightbender import config
from lightbender.engine.shader import Shader

Color = tuple[float, float, float]


class UiShapes:
    """Batched triangles in screen pixels."""

    def __init__(self, max_vertices: int = 65536) -> None:
        self.max_vertices = max(64, int(max_vertices))
        self._vertices = np.zeros((self.max_vertices, 6), dtype=np.float32)
        self._count = 0
        shader_dir = config.SHADER_DIR / "ui"
        self._shader = Shader(shader_dir / "ui.vert", shader_dir / "ui.frag")
        self._vao = int(GL.glGenVertexArrays(1))
        self._vbo = int(GL.glGenBuffers(1))

        GL.glBindVertexArray(self._vao)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self._vbo)
        GL.glBufferData(
            GL.GL_ARRAY_BUFFER, self._vertices.nbytes, None, GL.GL_DYNAMIC_DRAW
        )
        stride = 6 * np.dtype(np.float32).itemsize
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(
            0, 2, GL.GL_FLOAT, GL.GL_FALSE, stride, GL.ctypes.c_void_p(0)
        )
        GL.glEnableVertexAttribArray(1)
        GL.glVertexAttribPointer(
            1, 4, GL.GL_FLOAT, GL.GL_FALSE, stride, GL.ctypes.c_void_p(2 * 4)
        )
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)
        GL.glBindVertexArray(0)

    # -- build ---------------------------------------------------------------
    def begin(self) -> None:
        """Start a new frame of shapes."""
        self._count = 0

    @property
    def vertex_count(self) -> int:
        return self._count

    def _vertex(self, x: float, y: float, color: Color, alpha: float) -> None:
        if self._count >= self.max_vertices:
            return
        self._vertices[self._count] = (
            float(x),
            float(y),
            float(color[0]),
            float(color[1]),
            float(color[2]),
            float(alpha),
        )
        self._count += 1

    def _triangle(
        self,
        a: tuple[float, float],
        b: tuple[float, float],
        c: tuple[float, float],
        color: Color,
        alpha: float,
    ) -> None:
        self._vertex(*a, color, alpha)
        self._vertex(*b, color, alpha)
        self._vertex(*c, color, alpha)

    def _quad(
        self,
        a: tuple[float, float],
        b: tuple[float, float],
        c: tuple[float, float],
        d: tuple[float, float],
        color: Color,
        alpha: float,
    ) -> None:
        self._triangle(a, b, c, color, alpha)
        self._triangle(a, c, d, color, alpha)

    def rect(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        color: Color,
        alpha: float = 1.0,
    ) -> None:
        """Fill an axis-aligned rectangle."""
        if x0 > x1:
            x0, x1 = x1, x0
        if y0 > y1:
            y0, y1 = y1, y0
        self._quad((x0, y0), (x1, y0), (x1, y1), (x0, y1), color, alpha)

    def line(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        width: float,
        color: Color,
        alpha: float = 1.0,
    ) -> None:
        """Draw a line with the given pixel width."""
        dx = x1 - x0
        dy = y1 - y0
        length = math.hypot(dx, dy)
        if length <= 1e-5 or width <= 0.0:
            return
        nx = -dy / length * width * 0.5
        ny = dx / length * width * 0.5
        self._quad(
            (x0 + nx, y0 + ny),
            (x1 + nx, y1 + ny),
            (x1 - nx, y1 - ny),
            (x0 - nx, y0 - ny),
            color,
            alpha,
        )

    def polyline(
        self,
        points: list[tuple[float, float]],
        width: float,
        color: Color,
        alpha: float = 1.0,
        closed: bool = False,
    ) -> None:
        """Draw connected line segments."""
        if len(points) < 2:
            return
        for index in range(len(points) - 1):
            self.line(*points[index], *points[index + 1], width, color, alpha)
        if closed:
            self.line(*points[-1], *points[0], width, color, alpha)

    def frame(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        width: float,
        color: Color,
        alpha: float = 1.0,
    ) -> None:
        """Draw an unfilled rectangle."""
        self.polyline(
            [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
            width,
            color,
            alpha,
            closed=True,
        )

    def circle(
        self,
        cx: float,
        cy: float,
        radius: float,
        color: Color,
        alpha: float = 1.0,
        segments: int = 28,
    ) -> None:
        """Fill a circle."""
        if radius <= 0.0:
            return
        segments = max(6, segments)
        previous = (cx + radius, cy)
        for index in range(1, segments + 1):
            angle = math.tau * index / segments
            current = (cx + radius * math.cos(angle), cy + radius * math.sin(angle))
            self._triangle((cx, cy), previous, current, color, alpha)
            previous = current

    def ring(
        self,
        cx: float,
        cy: float,
        radius: float,
        width: float,
        color: Color,
        alpha: float = 1.0,
        segments: int = 40,
        start: float = 0.0,
        end: float = math.tau,
    ) -> None:
        """Draw a circular stroke, optionally as an arc."""
        if radius <= 0.0 or width <= 0.0:
            return
        segments = max(2, segments)
        inner = max(0.0, radius - width * 0.5)
        outer = radius + width * 0.5
        previous = (
            (cx + outer * math.cos(start), cy + outer * math.sin(start)),
            (cx + inner * math.cos(start), cy + inner * math.sin(start)),
        )
        for index in range(1, segments + 1):
            angle = start + (end - start) * index / segments
            current = (
                (cx + outer * math.cos(angle), cy + outer * math.sin(angle)),
                (cx + inner * math.cos(angle), cy + inner * math.sin(angle)),
            )
            self._quad(previous[0], current[0], current[1], previous[1], color, alpha)
            previous = current

    def arrow(
        self,
        cx: float,
        cy: float,
        direction: int,
        size: float,
        width: float,
        color: Color,
        alpha: float = 1.0,
    ) -> None:
        """Draw a chevron pointing left (-1) or right (+1)."""
        dx = size * direction
        self.line(cx - dx * 0.5, cy + size, cx + dx * 0.5, cy, width, color, alpha)
        self.line(cx + dx * 0.5, cy, cx - dx * 0.5, cy - size, width, color, alpha)

    # -- draw ----------------------------------------------------------------
    def draw(self, width: int, height: int) -> None:
        """Submit the accumulated triangles to the current framebuffer."""
        if self._count == 0:
            return
        previous_program = int(GL.glGetIntegerv(GL.GL_CURRENT_PROGRAM))
        previous_vao = int(GL.glGetIntegerv(GL.GL_VERTEX_ARRAY_BINDING))
        previous_array_buffer = int(GL.glGetIntegerv(GL.GL_ARRAY_BUFFER_BINDING))
        previous_blend = bool(GL.glIsEnabled(GL.GL_BLEND))
        previous_depth = bool(GL.glIsEnabled(GL.GL_DEPTH_TEST))
        previous_cull = bool(GL.glIsEnabled(GL.GL_CULL_FACE))
        previous_src_rgb = int(GL.glGetIntegerv(GL.GL_BLEND_SRC_RGB))
        previous_dst_rgb = int(GL.glGetIntegerv(GL.GL_BLEND_DST_RGB))
        previous_src_alpha = int(GL.glGetIntegerv(GL.GL_BLEND_SRC_ALPHA))
        previous_dst_alpha = int(GL.glGetIntegerv(GL.GL_BLEND_DST_ALPHA))
        previous_eq_rgb = int(GL.glGetIntegerv(GL.GL_BLEND_EQUATION_RGB))
        previous_eq_alpha = int(GL.glGetIntegerv(GL.GL_BLEND_EQUATION_ALPHA))

        try:
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendEquationSeparate(GL.GL_FUNC_ADD, GL.GL_FUNC_ADD)
            GL.glBlendFuncSeparate(
                GL.GL_SRC_ALPHA,
                GL.GL_ONE_MINUS_SRC_ALPHA,
                GL.GL_ONE,
                GL.GL_ONE_MINUS_SRC_ALPHA,
            )
            GL.glDisable(GL.GL_DEPTH_TEST)
            GL.glDisable(GL.GL_CULL_FACE)
            self._shader.use()
            self._shader.set_vec2(
                "uResolution", (float(max(1, width)), float(max(1, height)))
            )
            GL.glBindVertexArray(self._vao)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self._vbo)
            data = self._vertices[: self._count]
            GL.glBufferData(
                GL.GL_ARRAY_BUFFER, data.nbytes, data, GL.GL_DYNAMIC_DRAW
            )
            GL.glDrawArrays(GL.GL_TRIANGLES, 0, self._count)
        finally:
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, previous_array_buffer)
            GL.glBindVertexArray(previous_vao)
            GL.glUseProgram(previous_program)
            GL.glBlendFuncSeparate(
                previous_src_rgb,
                previous_dst_rgb,
                previous_src_alpha,
                previous_dst_alpha,
            )
            GL.glBlendEquationSeparate(previous_eq_rgb, previous_eq_alpha)
            (GL.glEnable if previous_blend else GL.glDisable)(GL.GL_BLEND)
            (GL.glEnable if previous_depth else GL.glDisable)(GL.GL_DEPTH_TEST)
            (GL.glEnable if previous_cull else GL.glDisable)(GL.GL_CULL_FACE)

    def reload_shaders(self) -> None:
        """Recompile the UI shader from disk (F5 path)."""
        self._shader.reload()

    def destroy(self) -> None:
        """Release owned GL objects."""
        if self._vbo:
            GL.glDeleteBuffers(1, [self._vbo])
            self._vbo = 0
        if self._vao:
            GL.glDeleteVertexArrays(1, [self._vao])
            self._vao = 0
        if self._shader.program:
            GL.glDeleteProgram(self._shader.program)
            self._shader.program = 0
