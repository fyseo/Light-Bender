"""GLFW window and OpenGL 3.3 core context. Owner: D1 Engine.

Only window/context concerns live here. Input callbacks belong to core.input so
there is exactly one owner per event.
"""
from __future__ import annotations

import ctypes
import sys
from dataclasses import dataclass

import glfw
from OpenGL import GL

from lightbender import config
from lightbender.engine.icon import window_images


@dataclass(frozen=True, slots=True)
class VideoMode:
    """One monitor mode exposed by the settings panel."""

    width: int
    height: int
    refresh_rate: int

    @property
    def label(self) -> str:
        return f"{self.width} X {self.height}"


def _on_resize(window, width: int, height: int) -> None:
    GL.glViewport(0, 0, width, height)


def _apply_window_icon(window) -> None:
    """Tag the window with the procedural app icon.

    The icon is cosmetic: a driver that refuses it must not stop the game, but
    the failure is reported rather than swallowed (RULES 34).
    """
    try:
        images = window_images()
        glfw.set_window_icon(window, len(images), images)
    except Exception as error:  # noqa: BLE001 - the window is still usable
        print(f"[window] could not set the app icon: {error}")


def _claim_taskbar_identity() -> None:
    """Stop the window from inheriting the `python.exe` app identity.

    Without an explicit AppUserModelID Windows groups the window with any
    pinned `python.exe` shortcut and draws that icon on the button, no matter
    what `glfw.set_window_icon` put on the window. Claiming an id of our own
    makes the taskbar button use this window's icon. Windows-only; a no-op
    everywhere else, and never fatal (RULES 34).
    """
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            config.TASKBAR_APP_ID
        )
    except Exception as error:  # noqa: BLE001 - the window is still usable
        print(f"[window] could not set the taskbar identity: {error}")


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
    # Stay hidden until the icon is on the window: Windows builds the taskbar
    # button from the icon that exists when the window is first shown, and
    # otherwise keeps `python.exe`'s icon for the life of the button.
    glfw.window_hint(glfw.VISIBLE, False)

    window = glfw.create_window(width, height, title, None, None)
    if window is None:
        glfw.terminate()
        raise RuntimeError("GLFW failed to create an OpenGL 3.3 core window")

    glfw.make_context_current(window)
    glfw.swap_interval(1)  # vsync
    glfw.set_framebuffer_size_callback(window, _on_resize)
    _claim_taskbar_identity()
    _apply_window_icon(window)
    glfw.show_window(window)

    version = GL.glGetString(GL.GL_VERSION).decode("utf-8", errors="replace")
    print(f"[window] OpenGL: {version}")
    GL.glClearColor(*config.CLEAR_COLOR)
    GL.glViewport(0, 0, *glfw.get_framebuffer_size(window))
    return window


def primary_monitor():
    """Return the primary monitor, or None when no display is available."""
    return glfw.get_primary_monitor()


def video_modes(monitor) -> list[VideoMode]:
    """Return unique monitor modes, largest first.

    The desktop mode is included even when GLFW does not list it so the
    settings panel can always offer the current resolution.
    """
    if monitor is None:
        return []
    found: set[tuple[int, int, int]] = set()
    current = glfw.get_video_mode(monitor)
    if current is not None:
        found.add((current.size.width, current.size.height, current.refresh_rate))
    for mode in glfw.get_video_modes(monitor) or ():
        found.add((mode.size.width, mode.size.height, mode.refresh_rate))
    return [
        VideoMode(width=width, height=height, refresh_rate=refresh)
        for width, height, refresh in sorted(
            found, key=lambda item: (item[0] * item[1], item[0], item[1], item[2]), reverse=True
        )
    ]


def resolution_options(monitor) -> list[tuple[int, int]]:
    """Return unique (width, height) pairs, largest first."""
    pairs = {(mode.width, mode.height) for mode in video_modes(monitor)}
    if not pairs:
        pairs.add((config.WINDOW_WIDTH, config.WINDOW_HEIGHT))
    return sorted(pairs, key=lambda item: (item[0] * item[1], item[0], item[1]), reverse=True)


def refresh_options(monitor, width: int, height: int) -> list[int]:
    """Return refresh rates available for one resolution, highest first."""
    rates = {
        mode.refresh_rate
        for mode in video_modes(monitor)
        if mode.width == width and mode.height == height and mode.refresh_rate > 0
    }
    return sorted(rates, reverse=True)


def apply_display_settings(
    window,
    *,
    mode: str,
    width: int,
    height: int,
    refresh_rate: int,
    vsync: bool,
) -> tuple[int, int]:
    """Switch the window between windowed, borderless, and exclusive modes.

    Returns the resulting framebuffer size so the caller can resize render
    targets. Unknown modes fall back to windowed behavior.
    """
    monitor = primary_monitor()
    width = max(640, int(width))
    height = max(360, int(height))

    if monitor is None:
        glfw.swap_interval(1 if vsync else 0)
        if glfw.get_window_monitor(window) is not None:
            glfw.set_window_monitor(window, None, 80, 80, width, height, 0)
        return glfw.get_framebuffer_size(window)

    # Leave exclusive fullscreen before changing decorations or position.
    if glfw.get_window_monitor(window) is not None:
        glfw.set_window_monitor(window, None, 0, 0, width, height, 0)

    if mode == "borderless":
        current = glfw.get_video_mode(monitor)
        desk_width = current.size.width if current is not None else width
        desk_height = current.size.height if current is not None else height
        glfw.set_window_attrib(window, glfw.DECORATED, glfw.FALSE)
        glfw.set_window_attrib(window, glfw.FLOATING, glfw.FALSE)
        glfw.set_window_pos(window, 0, 0)
        glfw.set_window_size(window, desk_width, desk_height)
    else:
        # windowed
        glfw.set_window_attrib(window, glfw.DECORATED, glfw.TRUE)
        glfw.set_window_attrib(window, glfw.FLOATING, glfw.FALSE)
        work = glfw.get_monitor_workarea(monitor)
        work_x, work_y, work_width, work_height = work
        usable_width = max(320, min(width, work_width))
        usable_height = max(240, min(height, work_height))
        glfw.set_window_size(window, usable_width, usable_height)
        glfw.set_window_pos(
            window,
            work_x + (work_width - usable_width) // 2,
            work_y + (work_height - usable_height) // 2,
        )

    glfw.swap_interval(1 if vsync else 0)
    return glfw.get_framebuffer_size(window)


def _closest_mode(monitor, width: int, height: int, refresh_rate: int) -> VideoMode:
    """Pick the requested mode, or the nearest listed mode when unavailable."""
    modes = video_modes(monitor)
    if not modes:
        current = glfw.get_video_mode(monitor)
        if current is not None:
            return VideoMode(current.size.width, current.size.height, max(0, current.refresh_rate))
        return VideoMode(width, height, 0)

    exact = [
        mode
        for mode in modes
        if mode.width == width and mode.height == height
        and (refresh_rate <= 0 or mode.refresh_rate == refresh_rate)
    ]
    if exact:
        return max(exact, key=lambda item: item.refresh_rate)

    same_shape = [mode for mode in modes if mode.width == width and mode.height == height]
    if same_shape:
        return max(same_shape, key=lambda item: item.refresh_rate)

    return min(
        modes,
        key=lambda item: (
            abs(item.width * item.height - width * height),
            abs(item.width - width) + abs(item.height - height),
            -item.refresh_rate,
        ),
    )
