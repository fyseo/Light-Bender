"""Pure-data entities for Light-Bender: Player, Block, Lamp, Bolt. No rendering, no collision, no input."""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from typing import Protocol

import glm

from lightbender import config
from lightbender.contracts import LightSource
from lightbender.game.collision import Box
from lightbender.game.exposure import ExposureMeter
from lightbender.render.shadow_volume import Cone

# Bolt flight time in seconds (contract; no config constant exists).
BOLT_LIFE = 0.6
# Boundary epsilon for flicker-phase edge tests on floating timers.
_EDGE = 1e-9


def _zero_vec3() -> glm.vec3:
    """Default-construct a zero glm.vec3 (dataclass factory)."""
    return glm.vec3(0.0, 0.0, 0.0)


def _default_source() -> LightSource:
    """Default-construct a neutral LightSource (dataclass factory)."""
    return LightSource(
        pos=glm.vec3(0.0, 0.0, 0.0),
        dir=glm.vec3(1.0, 0.0, 0.0),
        cone_deg=50.0,
        range=9.0,
        color=glm.vec3(1.0, 1.0, 1.0),
    )


@dataclass(slots=True)
class Entity:
    """Base entity: stable unique id, feet position, radius, alive flag."""

    id: int
    pos: glm.vec3
    radius: float = 0.0
    alive: bool = True

    def update(self, dt: float, world: WorldView) -> None:
        """Advance timers; the base entity does nothing."""


@dataclass(slots=True)
class Player(Entity):
    """The player; position is moved by verbs, update() only ticks timers."""

    velocity: glm.vec3 = field(default_factory=_zero_vec3)
    facing: float = 0.0  # radians; (sin a, cos a) = (x, z) look direction
    spawn: glm.vec3 = field(default_factory=_zero_vec3)
    meter: ExposureMeter = field(default_factory=ExposureMeter)
    bolt_cooldown: float = 0.0  # seconds until next bolt allowed
    dash_left: float = 0.0  # > 0 while dashing
    dash_cooldown: float = 0.0
    dash_dir: glm.vec3 = field(default_factory=lambda: glm.vec3(0.0, 0.0, 1.0))  # unit XZ, set when dash starts
    held: int | None = None  # id of the grabbed Block
    held_lamp: int | None = None  # id of the grabbed aimable Lamp
    respawn_freeze: float = 0.0  # > 0 during the bleachout freeze

    def update(self, dt: float, world: WorldView) -> None:
        """Decrement timers only; never integrate position."""
        self.bolt_cooldown = max(0.0, self.bolt_cooldown - dt)
        self.dash_cooldown = max(0.0, self.dash_cooldown - dt)
        self.dash_left = max(0.0, self.dash_left - dt)
        self.respawn_freeze = max(0.0, self.respawn_freeze - dt)

    def reset(self) -> None:
        """Restore spawn; zero velocity, cooldowns; held None; reset meter; alive."""
        self.pos = glm.vec3(self.spawn)
        self.velocity = glm.vec3(0.0, 0.0, 0.0)
        self.bolt_cooldown = 0.0
        self.dash_left = 0.0
        self.dash_cooldown = 0.0
        self.dash_dir = glm.vec3(0.0, 0.0, 1.0)
        self.held = None
        self.held_lamp = None
        self.respawn_freeze = 0.0
        self.meter.reset()
        self.alive = True


@dataclass(slots=True)
class Block(Entity):
    """A 1-grid-cell pushable caster; snapped to cell, rotated in 15-deg steps."""

    size: tuple[float, float] = (1.0, 1.0)  # (width_x, depth_z) at angle 0
    angle: float = 0.0  # radians, CCW from +Y; always a multiple of 15 deg
    cell: tuple[int, int] = (0, 0)  # grid cell it is snapped to
    held: bool = False

    def __post_init__(self) -> None:
        """Radius is the bounding-circle radius of the rectangle."""
        self.radius = math.hypot(float(self.size[0]) * 0.5, float(self.size[1]) * 0.5)

    def footprint(self) -> list[tuple[float, float]]:
        """Return 4 convex CCW corners in world XZ (any 15-deg angle)."""
        hw = float(self.size[0]) * 0.5
        hd = float(self.size[1]) * 0.5
        cx = float(self.pos.x)
        cz = float(self.pos.z)
        c = math.cos(self.angle)
        s = math.sin(self.angle)
        # CCW order in (x, z); rotation Ry(theta): x'=c*x+s*z, z'=-s*x+c*z.
        base = ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd))
        return [(cx + c * lx + s * lz, cz - s * lx + c * lz) for lx, lz in base]

    def aabb(self) -> tuple[float, float, float, float]:
        """Return world-XZ axis-aligned bounds (minx, minz, maxx, maxz)."""
        pts = self.footprint()
        xs = [p[0] for p in pts]
        zs = [p[1] for p in pts]
        return (min(xs), min(zs), max(xs), max(zs))


