"""Pure helpers for the D7 F2-style runtime diagnostic overlay.

The application owns OpenGL and rendering integration.  This module deliberately
has no OpenGL, GLFW, or GUI dependencies so that overlay formatting and bounds
can be checked in headless CI.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OverlayStats:
    """Runtime counters shown by an F2 diagnostic."""

    fps: float
    entity_count: int
    lamp_count: int
    shadow_quad_count: int
    cpu_hit_test: str


def format_overlay_lines(stats: OverlayStats) -> tuple[str, ...]:
    """Validate and format the diagnostic lines.

    Raises:
        ValueError: if a counter is negative or the CPU hit label is unknown.
    """
    if stats.fps < 0.0:
        raise ValueError("fps must be non-negative")
    if stats.entity_count < 0:
        raise ValueError("entity_count must be non-negative")
    if stats.lamp_count < 0:
        raise ValueError("lamp_count must be non-negative")
    if stats.shadow_quad_count < 0:
        raise ValueError("shadow_quad_count must be non-negative")
    hit = stats.cpu_hit_test.strip().upper()
    if hit not in {"LIT", "DARK"}:
        raise ValueError("cpu_hit_test must be 'LIT' or 'DARK'")

    return (
        f"FPS {stats.fps:5.1f}",
        f"ENTITIES {stats.entity_count}",
        f"LAMPS {stats.lamp_count}",
        f"SHADOW QUADS {stats.shadow_quad_count}",
        f"CPU HIT TEST {hit}",
    )


def format_overlay_text(stats: OverlayStats) -> str:
    """Return the diagnostic as newline-separated text."""
    return "\n".join(format_overlay_lines(stats))
