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
from lightbender.game.entities import Block, Bolt, Lamp, Player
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
            self.lamps.append(
                Lamp(
                    id=next_id,
                    pos=glm.vec3(spec.x, 0.0, spec.z),
                    radius=0.0,
                    source=source,
                    base_range=spec.range,
                    sweep_deg=spec.sweep_deg,
                    sweep_speed=spec.sweep_speed,
                    shatterable=spec.shatterable,
                )
            )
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
        self.bolts: list[Bolt] = []
        self._next_id = next_id + 1

        self._light_signature: tuple | None = None

    # -- ids -----------------------------------------------------------------
    def new_id(self) -> int:
        value = self._next_id
        self._next_id += 1
        return value

    # -- lighting views ------------------------------------------------------
    def cones(self):
        return [lamp.cone() for lamp in self.lamps if lamp.alive]

    def casters(self):
        return [
            *(self._wall_footprint(wall) for wall in self.walls),
            *(block.footprint() for block in self.blocks if block.alive),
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

    def collision_boxes(self) -> list[Box]:
        from lightbender.game.collision import box_from_block

        return [*self.walls, *(box_from_block(block) for block in self.blocks)]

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
        )

    def lights_changed(self) -> bool:
        signature = self.light_signature()
        if signature == self._light_signature:
            return False
        self._light_signature = signature
        return True

    # -- progress ------------------------------------------------------------
    def at_exit(self) -> bool:
        dx = self.player.pos.x - self.exit.x
        dz = self.player.pos.z - self.exit.z
        return dx * dx + dz * dz <= self.exit.radius * self.exit.radius