@dataclass(slots=True)
class Lamp(Entity):
    """A cone light caster; shatter runs collapse -> dark -> flicker -> full."""

    source: LightSource = field(default_factory=_default_source)  # 3D carry type
    base_range: float = 0.0
    shatter_left: float = 0.0  # > 0 means shatter animation running
    flicker_left: float = 0.0
    sweep_deg: float = 0.0
    sweep_speed: float = 0.0
    shatterable: bool = True
    _sweep_phase: float = field(default=0.0, init=False, repr=False)

    # Aimable lamp fields (for player-controlled rotation)
    aimable: bool = False
    aim_arc_deg: float = 120.0      # total angular arc the lamp can sweep
    aim_speed_deg: float = 90.0     # rotation speed in degrees/sec
    _aim_offset: float = field(default=0.0, init=False, repr=False)  # current offset from base dir (radians)
    _base_facing: tuple[float, float] = field(default=(1.0, 0.0), init=False, repr=False)  # stored base direction

    def cone(self) -> Cone:
        """Current floor cone; range 0 while dark, 0.5*base flicker, else base."""
        src = self.source
        rng = self.base_range
        sl = self.shatter_left
        flicker = (
            self.flicker_left > 0.0
            or (0.0 < sl < config.LAMP_FLICKER_TIME - _EDGE)
        )
        dark = sl > 0.0 or self.flicker_left > 0.0
        if flicker:
            rng = 0.5 * self.base_range
        elif dark:
            rng = 0.0

        # Base facing from source (or stored base for aimable lamps)
        if self.aimable:
            base_x, base_z = self._base_facing
        else:
            base_x, base_z = float(src.dir.x), float(src.dir.z)

        facing_x, facing_z = base_x, base_z

        # Apply aim offset for aimable lamps (CCW viewed from +Y, matching Ry(angle))
        if self.aimable and self._aim_offset != 0.0:
            cos_a = math.cos(self._aim_offset)
            sin_a = math.sin(self._aim_offset)
            facing_x, facing_z = (
                base_x * cos_a + base_z * sin_a,
                -base_x * sin_a + base_z * cos_a,
            )

        # Apply sweep oscillation (independent of aim)
        if self.sweep_deg > 0.0:
            offset = math.radians(self.sweep_deg * 0.5) * math.sin(self._sweep_phase)
            cos_a = math.cos(offset)
            sin_a = math.sin(offset)
            facing_x, facing_z = (
                facing_x * cos_a - facing_z * sin_a,
                facing_x * sin_a + facing_z * cos_a,
            )

        return Cone(
            pos=(float(src.pos.x), float(src.pos.z)),
            facing=(facing_x, facing_z),
            cone_deg=float(src.cone_deg),
            range=float(rng),
        )

    def rotate_aim(self, delta_deg: float) -> None:
        """Rotate the aimable lamp by delta_deg (clamped to aim_arc_deg)."""
        if not self.aimable:
            return
        max_offset = math.radians(self.aim_arc_deg * 0.5)
        delta_rad = math.radians(delta_deg)
        self._aim_offset = max(-max_offset, min(max_offset, self._aim_offset + delta_rad))

    def set_base_facing(self, dir_x: float, dir_z: float) -> None:
        """Store the base facing direction (called on init)."""
        self._base_facing = (dir_x, dir_z)
        # Also update source.dir for non-aimable behavior consistency
        self.source.dir = glm.vec3(dir_x, 0.0, dir_z)

    def shatter(self) -> None:
        """Start collapse: shatter_left = 4.0 + 0.5 (LAMP_SHATTER + FLICKER)."""
        self.shatter_left = float(config.LAMP_SHATTER_TIME + config.LAMP_FLICKER_TIME)
        self.flicker_left = 0.0

    def update(self, dt: float, world: WorldView) -> None:
        """Advance shatter timers; no-op when not shattered."""
        self.shatter_left = max(0.0, self.shatter_left - dt)
        self.flicker_left = max(0.0, self.flicker_left - dt)
        if self.sweep_deg > 0.0:
            self._sweep_phase = (self._sweep_phase + dt * self.sweep_speed) % (2.0 * math.pi)


