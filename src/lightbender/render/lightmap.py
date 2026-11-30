"""GPU lightmap generation for the game's top-down XZ lighting plane."""
from __future__ import annotations

from pathlib import Path
from typing import Sequence

import glm
import numpy as np
from OpenGL import GL

from lightbender import config
from lightbender.engine.shader import Shader
from lightbender.render.shadow_volume import lamp_lights, shadow_quads


class LightmapSystem:
    """Render additive cone lighting and shadow masks into a room texture."""

    def __init__(self, bounds: tuple[float, float, float, float], size: int = 1024) -> None:
        self.bounds = tuple(float(value) for value in bounds)
        self.size = int(size)
        if self.size <= 0:
            raise ValueError("lightmap size must be positive")
        xmin, xmax, zmin, zmax = self.bounds
        if xmax <= xmin or zmax <= zmin:
            raise ValueError("lightmap bounds must have positive width and height")
        self._projection = glm.ortho(xmin, xmax, zmin, zmax, -1.0, 1.0)
        self._shader_dir = config.SHADER_DIR / "lightmap"

        self._vao = int(GL.glGenVertexArrays(1))
        self._vbo = int(GL.glGenBuffers(1))
        GL.glBindVertexArray(self._vao)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self._vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, 0, None, GL.GL_DYNAMIC_DRAW)
        GL.glEnableVertexAttribArray(0)
        GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, 2 * 4, GL.ctypes.c_void_p(0))
        GL.glBindVertexArray(0)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)

        self._room_texture, self._room_fbo = self._make_target(GL.GL_LINEAR)
        self._temp_texture, self._temp_fbo = self._make_target(GL.GL_NEAREST)

        self._cone_shader = Shader(self._shader_dir / "lightmap.vert", self._shader_dir / "cone.frag")
        self._shadow_shader = Shader(self._shader_dir / "lightmap.vert", self._shader_dir / "shadow.frag")
        self._accumulate_shader = Shader(self._shader_dir / "lightmap.vert", self._shader_dir / "accumulate.frag")

    def _make_target(self, filtering: int) -> tuple[int, int]:
        texture = int(GL.glGenTextures(1))
        GL.glBindTexture(GL.GL_TEXTURE_2D, texture)
        GL.glTexImage2D(
            GL.GL_TEXTURE_2D,
            0,
            GL.GL_RGBA16F,
            self.size,
            self.size,
            0,
            GL.GL_RGBA,
            GL.GL_FLOAT,
            None,
        )
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, filtering)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, filtering)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)

        framebuffer = int(GL.glGenFramebuffers(1))
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, framebuffer)
        GL.glFramebufferTexture2D(
            GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, texture, 0
        )
        status = GL.glCheckFramebufferStatus(GL.GL_FRAMEBUFFER)
        if status != GL.GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"lightmap framebuffer is incomplete: 0x{status:04x}")
        return texture, framebuffer

    @property
    def texture(self) -> int:
        """OpenGL texture id for the LINEAR-filtered room lightmap."""
        return self._room_texture

    def world_to_uv(self, p: tuple[float, float]) -> tuple[float, float]:
        xmin, xmax, zmin, zmax = self.bounds
        return (float(p[0]) - xmin) / (xmax - xmin), (float(p[1]) - zmin) / (zmax - zmin)

    def uv_to_world(self, uv: tuple[float, float]) -> tuple[float, float]:
        xmin, xmax, zmin, zmax = self.bounds
        return (
            xmin + float(uv[0]) * (xmax - xmin),
            zmin + float(uv[1]) * (zmax - zmin),
        )

    def _upload_vertices(self, points: Sequence[tuple[float, float]]) -> None:
        vertices = np.ascontiguousarray(points, dtype=np.float32)
        if vertices.ndim != 2 or vertices.shape[1] != 2:
            raise ValueError("vertex data must be an Nx2 sequence")
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self._vbo)
        GL.glBufferData(GL.GL_ARRAY_BUFFER, vertices.nbytes, vertices, GL.GL_DYNAMIC_DRAW)
        GL.glBindVertexArray(self._vao)
        GL.glDrawArrays(GL.GL_TRIANGLE_FAN, 0, len(vertices))

    def _set_world_uniforms(self, shader: Shader) -> None:
        shader.set_mat4("uWorldToClip", self._projection)
        shader.set_vec2("uBoundsMin", (self.bounds[0], self.bounds[2]))
        shader.set_vec2("uBoundsSize", (self.bounds[1] - self.bounds[0], self.bounds[3] - self.bounds[2]))

    def rebuild(self, cones, casters, ambient: float = 0.0) -> None:
        """Re-render the room lightmap; render targets are reused between calls."""
        previous_fbo = int(GL.glGetIntegerv(GL.GL_FRAMEBUFFER_BINDING))
        previous_viewport = tuple(int(value) for value in GL.glGetIntegerv(GL.GL_VIEWPORT))
        was_cull_enabled = bool(GL.glIsEnabled(GL.GL_CULL_FACE))
        was_blend_enabled = bool(GL.glIsEnabled(GL.GL_BLEND))
        bounds_quad = (
            (self.bounds[0], self.bounds[2]),
            (self.bounds[1], self.bounds[2]),
            (self.bounds[1], self.bounds[3]),
            (self.bounds[0], self.bounds[3]),
        )

        try:
            GL.glDisable(GL.GL_DEPTH_TEST)
            GL.glDisable(GL.GL_CULL_FACE)
            GL.glBindVertexArray(self._vao)
            GL.glViewport(0, 0, self.size, self.size)

            GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self._room_fbo)
            GL.glClearColor(float(ambient), float(ambient), float(ambient), 1.0)
            GL.glClear(GL.GL_COLOR_BUFFER_BIT)
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_ONE, GL.GL_ONE)

            for cone in cones:
                GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self._temp_fbo)
                GL.glDisable(GL.GL_BLEND)
                GL.glClearColor(0.0, 0.0, 0.0, 0.0)
                GL.glClear(GL.GL_COLOR_BUFFER_BIT)

                shader = self._cone_shader
                shader.use()
                self._set_world_uniforms(shader)
                shader.set_vec2("uPos", cone.pos)
                shader.set_vec2("uFacing", cone.facing)
                shader.set_float("uConeDeg", cone.cone_deg)
                shader.set_float("uRange", cone.range)
                self._upload_vertices(bounds_quad)

                shader = self._shadow_shader
                shader.use()
                shader.set_mat4("uWorldToClip", self._projection)
                for caster in casters:
                    for quad in shadow_quads(caster, cone.pos, self.bounds):
                        self._upload_vertices(quad)

                GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self._room_fbo)
                GL.glEnable(GL.GL_BLEND)
                shader = self._accumulate_shader
                shader.use()
                self._set_world_uniforms(shader)
                GL.glActiveTexture(GL.GL_TEXTURE0)
                GL.glBindTexture(GL.GL_TEXTURE_2D, self._temp_texture)
                shader.set_int("uMask", 0)
                self._upload_vertices(bounds_quad)

        finally:
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, previous_fbo)
            GL.glViewport(*previous_viewport)
            # The public pass contract requires depth to be enabled on return.
            GL.glEnable(GL.GL_DEPTH_TEST)
            if was_cull_enabled:
                GL.glEnable(GL.GL_CULL_FACE)
            else:
                GL.glDisable(GL.GL_CULL_FACE)
            if was_blend_enabled:
                GL.glEnable(GL.GL_BLEND)
            else:
                GL.glDisable(GL.GL_BLEND)
            GL.glBindVertexArray(0)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, 0)

    def destroy(self) -> None:
        """Release all OpenGL objects owned by this lightmap system."""
        for shader in (self._cone_shader, self._shadow_shader, self._accumulate_shader):
            if shader.program:
                GL.glDeleteProgram(shader.program)
                shader.program = 0
        GL.glDeleteFramebuffers(2, [self._room_fbo, self._temp_fbo])
        GL.glDeleteTextures(2, [self._room_texture, self._temp_texture])
        GL.glDeleteBuffers(1, [self._vbo])
        GL.glDeleteVertexArrays(1, [self._vao])
        self._room_fbo = self._temp_fbo = 0
        self._room_texture = self._temp_texture = 0
        self._vbo = self._vao = 0


