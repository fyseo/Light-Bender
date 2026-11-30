"""Framebuffer targets for the HDR/edge/bloom pipeline. Owner: D1 Engine."""
from __future__ import annotations

from OpenGL import GL


def _make_texture(width: int, height: int, internal: int, fmt: int, dtype: int, filter_mode: int) -> int:
    texture = int(GL.glGenTextures(1))
    GL.glBindTexture(GL.GL_TEXTURE_2D, texture)
    GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, internal, width, height, 0, fmt, dtype, None)
    GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, filter_mode)
    GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, filter_mode)
    GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
    GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)
    return texture


class SceneTarget:
    """HDR colour + normal/ID + depth. The geometry pass renders here."""

    def __init__(self, width: int, height: int) -> None:
        self.fbo = int(GL.glGenFramebuffers(1))
        self.color = 0
        self.normal_id = 0
        self.depth = 0
        self.width = 0
        self.height = 0
        self.resize(width, height)

    def resize(self, width: int, height: int) -> None:
        width, height = max(1, width), max(1, height)
        if (width, height) == (self.width, self.height):
            return
        if self.color:
            GL.glDeleteTextures([self.color, self.normal_id, self.depth])
        self.width, self.height = width, height
        self.color = _make_texture(width, height, GL.GL_RGBA16F, GL.GL_RGBA, GL.GL_FLOAT, GL.GL_LINEAR)
        self.normal_id = _make_texture(width, height, GL.GL_RGBA16F, GL.GL_RGBA, GL.GL_FLOAT, GL.GL_NEAREST)
        self.depth = _make_texture(
            width, height, GL.GL_DEPTH_COMPONENT24, GL.GL_DEPTH_COMPONENT, GL.GL_FLOAT, GL.GL_NEAREST
        )
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.fbo)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, self.color, 0)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT1, GL.GL_TEXTURE_2D, self.normal_id, 0)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_DEPTH_ATTACHMENT, GL.GL_TEXTURE_2D, self.depth, 0)
        GL.glDrawBuffers(2, [GL.GL_COLOR_ATTACHMENT0, GL.GL_COLOR_ATTACHMENT1])
        status = GL.glCheckFramebufferStatus(GL.GL_FRAMEBUFFER)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)
        if status != GL.GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"scene framebuffer incomplete: 0x{int(status):04X}")

    def bind(self) -> None:
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.fbo)
        GL.glViewport(0, 0, self.width, self.height)


class ColorTarget:
    """Single-colour target used for the edge mask and the bloom ping-pong."""

    def __init__(
        self,
        width: int,
        height: int,
        internal: int = GL.GL_RGBA16F,
        fmt: int = GL.GL_RGBA,
        dtype: int = GL.GL_FLOAT,
        filter_mode: int = GL.GL_LINEAR,
    ) -> None:
        self.fbo = int(GL.glGenFramebuffers(1))
        self.color = 0
        self.width = 0
        self.height = 0
        self.internal = internal
        self.fmt = fmt
        self.dtype = dtype
        self.filter_mode = filter_mode
        self.resize(width, height)

    def resize(self, width: int, height: int) -> None:
        width, height = max(1, width), max(1, height)
        if (width, height) == (self.width, self.height):
            return
        if self.color:
            GL.glDeleteTextures([self.color])
        self.width, self.height = width, height
        GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
        self.color = _make_texture(width, height, self.internal, self.fmt, self.dtype, self.filter_mode)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.fbo)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, self.color, 0)
        status = GL.glCheckFramebufferStatus(GL.GL_FRAMEBUFFER)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)
        if status != GL.GL_FRAMEBUFFER_COMPLETE:
            raise RuntimeError(f"colour framebuffer incomplete: 0x{int(status):04X}")

    def bind(self) -> None:
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.fbo)
        GL.glViewport(0, 0, self.width, self.height)