@dataclass(slots=True)
class Bolt(Entity):
    """A shadow-bolt projectile; integrates position, ticks life."""

    vel: glm.vec3 = field(default_factory=_zero_vec3)
    life: float = BOLT_LIFE  # starts at 0.6 s
    owner_id: int = 0

    def update(self, dt: float, world: WorldView) -> None:
        """Integrate pos += vel*dt; life -= dt; alive=False at life <= 0."""
        self.pos = self.pos + self.vel * dt
        self.life -= dt
        if self.life <= 0.0:
            self.alive = False


@dataclass(slots=True)
class Signal(Entity):
    """A signal source: switch, plate, sensor, or timer. Evaluates to a boolean state."""

    type: str = "switch"                    # "switch" | "plate" | "sensor" | "timer"
    mode: str = "hold"                      # switch: "latch"|"momentary"; plate: "hold"; timer: "oneshot"
    want: str = "dark"                      # sensor: "dark"|"lit"
    radius: float = 1.0
    seconds: float = 4.0                    # timer duration
    trigger: str = ""                       # timer: signal id that starts it
    spec_id: str = ""                       # the signal id from level JSON (e.g. "p1")
    _state: bool = field(default=False, init=False, repr=False)   # current evaluated state
    _prev_state: bool = field(default=False, init=False, repr=False) # state at end of previous frame
    _latched: bool = field(default=False, init=False, repr=False) # for latch switches
    _timer_left: float = field(default=0.0, init=False, repr=False) # timer countdown
    _was_active: bool = field(default=False, init=False, repr=False) # previous frame active state (plates)
    _was_latched: bool = field(default=False, init=False, repr=False) # previous frame latched state (switches)

    def evaluate(self, world: WorldView) -> bool:
        """Evaluate the signal given the current world state."""
        if self.type == "switch":
            if self.mode == "latch":
                return self._latched
            return self._state  # momentary: true only while held
        elif self.type == "plate":
            # True if player or any alive block is within radius
            px, pz = world.player.pos.x, world.player.pos.z
            if (px - self.pos.x) ** 2 + (pz - self.pos.z) ** 2 <= self.radius * self.radius:
                return True
            for block in world.blocks:
                if block.alive:
                    bx, bz = block.pos.x, block.pos.z
                    if (bx - self.pos.x) ** 2 + (bz - self.pos.z) ** 2 <= self.radius * self.radius:
                        return True
            return False
        elif self.type == "sensor":
            # Evaluate light level at sensor position
            lit = world.is_lit_at(self.pos.x, self.pos.z)
            return (not lit) if self.want == "dark" else lit
        elif self.type == "timer":
            if self._timer_left > 0.0:
                return True
            # Check trigger
            trigger_signal = next((s for s in world.signals if s.spec_id == self.trigger), None)
            if trigger_signal and trigger_signal.evaluate(world):
                self._timer_left = self.seconds
                return True
            return False
        return False

    def toggle(self) -> bool:
        """Toggle a switch signal and return its new state."""
        if self.type != "switch":
            return self._state
        if self.mode == "latch":
            self._latched = not self._latched
            self._state = self._latched
            return self._latched
        self._state = not self._state
        return self._state

    def update(self, dt: float, world: WorldView) -> None:
        """Advance timers and evaluate state."""
        if self.type == "timer":
            if self._timer_left > 0.0:
                self._timer_left = max(0.0, self._timer_left - dt)
        # For switches, state is set externally (via interaction)
        # For plates/sensors, state is evaluated on demand
        self._state = self.evaluate(world)


@dataclass(slots=True)
class Gate(Entity):
    """A conditional wall/gate: open = removed from world; closed = solid caster + collider."""

    size: tuple[float, float] = (1.0, 1.0)  # (width_x, depth_z)
    height: float = 1.2
    angle: float = 0.0
    requires: list[str] = field(default_factory=list)  # signal ids
    op: str = "and"                   # "and" | "or"
    _open: bool = field(default=False, init=False, repr=False)

    def footprint(self) -> list[tuple[float, float]]:
        """Return 4 convex CCW corners in world XZ."""
        hw = float(self.size[0]) * 0.5
        hd = float(self.size[1]) * 0.5
        cx = float(self.pos.x)
        cz = float(self.pos.z)
        c = math.cos(self.angle)
        s = math.sin(self.angle)
        base = ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd))
        return [(cx + c * lx + s * lz, cz - s * lx + c * lz) for lx, lz in base]

    def is_open(self, signals: dict[str, Signal]) -> bool:
        """Evaluate whether this gate should be open given current signal states."""
        if not self.requires:
            return True
        states = []
        for req in self.requires:
            sig = signals.get(req)
            if sig is None:
                states.append(False)
            else:
                states.append(sig)
        if self.op == "and":
            return all(states)
        return any(states)


