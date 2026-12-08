"""D5 procedural audio playback.

Cues: bolt (bright zap), shatter (glass-like burst), dash (airy rush), land
(low thump), hurt (rough warning), bleach (descending wash), grab (short
mechanical catch), rotate (rising metallic tick), relight (warm rise), and
exit (resolved chord). ``ambient.wav`` is a quiet seamless room bed and ``music.wav`` is its slow
musical companion. Both beds loop continuously; transitions duck only ambient.

Create one :class:`Audio` for the lifetime of the app, call ``start_ambient``
once, and route gameplay events through ``play``. ``on_room_transition`` and
``play("bleach")`` duck the ambient bed by 6 dB for one second. Mute is owned
by this long-lived object, so it naturally survives room changes.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Generator

import numpy as np

try:
    import miniaudio
except ImportError:
    miniaudio = None  # type: ignore[assignment]


_CUES = (
    "bolt",
    "shatter",
    "dash",
    "land",
    "hurt",
    "bleach",
    "grab",
    "rotate",
    "relight",
    "exit",
)
_AMBIENT = "ambient"
_DEFAULT_SAMPLE_RATE = 44_100
_DUCK_GAIN = 10.0 ** (-6.0 / 20.0)
_DUCK_SECONDS = 1.0
_LOGGER = logging.getLogger(__name__)


@dataclass
class _Voice:
    samples: np.ndarray
    volume: float
    looping: bool
    bus: str | None = None
    cursor: int = 0


class Audio:
    """Non-blocking miniaudio mixer with optional headless operation.

    Args:
        asset_dir: Directory containing the generated WAV files. Defaults to
            the repository's ``assets/audio`` directory.
        sample_rate: Device/mixer sample rate.
        start_device: Open a playback device. Set false for tests and headless
            environments; audio calls still safely enqueue and mix in memory.
    """

    def __init__(
        self,
        asset_dir: str | Path | None = None,
        sample_rate: int = _DEFAULT_SAMPLE_RATE,
        start_device: bool = True,
    ) -> None:
        self.sample_rate = sample_rate
        if asset_dir is None:
            asset_dir = Path(__file__).resolve().parents[3] / "assets" / "audio"
        self.asset_dir = Path(asset_dir)
        self._samples: dict[str, np.ndarray] = {}
        self._warned_missing: set[str] = set()
        self._commands: queue.SimpleQueue[tuple] = queue.SimpleQueue()
        self._voices: list[_Voice] = []
        self._duck_frames = 0
        self._muted = threading.Event()
        self._master_volume = 1.0
        self._device = None
        self._stream: Generator | None = None
        self._load_assets()
        if start_device:
            self._open_device()

    def _warn_missing(self, name: str) -> None:
        if name in self._warned_missing:
            return
        self._warned_missing.add(name)
        _LOGGER.warning(
            "Audio file is missing or unreadable: %s. Regenerate audio with "
            "'python tools/gen_audio.py'; playback of this cue will be silent.",
            self.asset_dir / f"{name}.wav",
        )

    def _load_assets(self) -> None:
        for name in (*_CUES, _AMBIENT, "music"):
            path = self.asset_dir / f"{name}.wav"
            try:
                with wave.open(str(path), "rb") as wav:
                    if wav.getnchannels() != 1 or wav.getsampwidth() != 2:
                        raise ValueError("expected mono PCM16")
                    source_rate = wav.getframerate()
                    pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
                if pcm.size == 0:
                    raise ValueError("file contains no samples")
                samples = pcm.astype(np.float32) / 32768.0
                if source_rate != self.sample_rate:
                    target_size = max(1, round(samples.size * self.sample_rate / source_rate))
                    source_x = np.arange(samples.size, dtype=np.float64)
                    target_x = np.arange(target_size, dtype=np.float64) * source_rate / self.sample_rate
                    samples = np.interp(target_x, source_x, samples).astype(np.float32)
                self._samples[name] = np.ascontiguousarray(samples, dtype=np.float32)
            except (OSError, EOFError, ValueError, wave.Error) as exc:
                self._warn_missing(name)
                _LOGGER.debug("Could not load %s: %s", path, exc)

    def _open_device(self) -> None:
        if miniaudio is None:
            _LOGGER.warning("miniaudio is unavailable; audio is silent. Install project dependencies.")
            return
        try:
            self._device = miniaudio.PlaybackDevice(
                output_format=miniaudio.SampleFormat.SIGNED16,
                nchannels=2,
                sample_rate=self.sample_rate,
                buffersize_msec=40,
                app_name="Light-Bender",
            )
            self._stream = self._playback_stream()
            next(self._stream)
            self._device.start(self._stream)
        except Exception as exc:
            self._device = None
            self._stream = None
            _LOGGER.warning("Could not open an audio output device; continuing silently: %s", exc)

    def _playback_stream(self) -> Generator[np.ndarray, int, None]:
        frame_count = yield
        while True:
            frame_count = yield self._mix_frames(frame_count)

    def play(self, cue: str, vol: float = 1.0) -> bool:
        """Queue a sound effect without waiting for playback.

        Returns false for unknown or missing cues; either case degrades to
        silence and logs an actionable warning.
        """
        if cue not in _CUES:
            _LOGGER.warning("Unknown audio cue %r; supported cues: %s.", cue, ", ".join(_CUES))
            return False
        samples = self._samples.get(cue)
        if samples is None:
            self._warn_missing(cue)
            return False
        if cue == "bleach":
            self.duck_ambient()
        self._commands.put(("voice", samples, self._bounded_volume(vol), False, False))
        return True

    def start_ambient(self, vol: float = 0.22) -> bool:
        """Start or restart the ambient and slow-music loops together."""
        samples = self._samples.get(_AMBIENT)
        if samples is not None:
            self._commands.put(("bed", _AMBIENT, samples, self._bounded_volume(vol)))
        else:
            self._warn_missing(_AMBIENT)
        self.start_music()
        return samples is not None

    def start_music(self, vol: float = 0.20) -> bool:
        """Start or restart the seamless slow-music loop independently."""
        samples = self._samples.get("music")
        if samples is None:
            self._warn_missing("music")
            return False
        self._commands.put(("bed", "music", samples, self._bounded_volume(vol)))
        return True

    def duck_ambient(self, seconds: float = _DUCK_SECONDS) -> None:
        """Lower the ambient bed by 6 dB for the requested duration."""
        self._commands.put(("duck", max(0, round(seconds * self.sample_rate))))

    def on_room_transition(self) -> None:
        """Apply the brief ambient duck used when changing rooms."""
        self.duck_ambient()

    def set_muted(self, muted: bool) -> None:
        """Mute or unmute all playback immediately."""
        if muted:
            self._muted.set()
        else:
            self._muted.clear()

    def toggle_mute(self) -> bool:
        """Toggle mute and return the new muted state."""
        if self._muted.is_set():
            self._muted.clear()
        else:
            self._muted.set()
        return self._muted.is_set()

    @property
    def muted(self) -> bool:
        """Whether playback is currently muted."""
        return self._muted.is_set()

    def set_volume(self, volume: float) -> float:
        """Set the master output gain (0..1) and return the clamped value."""
        self._master_volume = float(np.clip(volume, 0.0, 1.0))
        return self._master_volume

    @property
    def volume(self) -> float:
        """Current master output gain in 0..1."""
        return self._master_volume

    @staticmethod
    def _bounded_volume(vol: float) -> float:
        return float(np.clip(vol, 0.0, 1.0))

    def _drain_commands(self) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                break
            kind = command[0]
            if kind == "duck":
                self._duck_frames = command[1]
            elif kind == "bed":
                bus, samples, volume = command[1:]
                self._voices = [voice for voice in self._voices if voice.bus != bus]
                self._voices.append(_Voice(samples, volume, True, bus))
            elif kind == "voice":
                self._voices.append(_Voice(command[1], command[2], command[3]))

    def _add_voice(self, output: np.ndarray, voice: _Voice) -> bool:
        frame_count = output.size
        if voice.looping:
            written = 0
            sample_count = voice.samples.size
            while written < frame_count:
                count = min(frame_count - written, sample_count - voice.cursor)
                output[written : written + count] += voice.samples[voice.cursor : voice.cursor + count] * voice.volume
                written += count
                voice.cursor = (voice.cursor + count) % sample_count
            return True
        count = min(frame_count, voice.samples.size - voice.cursor)
        if count > 0:
            output[:count] += voice.samples[voice.cursor : voice.cursor + count] * voice.volume
            voice.cursor += count
        return voice.cursor < voice.samples.size

    def _mix_frames(self, frame_count: int) -> np.ndarray:
        """Mix one callback block into the int16 stereo format used by miniaudio."""
        self._drain_commands()
        mixed = np.zeros(frame_count, dtype=np.float32)
        remaining: list[_Voice] = []
        for voice in self._voices:
            if voice.bus == _AMBIENT and self._duck_frames > 0:
                ducked = min(frame_count, self._duck_frames)
                if ducked:
                    segment = np.zeros(ducked, dtype=np.float32)
                    still_active = self._add_voice(segment, voice)
                    mixed[:ducked] += segment * _DUCK_GAIN
                    if ducked < frame_count:
                        tail = np.zeros(frame_count - ducked, dtype=np.float32)
                        self._add_voice(tail, voice)
                        mixed[ducked:] += tail
                    if still_active:
                        remaining.append(voice)
                    continue
            if self._add_voice(mixed, voice):
                remaining.append(voice)
        self._voices = remaining
        if self._duck_frames:
            self._duck_frames = max(0, self._duck_frames - frame_count)
        mixed *= self._master_volume
        if self._muted.is_set():
            mixed.fill(0.0)
        mono_i16 = np.clip(mixed, -1.0, 1.0)
        mono_i16 = (mono_i16 * 32767.0).astype(np.int16)
        stereo = np.empty((frame_count, 2), dtype=np.int16)
        stereo[:, 0] = mono_i16
        stereo[:, 1] = mono_i16
        return stereo

    def close(self) -> None:
        """Stop playback and release the output device."""
        if self._device is not None:
            try:
                self._device.stop()
                self._device.close()
            except Exception as exc:
                _LOGGER.debug("Audio device shutdown reported: %s", exc)
            self._device = None
            self._stream = None

    def __enter__(self) -> Audio:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _selftest() -> None:
    """Run headless mixer, mute, missing-file, and overlap timing checks."""
    with Audio(start_device=False) as audio:
        if not all(name in audio._samples for name in (*_CUES, _AMBIENT, "music")):
            raise SystemExit("AUDIO_TEST_FAIL generated WAVs are missing; run python tools/gen_audio.py")
        for _ in range(20):
            if not audio.play("bolt"):
                raise SystemExit("AUDIO_TEST_FAIL bolt cue unavailable")
        start = time.perf_counter()
        audio._mix_frames(512)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        audio._voices.clear()
        audio.start_ambient(vol=1.0)
        audio._mix_frames(1)
        buses = {voice.bus for voice in audio._voices}
        if buses != {_AMBIENT, "music"}:
            raise SystemExit(f"AUDIO_TEST_FAIL start_ambient started beds {buses}")
        audio._voices = [voice for voice in audio._voices if voice.bus == _AMBIENT]
        audio._voices[0].cursor = 0
        normal = audio._mix_frames(512)
        audio._voices.clear()
        audio.start_ambient(vol=1.0)
        audio._mix_frames(1)
        audio._voices = [voice for voice in audio._voices if voice.bus == _AMBIENT]
        audio._voices[0].cursor = 0
        audio.duck_ambient()
        ducked = audio._mix_frames(512)
        normal_rms = float(np.sqrt(np.mean(normal.astype(np.float32) ** 2)))
        ducked_rms = float(np.sqrt(np.mean(ducked.astype(np.float32) ** 2)))
        duck_ratio = ducked_rms / max(normal_rms, 1.0)
        if not 0.48 <= duck_ratio <= 0.52:
            raise SystemExit(f"AUDIO_TEST_FAIL ambient duck ratio was {duck_ratio:.3f}, expected about 0.501")
        audio._voices.clear()
        audio.start_music(vol=1.0)
        audio._mix_frames(1)
        audio._voices[0].cursor = 0
        music_normal = audio._mix_frames(512)
        audio._voices.clear()
        audio.start_music(vol=1.0)
        audio.duck_ambient()
        audio._mix_frames(1)
        audio._voices[0].cursor = 0
        music_ducked = audio._mix_frames(512)
        if not np.array_equal(music_normal, music_ducked):
            raise SystemExit("AUDIO_TEST_FAIL ambient duck affected music")
        audio._voices.clear()
        audio.start_ambient(vol=1.0)
        audio.set_muted(True)
        silent = audio._mix_frames(256)
        if np.any(silent) or {voice.bus for voice in audio._voices} != {_AMBIENT, "music"}:
            raise SystemExit("AUDIO_TEST_FAIL mute allowed nonzero output")
        audio.set_muted(False)
        if elapsed_ms >= 2.0:
            raise SystemExit(f"AUDIO_TEST_FAIL 20-voice mix took {elapsed_ms:.3f} ms (limit 2 ms)")
        stream = audio._playback_stream()
        next(stream)
        first_block = stream.send(128)
        second_block = stream.send(64)
        stream.close()
        if first_block.shape != (128, 2) or second_block.shape != (64, 2):
            raise SystemExit("AUDIO_TEST_FAIL miniaudio callback returned an invalid stereo block")

    missing = Audio(asset_dir=Path(__file__).with_name("_missing_audio_selftest"), start_device=False)
    if missing.play("bolt") or missing.start_music():
        raise SystemExit("AUDIO_TEST_FAIL missing cue did not degrade to silence")
    missing.close()
    print(
        f"AUDIO_TEST_OK voices=20 mix_ms={elapsed_ms:.3f} hardware=not-opened "
        f"duck_ratio={duck_ratio:.3f} music_unducked=1 muted=both-silent"
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="D5 audio playback diagnostics")
    parser.add_argument("--selftest", action="store_true", help="run headless mixer checks")
    args = parser.parse_args()
    if args.selftest:
        _selftest()
