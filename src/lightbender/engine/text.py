"""Procedural 5x7 bitmap text rendered in screen space with OpenGL 3.3.

The glyph atlas is generated at import-time from embedded bit patterns; no font
files or compatibility-profile features are used. ``size`` is the integer-sized
pixel scale of each bitmap cell (the glyph height is ``7 * size`` pixels).
"""
from __future__ import annotations

import ctypes
import math
import sys
from typing import Final

import glfw
import numpy as np
from OpenGL import GL


# Each glyph is seven rows of five binary pixels, top row first.
_GLYPH_ROWS: Final[dict[str, tuple[str, ...]]] = {
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01111", "10000", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "10000", "11110", "00001", "00001", "11110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    " ": ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    ".": ("00000", "00000", "00000", "00000", "00000", "00110", "00110"),
    ":": ("00000", "00110", "00110", "00000", "00110", "00110", "00000"),
    "!": ("00100", "00100", "00100", "00100", "00100", "00000", "00100"),
    "?": ("01110", "10001", "00001", "00010", "00100", "00000", "00100"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    "/": ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
}

GLYPH_CHARS: Final[str] = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .:!?-/"
GLYPH_WIDTH: Final[int] = 5
GLYPH_HEIGHT: Final[int] = 7
GLYPH_COLUMNS: Final[int] = 8
GLYPH_ROWS: Final[int] = math.ceil(len(GLYPH_CHARS) / GLYPH_COLUMNS)
ATLAS_WIDTH: Final[int] = GLYPH_COLUMNS * GLYPH_WIDTH
ATLAS_HEIGHT: Final[int] = GLYPH_ROWS * GLYPH_HEIGHT
_CELL_INDEX: Final[dict[str, int]] = {char: i for i, char in enumerate(GLYPH_CHARS)}


_VERTEX_SOURCE: Final[str] = """#version 330 core
layout (location = 0) in vec2 aPosition;
layout (location = 1) in vec2 aTexCoord;
uniform vec2 uResolution;
out vec2 vTexCoord;
void main() {
    vec2 ndc = (aPosition / uResolution) * 2.0 - 1.0;
    gl_Position = vec4(ndc, 0.0, 1.0);
    vTexCoord = aTexCoord;
}
"""
_FRAGMENT_SOURCE: Final[str] = """#version 330 core
in vec2 vTexCoord;
uniform sampler2D uAtlas;
uniform vec3 uColor;
out vec4 fragColor;
void main() {
    float coverage = texture(uAtlas, vTexCoord).r;
    fragColor = vec4(uColor, coverage);
}
"""


def _build_glyph_atlas() -> np.ndarray:
    """Return the bottom-up, contiguous uint8 single-channel glyph atlas."""
    atlas = np.zeros((ATLAS_HEIGHT, ATLAS_WIDTH), dtype=np.uint8)
    for index, char in enumerate(GLYPH_CHARS):
        rows = _GLYPH_ROWS[char]
        if len(rows) != GLYPH_HEIGHT or any(len(row) != GLYPH_WIDTH for row in rows):
            raise AssertionError(f"glyph {char!r} must be {GLYPH_WIDTH}x{GLYPH_HEIGHT}")
        cell_x = (index % GLYPH_COLUMNS) * GLYPH_WIDTH
        cell_y = (index // GLYPH_COLUMNS) * GLYPH_HEIGHT
        for top_row, bits in enumerate(rows):
            for column, bit in enumerate(bits):
                if bit == "1":
                    # OpenGL texture row zero is the bottom row.
                    atlas[cell_y + GLYPH_HEIGHT - 1 - top_row, cell_x + column] = 255
                elif bit != "0":
                    raise AssertionError(f"invalid bitmap value {bit!r} for {char!r}")
    if atlas.dtype != np.uint8 or not atlas.flags.c_contiguous:
        raise AssertionError("glyph atlas must be a C-contiguous uint8 array")
    return atlas


_GLYPH_ATLAS: Final[np.ndarray] = _build_glyph_atlas()


def _build_text_vertices(
    text: str, x: float, y: float, size: float
) -> np.ndarray:
    """Build pixel-coordinate triangle vertices and atlas UVs for a string.

    ``x`` and ``y`` are the lower-left screen-space origin. Coordinates and the
    bitmap scale are rounded to whole pixels for crisp edges. Each vertex is
    ``(pixel_x, pixel_y, u, v)``; the result is always float32 and C-contiguous.
    """
    if size <= 0.0 or not text:
        return np.empty((0, 4), dtype=np.float32)
    scale = max(1, int(round(size)))
    origin_x = int(round(x))
    origin_y = int(round(y))
    cursor_x = origin_x
    cursor_y = origin_y
    vertices: list[tuple[float, float, float, float]] = []

    def emit_quad(left: int, bottom: int, char: str) -> None:
        index = _CELL_INDEX.get(char, _CELL_INDEX["?"])
        column = index % GLYPH_COLUMNS
        row = index // GLYPH_COLUMNS
        u0 = column * GLYPH_WIDTH / ATLAS_WIDTH
        u1 = (column + 1) * GLYPH_WIDTH / ATLAS_WIDTH
        v0 = row * GLYPH_HEIGHT / ATLAS_HEIGHT
        v1 = (row + 1) * GLYPH_HEIGHT / ATLAS_HEIGHT
        right = left + GLYPH_WIDTH * scale
        top = bottom + GLYPH_HEIGHT * scale
        bl = (left, bottom, u0, v0)
        br = (right, bottom, u1, v0)
        tr = (right, top, u1, v1)
        tl = (left, top, u0, v1)
        vertices.extend((bl, br, tr, bl, tr, tl))

    for char in text:
        if char == "\n":
            cursor_x = origin_x
            cursor_y -= (GLYPH_HEIGHT + 2) * scale
            continue
        resolved = char.upper()
        if resolved not in _CELL_INDEX:
            resolved = "?"
        if resolved != " ":
            emit_quad(cursor_x, cursor_y, resolved)
        cursor_x += (GLYPH_WIDTH + 1) * scale

    result = np.asarray(vertices, dtype=np.float32).reshape((-1, 4))
    if not result.flags.c_contiguous:
        result = np.ascontiguousarray(result, dtype=np.float32)
    return result


def _int_state(parameter: int) -> int:
    """Read a scalar OpenGL integer state despite PyOpenGL's return variants."""
    return int(np.asarray(GL.glGetIntegerv(parameter)).reshape(-1)[0])


def _compile_shader(kind: int, source: str, label: str) -> int:
    """Compile an inline shader and raise an actionable error on failure."""
    shader = int(GL.glCreateShader(kind))
    GL.glShaderSource(shader, source)
    GL.glCompileShader(shader)
    if not GL.glGetShaderiv(shader, GL.GL_COMPILE_STATUS):
        log = GL.glGetShaderInfoLog(shader)
        if isinstance(log, bytes):
            log = log.decode("utf-8", "replace")
        GL.glDeleteShader(shader)
        raise RuntimeError(f"text {label} shader failed to compile:\n{log}")
    return shader


def _create_program() -> int:
    """Compile and link the OpenGL 3.3 text shaders."""
    vertex = _compile_shader(GL.GL_VERTEX_SHADER, _VERTEX_SOURCE, "vertex")
    try:
        fragment = _compile_shader(GL.GL_FRAGMENT_SHADER, _FRAGMENT_SOURCE, "fragment")
    except Exception:
        GL.glDeleteShader(vertex)
        raise
    program = int(GL.glCreateProgram())
    GL.glAttachShader(program, vertex)
    GL.glAttachShader(program, fragment)
    GL.glLinkProgram(program)
    GL.glDeleteShader(vertex)
    GL.glDeleteShader(fragment)
    if not GL.glGetProgramiv(program, GL.GL_LINK_STATUS):
        log = GL.glGetProgramInfoLog(program)
        if isinstance(log, bytes):
            log = log.decode("utf-8", "replace")
        GL.glDeleteProgram(program)
        raise RuntimeError(f"text shader program failed to link:\n{log}")
    return program


class TextRenderer:
    """Draw crisp bitmap text in screen pixels with one batch per string.

    Construction and ``destroy`` require a current OpenGL 3.3 context. ``draw``
    restores the active program, VAO, array-buffer binding, unit-zero texture
    binding, active texture unit, blend configuration, and depth/cull enable
    states that it changes. The current viewport must match ``resize`` dimensions.
    """

    def __init__(self, width: int, height: int) -> None:
        """Create the atlas texture, dynamic vertex buffer, and shader program."""
        self.width = max(1, int(width))
        self.height = max(1, int(height))
        self.program = 0
        self.vao = 0
        self.vbo = 0
        self.texture = 0
        self._locations: dict[str, int] = {}

        # Restore bindings changed during allocation; the caller owns GL state.
        previous_vao = _int_state(GL.GL_VERTEX_ARRAY_BINDING)
        previous_array_buffer = _int_state(GL.GL_ARRAY_BUFFER_BINDING)
        previous_active_texture = _int_state(GL.GL_ACTIVE_TEXTURE)
        GL.glActiveTexture(GL.GL_TEXTURE0)
        previous_texture = _int_state(GL.GL_TEXTURE_BINDING_2D)
        previous_unpack = _int_state(GL.GL_UNPACK_ALIGNMENT)
        try:
            self.program = _create_program()
            self._locations = {
                name: int(GL.glGetUniformLocation(self.program, name))
                for name in ("uResolution", "uAtlas", "uColor")
            }

            self.texture = int(GL.glGenTextures(1))
            GL.glBindTexture(GL.GL_TEXTURE_2D, self.texture)
            GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, 1)
            GL.glTexImage2D(
                GL.GL_TEXTURE_2D,
                0,
                GL.GL_R8,
                ATLAS_WIDTH,
                ATLAS_HEIGHT,
                0,
                GL.GL_RED,
                GL.GL_UNSIGNED_BYTE,
                _GLYPH_ATLAS,
            )
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_NEAREST)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_NEAREST)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE)
            GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)

            self.vao = int(GL.glGenVertexArrays(1))
            self.vbo = int(GL.glGenBuffers(1))
            GL.glBindVertexArray(self.vao)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
            GL.glBufferData(GL.GL_ARRAY_BUFFER, 0, None, GL.GL_DYNAMIC_DRAW)
            stride = 4 * np.dtype(np.float32).itemsize
            GL.glEnableVertexAttribArray(0)
            GL.glVertexAttribPointer(0, 2, GL.GL_FLOAT, GL.GL_FALSE, stride, None)
            GL.glEnableVertexAttribArray(1)
            GL.glVertexAttribPointer(
                1, 2, GL.GL_FLOAT, GL.GL_FALSE, stride, ctypes.c_void_p(2 * 4)
            )
        except Exception:
            self.destroy()
            raise
        finally:
            GL.glPixelStorei(GL.GL_UNPACK_ALIGNMENT, previous_unpack)
            GL.glBindVertexArray(previous_vao)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, previous_array_buffer)
            GL.glBindTexture(GL.GL_TEXTURE_2D, previous_texture)
            GL.glActiveTexture(previous_active_texture)

    def resize(self, width: int, height: int) -> None:
        """Update the pixel dimensions used to convert screen coordinates."""
        self.width = max(1, int(width))
        self.height = max(1, int(height))

    def draw(
        self,
        s: str,
        x: float,
        y: float,
        size: float,
        color: tuple[float, float, float],
    ) -> None:
        """Draw one string at a bottom-left-origin screen-pixel position.

        ASCII letters are case-insensitive. Unsupported characters are rendered
        as ``?``; a newline moves to the next line. A blank string or non-positive
        size is a no-op. The string is submitted in one ``glDrawArrays`` batch.
        """
        if not s or size <= 0.0:
            return
        vertices = _build_text_vertices(s, x, y, size)
        if vertices.size == 0:
            return
        if vertices.dtype != np.float32 or not vertices.flags.c_contiguous:
            raise AssertionError("text vertices must be float32 and C-contiguous")

        previous_program = _int_state(GL.GL_CURRENT_PROGRAM)
        previous_vao = _int_state(GL.GL_VERTEX_ARRAY_BINDING)
        previous_array_buffer = _int_state(GL.GL_ARRAY_BUFFER_BINDING)
        previous_active_texture = _int_state(GL.GL_ACTIVE_TEXTURE)
        GL.glActiveTexture(GL.GL_TEXTURE0)
        previous_texture = _int_state(GL.GL_TEXTURE_BINDING_2D)
        previous_blend = bool(GL.glIsEnabled(GL.GL_BLEND))
        previous_depth = bool(GL.glIsEnabled(GL.GL_DEPTH_TEST))
        previous_cull = bool(GL.glIsEnabled(GL.GL_CULL_FACE))
        previous_blend_src_rgb = _int_state(GL.GL_BLEND_SRC_RGB)
        previous_blend_dst_rgb = _int_state(GL.GL_BLEND_DST_RGB)
        previous_blend_src_alpha = _int_state(GL.GL_BLEND_SRC_ALPHA)
        previous_blend_dst_alpha = _int_state(GL.GL_BLEND_DST_ALPHA)
        previous_blend_eq_rgb = _int_state(GL.GL_BLEND_EQUATION_RGB)
        previous_blend_eq_alpha = _int_state(GL.GL_BLEND_EQUATION_ALPHA)

        try:
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendEquationSeparate(GL.GL_FUNC_ADD, GL.GL_FUNC_ADD)
            GL.glBlendFuncSeparate(
                GL.GL_SRC_ALPHA,
                GL.GL_ONE_MINUS_SRC_ALPHA,
                GL.GL_ONE,
                GL.GL_ONE_MINUS_SRC_ALPHA,
            )
            GL.glDisable(GL.GL_DEPTH_TEST)
            GL.glDisable(GL.GL_CULL_FACE)
            GL.glUseProgram(self.program)
            GL.glUniform2f(self._locations["uResolution"], float(self.width), float(self.height))
            GL.glUniform3f(
                self._locations["uColor"], float(color[0]), float(color[1]), float(color[2])
            )
            GL.glUniform1i(self._locations["uAtlas"], 0)
            GL.glBindTexture(GL.GL_TEXTURE_2D, self.texture)
            GL.glBindVertexArray(self.vao)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.vbo)
            GL.glBufferData(
                GL.GL_ARRAY_BUFFER, vertices.nbytes, vertices, GL.GL_DYNAMIC_DRAW
            )
            GL.glDrawArrays(GL.GL_TRIANGLES, 0, len(vertices))
        finally:
            GL.glUseProgram(previous_program)
            GL.glBindVertexArray(previous_vao)
            GL.glBindBuffer(GL.GL_ARRAY_BUFFER, previous_array_buffer)
            GL.glBindTexture(GL.GL_TEXTURE_2D, previous_texture)
            GL.glActiveTexture(previous_active_texture)
            GL.glBlendFuncSeparate(
                previous_blend_src_rgb,
                previous_blend_dst_rgb,
                previous_blend_src_alpha,
                previous_blend_dst_alpha,
            )
            GL.glBlendEquationSeparate(previous_blend_eq_rgb, previous_blend_eq_alpha)
            (GL.glEnable if previous_blend else GL.glDisable)(GL.GL_BLEND)
            (GL.glEnable if previous_depth else GL.glDisable)(GL.GL_DEPTH_TEST)
            (GL.glEnable if previous_cull else GL.glDisable)(GL.GL_CULL_FACE)

    def destroy(self) -> None:
        """Release the owned GL program, texture, VAO, and vertex buffer."""
        if self.vbo:
            GL.glDeleteBuffers(1, [self.vbo])
            self.vbo = 0
        if self.vao:
            GL.glDeleteVertexArrays(1, [self.vao])
            self.vao = 0
        if self.texture:
            GL.glDeleteTextures(1, [self.texture])
            self.texture = 0
        if self.program:
            GL.glDeleteProgram(self.program)
            self.program = 0


