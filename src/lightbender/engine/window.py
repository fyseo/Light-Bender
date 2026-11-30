"""GLFW window and OpenGL 3.3 core context. Owner: D1 Engine.

Only window/context concerns live here. Input callbacks belong to core.input so
there is exactly one owner per event.
"""
from __future__ import annotations

import glfw
from OpenGL import GL

from lightbender import config


def _on_resize(window, width: int, height: int) -> None:
    GL.glViewport(0, 0, width, height)


def create_window(
    width: int | None = None,
    height: int | None = None,
    title: str | None = None,
):
    width = config.WINDOW_WIDTH if width is None else width
    height = config.WINDOW_HEIGHT if height is None else height
    title = config.WINDOW_TITLE if title is None else title

    if not glfw.init():
        raise RuntimeError("GLFW failed to initialise")

    glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
    glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
    glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
    glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, True)
    glfw.window_hint(glfw.SAMPLES, 0)  # edges are a post pass
    glfw.window_hint(glfw.VISIBLE, True)

    window = glfw.create_window(width, height, title, None, None)
    if window is None:
        glfw.terminate()
        raise RuntimeError("GLFW failed to create an OpenGL 3.3 core window")

    glfw.make_context_current(window)
    glfw.swap_interval(1)  # vsync
    glfw.set_framebuffer_size_callback(window, _on_resize)

    version = GL.glGetString(GL.GL_VERSION).decode("utf-8", errors="replace")
    print(f"[window] OpenGL: {version}")
    GL.glClearColor(*config.CLEAR_COLOR)
    GL.glViewport(0, 0, *glfw.get_framebuffer_size(window))
    return window