class WorldView(Protocol):
    """Duck-typed world passed to ``update``; not implemented here.

    Attributes:
        player: the controlled Player.
        blocks: list of Block casters.
        lamps: list of Lamp light sources.
        bolts: list of in-flight Bolt projectiles.
        walls: list of collision.Box static walls.
        signals: list of Signal sources.
        gates: list of Gate entities.

    ``is_lit_at`` is the CPU shadow truth (Gate 2); never sample the GPU
    lightmap from gameplay. ``light_level_at`` is summed cone light, clamped
    to 0..1. Neither is implemented by entities.
    """

    player: Player
    blocks: list[Block]
    lamps: list[Lamp]
    bolts: list[Bolt]
    walls: list[Box]
    signals: list[Signal]
    gates: list[Gate]

    def is_lit_at(self, x: float, z: float) -> bool:
        """Return whether (x, z) is lit by any cone without shadow."""
        ...

    def light_level_at(self, x: float, z: float) -> float:
        """Return summed light at (x, z), clamped 0..1."""
        ...


# --- Self-test ---------------------------------------------------------------

def _selftest() -> None:
    """Deterministic entity checks; print exactly one result line."""
    try:
        _run_checks()
    except Exception as error:  # noqa: BLE001 - report any failure uniformly
        print(f"ENTITY_TEST_FAIL: {error}")
        sys.exit(1)


def _signed_area2(pts: list[tuple[float, float]]) -> float:
    """Twice the signed area; positive = CCW in (x, z)."""
    total = 0.0
    for i, a in enumerate(pts):
        b = pts[(i + 1) % len(pts)]
        total += a[0] * b[1] - b[0] * a[1]
    return total


def _is_convex(pts: list[tuple[float, float]]) -> bool:
    """Return whether polygon corners are convex (all cross products same sign)."""
    n = len(pts)
    sign = 0
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        c = pts[(i + 2) % n]
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if cross > 1e-12:
            if sign < 0:
                return False
            sign = 1
        elif cross < -1e-12:
            if sign > 0:
                return False
            sign = -1
    return True