def _run_self_test() -> None:
    """Run GL-independent atlas and geometry checks for this module."""
    atlas = _build_glyph_atlas()
    assert atlas.shape == (ATLAS_HEIGHT, ATLAS_WIDTH)
    assert atlas.dtype == np.uint8 and atlas.flags.c_contiguous
    assert len(GLYPH_CHARS) == len(_GLYPH_ROWS) == 43
    assert int(np.count_nonzero(atlas)) > 0
    assert all(char in _CELL_INDEX for char in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 .:!?-/")

    vertices = _build_text_vertices("A z?\n!", 11.4, 17.6, 2.0)
    assert vertices.shape == (24, 4)
    assert vertices.dtype == np.float32 and vertices.flags.c_contiguous
    assert np.isfinite(vertices).all()
    # A and z? occupy three quads on line one; ! is on line two.
    assert float(vertices[:, 0].min()) == 11.0
    assert float(vertices[:, 0].max()) == 11.0 + 3 * 6 * 2 + 5 * 2
    assert float(vertices[:, 1].min()) == 18.0 - 9 * 2
    assert float(vertices[:, 1].max()) == 18.0 + 7 * 2
    assert float(vertices[:, 2].min()) >= 0.0 and float(vertices[:, 2].max()) <= 1.0
    assert float(vertices[:, 3].min()) >= 0.0 and float(vertices[:, 3].max()) <= 1.0
    fallback = _build_text_vertices("é", 0, 0, 1)
    question = _build_text_vertices("?", 0, 0, 1)
    assert np.array_equal(fallback, question)
    print(
        f"TEXT_TEST_OK atlas={ATLAS_WIDTH}x{ATLAS_HEIGHT} "
        f"glyphs={len(GLYPH_CHARS)} vertices={len(vertices)}"
    )


def _run_gl_smoke_test() -> None:
    """Optionally create a hidden GLFW context and exercise init/draw/destroy."""
    if not glfw.init():
        print("TEXT_GL_SMOKE_SKIPPED glfw.init() failed (no display/context available)")
        return
    window = None
    renderer = None
    try:
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
        glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
        glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
        window = glfw.create_window(64, 64, "text smoke", None, None)
        if not window:
            print("TEXT_GL_SMOKE_SKIPPED GLFW could not create a hidden OpenGL 3.3 window")
            return
        glfw.make_context_current(window)
        renderer = TextRenderer(64, 64)
        renderer.draw("A1!?", 2, 3, 1, (1.0, 0.8, 0.4))
        GL.glFinish()
        error = GL.glGetError()
        if error != GL.GL_NO_ERROR:
            raise RuntimeError(f"OpenGL error after text draw: 0x{error:04x}")
        print("TEXT_GL_SMOKE_OK hidden OpenGL 3.3 context init/draw/destroy")
    finally:
        if renderer is not None:
            renderer.destroy()
        if window is not None:
            glfw.destroy_window(window)
        glfw.terminate()


if __name__ == "__main__":
    _run_self_test()
    if "--gl-smoke" in sys.argv:
        _run_gl_smoke_test()
