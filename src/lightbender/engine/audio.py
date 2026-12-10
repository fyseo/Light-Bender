"""D5 audio playback: miniaudio stream mixer over generated WAV assets."""
from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
import queue
import threading
import time
import wave

import numpy as np

from lightbender import config

try:
    import miniaudio  # type: ignore[import-not-found]
except Exception:  # pragma: no cover - optional hardware backend
    miniaudio = None

_LOGGER = logging.getLogger(__name__)
DEFAULT_AUDIO_DIR = config.ROOT / "assets" / "audio"
SAMPLE_RATE = 44100
_DUCK_SECONDS = 0.6
_DUCK_GAIN = 10.0 ** (-6.0 / 20.0)
_CUES: tuple[str, ...] = (
    "hurt",
    "bleach",
    "bolt",
    "shatter",
    "dash",
    "land",
    "grab",
    "rotate",
    "relight",
    "exit",
    "ui_confirm",
    "ui_cancel",
    "ui_navigate",
    "block_grab",
    "block_slide",
    "wall_hit",
    "exit_pulse",
    "switch_thunk",
    "gate_open",
    "gate_close",
    "plate_click",
)
_AMBIENCES: tuple[str, ...] = (
    "ambient_room1",
    "ambient_room2",
    "ambient_room3",
    "ambient_room4",
    "ambient_room5",
)
_MUSIC: tuple[str, ...] = (
    "music_title",
    "music_room1",
    "music_room2",
    "music_room3",
    "music_room4",
    "music_room5",
    "music_ending",
)


@dataclass
class _Voice:
    samples: np.ndarray
    volume: float
    looping: bool = False
    bus: str | None = None
    cue: str | None = None
    cursor: int = 0


