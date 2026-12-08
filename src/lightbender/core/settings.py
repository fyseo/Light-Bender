"""Persisted player settings for display and audio.

The file lives outside the repository so a checkout never carries machine
specific values. Missing or malformed files fall back to the defaults, which is
why a first launch opens in borderless fullscreen.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

DISPLAY_MODES: tuple[str, ...] = ("windowed", "borderless", "fullscreen")
DISPLAY_MODE_LABELS: dict[str, str] = {
    "windowed": "WINDOWED",
    "borderless": "BORDERLESS",
    "fullscreen": "FULLSCREEN",
}


@dataclass(slots=True)
class Settings:
    """Player-facing options that survive a restart."""

    master_volume: float = 0.8
    muted: bool = False
    display_mode: str = "borderless"
    window_width: int = 1600
    window_height: int = 900
    refresh_rate: int = 0
    vsync: bool = True

    def sanitized(self) -> "Settings":
        """Return a copy with every field clamped to a valid range."""
        mode = self.display_mode if self.display_mode in DISPLAY_MODES else "borderless"
        return Settings(
            master_volume=_clamp_float(self.master_volume, 0.0, 1.0, 0.8),
            muted=bool(self.muted),
            display_mode=mode,
            window_width=_clamp_int(self.window_width, 640, 7680, 1600),
            window_height=_clamp_int(self.window_height, 360, 4320, 900),
            refresh_rate=_clamp_int(self.refresh_rate, 0, 480, 0),
            vsync=bool(self.vsync),
        )


def settings_path() -> Path:
    """Return the platform-appropriate settings path."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "Light-Bender" / "settings.json"


def load_settings(path: Path | None = None) -> Settings:
    """Load settings, returning defaults when the file is absent or invalid."""
    target = settings_path() if path is None else Path(path)
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return Settings()
    except (OSError, ValueError) as exc:
        print(f"[settings] could not read {target}: {exc}; using defaults")
        return Settings()
    if not isinstance(raw, dict):
        print(f"[settings] {target} is not a JSON object; using defaults")
        return Settings()
    defaults = Settings()
    return Settings(
        master_volume=raw.get("master_volume", defaults.master_volume),
        muted=raw.get("muted", defaults.muted),
        display_mode=raw.get("display_mode", defaults.display_mode),
        window_width=raw.get("window_width", defaults.window_width),
        window_height=raw.get("window_height", defaults.window_height),
        refresh_rate=raw.get("refresh_rate", defaults.refresh_rate),
        vsync=raw.get("vsync", defaults.vsync),
    ).sanitized()


def save_settings(settings: Settings, path: Path | None = None) -> bool:
    """Write settings atomically. Returns False when the path is unwritable."""
    target = settings_path() if path is None else Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_text(
            json.dumps(asdict(settings.sanitized()), indent=2) + "\n",
            encoding="utf-8",
        )
        temporary.replace(target)
        return True
    except OSError as exc:
        print(f"[settings] could not write {target}: {exc}")
        return False


def _clamp_float(value, low: float, high: float, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return min(high, max(low, number))


def _clamp_int(value, low: int, high: int, fallback: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return min(high, max(low, number))


if __name__ == "__main__":
    sample = Settings(master_volume=4.0, display_mode="nope", window_width=10)
    fixed = sample.sanitized()
    assert fixed.master_volume == 1.0
    assert fixed.display_mode == "borderless"
    assert fixed.window_width == 640
    print("SETTINGS_TEST_OK")