def _run_checks() -> None:
    from lightbender.game.collision import box_from_block, overlaps_any

    # Footprints: CCW, convex, 4 points, within radius, for every 15-deg angle.
    angles_checked = 0
    size = (1.5, 1.0)
    for k in range(24):
        angle = math.radians(15.0 * k)
        block = Block(id=1, pos=glm.vec3(0.0, 0.0, 0.0), size=size, angle=angle, cell=(0, 0))
        pts = block.footprint()
        assert len(pts) == 4, f"footprint has {len(pts)} points"
        assert _signed_area2(pts) > 0.0, f"not CCW at {math.degrees(angle)} deg"
        assert _is_convex(pts), f"not convex at {math.degrees(angle)} deg"
        r = math.hypot(size[0] * 0.5, size[1] * 0.5)
        assert abs(block.radius - r) < 1e-9, "radius not bounding-circle"
        for px, pz in pts:
            assert math.hypot(px, pz) <= r + 1e-9, f"corner outside radius at {math.degrees(angle)} deg"
        angles_checked += 1
    assert angles_checked == 24

    # aabb of a 1x1 block at 45 deg ~= +-0.7071 relative to centre.
    # Footprint agrees with collision.box_from_block at a non-zero angle:
    # a point just inside a rotated corner penetrates a tiny-radius probe,
    # and the converted Box matches the footprint orientation.
    rot = Block(id=9, pos=glm.vec3(0.0, 0.0, 0.0), size=(1.0, 1.0), angle=math.radians(45.0), cell=(0, 0))
    box = box_from_block(rot)
    assert abs(box.angle - math.radians(45.0)) < 1e-12, "box_from_block angle mismatch"
    assert _signed_area2(rot.footprint()) > 0.0, "rotated footprint not CCW"
    corner = rot.footprint()[1]
    assert overlaps_any((corner[0] * 0.98, corner[1] * 0.98), 1e-6, [box]), "inside rotated corner not penetrating"
    assert not overlaps_any((corner[0] * 1.02, corner[1] * 1.02), 1e-6, [box]), "outside rotated corner penetrating"

    half_diag = math.sqrt(2.0) / 2.0
    block45 = Block(id=2, pos=glm.vec3(0.0, 0.0, 0.0), size=(1.0, 1.0), angle=math.radians(45.0), cell=(0, 0))
    minx, minz, maxx, maxz = block45.aabb()
    assert abs(minx - (-half_diag)) < 1e-6, f"aabb minx {minx}"
    assert abs(minz - (-half_diag)) < 1e-6, f"aabb minz {minz}"
    assert abs(maxx - half_diag) < 1e-6, f"aabb maxx {maxx}"
    assert abs(maxz - half_diag) < 1e-6, f"aabb maxz {maxz}"

    # Lamp shatter timeline (contract; no world needed for timer update).
    base = 9.0
    lamp = Lamp(
        id=3,
        pos=glm.vec3(0.0, 0.0, 0.0),
        source=LightSource(
            pos=glm.vec3(0.0, 1.5, 0.0),
            dir=glm.vec3(1.0, 0.0, 0.0),
            cone_deg=50.0,
            range=base,
            color=glm.vec3(1.0, 0.7, 0.36),
        ),
        base_range=base,
    )
    assert abs(lamp.cone().range - base) < 1e-9, "unshattered range != base"
    lamp.shatter()
    assert abs(lamp.shatter_left - (4.0 + 0.5)) < 1e-9, "shatter_left != 4.0 + 0.5"

    dt = 1.0 / 60.0
    steps_per = lambda seconds: max(1, int(round(seconds / dt)))  # noqa: E731

    def advance(seconds: float) -> None:
        for _ in range(steps_per(seconds)):
            lamp.update(dt, None)

    # range == 0 after 0.16 s (collapse 0.15 s done, dark).
    advance(0.16)
    assert lamp.cone().range == 0.0, f"not dark at 0.16s: {lamp.cone().range}"
    # still dark at 4.0 s total.
    advance(4.0 - 0.16)
    assert lamp.cone().range == 0.0, f"not dark at 4.0s: {lamp.cone().range}"
    # flicker window: 0.5 * base inside (4.0, 4.5); sample inside.
    advance(4.25 - 4.0)
    assert abs(lamp.cone().range - 0.5 * base) < 1e-9, f"flicker range {lamp.cone().range}"
    # back to full at 4.75 s total.
    advance(4.75 - 4.25)
    assert abs(lamp.cone().range - base) < 1e-9, f"not full at 4.75s: {lamp.cone().range}"
    assert lamp.shatter_left == 0.0 and lamp.flicker_left == 0.0, "shatter timers not drained"

    # Player.reset clears cooldowns, held, restores spawn/velocity/alive, resets meter.
    player = Player(
        id=4,
        pos=glm.vec3(5.0, 0.0, 5.0),
        radius=config.PLAYER_RADIUS,
        velocity=glm.vec3(1.0, 0.0, 1.0),
        facing=1.0,
        spawn=glm.vec3(0.0, 0.0, 0.0),
        meter=ExposureMeter(10.0),
        bolt_cooldown=0.3,
        dash_left=0.1,
        dash_cooldown=1.0,
        dash_dir=glm.vec3(1.0, 0.0, 0.0),
        held=99,
        respawn_freeze=1.5,
        alive=False,
    )
    # update only ticks timers; never integrates position.
    before = glm.vec3(player.pos)
    player.update(0.1, None)
    assert player.pos == before, "Player.update integrated position"
    assert player.bolt_cooldown < 0.3 and player.dash_cooldown < 1.0, "timers not decremented"

    player.reset()
    assert player.pos == player.spawn, "reset did not restore spawn"
    assert player.velocity == glm.vec3(0.0, 0.0, 0.0), "reset did not zero velocity"
    assert player.bolt_cooldown == 0.0, "reset did not clear bolt_cooldown"
    assert player.dash_cooldown == 0.0, "reset did not clear dash_cooldown"
    assert player.dash_left == 0.0, "reset did not clear dash_left"
    assert player.respawn_freeze == 0.0, "reset did not clear respawn_freeze"
    assert player.held is None, "reset did not clear held"
    assert player.alive is True, "reset did not set alive"
    assert abs(player.meter.value - config.EXPOSURE_RESPAWN) < 1e-9, "meter not reset"
    assert not player.meter.bleached, "meter bleached not cleared"

    # Bolt: integrates pos, ticks life, alive=False at life <= 0.
    bolt = Bolt(id=5, pos=glm.vec3(0.0, 0.0, 0.0), vel=glm.vec3(1.0, 0.0, 0.0), life=0.1, owner_id=4)
    for _ in range(12):  # 0.2 s total
        bolt.update(1.0 / 60.0, None)
    assert bolt.alive is False, "bolt still alive past life"
    assert bolt.pos.x > 0.0, f"bolt did not advance: {bolt.pos.x}"
    assert bolt.life <= 0.0, "life not <= 0"

    print(f"ENTITY_TEST_OK footprint_angles={angles_checked} cone=ok bolts=ok")


if __name__ == "__main__":
    _selftest()