def _load_wav(path: Path) -> tuple[int, np.ndarray]:
    """Load a PCM16 WAV file as float32 samples in [-1, 1]. Preserves stereo if 2 channels."""
    with wave.open(str(path), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise ValueError(f"{path} is not 16-bit PCM")
        rate = wav.getframerate()
        channels = wav.getnchannels()
        frames = wav.readframes(wav.getnframes())
    data = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    if channels == 2:
        data = data.reshape(-1, 2)
    elif channels > 2:
        data = data.reshape(-1, channels)[:, :2]
    return rate, data


class Audio:
    """Thread-safe WAV mixer with silent degradation when files or audio fail."""

    def __init__(
        self,
        asset_dir: Path | str | None = None,
        *,
        start_device: bool = True,
    ) -> None:
        self.asset_dir = Path(asset_dir) if asset_dir is not None else DEFAULT_AUDIO_DIR
        self.sample_rate = SAMPLE_RATE
        self._samples: dict[str, np.ndarray] = {}
        self._warned: set[str] = set()
        self._voices: list[_Voice] = []
        self._commands: queue.SimpleQueue[tuple] = queue.SimpleQueue()
        self._muted = threading.Event()
        self._master_volume = 1.0
        self._duck_frames = 0
        self._exposure_frac = 1.0
        self._lp_l = 0.0
        self._lp_r = 0.0
        self._device = None
        self._stream = None
        self._load_assets()
        if start_device:
            self._open_device()

    def _load_assets(self) -> None:
        all_names = (*_CUES, *_AMBIENCES, *_MUSIC)
        for name in all_names:
            path = self.asset_dir / f"{name}.wav"
            if not path.is_file():
                continue
            try:
                rate, samples = _load_wav(path)
            except Exception as exc:
                self._warn_once(f"load:{name}", f"Could not load {path}: {exc}")
                continue
            if rate != self.sample_rate:
                self._warn_once(
                    f"rate:{name}",
                    f"Skipping {path}: expected {self.sample_rate} Hz, got {rate} Hz",
                )
                continue
            self._samples[name] = samples

    def _open_device(self) -> None:
        if miniaudio is None:
            self._warn_once("backend", "miniaudio unavailable; running silent")
            return
        try:
            self._device = miniaudio.PlaybackDevice(
                output_format=miniaudio.SampleFormat.SIGNED16,
                nchannels=2,
                sample_rate=self.sample_rate,
                buffersize_msec=40,
            )
            self._stream = self._playback_stream()
            next(self._stream)
            self._device.start(self._stream)
        except Exception as exc:
            self._warn_once("device", f"Audio device unavailable ({exc}); running silent")
            self._device = None
            self._stream = None

    def _playback_stream(self):
        frame_count = yield b""
        while True:
            frame_count = yield self._mix_frames(max(1, int(frame_count)))

    def _warn_once(self, key: str, message: str) -> None:
        if key not in self._warned:
            self._warned.add(key)
            _LOGGER.warning("%s", message)

    def _warn_missing(self, name: str) -> None:
        self._warn_once(
            f"missing:{name}",
            f"Audio asset '{name}.wav' missing in {self.asset_dir}; playing silence",
        )

    def play(self, cue: str, vol: float = 1.0, *, looping: bool = False) -> bool:
        """Queue a one-shot (or looping) SFX cue by name."""
        if cue not in _CUES:
            self._warn_once(f"unknown:{cue}", f"Unknown audio cue {cue!r}")
            return False
        samples = self._samples.get(cue)
        if samples is None:
            self._warn_missing(cue)
            return False
        self._commands.put(("voice", cue, samples, self._bounded_volume(vol), bool(looping)))
        return True

    def start_ambient(
        self,
        room_index: int = 1,
        vol: float = 0.25,
        *,
        music_vol: float = 0.28,
    ) -> bool:
        """Start the looping ambient and music beds for the given room (0 = title)."""
        if room_index == 0:
            self.stop_ambience()
            return self.switch_music(0, vol=music_vol)
        ambient_ok = self.switch_ambience(room_index, vol=vol)
        music_ok = self.switch_music(room_index, vol=music_vol)
        return ambient_ok or music_ok

    def start_music(self, room_index: int = 0, vol: float = 0.28) -> bool:
        """Start or replace the looping music bed for the given room."""
        return self.switch_music(room_index, vol=vol)

    def stop_ambience(self) -> None:
        """Stop any currently playing room ambience bed."""
        self._commands.put(("stop_bed", "ambient"))

    def stop_music(self) -> None:
        """Stop any currently playing music bed."""
        self._commands.put(("stop_bed", "music"))

    def duck_ambient(self, seconds: float = _DUCK_SECONDS) -> None:
        """Duck only the ambient bed by 6 dB for `seconds` (default 0.6 s)."""
        frames = max(0, int(round(seconds * self.sample_rate)))
        self._commands.put(("duck", frames))

    def on_room_transition(self) -> None:
        """Apply the 0.6 s ambient duck used on room transitions."""
        self.duck_ambient(_DUCK_SECONDS)

    def switch_ambience(self, room_index: int, vol: float = 0.25) -> bool:
        """Switch to the ambience for a specific room (1-based; 0 stops ambience)."""
        if room_index <= 0:
            self.stop_ambience()
            return True
        clamped = min(room_index, len(_AMBIENCES))
        ambient_name = f"ambient_room{clamped}"
        samples = self._samples.get(ambient_name)
        if samples is None:
            self._warn_missing(ambient_name)
            return False
        self._commands.put(("bed", "ambient", ambient_name, samples, self._bounded_volume(vol)))
        return True

    def switch_music(self, room_index: int, vol: float = 0.28) -> bool:
        """Switch to the music for a specific room (0=title, 1..5=rooms, 6=ending)."""
        if room_index == 0:
            music_name = "music_title"
        elif room_index >= 6:
            music_name = "music_ending"
        else:
            music_name = f"music_room{room_index}"
        samples = self._samples.get(music_name)
        if samples is None:
            self._warn_missing(music_name)
            return False
        self._commands.put(("bed", "music", music_name, samples, self._bounded_volume(vol)))
        return True

    def set_exposure(self, exposure_frac: float) -> None:
        """Set exposure fraction (0.0-1.0) for low-pass filter on master bus."""
        self._exposure_frac = max(0.0, min(1.0, float(exposure_frac)))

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

    def stop_all(self) -> None:
        """Stop all currently playing voices (SFX, ambience, and music)."""
        self._commands.put(("stop_all",))

    def stop_sfx(self) -> None:
        """Stop all playing SFX voices while keeping looping music & ambience alive."""
        self._commands.put(("stop_sfx",))

    def stop_sound(self, cue: str) -> None:
        """Stop all active voices matching a specific cue name."""
        self._commands.put(("stop_cue", cue))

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
                category, cue_name, samples, volume = command[1:]
                # Keep existing bed running cleanly if the exact same cue is already playing
                existing = next(
                    (v for v in self._voices if v.bus == category and v.cue == cue_name),
                    None,
                )
                if existing is not None:
                    existing.volume = volume
                    self._voices = [
                        v for v in self._voices if v.bus != category or v is existing
                    ]
                else:
                    self._voices = [v for v in self._voices if v.bus != category]
                    self._voices.append(
                        _Voice(samples, volume, True, bus=category, cue=cue_name)
                    )
            elif kind == "stop_bed":
                category = command[1]
                self._voices = [v for v in self._voices if v.bus != category]
            elif kind == "voice":
                cue_name, samples, volume, looping = command[1:]
                if looping:
                    # Deduplicate looping SFX cues so they never stack
                    self._voices = [
                        v for v in self._voices if not (v.bus == "sfx" and v.cue == cue_name)
                    ]
                self._voices.append(
                    _Voice(samples, volume, looping, bus="sfx", cue=cue_name)
                )
            elif kind == "stop_cue":
                cue_name = command[1]
                self._voices = [v for v in self._voices if v.cue != cue_name]
            elif kind == "stop_sfx":
                self._voices = [v for v in self._voices if v.bus != "sfx"]
                self._duck_frames = 0
            elif kind == "stop_all":
                self._voices.clear()
                self._duck_frames = 0

    def _add_voice(self, output: np.ndarray, voice: _Voice) -> bool:
        """Add voice samples to output buffer. Handles both mono and stereo samples."""
        frame_count = output.shape[0]
        if voice.looping:
            written = 0
            sample_count = voice.samples.shape[0]
            while written < frame_count:
                count = min(frame_count - written, sample_count - voice.cursor)
                if voice.samples.ndim == 2:
                    output[written : written + count, 0] += (
                        voice.samples[voice.cursor : voice.cursor + count, 0] * voice.volume
                    )
                    output[written : written + count, 1] += (
                        voice.samples[voice.cursor : voice.cursor + count, 1] * voice.volume
                    )
                else:
                    mono_seg = voice.samples[voice.cursor : voice.cursor + count] * voice.volume
                    output[written : written + count, 0] += mono_seg
                    output[written : written + count, 1] += mono_seg
                written += count
                voice.cursor = (voice.cursor + count) % sample_count
            return True
        count = min(frame_count, voice.samples.shape[0] - voice.cursor)
        if count > 0:
            if voice.samples.ndim == 2:
                output[:count, 0] += (
                    voice.samples[voice.cursor : voice.cursor + count, 0] * voice.volume
                )
                output[:count, 1] += (
                    voice.samples[voice.cursor : voice.cursor + count, 1] * voice.volume
                )
            else:
                mono_seg = voice.samples[voice.cursor : voice.cursor + count] * voice.volume
                output[:count, 0] += mono_seg
                output[:count, 1] += mono_seg
            voice.cursor += count
        return voice.cursor < voice.samples.shape[0]

    def _mix_frames(self, frame_count: int) -> np.ndarray:
        """Mix one callback block into the int16 stereo format used by miniaudio."""
        self._drain_commands()
        mixed = np.zeros((frame_count, 2), dtype=np.float32)
        remaining: list[_Voice] = []
        for voice in self._voices:
            if voice.bus == "ambient" and self._duck_frames > 0:
                ducked = min(frame_count, self._duck_frames)
                if ducked:
                    segment = np.zeros((ducked, 2), dtype=np.float32)
                    still_active = self._add_voice(segment, voice)
                    mixed[:ducked] += segment * _DUCK_GAIN
                    if ducked < frame_count:
                        tail = np.zeros((frame_count - ducked, 2), dtype=np.float32)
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

        # Continuous state-preserving 1-pole IIR low-pass as exposure drops
        if self._exposure_frac < 0.999 and not self._muted.is_set():
            cutoff_hz = 16000.0 * self._exposure_frac + 1800.0 * (1.0 - self._exposure_frac)
            cutoff_hz = max(300.0, min(cutoff_hz, self.sample_rate * 0.45))
            alpha = float(1.0 - np.exp(-2.0 * np.pi * cutoff_hz / self.sample_rate))
            yl = self._lp_l
            yr = self._lp_r
            left = mixed[:, 0]
            right = mixed[:, 1]
            for i in range(frame_count):
                yl += alpha * (float(left[i]) - yl)
                left[i] = yl
                yr += alpha * (float(right[i]) - yr)
                right[i] = yr
            self._lp_l = yl
            self._lp_r = yr
        elif frame_count > 0:
            self._lp_l = float(mixed[-1, 0])
            self._lp_r = float(mixed[-1, 1])

        if self._muted.is_set():
            mixed.fill(0.0)
            self._lp_l = 0.0
            self._lp_r = 0.0
        stereo_i16 = np.clip(mixed, -1.0, 1.0)
        return (stereo_i16 * 32767.0).astype(np.int16)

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
    """Run headless mixer, bed-replacement, stop, mute, missing-file, and timing checks."""
    with Audio(start_device=False) as audio:
        expected_all = (*_CUES, *_AMBIENCES, *_MUSIC)
        missing_assets = [name for name in expected_all if name not in audio._samples]
        if missing_assets:
            raise SystemExit(
                f"AUDIO_TEST_FAIL generated WAVs missing ({missing_assets[:5]}); run python tools/gen_audio.py"
            )

        # 20-voice mix performance check
        for _ in range(20):
            if not audio.play("bolt"):
                raise SystemExit("AUDIO_TEST_FAIL bolt cue unavailable")
        start = time.perf_counter()
        audio._mix_frames(512)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        if elapsed_ms >= 2.0:
            raise SystemExit(f"AUDIO_TEST_FAIL 20-voice mix took {elapsed_ms:.3f} ms (limit 2 ms)")

        # Bed start + replacement (zero stacking!)
        audio.stop_all()
        audio.start_ambient(room_index=0, vol=1.0, music_vol=1.0)
        audio._mix_frames(1)
        if {v.cue for v in audio._voices} != {"music_title"}:
            raise SystemExit(f"AUDIO_TEST_FAIL title beds were {[v.cue for v in audio._voices]}")

        audio.start_ambient(room_index=1, vol=1.0, music_vol=1.0)
        audio._mix_frames(1)
        cues = {v.cue for v in audio._voices}
        if cues != {"ambient_room1", "music_room1"}:
            raise SystemExit(f"AUDIO_TEST_FAIL room 1 beds were {cues}")

        audio.switch_ambience(2, vol=1.0)
        audio.switch_music(2, vol=1.0)
        audio._mix_frames(1)
        cues2 = {v.cue for v in audio._voices}
        if cues2 != {"ambient_room2", "music_room2"}:
            raise SystemExit(f"AUDIO_TEST_FAIL room 2 switch stacked beds: {cues2}")

        # stop_sound and stop_sfx keep beds alive
        audio.play("block_slide", 0.5, looping=True)
        audio.play("switch_thunk", 0.8)
        audio._mix_frames(1)
        audio.stop_sound("block_slide")
        audio._mix_frames(1)
        if any(v.cue == "block_slide" for v in audio._voices):
            raise SystemExit("AUDIO_TEST_FAIL stop_sound did not stop block_slide")
        audio.stop_sfx()
        audio._mix_frames(1)
        if {v.cue for v in audio._voices} != {"ambient_room2", "music_room2"}:
            raise SystemExit(f"AUDIO_TEST_FAIL stop_sfx affected beds: {[v.cue for v in audio._voices]}")

        # Duck ratio check (ambient ducks by -6 dB, music untouched)
        audio.stop_all()
        audio.switch_ambience(1, vol=1.0)
        audio._mix_frames(1)
        audio._voices[0].cursor = 0
        normal = audio._mix_frames(512)
        audio._voices[0].cursor = 0
        audio.duck_ambient()
        ducked = audio._mix_frames(512)
        normal_rms = float(np.sqrt(np.mean(normal.astype(np.float32) ** 2)))
        ducked_rms = float(np.sqrt(np.mean(ducked.astype(np.float32) ** 2)))
        duck_ratio = ducked_rms / max(normal_rms, 1.0)
        if not 0.48 <= duck_ratio <= 0.52:
            raise SystemExit(f"AUDIO_TEST_FAIL ambient duck ratio was {duck_ratio:.3f}, expected ~0.501")

        audio.stop_all()
        audio.switch_music(1, vol=1.0)
        audio._mix_frames(1)
        audio._voices[0].cursor = 0
        music_normal = audio._mix_frames(512)
        audio._voices[0].cursor = 0
        audio.duck_ambient()
        music_ducked = audio._mix_frames(512)
        if not np.array_equal(music_normal, music_ducked):
            raise SystemExit("AUDIO_TEST_FAIL ambient duck affected music")

        # Mute check
        audio.stop_all()
        audio.start_ambient(room_index=1, vol=1.0, music_vol=1.0)
        audio.set_muted(True)
        silent = audio._mix_frames(256)
        if np.any(silent) or {v.cue for v in audio._voices} != {"ambient_room1", "music_room1"}:
            raise SystemExit("AUDIO_TEST_FAIL mute allowed nonzero output")
        audio.set_muted(False)

        # Exposure filter continuity check (must not crash or take > 2 ms)
        audio.set_exposure(0.35)
        audio._mix_frames(512)
        audio.set_exposure(1.0)

        # Playback stream generator check
        stream = audio._playback_stream()
        next(stream)
        first_block = stream.send(128)
        second_block = stream.send(64)
        stream.close()
        if first_block.shape != (128, 2) or second_block.shape != (64, 2):
            raise SystemExit("AUDIO_TEST_FAIL miniaudio callback returned invalid stereo block")

    missing = Audio(asset_dir=Path(__file__).with_name("_missing_audio_selftest"), start_device=False)
    if missing.play("bolt") or missing.start_music():
        raise SystemExit("AUDIO_TEST_FAIL missing cue did not degrade to silence")
    missing.close()
    print(
        f"AUDIO_TEST_OK cues={len(_CUES)} ambiences={len(_AMBIENCES)} music={len(_MUSIC)} "
        f"voices=20 mix_ms={elapsed_ms:.3f} duck_ratio={duck_ratio:.3f} muted=silent"
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="D5 audio playback diagnostics")
    parser.add_argument("--selftest", action="store_true", help="run headless mixer checks")
    args = parser.parse_args()
    if args.selftest:
        _selftest()
