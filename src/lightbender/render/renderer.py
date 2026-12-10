"""Render pipeline: geometry -> edge -> bloom -> ACES composite.

Owner: D1 Engine. D2 will replace the flat lighting with the shadow lightmap;
the pass structure here is already the final one.
"""
from __future__ import annotations

from dataclasses import dataclass

import glm
from OpenGL import GL

from lightbender import config
from lightbender.engine.fbo import ColorTarget, SceneTarget
from lightbender.engine.gl import hex_rgb
from lightbender.engine.mesh import ScreenQuad
from lightbender.engine.shader import Shader
from lightbender.render.lightmap import LightmapSystem
from lightbender.render.ui_overlay import UiShapes


@dataclass(slots=True)
class Instance:
    """One draw submission.

    Modes: `0` lit surface, `1` floor grid, `2` player ground shadow, `3`
    player body, `4` void shard, `5` exit threshold (`aux` = hole radius).
    """

    mesh: object
    model: glm.mat4
    color: tuple[float, float, float]
    emissive: float = 0.0
    rim: tuple[float, float, float] = (0.0, 0.0, 0.0)
    id: float = 0.0
    mode: int = 0
    aux: float = 0.0


class Renderer:
    def __init__(self, width: int, height: int) -> None:
        self.width = max(1, width)
        self.height = max(1, height)

        self.scene = SceneTarget(self.width, self.height)
        self.edge = ColorTarget(
            self.width, self.height, GL.GL_R8, GL.GL_RED, GL.GL_UNSIGNED_BYTE, GL.GL_NEAREST
        )
        self.bloom_a = ColorTarget(self.width // 2, self.height // 2)
        self.bloom_b = ColorTarget(self.width // 2, self.height // 2)
        self.quad = ScreenQuad()
        self.ui_shapes = UiShapes()

        shader_dir = config.SHADER_DIR / "core"
        self.sh_geometry = Shader(shader_dir / "geometry.vert", shader_dir / "geometry.frag")
        self.sh_backdrop = Shader(shader_dir / "backdrop.vert", shader_dir / "backdrop.frag")
        self.sh_edge = Shader(shader_dir / "fullscreen.vert", shader_dir / "edge.frag")
        self.sh_threshold = Shader(shader_dir / "fullscreen.vert", shader_dir / "bloom_threshold.frag")
        self.sh_blur = Shader(shader_dir / "fullscreen.vert", shader_dir / "blur.frag")
        self.sh_composite = Shader(shader_dir / "fullscreen.vert", shader_dir / "composite.frag")
        self.sh_cursor = Shader(shader_dir / "fullscreen.vert", config.SHADER_DIR / "ui" / "cursor.frag")

        self.near = 0.1
        self.far = 120.0

        # Palette (linear light). Tuned by eye against the locked reference.
        self.light_dir = glm.normalize(glm.vec3(-0.45, 0.9, 0.35))
        self.light_color = glm.vec3(1.15, 0.95, 0.72)
        self.fill_dir = glm.normalize(glm.vec3(0.7, 0.25, -0.6))
        self.fill_color = glm.vec3(0.28, 0.38, 0.85)
        self.floor_color = glm.vec3(*hex_rgb("#0B0E16"))
        self.grid_color = glm.vec3(*hex_rgb("#1B2430"))
        self.fog_color = glm.vec3(*hex_rgb("#070A0F"))
        self.fog_density = 0.0075
        self.grid_scale = 1.0

        # D2 lightmap. `None` until the game calls enable_lighting(), which keeps
        # the D1 showroom usable without a light environment.
        self.lightmap: LightmapSystem | None = None
        self.light_tint = glm.vec3(1.0, 0.78, 0.52)
        self.ambient = 0.045
        self.light_strength = 7.0
        self.light_add = 0.022
        self._cones: list = []
        self._casters: list = []
        self.screen_warn = 0.0
        self.player_danger = 0.0
        self.player_lit = 0.0
        # Shadow-sense readability cue (cosmetic; never affects is_lit()).
        self.sense_enabled = True
        self.sense_pos = glm.vec2(0.0, 0.0)
        self.sense_radius = float(config.SHADOW_SENSE_RADIUS)
        self.sense_strength = float(config.SHADOW_SENSE_STRENGTH)
        self.sense_color = glm.vec3(*config.SHADOW_SENSE_COLOR)
        self._time_accum = 0.0
        # Room bounds for backdrop bounds-aware fog (xmin, xmax, zmin, zmax)
        self.room_bounds: tuple[float, float, float, float] = (-12.0, 12.0, -12.0, 12.0)
        # Backdrop / fog toggle (F4 diagnostic, RULES B.19).
        self.backdrop_enabled: bool = True
        # Fog parameters (per-room, set when room loads)
        self.fog_start: float = 0.25   # units outside the bounds where water fog begins
        self.fog_end: float = 6.0      # units outside the bounds where fog is opaque
        self.wall_fade: float = 0.0    # wall top fade height (0 = no fade)
        self.wall_top: float = 1.2     # world Y of the wall tops (set per room)
        # Mean backdrop mist colour, shared with geometry wall-edge blending.
        # Keep in sync with FOG_BASE in `shaders/core/backdrop.frag`.
        self.mist_color = glm.vec3(0.011, 0.015, 0.021)
        # Minimalist Monument Valley UI state, pushed by the game each frame.
        self.hud_show = 0.0
        self.hud_exposure = 1.0
        self.hud_dash = 1.0
        self.reticle = (0.0, 0.0)
        self.reticle_show = 1.0
        self.reticle_blocked = 0.0
        self.reticle_interact = 0.0
        self.reticle_hurt = 0.0
        self.ui_veil = 0.0
        self.ui_prompt_pulse = 0.0
        self.ui_prompt_y = 220.0
        self.ui_pause_btn = 0.0
        self.ui_pause_hover = 0.0
        self.ui_top_bar = 0.0

    # -- lifecycle -----------------------------------------------------------
    def enable_lighting(self, bounds: tuple[float, float, float, float], size: int | None = None) -> None:
        """Create the lightmap for a world-XZ bounds rectangle.

        Called again when the room sequence advances; the previous system's
        framebuffers, textures and shaders are released first.
        """
        if self.lightmap is not None:
            self.lightmap.destroy()
        self.lightmap = LightmapSystem(bounds, config.LIGHTMAP_SIZE if size is None else size)
        self.room_bounds = bounds  # store for backdrop bounds-aware fog

    def set_light_environment(self, cones, casters, ambient: float = 0.0) -> None:
        """Rebuild the lightmap from the current lamps and shadow casters.

        Called on change (static lamps, moved block, shattered lamp), not every
        frame: re-rendering six 1024² maps per frame is wasted work.
        """
        self._cones = list(cones)
        self._casters = list(casters)
        if self.lightmap is not None:
            self.lightmap.rebuild(self._cones, self._casters, ambient)

    def set_backdrop_fog(
        self,
        fog_start: float = 0.25,
        fog_end: float = 6.0,
        wall_fade: float = 0.0,
        wall_top: float = 1.2,
    ) -> None:
        """Set per-room backdrop fog parameters.

        fog_start: units outside the room bounds where water fog begins (default 0.25)
        fog_end: units outside the room bounds where the fog is opaque (default 6.0u)
        wall_fade: height below the wall top over which walls fade to mist
                   (0..1.2; 0 disables the top fade, default 0)
        wall_top: world Y of the wall tops (used for the fade band)
        """
        self.fog_start = fog_start
        self.fog_end = fog_end
        self.wall_fade = wall_fade
        self.wall_top = wall_top

    def reload_shaders(self) -> None:
        """Recompile every program from disk. Bound to F5 in the harness."""
        for shader in (
            self.sh_backdrop,
            self.sh_geometry,
            self.sh_edge,
            self.sh_threshold,
            self.sh_blur,
            self.sh_composite,
            self.sh_cursor,
        ):
            shader.reload()
        self.ui_shapes.reload_shaders()

    def resize(self, width: int, height: int) -> None:
        width, height = max(1, width), max(1, height)
        if (width, height) == (self.width, self.height):
            return
        self.width, self.height = width, height
        self.scene.resize(width, height)
        self.edge.resize(width, height)
        self.bloom_a.resize(width // 2, height // 2)
        self.bloom_b.resize(width // 2, height // 2)

    # -- helpers -------------------------------------------------------------
    @staticmethod
    def _bind_texture(unit: int, texture: int) -> None:
        GL.glActiveTexture(GL.GL_TEXTURE0 + unit)
        GL.glBindTexture(GL.GL_TEXTURE_2D, texture)

    # -- frame ---------------------------------------------------------------
    def draw(self, instances: list[Instance], camera, time: float = 0.0) -> None:
        view = camera.view()
        projection = camera.projection(self.width / self.height)
        eye = camera.eye()

        # 1. geometry -> HDR colour + normal/ID + depth
        self.scene.bind()
        GL.glClearColor(0.012, 0.016, 0.025, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glDepthFunc(GL.GL_LEQUAL)
        GL.glEnable(GL.GL_CULL_FACE)
        GL.glCullFace(GL.GL_BACK)
        GL.glFrontFace(GL.GL_CCW)

        # --- world-anchored drowned-basin backdrop (never writes depth) ---
        # Drawn first with depth test/write off so it cannot occlude room
        # geometry. Toggled at runtime via F4 (RULES B.19).
        if self.backdrop_enabled:
            GL.glDisable(GL.GL_DEPTH_TEST)
            GL.glDepthMask(GL.GL_FALSE)
            shader = self.sh_backdrop
            shader.use()
            shader.set_float("u_time", time)
            shader.set_mat4("uView", view)
            shader.set_mat4("uProj", projection)
            shader.set_vec3("uCameraPos", eye)
            xmin, xmax, zmin, zmax = self.room_bounds
            shader.set_vec4("uRoomBounds", (xmin, xmax, zmin, zmax))
            shader.set_float("uFogStart", self.fog_start)
            shader.set_float("uFogEnd", self.fog_end)
            self.quad.draw()
            GL.glDepthMask(GL.GL_TRUE)
            GL.glEnable(GL.GL_DEPTH_TEST)

        # --- room geometry ---
        shader = self.sh_geometry
        shader.use()
        shader.set_mat4("uView", view)
        shader.set_mat4("uProj", projection)
        shader.set_vec3("uLightDir", self.light_dir)
        shader.set_vec3("uLightColor", self.light_color)
        shader.set_vec3("uFillDir", self.fill_dir)
        shader.set_vec3("uFillColor", self.fill_color)
        shader.set_vec3("uCameraPos", eye)
        shader.set_vec3("uFloorColor", self.floor_color)
        shader.set_vec3("uGridColor", self.grid_color)
        shader.set_float("uGridScale", self.grid_scale)
        shader.set_vec3("uFogColor", self.fog_color)
        shader.set_float("uFogDensity", self.fog_density)
        # Wall-edge blend into the same mist colour the backdrop uses.
        active_wall_fade = self.wall_fade if self.backdrop_enabled else 0.0
        shader.set_float("uWallFade", active_wall_fade)
        shader.set_float("uWallTop", self.wall_top)
        shader.set_vec4("uRoomBounds", self.room_bounds)
        shader.set_vec3("uMistColor", self.mist_color)
        shader.set_float("uTime", time)
        shader.set_float("uPlayerDanger", self.player_danger)
        shader.set_float("uPlayerLit", self.player_lit)

        if self.lightmap is not None:
            self._bind_texture(3, self.lightmap.texture)
            xmin, xmax, zmin, zmax = self.lightmap.bounds
            shader.set_int("uLightmap", 3)
            shader.set_int("uUseLightmap", 1)
            shader.set_vec2("uLightmapMin", (xmin, zmin))
            shader.set_vec2("uLightmapSize", (xmax - xmin, zmax - zmin))
            shader.set_vec3("uLightTint", self.light_tint)
            shader.set_float("uAmbient", self.ambient)
            shader.set_float("uLightStrength", self.light_strength)
            shader.set_float("uLightAdd", self.light_add)
            shader.set_float("uPenumbra", 0.0)
            shader.set_vec2("uSensePos", self.sense_pos)
            shader.set_float("uSenseRadius", self.sense_radius)
            shader.set_float(
                "uSenseStrength",
                self.sense_strength if self.sense_enabled else 0.0,
            )
            shader.set_vec3("uSenseColor", self.sense_color)
        else:
            shader.set_int("uUseLightmap", 0)
            shader.set_float("uAmbient", 1.0)
            shader.set_float("uLightStrength", 0.0)
            shader.set_float("uLightAdd", 0.0)
            shader.set_float("uPenumbra", 0.0)
            shader.set_vec2("uSensePos", self.sense_pos)
            shader.set_float("uSenseRadius", self.sense_radius)
            shader.set_float("uSenseStrength", 0.0)
            shader.set_vec3("uSenseColor", self.sense_color)

        for instance in instances:
            shader.set_mat4("uModel", instance.model)
            shader.set_vec3("uBaseColor", instance.color)
            shader.set_vec3("uRimColor", instance.rim)
            shader.set_float("uEmissive", instance.emissive)
            shader.set_float("uId", instance.id)
            shader.set_int("uMode", instance.mode)
            # Instance origin + one mode-specific scalar (mode 5: hole radius).
            origin = instance.model[3]
            shader.set_vec3("uInstancePos", (origin.x, origin.y, origin.z))
            shader.set_float("uExitRadius", instance.aux)
            instance.mesh.draw()

        GL.glDisable(GL.GL_DEPTH_TEST)
        GL.glDisable(GL.GL_CULL_FACE)

        # 2. edge mask
        self.edge.bind()
        GL.glClearColor(0.0, 0.0, 0.0, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        shader = self.sh_edge
        shader.use()
        self._bind_texture(0, self.scene.depth)
        shader.set_int("uDepth", 0)
        self._bind_texture(1, self.scene.normal_id)
        shader.set_int("uNormalId", 1)
        shader.set_vec2("uResolution", (self.width, self.height))
        shader.set_float("uNear", self.near)
        shader.set_float("uFar", self.far)
        shader.set_float("uThickness", 1.0)
        shader.set_float("uWallFade", active_wall_fade)
        self.quad.draw()

        # 3. bloom: threshold + separable blur
        self.bloom_a.bind()
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        shader = self.sh_threshold
        shader.use()
        self._bind_texture(0, self.scene.color)
        shader.set_int("uColor", 0)
        shader.set_float("uThreshold", 1.0)
        shader.set_float("uKnee", 0.8)
        self.quad.draw()

        texel = (1.0 / self.bloom_a.width, 1.0 / self.bloom_a.height)
        self.bloom_b.bind()
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        shader = self.sh_blur
        shader.use()
        self._bind_texture(0, self.bloom_a.color)
        shader.set_int("uColor", 0)
        shader.set_vec2("uTexel", texel)
        shader.set_vec2("uDirection", (1.0, 0.0))
        self.quad.draw()

        self.bloom_a.bind()
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        self._bind_texture(0, self.bloom_b.color)
        shader.set_int("uColor", 0)
        shader.set_vec2("uDirection", (0.0, 1.0))
        self.quad.draw()

        # 4. composite -> default framebuffer
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, 0)
        GL.glViewport(0, 0, self.width, self.height)
        GL.glClearColor(0.0, 0.0, 0.0, 1.0)
        GL.glClear(GL.GL_COLOR_BUFFER_BIT)
        shader = self.sh_composite
        shader.use()
        self._bind_texture(0, self.scene.color)
        shader.set_int("uColor", 0)
        self._bind_texture(1, self.edge.color)
        shader.set_int("uEdge", 1)
        self._bind_texture(2, self.bloom_a.color)
        shader.set_int("uBloom", 2)
        shader.set_float("uExposure", 1.05)
        shader.set_float("uBloomStrength", 0.22)
        shader.set_float("uEdgeStrength", 0.8)
        shader.set_float("uVignette", 0.55)
        shader.set_float("uWarn", self.screen_warn)
        shader.set_vec3("uTint", (1.02, 0.98, 1.06))
        shader.set_vec2("uResolution", (float(self.width), float(self.height)))
        shader.set_vec2("uMouse", self.reticle)
        shader.set_float("uHudExposure", self.hud_exposure)
        shader.set_float("uHudDash", self.hud_dash)
        shader.set_float("uHudShow", self.hud_show)
        shader.set_float("uReticleShow", self.reticle_show)
        shader.set_float("uReticleBlocked", self.reticle_blocked)
        shader.set_float("uReticleInteract", self.reticle_interact)
        shader.set_float("uReticleHurt", self.reticle_hurt)
        shader.set_float("uUiVeil", self.ui_veil)
        shader.set_float("uUiPromptPulse", self.ui_prompt_pulse)
        shader.set_float("uUiPromptY", self.ui_prompt_y)
        shader.set_float("uUiPauseBtn", self.ui_pause_btn)
        shader.set_float("uUiPauseHover", self.ui_pause_hover)
        shader.set_float("uUiTopBar", self.ui_top_bar)
        shader.set_float("uUiTime", time)
        self.quad.draw()

        GL.glEnable(GL.GL_DEPTH_TEST)

    def draw_cursor(self, time: float) -> None:
        """Draw the menu cursor over the finished frame.

        Reuses the composite reticle's SDF maths so menus show exactly the
        same anti-aliased ring + dot as gameplay. Drawn last (after the UI
        overlay and text), so panels can never hide it. Scissored to a small
        box around the pointer because the quad itself covers the screen.
        """
        cx, cy = float(self.reticle[0]), float(self.reticle[1])
        margin = 20.0
        if (
            cx < -margin
            or cy < -margin
            or cx > self.width + margin
            or cy > self.height + margin
        ):
            return

        previous_blend = bool(GL.glIsEnabled(GL.GL_BLEND))
        previous_depth = bool(GL.glIsEnabled(GL.GL_DEPTH_TEST))
        previous_scissor = bool(GL.glIsEnabled(GL.GL_SCISSOR_TEST))
        previous_src = int(GL.glGetIntegerv(GL.GL_BLEND_SRC_RGB))
        previous_dst = int(GL.glGetIntegerv(GL.GL_BLEND_DST_RGB))
        previous_box = GL.glGetIntegerv(GL.GL_SCISSOR_BOX)

        shader = self.sh_cursor
        shader.use()
        shader.set_vec2("uResolution", (float(self.width), float(self.height)))
        shader.set_vec2("uMouse", (cx, cy))
        shader.set_float("uInteract", float(self.reticle_interact))
        shader.set_float("uBlocked", float(self.reticle_blocked))
        shader.set_float("uHurt", float(self.reticle_hurt))
        shader.set_float("uTime", float(time))

        half = 16
        x0 = max(0, min(self.width, int(cx) - half))
        y0 = max(0, min(self.height, int(cy) - half))
        x1 = max(0, min(self.width, int(cx) + half))
        y1 = max(0, min(self.height, int(cy) + half))
        try:
            GL.glDisable(GL.GL_DEPTH_TEST)
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            if x1 > x0 and y1 > y0:
                GL.glEnable(GL.GL_SCISSOR_TEST)
                GL.glScissor(x0, y0, x1 - x0, y1 - y0)
            self.quad.draw()
        finally:
            if previous_scissor:
                GL.glScissor(
                    int(previous_box[0]),
                    int(previous_box[1]),
                    int(previous_box[2]),
                    int(previous_box[3]),
                )
            else:
                GL.glDisable(GL.GL_SCISSOR_TEST)
            GL.glBlendFunc(previous_src, previous_dst)
            if not previous_blend:
                GL.glDisable(GL.GL_BLEND)
            if previous_depth:
                GL.glEnable(GL.GL_DEPTH_TEST)
