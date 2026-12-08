"""Fixed-yaw perspective 3/4 camera. Owner: D1 Engine.

Locked design: yaw never changes, so WASD stays screen-relative and the mouse
ray can never disagree with what the player sees. Spring follow, velocity lead,
cursor look-ahead, and a room-entry settle.
"""
from __future__ import annotations

import math

import glm

from lightbender import config


class Camera:
    def __init__(self) -> None:
        self.target = glm.vec3(0.0, 0.0, 0.0)
        self.yaw = math.radians(config.CAMERA_YAW_DEG)
        self.pitch = math.radians(config.CAMERA_PITCH_DEG)
        self.distance = config.CAMERA_DISTANCE
        self.fov = math.radians(config.CAMERA_FOV_DEG)
        self._settle_remaining = 0.0
        self._settle_duration = 0.0
        # Cinematic title/level reveal: a vertical crane lift on top of the
        # locked 3/4 view. It is 0 during play; the app animates it to 0 as the
        # level descends into frame. Yaw and pitch stay locked.
        self.reveal_lift = 0.0

    # -- ground basis (screen-relative movement) -----------------------------
    def forward_xz(self) -> glm.vec3:
        return glm.normalize(glm.vec3(-math.sin(self.yaw), 0.0, -math.cos(self.yaw)))

    def right_xz(self) -> glm.vec3:
        return glm.normalize(glm.cross(self.forward_xz(), glm.vec3(0.0, 1.0, 0.0)))

    # -- framing -------------------------------------------------------------
    def snap_to(self, point: glm.vec3) -> None:
        self.target = glm.vec3(point)

    def begin_settle(self, duration: float | None = None) -> None:
        self._settle_duration = config.CAMERA_SETTLE_TIME if duration is None else duration
        self._settle_remaining = self._settle_duration

    def follow(self, desired: glm.vec3, velocity: glm.vec3, dt: float) -> None:
        lead = glm.vec3(velocity.x, 0.0, velocity.z) * 0.12
        if glm.length(lead) > 2.0:
            lead = glm.normalize(lead) * 2.0
        want = desired + lead
        alpha = 1.0 - math.exp(-config.CAMERA_FOLLOW_K * dt)
        self.target += (want - self.target) * alpha
        if self._settle_remaining > 0.0:
            self._settle_remaining = max(0.0, self._settle_remaining - dt)

    def _settle_amount(self) -> float:
        if self._settle_duration <= 0.0 or self._settle_remaining <= 0.0:
            return 0.0
        t = self._settle_remaining / self._settle_duration
        return t * t  # ease-out

    def offset(self) -> glm.vec3:
        settle = self._settle_amount()
        pitch = self.pitch + math.radians(8.0) * settle
        distance = self.distance * (1.0 + 0.35 * settle)
        offset = glm.vec3(
            math.sin(self.yaw) * math.cos(pitch),
            math.sin(pitch),
            math.cos(self.yaw) * math.cos(pitch),
        ) * distance
        return offset + glm.vec3(0.0, self.reveal_lift, 0.0)

    def eye(self) -> glm.vec3:
        return self.target + self.offset()

    # -- picking -------------------------------------------------------------
    def ray_from_ndc(self, ndc_x: float, ndc_y: float, aspect: float) -> tuple[glm.vec3, glm.vec3]:
        """World-space (origin, unit direction) for a point in normalised device coords."""
        inv = glm.inverse(self.projection(aspect) * self.view())
        near = inv * glm.vec4(ndc_x, ndc_y, -1.0, 1.0)
        far = inv * glm.vec4(ndc_x, ndc_y, 1.0, 1.0)
        near /= near.w
        far /= far.w
        origin = glm.vec3(near)
        direction = glm.vec3(far) - origin
        return origin, glm.normalize(direction)

    def ground_point(self, ndc_x: float, ndc_y: float, aspect: float) -> glm.vec3 | None:
        """Intersect the picking ray with the y = 0 plane. None if it never does."""
        origin, direction = self.ray_from_ndc(ndc_x, ndc_y, aspect)
        if abs(direction.y) < 1e-6:
            return None
        t = -origin.y / direction.y
        if t <= 0.0:
            return None
        return origin + direction * t

    def view(self) -> glm.mat4:
        return glm.lookAt(self.eye(), self.target, glm.vec3(0.0, 1.0, 0.0))

    def projection(self, aspect: float) -> glm.mat4:
        return glm.perspective(self.fov, max(aspect, 1e-4), 0.1, 120.0)
