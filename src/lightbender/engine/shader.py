"""GLSL program wrapper with compile logs and uniform caching. Owner: D1 Engine."""
from __future__ import annotations

from pathlib import Path

import glm
from OpenGL import GL


class Shader:
    """Compiles a vertex/fragment pair and exposes typed uniform setters."""

    def __init__(self, vert_path: str | Path, frag_path: str | Path) -> None:
        self.vert_path = Path(vert_path)
        self.frag_path = Path(frag_path)
        self.program = 0
        self._uniforms: dict[str, int] = {}
        self.reload()

    # -- compilation ---------------------------------------------------------
    def _compile(self, path: Path, kind: int) -> int:
        source = path.read_text(encoding="utf-8")
        shader = GL.glCreateShader(kind)
        GL.glShaderSource(shader, source)
        GL.glCompileShader(shader)
        if not GL.glGetShaderiv(shader, GL.GL_COMPILE_STATUS):
            log = GL.glGetShaderInfoLog(shader).decode("utf-8", "replace")
            GL.glDeleteShader(shader)
            label = "vertex" if kind == GL.GL_VERTEX_SHADER else "fragment"
            raise RuntimeError(f"{label} shader failed to compile: {path}\n{log}")
        return shader

    def reload(self) -> None:
        """Recompile from disk. Also the F5/shader hot-reload path."""
        vert = self._compile(self.vert_path, GL.GL_VERTEX_SHADER)
        frag = self._compile(self.frag_path, GL.GL_FRAGMENT_SHADER)
        program = GL.glCreateProgram()
        GL.glAttachShader(program, vert)
        GL.glAttachShader(program, frag)
        GL.glLinkProgram(program)
        GL.glDeleteShader(vert)
        GL.glDeleteShader(frag)
        if not GL.glGetProgramiv(program, GL.GL_LINK_STATUS):
            log = GL.glGetProgramInfoLog(program).decode("utf-8", "replace")
            GL.glDeleteProgram(program)
            raise RuntimeError(f"program failed to link: {self.vert_path}\n{log}")
        if self.program:
            GL.glDeleteProgram(self.program)
        self.program = program
        self._uniforms.clear()

    # -- binding -------------------------------------------------------------
    def use(self) -> None:
        GL.glUseProgram(self.program)

    def loc(self, name: str) -> int:
        if name not in self._uniforms:
            self._uniforms[name] = GL.glGetUniformLocation(self.program, name)
        return self._uniforms[name]

    # -- uniforms ------------------------------------------------------------
    def set_int(self, name: str, value: int) -> None:
        location = self.loc(name)
        if location >= 0:
            GL.glUniform1i(location, int(value))

    def set_float(self, name: str, value: float) -> None:
        location = self.loc(name)
        if location >= 0:
            GL.glUniform1f(location, float(value))

    def set_vec2(self, name: str, value) -> None:
        location = self.loc(name)
        if location >= 0:
            GL.glUniform2f(location, float(value[0]), float(value[1]))

    def set_vec3(self, name: str, value) -> None:
        location = self.loc(name)
        if location >= 0:
            GL.glUniform3f(location, float(value[0]), float(value[1]), float(value[2]))

    def set_vec4(self, name: str, value) -> None:
        location = self.loc(name)
        if location >= 0:
            GL.glUniform4f(location, float(value[0]), float(value[1]), float(value[2]), float(value[3]))

    def set_mat4(self, name: str, value) -> None:
        location = self.loc(name)
        if location >= 0:
            GL.glUniformMatrix4fv(location, 1, GL.GL_FALSE, glm.value_ptr(value))

    def set_mat3(self, name: str, value) -> None:
        location = self.loc(name)
        if location >= 0:
            GL.glUniformMatrix3fv(location, 1, GL.GL_FALSE, glm.value_ptr(value))
