"""GLFW window and OpenGL 3.3 core context. Owner: D1 Engine.

Gate 0 implementation only: window creation, input callback, clear and swap.
D1 adds the fixed-timestep loop, GL debug callback and resize handling.
"""
from __future__ import annotations

from typing import Callable

import glfw
from OpenGL import GL

from lightbender import config

FrameCallback = Callable[[object, float], None]


def _on_key(window, key: int, scancode: int, action: int, mods: int) -> None:
    if key == glfw.KEY_ESCAPE and action == glfw.PRESS:
        glfw.set_window_should_close(window, True)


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
    glfw.window_hint(glfw.SAMPLES, 0)  # edges are done in a post pass

    window = glfw.create_window(width, height, title, None, None)
    if window is None:
        glfw.terminate()
        raise RuntimeError("GLFW failed to create an OpenGL 3.3 core window")

    glfw.make_context_current(window)
    glfw.set_key_callback(window, _on_key)
    glfw.set_framebuffer_size_callback(window, _on_resize)

    version = GL.glGetString(GL.GL_VERSION).decode("utf-8", errors="replace")
    print(f"[window] OpenGL: {version}")
    GL.glClearColor(*config.CLEAR_COLOR)
    return window


def run(window, on_frame: FrameCallback | None = None) -> None:
    previous = glfw.get_time()
    while not glfw.window_should_close(window):
        now = glfw.get_time()
        dt = min(now - previous, config.MAX_FRAME_DT)
        previous = now

        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        if on_frame is not None:
            on_frame(window, dt)

        glfw.swap_buffers(window)
        glfw.poll_events()
    glfw.terminate()
