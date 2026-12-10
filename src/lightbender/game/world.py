"""The live game world: level data -> entities, and the CPU light truth.

Owner: D0 Manager. This is the only place that knows how `Room` (D4),
entities (D3) and the shadow system (D2) fit together. Gameplay code queries
`is_lit_at()`; the renderer is fed `cones()`/`casters()` only when something
actually changed.

Held blocks still cast a shadow. Placing them is therefore immediate and
honest: what you see in the lightmap is exactly what kills you.
"""
from __future__ import annotations

import glm

from lightbender import config
from lightbender.contracts import LightSource
from lightbender.game.collision import Box
from lightbender.game.entities import Block, Bolt, Lamp, Player, Signal, Gate
from lightbender.game.exposure import ExposureMeter
from lightbender.render.shadow_volume import lit_count


class World:
    """One room's entities plus the derived collision / lighting views."""

    def __init__(self, room) -> None:
        self.room = room
        self.bounds = room.bounds
        self.exit = room.exit

        self.walls = [
            Box(center=(w.x, w.z), half=(w.w * 0.5, w.d * 0.5))
            for w in room.walls
        ]

        next_id = 1
        self.blocks: list[Block] = []
        for spec in room.blocks:
            self.blocks.append(
                Block(
                    id=next_id,
                    pos=glm.vec3(spec.x, 0.0, spec.z),
                    radius=0.5 * max(spec.w, spec.d) * 1.415,
                    size=(spec.w, spec.d),
                    angle=glm.radians(spec.angle_deg),
                    cell=(int(round(spec.x)), int(round(spec.z))),
                )
            )
            next_id += 1

        self.lamps: list[Lamp] = []
        for spec in room.lamps:
            source = LightSource(
                pos=glm.vec3(spec.x, 2.3, spec.z),
                dir=glm.vec3(spec.dir[0], 0.0, spec.dir[1]),
                cone_deg=spec.cone_deg,
                range=spec.range,
                color=glm.vec3(*spec.color),
            )
            lamp = Lamp(
                id=next_id,
                pos=glm.vec3(spec.x, 0.0, spec.z),
                radius=0.0,
                source=source,
                base_range=spec.range,
                sweep_deg=spec.sweep_deg,
                sweep_speed=spec.sweep_speed,
                shatterable=spec.shatterable,
                aimable=spec.aimable,
                aim_arc_deg=spec.aim_arc_deg,
                aim_speed_deg=spec.aim_speed_deg,
            )
            # Store base facing for aimable lamps
            lamp.set_base_facing(spec.dir[0], spec.dir[1])
            self.lamps.append(lamp)
            next_id += 1

        self.player = Player(
            id=next_id,
            pos=glm.vec3(room.spawn[0], 0.0, room.spawn[1]),
            radius=config.PLAYER_RADIUS,
            velocity=glm.vec3(0.0),
            facing=0.0,
            spawn=glm.vec3(room.spawn[0], 0.0, room.spawn[1]),
            meter=ExposureMeter(),
        )
        next_id += 1
        self.bolts: list[Bolt] = []

        # Signals & Gates (new mechanics)
        self.signals: list[Signal] = []
        for spec in room.signals:
            self.signals.append(
                Signal(
                    id=next_id,
                    pos=glm.vec3(spec.x, 0.0, spec.z),
                    radius=spec.radius,
                    type=spec.type,
                    mode=spec.mode,
                    want=spec.want,
                    seconds=spec.seconds,
                    trigger=spec.trigger,
                    spec_id=spec.id,
                )
            )
            next_id += 1

        self.gates: list[Gate] = []
        for spec in room.gates:
            self.gates.append(
                Gate(
                    id=next_id,
                    pos=glm.vec3(spec.x, 0.0, spec.z),
                    size=(spec.w, spec.d),
                    height=spec.h,
                    angle=0.0,  # gates are axis-aligned
                    requires=spec.requires,
                    op=spec.op,
                )
            )
            next_id += 1

        self._next_id = next_id
        self._light_signature: tuple | None = None
        self._init_signals()

    # -- ids -----------------------------------------------------------------
    def new_id(self) -> int:
        value = self._next_id
        self._next_id += 1
        return value

    # -- lighting views ------------------------------------------------------
    def cones(self):
        return [lamp.cone() for lamp in self.lamps if lamp.alive]

    def casters(self):
        # Build a quick lookup of signal states for gate evaluation
        signal_states = {s.spec_id: s._state for s in self.signals}
        return [
            *(self._wall_footprint(wall) for wall in self.walls),
            *(block.footprint() for block in self.blocks if block.alive),
            *(gate.footprint() for gate in self.gates if not gate.is_open(signal_states)),
        ]

    @staticmethod
    def _wall_footprint(box: Box) -> list[tuple[float, float]]:
        """Return an axis-aligned wall collision box as four CCW XZ corners."""
        cx, cz = box.center
        hx, hz = box.half
        return [
            (cx - hx, cz - hz),
            (cx + hx, cz - hz),
            (cx + hx, cz + hz),
            (cx - hx, cz + hz),
        ]

    def is_lit_at(self, x: float, z: float) -> bool:
        return lit_count((x, z), self.cones(), self.casters(), self.bounds) > 0

    def light_level_at(self, x: float, z: float) -> float:
        # Binary truth: one or more cones. Intensity falloff is a Gate 4 polish
        # task; keeping it binary here guarantees CPU and GPU agree exactly.
        return 1.0 if self.is_lit_at(x, z) else 0.0

    def closed_gate_boxes(self) -> list[Box]:
        """Return collision boxes for all currently closed gates."""
        signal_states = {s.spec_id: s._state for s in self.signals}
        return [
            Box(center=(gate.pos.x, gate.pos.z), half=(gate.size[0] * 0.5, gate.size[1] * 0.5))
            for gate in self.gates if not gate.is_open(signal_states)
        ]

    def collision_boxes(self) -> list[Box]:
        from lightbender.game.collision import box_from_block

        return [*self.walls, *(box_from_block(block) for block in self.blocks), *self.closed_gate_boxes()]

    # -- change detection ----------------------------------------------------
    def light_signature(self) -> tuple:
        # Lamp state is quantised to the three cone ranges that actually matter
        # (dark / flicker / full). Using the raw timer would force a 1024^2
        # rebuild every frame for 4.5 s after every bolt.
        def lamp_state(lamp) -> int:
            if lamp.shatter_left <= 0.0:
                return 2
            if lamp.shatter_left > config.LAMP_FLICKER_TIME:
                return 0
            return 1

        signal_states = {s.spec_id: s._state for s in self.signals}

        return (
            tuple(
                (
                    lamp.id,
                    round(lamp.pos.x, 3),
                    round(lamp.pos.z, 3),
                    lamp_state(lamp),
                    tuple(round(value, 3) for value in lamp.cone().facing),
                    round(lamp.cone().range, 3),
                )
                for lamp in self.lamps
            ),
            tuple(
                (block.id, round(block.pos.x, 3), round(block.pos.z, 3),
                 round(block.angle, 4))
                for block in self.blocks
            ),
            tuple(
                (gate.id, 1 if not gate.is_open(signal_states) else 0)
                for gate in self.gates
            ),
        )

    def lights_changed(self) -> bool:
        signature = self.light_signature()
        if signature == self._light_signature:
            return False
        self._light_signature = signature
        return True

    # -- signal/gate update --------------------------------------------------
    def _init_signals(self) -> None:
        """Evaluate initial sensor and plate states before the first lightmap build."""
        if not self.signals:
            return
        base_casters = [
            *(self._wall_footprint(wall) for wall in self.walls),
            *(block.footprint() for block in self.blocks if block.alive),
            *(gate.footprint() for gate in self.gates if gate.requires),
        ]
        for signal in self.signals:
            if signal.type == "sensor":
                lit = lit_count((signal.pos.x, signal.pos.z), self.cones(), base_casters, self.bounds) > 0
                signal._state = (not lit) if signal.want == "dark" else lit
            elif signal.type == "plate":
                px, pz = self.player.pos.x, self.player.pos.z
                on_plate = (px - signal.pos.x) ** 2 + (pz - signal.pos.z) ** 2 <= signal.radius * signal.radius
                if not on_plate:
                    for block in self.blocks:
                        if block.alive:
                            bx, bz = block.pos.x, block.pos.z
                            if (bx - signal.pos.x) ** 2 + (bz - signal.pos.z) ** 2 <= signal.radius * signal.radius:
                                on_plate = True
                                break
                signal._state = on_plate
            elif signal.type == "switch" and signal.mode == "latch":
                signal._state = signal._latched
            signal._prev_state = signal._state

    def update_signals_and_gates(self, dt: float) -> None:
        """Evaluate all signals and update gate open/closed state.

        Uses previous frame's gate states for signal evaluation to avoid
        feedback loops (e.g., sensor -> gate -> light -> sensor).
        Timers use rising-edge detection on their trigger signal using
        each signal's `_prev_state` (state at end of previous frame).
        """
        # Capture gate states at start of frame (based on previous frame's signal states)
        prev_gate_states = {
            gate.id: not gate.is_open({s.spec_id: s._prev_state for s in self.signals})
            for gate in self.gates
        }

        # Build a fixed caster list for signal evaluation (excluding gate feedback)
        # Gates that were closed last frame stay as casters for signal evaluation
        fixed_casters = [
            *(self._wall_footprint(wall) for wall in self.walls),
            *(block.footprint() for block in self.blocks if block.alive),
            *(gate.footprint() for gate in self.gates if prev_gate_states.get(gate.id, True)),
        ]

        # Pass 1: Evaluate non-timer signals (sensors, plates, switches)
        # These only depend on previous frame's gate states (via fixed_casters)
        for signal in self.signals:
            if signal.type == "sensor":
                # Sensor: evaluate light level using fixed casters
                lit = lit_count((signal.pos.x, signal.pos.z), self.cones(), fixed_casters, self.bounds) > 0
                signal._state = (not lit) if signal.want == "dark" else lit
            elif signal.type == "plate":
                # Plate: check player/block position (no gate dependency)
                px, pz = self.player.pos.x, self.player.pos.z
                on_plate = (px - signal.pos.x) ** 2 + (pz - signal.pos.z) ** 2 <= signal.radius * signal.radius
                if not on_plate:
                    for block in self.blocks:
                        if block.alive:
                            bx, bz = block.pos.x, block.pos.z
                            if (bx - signal.pos.x) ** 2 + (bz - signal.pos.z) ** 2 <= signal.radius * signal.radius:
                                on_plate = True
                                break
                signal._state = on_plate
            elif signal.type == "switch":
                # Latch switches stay latched once toggled; momentary keeps external _state.
                if signal.mode == "latch":
                    signal._state = signal._latched
            # Timers handled in pass 2

        # Pass 2: Evaluate timers using rising-edge detection on trigger signal
        # Rising edge = trigger._state is True now, but trigger._prev_state was False
        for signal in self.signals:
            if signal.type != "timer":
                continue
            # Timer: advance countdown, check trigger on RISING EDGE only
            if signal._timer_left > 0.0:
                signal._timer_left = max(0.0, signal._timer_left - dt)
                signal._state = True
            else:
                # Find trigger signal
                trigger = next((s for s in self.signals if s.spec_id == signal.trigger), None)
                if trigger and trigger._state and not trigger._prev_state:
                    signal._timer_left = signal.seconds
                    signal._state = True
                else:
                    signal._state = False

        # Update _prev_state for all signals at end of frame
        for signal in self.signals:
            signal._prev_state = signal._state

        # Gate states are implicit in is_open() which reads current signal states
        # light_signature() will detect changes next frame

    # -- progress ------------------------------------------------------------
    def at_exit(self) -> bool:
        dx = self.player.pos.x - self.exit.x
        dz = self.player.pos.z - self.exit.z
        return dx * dx + dz * dz <= self.exit.radius * self.exit.radius
