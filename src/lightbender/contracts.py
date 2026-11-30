"""Frozen interface contracts. Owner: D0 Manager.

Frozen at Gate 3 (end of Day 3). After that point, changing this file requires
a manager edit AND a matching entry in PLAN.md. Departments adapt to these
types; they do not negotiate them.

The important design decision here: ``LightSource`` is a *component*, not an
entity, and ``Hazard`` is a protocol. A future patrolling guard is just an
entity with a LightSource plus a Hazard implementation — the shadow system
never needs to know what is carrying the light.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, TYPE_CHECKING

from glm import vec3

if TYPE_CHECKING:
    from lightbender.render.renderer import Renderer


@dataclass(slots=True)
class LightSource:
    """A cone light attached to some entity (lamp, drone, player ability)."""

    pos: vec3
    dir: vec3
    cone_deg: float
    range: float
    color: vec3
    intensity: float = 1.0
    enabled: bool = True


class Hazard(Protocol):
    """Anything that can kill the player. Future guards plug in here."""

    def lethal_at(self, p: vec3) -> bool: ...


class Renderable(Protocol):
    """Anything the renderer can draw."""

    def draw(self, renderer: "Renderer") -> None: ...


class Audio(Protocol):
    """Non-blocking audio playback. Cue names are defined by D5."""

    def play(self, cue: str, vol: float = 1.0) -> None: ...


class Text(Protocol):
    """Bitmap-font text drawing in screen space."""

    def draw(self, s: str, x: float, y: float, size: float, color: vec3) -> None: ...
