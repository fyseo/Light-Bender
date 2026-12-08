"""Keyboard / mouse state with edge-triggered presses. Owner: D1 Engine.

GLFW callbacks are owned here (not in window.py) so there is exactly one
callback per event and no silent overwrite between modules.
"""
from __future__ import annotations

import glfw


class Input:
    def __init__(self, window) -> None:
        self.window = window
        self._down: set[int] = set()
        self._pressed: set[int] = set()
        self._mouse_down: set[int] = set()
        self._mouse_pressed: set[int] = set()
        self.mouse: tuple[float, float] = glfw.get_cursor_pos(window)
        self.mouse_delta: tuple[float, float] = (0.0, 0.0)
        self.scroll: float = 0.0

        glfw.set_key_callback(window, self._on_key)
        glfw.set_cursor_pos_callback(window, self._on_cursor)
        glfw.set_scroll_callback(window, self._on_scroll)
        glfw.set_mouse_button_callback(window, self._on_mouse_button)

    # -- callbacks -----------------------------------------------------------
    def _on_key(self, window, key: int, scancode: int, action: int, mods: int) -> None:
        # ESC is a normal key: the app uses it to back out of menus and open the
        # pause bar, like a console game. Quitting is the window close button or
        # the explicit QUIT item in the pause/chapter bar.
        if action == glfw.PRESS:
            self._down.add(key)
            self._pressed.add(key)
        elif action == glfw.RELEASE:
            self._down.discard(key)

    def _on_cursor(self, window, x: float, y: float) -> None:
        dx = x - self.mouse[0]
        dy = y - self.mouse[1]
        self.mouse_delta = (self.mouse_delta[0] + dx, self.mouse_delta[1] + dy)
        self.mouse = (x, y)

    def _on_scroll(self, window, dx: float, dy: float) -> None:
        self.scroll += dy

    def _on_mouse_button(self, window, button: int, action: int, mods: int) -> None:
        if action == glfw.PRESS:
            self._mouse_down.add(button)
            self._mouse_pressed.add(button)
        elif action == glfw.RELEASE:
            self._mouse_down.discard(button)

    # -- queries -------------------------------------------------------------
    def down(self, key: int) -> bool:
        return key in self._down

    def pressed(self, key: int) -> bool:
        return key in self._pressed

    def axis(self, negative: int, positive: int) -> float:
        value = 0.0
        if self.down(positive):
            value += 1.0
        if self.down(negative):
            value -= 1.0
        return value

    def mouse_down(self, button: int) -> bool:
        return button in self._mouse_down

    def mouse_pressed(self, button: int) -> bool:
        return button in self._mouse_pressed

    def mouse_ndc(self) -> tuple[float, float]:
        """Cursor position in NDC, with +Y up so it matches the projection."""
        width, height = glfw.get_window_size(self.window)
        width = max(width, 1)
        height = max(height, 1)
        return (self.mouse[0] / width * 2.0 - 1.0, 1.0 - self.mouse[1] / height * 2.0)

    def end_frame(self) -> None:
        self._pressed.clear()
        self._mouse_pressed.clear()
        self.mouse_delta = (0.0, 0.0)
        self.scroll = 0.0
