"""Low-level GL helpers. Owner: D1 Engine.

Palette conversion, error checks, and an optional KHR_debug callback.
"""
from __future__ import annotations

import ctypes

import glfw
from OpenGL import GL


def hex_rgb(value: str) -> tuple[float, float, float]:
    """Convert an sRGB hex string to a linear-light RGB tuple."""
    h = value.lstrip("#")
    return tuple((int(h[i : i + 2], 16) / 255.0) ** 2.2 for i in (0, 2, 4))


# The CFUNCTYPE wrapper must outlive the call: GL holds a raw pointer to it.
# Collecting it causes a segfault the next time a GL error fires, so keep it here.
_DEBUG_PROC = None


def check_error(tag: str = "") -> None:
    """Raise on the first pending GL error. Use at pass boundaries in debug."""
    err = GL.glGetError()
    if err != GL.GL_NO_ERROR:
        raise RuntimeError(f"OpenGL error 0x{int(err):04X} ({tag})")


def install_debug_callback() -> bool:
    """Install a KHR_debug message callback. Returns False if unavailable.

    Kept deliberately defensive: a bad callback signature can crash the process,
    so every failure path degrades to silence instead of taking the app down.
    """
    try:
        if not glfw.extension_supported("GL_KHR_debug"):
            print("[gl] KHR_debug not available; continuing without debug output")
            return False

        severity_names = {
            GL.GL_DEBUG_SEVERITY_HIGH: "HIGH",
            GL.GL_DEBUG_SEVERITY_MEDIUM: "MED",
            GL.GL_DEBUG_SEVERITY_LOW: "LOW",
        }

        def _callback(source, dtype, ident, severity, length, message, user_param):
            if severity == GL.GL_DEBUG_SEVERITY_NOTIFICATION:
                return
            text = ctypes.string_at(message, length).decode("utf-8", "replace").rstrip()
            tag = severity_names.get(severity, "?")
            print(f"[gl:{tag}] {text}")

        global _DEBUG_PROC
        _DEBUG_PROC = GL.GLDEBUGPROC(_callback)
        GL.glEnable(GL.GL_DEBUG_OUTPUT)
        GL.glDebugMessageCallback(_DEBUG_PROC, None)
        return True
    except Exception as exc:  # pragma: no cover - defensive
        print(f"[gl] debug callback unavailable: {exc}")
        return False
