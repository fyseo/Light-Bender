"""Pure-data HUD and story layouts for D0 to render.

Integration contract
--------------------
Call :func:`build_hud_frame` once per rendered frame with the player's world
``(x, z)``, the *existing* exposure value, viewport dimensions, UI state, and
any projected screen rectangles occupied by lamps or the exit. Draw
``frame.exposure_ring`` as a camera-facing ring at its world-space centre and
radius; draw ``frame.bolt_core`` as three camera-facing cyan diamonds above the
player. The core is only an ability-ready indicator: its three facets all dim
when the caller reports that the bolt is unavailable. The caller should derive
that fact from the existing exposure/cooldown rules. It stores no ammo and
never changes the shared exposure rules.

Draw each :class:`TextCommand` at its pixel ``(x, y)`` using
``TextRenderer.draw(text, x, y, size, color)``. ``CENTER`` commands use x as a
horizontal centre (apply the usual 6-pixel-per-cell advance); all text uses
the existing uppercase 5x7 bitmap font, a minimum cell scale of 3, and cool
white/cyan colours. Room cards are placed in the first unoccupied corner;
pass conservative projected lamp and exit rectangles to guarantee the card
does not cover them. If all corners are occupied the card is omitted.
``GhostLabel`` is world-relative text attached to the shadow-preview ghost.
Callers own projection, drawing, card timing, and state/input transitions.
This module is GL-independent and does not mutate gameplay state.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Final

from lightbender import config


Color = tuple[float, float, float]
WorldXZ = tuple[float, float]

MIN_TEXT_SIZE: Final[int] = 3
ROOM_CARD_DURATION: Final[float] = 2.0
ROOM_CARD_FADE_SECONDS: Final[float] = 0.45
HUD_MARGIN: Final[int] = 32
EXPOSURE_RING_MAX_RADIUS: Final[float] = 0.92
EXPOSURE_RING_WIDTH: Final[float] = 0.035
CORE_HEIGHT: Final[float] = 1.58
CORE_DIAMOND_SIZE: Final[float] = 0.075
CORE_DIAMOND_OFFSETS: Final[tuple[float, float, float]] = (-0.13, 0.0, 0.13)

COLOR_TEXT: Final[Color] = (0.86, 0.90, 0.93)
COLOR_CYAN: Final[Color] = (0.20, 0.82, 0.93)
COLOR_CYAN_DIM: Final[Color] = (0.18, 0.33, 0.38)
COLOR_MUTED: Final[Color] = (0.57, 0.69, 0.74)

TITLE_LORE: Final[tuple[str, str, str]] = (
    "THE LIGHTHOUSE KEEPS WHAT THE SEA FORGETS",
    "BELOW THE DROWNED LAMPS STILL REMEMBER",
    "FOLLOW THE SHADOW HOME",
)
ENDING_LORE: Final[tuple[str, str, str]] = TITLE_LORE


class HudState(str, Enum):
    """Presentation state only; it does not drive the gameplay state machine."""

    TITLE = "title"
    PLAYING = "playing"
    PAUSED = "paused"
    DEAD = "dead"
    VICTORY = "victory"


class TextAlignment(str, Enum):
    """Horizontal alignment to apply when submitting a text command."""

    LEFT = "left"
    CENTER = "center"


@dataclass(frozen=True)
class ScreenRect:
    """Half-open pixel rectangle occupied by a projected gameplay object."""

    left: float
    bottom: float
    right: float
    top: float

    def intersects(self, other: ScreenRect) -> bool:
        """Return whether this rectangle overlaps another rectangle."""
        return (
            self.left < other.right
            and other.left < self.right
            and self.bottom < other.top
            and other.bottom < self.top
        )


@dataclass(frozen=True)
class TextCommand:
    """One bitmap-font draw request in bottom-left-origin screen pixels."""

    text: str
    x: float
    y: float
    size: int
    color: Color
    alignment: TextAlignment = TextAlignment.LEFT


@dataclass(frozen=True)
class ExposureRing:
    """World-space exposure ring, sized linearly by the shared meter fraction."""

    center_xz: WorldXZ
    radius: float
    max_radius: float
    line_width: float
    exposure_fraction: float
    color: Color


@dataclass(frozen=True)
class BoltCore:
    """Three-facet bolt icon; facets indicate affordability, not bolt count."""

    center_xz: WorldXZ
    height: float
    facet_offsets: tuple[float, float, float]
    facet_size: float
    ready: bool
    color: Color
    dim_color: Color
    meaning: str = "BOLT USES EXPOSURE"


@dataclass(frozen=True)
class GhostLabel:
    """World-relative label explaining that the ghost is a shadow prediction."""

    title: str
    subtitle: str
    world_offset: tuple[float, float, float]
    size: int
    color: Color


@dataclass(frozen=True)
class HudFrame:
    """Immutable render inputs; no gameplay values are written by this module."""

    exposure_ring: ExposureRing | None
    bolt_core: BoltCore | None
    text: tuple[TextCommand, ...]
    ghost_label: GhostLabel | None


def build_hud_frame(
    exposure: float,
    player_xz: WorldXZ,
    viewport: tuple[int, int],
    *,
    state: HudState = HudState.PLAYING,
    room_name: str | None = None,
    room_index: int = 1,
    room_count: int = 1,
    room_card_seconds_remaining: float = 0.0,
    protected_rects: tuple[ScreenRect, ...] = (),
    bolt_ready: bool = True,
    shadow_preview_visible: bool = False,
) -> HudFrame:
    """Build ring, core, and text data from current game facts.

    ``exposure`` is the same meter consumed by movement abilities and light;
    no cached, decremented, or independent ammo/health value is created.
    ``bolt_ready`` is a presentation input supplied by the caller, which can
    combine the existing affordability and cooldown checks.
    ``protected_rects`` are screen-space extents of the exit and active lamps
    and are used only to choose a safe corner for the transient room card.
    Invalid exposure values are clamped for presentation, not written back.
    """
    width, height = max(1, int(viewport[0])), max(1, int(viewport[1]))
    maximum = float(config.EXPOSURE_MAX)
    fraction = min(1.0, max(0.0, float(exposure) / maximum))
    ring = ExposureRing(
        center_xz=(float(player_xz[0]), float(player_xz[1])),
        radius=EXPOSURE_RING_MAX_RADIUS * fraction,
        max_radius=EXPOSURE_RING_MAX_RADIUS,
        line_width=EXPOSURE_RING_WIDTH,
        exposure_fraction=fraction,
        color=COLOR_MUTED,
    )
    core = BoltCore(
        center_xz=ring.center_xz,
        height=CORE_HEIGHT,
        facet_offsets=CORE_DIAMOND_OFFSETS,
        facet_size=CORE_DIAMOND_SIZE,
        ready=bool(bolt_ready),
        color=COLOR_CYAN,
        dim_color=COLOR_CYAN_DIM,
    )

    text: list[TextCommand] = []
    if state is HudState.PLAYING:
        if room_name and room_card_seconds_remaining > 0.0:
            card_commands = _room_card(
                room_name,
                room_index,
                room_count,
                room_card_seconds_remaining,
                width,
                height,
                protected_rects,
            )
            text.extend(card_commands)
    elif state is HudState.TITLE:
        text.extend(_centered_lines(("LIGHT BENEATH", *TITLE_LORE, "PRESS ENTER"), width, height))
    elif state is HudState.PAUSED:
        text.extend(
            _centered_lines(
                ("PAUSED", "ENTER TO RESUME", "R TO RESTART ROOM"), width, height
            )
        )
    elif state is HudState.DEAD:
        text.extend(_centered_lines(("BLEACHED", "R TO RESTART ROOM"), width, height))
    elif state is HudState.VICTORY:
        text.extend(
            _centered_lines(
                ("SEQUENCE COMPLETE", *ENDING_LORE, "R TO RESTART FINAL ROOM"),
                width,
                height,
            )
        )

    ghost = None
    if shadow_preview_visible:
        ghost = GhostLabel(
            title="PREDICTED SHADOW",
            subtitle="RELEASE TO PLACE",
            world_offset=(0.0, 0.28, 0.0),
            size=MIN_TEXT_SIZE,
            color=COLOR_CYAN,
        )
    return HudFrame(
        exposure_ring=ring if state is HudState.PLAYING else None,
        bolt_core=core if state is HudState.PLAYING else None,
        text=tuple(text),
        ghost_label=ghost,
    )


def _room_card(
    room_name: str,
    room_index: int,
    room_count: int,
    seconds_remaining: float,
    width: int,
    height: int,
    protected_rects: tuple[ScreenRect, ...],
) -> tuple[TextCommand, ...]:
    """Return a fading two-line room card, or no card if every corner is busy."""
    lines = (f"ROOM {room_index:02d}/{room_count:02d}", room_name.upper())
    size = MIN_TEXT_SIZE
    card_width = max(
        _text_width(lines[0]) * size,
        _text_width(lines[1]) * (size + 1),
    )
    title_height = 7 * (size + 1)
    title_gap = 2 * size
    card_height = title_height + title_gap + 7 * size
    candidates = (
        (HUD_MARGIN, height - HUD_MARGIN - card_height),
        (width - HUD_MARGIN - card_width, height - HUD_MARGIN - card_height),
        (HUD_MARGIN, HUD_MARGIN),
        (width - HUD_MARGIN - card_width, HUD_MARGIN),
    )
    chosen: tuple[float, float] | None = None
    for x, y in candidates:
        card_rect = ScreenRect(x, y, x + card_width, y + card_height)
        if (
            x >= HUD_MARGIN
            and y >= HUD_MARGIN
            and card_rect.right <= width - HUD_MARGIN
            and card_rect.top <= height - HUD_MARGIN
            and not any(card_rect.intersects(rect) for rect in protected_rects)
        ):
            chosen = (x, y)
            break
    if chosen is None:
        return ()

    fade = min(1.0, max(0.0, seconds_remaining / ROOM_CARD_FADE_SECONDS))
    color = tuple(channel * fade for channel in COLOR_TEXT)
    x, bottom = chosen
    return (
        TextCommand(lines[0], x, bottom + 7 * size + title_gap, size, color),
        TextCommand(lines[1], x, bottom, size + 1, color),
    )


def _centered_lines(
    lines: tuple[str, ...], width: int, height: int
) -> tuple[TextCommand, ...]:
    """Place a compact centered overlay using readable 3- and 4-cell text."""
    sizes = tuple(4 if index == 0 else MIN_TEXT_SIZE for index in range(len(lines)))
    total_height = sum(7 * size for size in sizes) + 2 * (len(lines) - 1) * MIN_TEXT_SIZE
    top = (height + total_height) * 0.5
    commands: list[TextCommand] = []
    for line, size in zip(lines, sizes, strict=True):
        y = top - 7 * size
        commands.append(
            TextCommand(line, width * 0.5, y, size, COLOR_TEXT, TextAlignment.CENTER)
        )
        top = y - 2 * MIN_TEXT_SIZE
    return tuple(commands)


def _text_width(text: str) -> int:
    """Return 5x7 bitmap line width in cells, including inter-glyph spacing."""
    return max(0, len(text) * 6 - (1 if text else 0))


def _selftest() -> None:
    """Exercise HUD data and safe layout without importing or creating OpenGL."""
    lore_path = Path(__file__).resolve().parents[3] / "content" / "lore.md"
    assert tuple(lore_path.read_text(encoding="utf-8").splitlines()) == TITLE_LORE
    assert len(TITLE_LORE) == len(ENDING_LORE) == 3

    full = build_hud_frame(100.0, (1.25, -2.5), (1600, 900))
    half = build_hud_frame(50.0, (1.25, -2.5), (1600, 900))
    empty = build_hud_frame(0.0, (1.25, -2.5), (1600, 900))
    assert full.exposure_ring is not None and half.exposure_ring is not None
    assert empty.exposure_ring is not None
    assert full.exposure_ring.radius == EXPOSURE_RING_MAX_RADIUS
    assert half.exposure_ring.radius == EXPOSURE_RING_MAX_RADIUS * 0.5
    assert empty.exposure_ring.radius == 0.0
    assert full.bolt_core is not None and full.bolt_core.ready
    assert empty.bolt_core is not None and empty.bolt_core.ready
    assert len(full.bolt_core.facet_offsets) == 3
    ready_frame = build_hud_frame(
        0.0, (0.0, 0.0), (1600, 900), bolt_ready=True
    )
    dim_frame = build_hud_frame(
        100.0, (0.0, 0.0), (1600, 900), bolt_ready=False
    )
    assert ready_frame.bolt_core is not None and ready_frame.bolt_core.ready
    assert dim_frame.bolt_core is not None and not dim_frame.bolt_core.ready
    assert ready_frame.bolt_core.color == COLOR_CYAN
    assert dim_frame.bolt_core.dim_color == COLOR_CYAN_DIM

    obstacle = ScreenRect(0.0, 0.0, 1600.0, 900.0)
    blocked = build_hud_frame(
        100.0,
        (0.0, 0.0),
        (1600, 900),
        room_name="THE LEVER",
        room_card_seconds_remaining=2.0,
        protected_rects=(obstacle,),
    )
    assert not blocked.text
    card = build_hud_frame(
        100.0,
        (0.0, 0.0),
        (1600, 900),
        room_name="THE LEVER",
        room_card_seconds_remaining=2.0,
    )
    assert len(card.text) == 2
    assert min(command.size for command in card.text) >= MIN_TEXT_SIZE
    card_bounds = ScreenRect(
        card.text[0].x,
        card.text[1].y,
        card.text[0].x + max(_text_width(command.text) * command.size for command in card.text),
        card.text[0].y + 7 * card.text[0].size,
    )
    assert not card_bounds.intersects(ScreenRect(0, 0, 1, 1))
    assert card_bounds.top <= 900 - HUD_MARGIN
    assert card_bounds.right <= 1600 - HUD_MARGIN
    corner_occupied = build_hud_frame(
        100.0,
        (0.0, 0.0),
        (1600, 900),
        room_name="THE LEVER",
        room_card_seconds_remaining=2.0,
        protected_rects=(ScreenRect(0, 800, 400, 900),),
    )
    assert corner_occupied.text
    assert not ScreenRect(
        corner_occupied.text[0].x,
        corner_occupied.text[1].y,
        corner_occupied.text[0].x
        + max(_text_width(command.text) * command.size for command in corner_occupied.text),
        corner_occupied.text[0].y + 7 * corner_occupied.text[0].size,
    ).intersects(ScreenRect(0, 800, 400, 900))

    fade_half = build_hud_frame(
        100.0,
        (0.0, 0.0),
        (1600, 900),
        room_name="THE LEVER",
        room_card_seconds_remaining=ROOM_CARD_FADE_SECONDS / 2,
    )
    assert fade_half.text[0].color == tuple(channel * 0.5 for channel in COLOR_TEXT)

    pause = build_hud_frame(45.0, (0.0, 0.0), (1600, 900), state=HudState.PAUSED)
    assert [command.text for command in pause.text] == [
        "PAUSED",
        "ENTER TO RESUME",
        "R TO RESTART ROOM",
    ]
    assert pause.exposure_ring is None and pause.bolt_core is None
    title = build_hud_frame(100.0, (0.0, 0.0), (1600, 900), state=HudState.TITLE)
    ending = build_hud_frame(100.0, (0.0, 0.0), (1600, 900), state=HudState.VICTORY)
    assert tuple(line for line in TITLE_LORE) == tuple(
        command.text for command in title.text[1:4]
    )
    assert title.text[0].y > title.text[1].y > title.text[2].y
    assert tuple(line for line in ENDING_LORE) == tuple(
        command.text for command in ending.text[1:4]
    )
    assert all(
        _text_width(command.text) * command.size <= 1600 - HUD_MARGIN * 2
        for frame in (title, ending, pause)
        for command in frame.text
    )
    ghost = build_hud_frame(
        100.0, (0.0, 0.0), (1600, 900), shadow_preview_visible=True
    ).ghost_label
    assert ghost is not None and "SHADOW" in ghost.title and "PLACE" in ghost.subtitle
    assert all(
        command.size >= MIN_TEXT_SIZE
        for state in HudState
        for command in build_hud_frame(
            100.0, (0.0, 0.0), (1600, 900), state=state
        ).text
    )
    assert COLOR_TEXT[2] > COLOR_TEXT[0] and COLOR_CYAN[2] > COLOR_CYAN[0]
    assert all(
        text in {" ", "?", *"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.:!?-/"}
        for frame in (
            title,
            ending,
            pause,
            card,
            build_hud_frame(
                100.0,
                (0.0, 0.0),
                (1600, 900),
                state=HudState.DEAD,
            ),
        )
        for command in frame.text
        for text in command.text
    )
    print(
        f"HUD_TEST_OK ring={full.exposure_ring.radius:.2f}->{empty.exposure_ring.radius:.2f} "
        f"core_facets={len(full.bolt_core.facet_offsets)} safe_card=ok states={len(HudState)}"
    )


if __name__ == "__main__":
    _selftest()