def _selftest() -> None:
    import glfw

    from lightbender.render.shadow_volume import Cone

    if not glfw.init():
        raise RuntimeError("glfw.init() failed")
    window = None
    lightmap = None
    try:
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        window = glfw.create_window(256, 256, "Lightmap self-test", None, None)
        if window is None:
            raise RuntimeError("could not create hidden OpenGL 3.3 context")
        glfw.make_context_current(window)

        bounds = (-10.0, 10.0, -10.0, 10.0)
        size = 1024
        lightmap = LightmapSystem(bounds, size)
        cone = Cone((-4.0, 0.0), (1.0, 0.0), 50.0, 12.0)
        caster = [(0.0, -1.0), (1.0, -1.0), (1.0, 1.0), (0.0, 1.0)]
        lightmap.rebuild([cone], [caster])

        GL.glBindTexture(GL.GL_TEXTURE_2D, lightmap.texture)
        raw = GL.glGetTexImage(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, GL.GL_FLOAT)
        image = np.frombuffer(raw, dtype=np.float32).reshape((size, size, 4))

        def sample(point: tuple[float, float]) -> float:
            u, v = lightmap.world_to_uv(point)
            x = min(size - 1, max(0, int(round(u * size - 0.5))))
            y = min(size - 1, max(0, int(round(v * size - 0.5))))
            return float(image[y, x, 0])

        shadow_value = sample((5.0, 0.0))
        assert lamp_lights((2.0, 2.0), cone, [caster], bounds), "lit fixture point is actually shadowed/outside cone"
        lit_value = sample((2.0, 2.0))
        assert shadow_value < 0.05, f"behind-caster sample should be dark, got {shadow_value:.3f}"
        assert lit_value > 0.9, f"clear cone sample should be lit, got {lit_value:.3f}"

        correct = 0
        total = 40 * 40
        for iz in range(40):
            for ix in range(40):
                point = (-10.0 + (ix + 0.5) * 20.0 / 40, -10.0 + (iz + 0.5) * 20.0 / 40)
                expected = lamp_lights(point, cone, [caster], bounds)
                actual = sample(point) > 0.5
                correct += expected == actual
        agreement = 100.0 * correct / total
        assert agreement >= 99.0, f"grid agreement too low: {agreement:.1f}%"
        print(f"LIGHTMAP_TEST_OK shadow={shadow_value:.3f} lit={lit_value:.3f} agree={agreement:.1f}%")
    finally:
        if lightmap is not None:
            lightmap.destroy()
        if window is not None:
            glfw.destroy_window(window)
        glfw.terminate()


if __name__ == "__main__":
    try:
        _selftest()
    except Exception as error:
        print(f"LIGHTMAP_TEST_FAIL: {error}")
        raise SystemExit(1) from error
