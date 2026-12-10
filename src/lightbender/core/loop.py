"""Fixed-timestep game loop. Owner: D1 Engine.

Gameplay always advances in 1/60 s steps; rendering interpolates with the
leftover accumulator. A hard cap on catch-up steps prevents the spiral of death
after an alt-tab.
"""
from __future__ import annotations

from typing import Callable

import glfw

from lightbender import config

UpdateFn = Callable[[float], None]
RenderFn = Callable[[float], None]


def run(window, update: UpdateFn, render: RenderFn, fixed_dt: float = 1.0 / 60.0, max_steps: int = 4) -> None:
    previous = glfw.get_time()
    accumulator = 0.0

    while not glfw.window_should_close(window):
        glfw.poll_events()
        now = glfw.get_time()
        frame_time = min(now - previous, config.MAX_FRAME_DT)
        previous = now
        accumulator += frame_time

        steps = 0
        while accumulator >= fixed_dt and steps < max_steps:
            update(fixed_dt)
            accumulator -= fixed_dt
            steps += 1
        if steps == max_steps:
            accumulator = 0.0  # drop work rather than fall further behind

        render(accumulator / fixed_dt)
        glfw.swap_buffers(window)

    glfw.terminate()
