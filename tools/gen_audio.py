"""Generate the D5 procedural sound library as deterministic mono/stereo PCM16 WAVs.

Design (2026-12-09):
- Aesthetic: Ethereal mystery — sparse, harmonic, otherworldly
- Format: 48kHz stereo, deterministic seed, no size limit
- Room-specific ambiences (5) + music themes (5 rooms + title + ending = 7)
- Reverb/distance modeling for spatialization (numpy-only)
"""
from __future__ import annotations

import argparse
import io
import wave
from pathlib import Path

import numpy as np


SAMPLE_RATE = 48_000
SEED = 0xD5A0D10

# Core gameplay cues
CUES = (
    "bolt", "shatter", "dash", "land", "hurt", "bleach",
    "grab", "rotate", "relight", "exit",
    "block_slide", "wall_hit", "exit_pulse",
)

# Room-specific ambiences (5 rooms)
ROOM_AMBIENCES = (
    "ambient_room1", "ambient_room2", "ambient_room3",
    "ambient_room4", "ambient_room5",
)

# Room-specific music (5 rooms + title + ending)
MUSIC_TRACKS = (
    "music_title", "music_room1", "music_room2", "music_room3",
    "music_room4", "music_room5", "music_ending",
)

ALL_SOUNDS = (*CUES, *ROOM_AMBIENCES, *MUSIC_TRACKS)

OUTPUT_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio"

# Durations in seconds
DURATIONS = {
    # Gameplay cues
    "bolt": 0.22,
    "shatter": 0.55,
    "dash": 0.38,
    "land": 0.28,
    "hurt": 0.42,
    "bleach": 1.1,
    "grab": 0.22,
    "rotate": 0.3,
    "relight": 0.75,
    "exit": 1.1,
    "block_slide": 0.45,
    "wall_hit": 0.2,
    "exit_pulse": 0.6,
    # Ambience (looping)
    "ambient_room1": 8.0,
    "ambient_room2": 8.0,
    "ambient_room3": 8.0,
    "ambient_room4": 8.0,
    "ambient_room5": 8.0,
    # Music (looping)
    "music_title": 12.0,
    "music_room1": 16.0,
    "music_room2": 16.0,
    "music_room3": 16.0,
    "music_room4": 16.0,
    "music_room5": 16.0,
    "music_ending": 12.0,
}

# Room character profiles for ambience/music
ROOM_PROFILES = {
    1: {"name": "Awakening", "base_hz": 55.0, "timbre": "cold_drone", "reverb": 0.35},
    2: {"name": "The Seam", "base_hz": 61.74, "timbre": "wind_through_stone", "reverb": 0.45},
    3: {"name": "The Dial", "base_hz": 69.30, "timbre": "resonant_metal", "reverb": 0.40},
    4: {"name": "The Sweep", "base_hz": 77.78, "timbre": "sweeping_wind", "reverb": 0.50},
    5: {"name": "The Gate", "base_hz": 87.31, "timbre": "deep_abyss", "reverb": 0.55},
}


def _envelope(t: np.ndarray, duration: float, attack: float = 0.01, release: float = 0.1) -> np.ndarray:
    """Return a short attack/release envelope for a clip."""
    attack_env = np.clip(t / max(attack, 1e-4), 0.0, 1.0)
    release_env = np.clip((duration - t) / max(release, 1e-4), 0.0, 1.0)
    return np.minimum(attack_env, release_env)


def _smooth_envelope(t: np.ndarray, duration: float, shape: float = 0.5) -> np.ndarray:
    """Smooth sine-shaped envelope for looping content."""
    return np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** shape


def _chirp(t: np.ndarray, duration: float, start_hz: float, end_hz: float) -> np.ndarray:
    """Frequency sweep."""
    slope = (end_hz - start_hz) / duration
    phase = 2.0 * np.pi * (start_hz * t + 0.5 * slope * t * t)
    return np.sin(phase)


def _reverb_tail(length: int, decay: float = 0.0008, density: int = 17) -> np.ndarray:
    """Generate a simple all-pass reverb tail for stereo width."""
    tail = np.zeros(length, dtype=np.float32)
    for i in range(density):
        delay = int(length * (i + 1) / (density + 1))
        if delay < length:
            tail[delay:] += np.exp(-np.arange(length - delay) * decay) * (0.15 / density)
    return tail


def _convolve_simple(signal: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    """Simple 1D convolution using numpy (for short kernels only)."""
    if len(kernel) > len(signal):
        return np.zeros_like(signal)
    result = np.zeros_like(signal)
    k = len(kernel)
    for i in range(len(signal)):
        start = max(0, i - k + 1)
        end = min(len(signal), i + 1)
        sig_slice = signal[start:end]
        ker_slice = kernel[k - (end - start):k]
        if len(sig_slice) == len(ker_slice):
            result[i] = np.sum(sig_slice * ker_slice)
    return result


def _moving_average(signal: np.ndarray, window: int) -> np.ndarray:
    """Moving average using cumulative sum (fast)."""
    cumsum = np.cumsum(np.insert(signal, 0, 0))
    return (cumsum[window:] - cumsum[:-window]) / window


def _stereo_spread(mono: np.ndarray, width: float = 0.3) -> np.ndarray:
    """Convert mono to stereo with slight decorrelation."""
    stereo = np.empty((mono.size, 2), dtype=np.float32)
    stereo[:, 0] = mono * (1.0 + width * 0.5)
    stereo[:, 1] = mono * (1.0 - width * 0.5)
    return stereo


def synthesize(name: str) -> np.ndarray:
    """Render a cue deterministically to floating-point stereo samples."""
    duration = DURATIONS[name]
    count = round(duration * SAMPLE_RATE)
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    rng = np.random.default_rng(SEED + ALL_SOUNDS.index(name) * 7919)
    noise = rng.standard_normal(count)

    # Room ambiences
    if name.startswith("ambient_room"):
        room_num = int(name[-1])
        profile = ROOM_PROFILES[room_num]
        base_hz = profile["base_hz"]
        timbre = profile["timbre"]
        reverb_amt = profile["reverb"]

        if timbre == "cold_drone":
            tone = (
                0.45 * np.sin(2.0 * np.pi * base_hz * t)
                + 0.28 * np.sin(2.0 * np.pi * base_hz * 1.5 * t + 0.7)
                + 0.18 * np.sin(2.0 * np.pi * base_hz * 2.0 * t + 1.4)
                + 0.09 * np.sin(2.0 * np.pi * base_hz * 3.0 * t + 0.3)
            )
            swell = 0.6 + 0.4 * np.sin(2.0 * np.pi * 0.12 * t + 0.5)
            signal = tone * swell * 0.045

        elif timbre == "wind_through_stone":
            # Simple moving average for wind noise
            window = 48
            wind = _moving_average(noise, window)
            wind = np.pad(wind, (window, 0), mode="edge")[:len(noise)]
            resonance = (
                0.5 * np.sin(2.0 * np.pi * base_hz * t)
                + 0.3 * np.sin(2.0 * np.pi * base_hz * 2.0 * t + 1.2)
            )
            swell = 0.55 + 0.45 * np.sin(2.0 * np.pi * 0.18 * t + 1.0)
            signal = (wind * 0.6 + resonance * 0.4) * swell * 0.055

        elif timbre == "resonant_metal":
            metal = (
                0.35 * np.sin(2.0 * np.pi * base_hz * t)
                + 0.28 * np.sin(2.0 * np.pi * base_hz * 2.5 * t + 0.8)
                + 0.22 * np.sin(2.0 * np.pi * base_hz * 4.0 * t + 1.6)
                + 0.15 * np.sin(2.0 * np.pi * base_hz * 6.0 * t + 0.4)
            )
            shimmer = 0.1 * np.sin(2.0 * np.pi * (base_hz * 12) * t) * np.exp(-t * 0.15)
            swell = 0.65 + 0.35 * np.sin(2.0 * np.pi * 0.15 * t + 0.3)
            signal = (metal + shimmer) * swell * 0.05

        elif timbre == "sweeping_wind":
            sweep_phase = 2.0 * np.pi * 0.08 * t
            # Simple moving average for wind
            window = 36
            wind = _moving_average(noise, window)
            wind = np.pad(wind, (window, 0), mode="edge")[:len(noise)]
            sweep_tone = (
                0.4 * np.sin(2.0 * np.pi * base_hz * t + sweep_phase)
                + 0.3 * np.sin(2.0 * np.pi * base_hz * 1.5 * t - sweep_phase)
            )
            swell = 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.2 * t + 0.7)
            signal = (wind * 0.7 + sweep_tone * 0.3) * swell * 0.055

        elif timbre == "deep_abyss":
            abyss = (
                0.5 * np.sin(2.0 * np.pi * base_hz * t)
                + 0.3 * np.sin(2.0 * np.pi * base_hz * 2.0 * t + 1.0)
                + 0.2 * np.sin(2.0 * np.pi * base_hz * 3.0 * t + 2.0)
            )
            rumble = 0.15 * noise * np.exp(-t * 0.08)
            swell = 0.7 + 0.3 * np.sin(2.0 * np.pi * 0.1 * t + 1.5)
            signal = (abyss + rumble) * swell * 0.06

        # Apply room reverb (simple all-pass)
        reverb = _reverb_tail(count, decay=0.0012, density=21)
        signal = signal * (1.0 - reverb_amt) + _convolve_simple(signal, reverb) * reverb_amt

        return _stereo_spread(signal.astype(np.float32), width=0.4)

    # Music tracks
    if name.startswith("music_"):
        track_type = name[6:]  # title, room1-5, ending

        if track_type == "title":
            chord_a = (
                0.4 * np.sin(2.0 * np.pi * 110.0 * t)
                + 0.3 * np.sin(2.0 * np.pi * 138.6 * t)
                + 0.2 * np.sin(2.0 * np.pi * 164.8 * t)
            )
            chord_b = (
                0.35 * np.sin(2.0 * np.pi * 98.0 * t)
                + 0.25 * np.sin(2.0 * np.pi * 123.5 * t)
                + 0.2 * np.sin(2.0 * np.pi * 146.8 * t)
            )
            blend = 0.5 - 0.5 * np.cos(2.0 * np.pi * t / duration)
            swell = 0.7 + 0.3 * np.sin(2.0 * np.pi * 0.06 * t)
            signal = (chord_a * (1.0 - blend) + chord_b * blend) * swell * 0.055

        elif track_type == "ending":
            chord = (
                0.35 * np.sin(2.0 * np.pi * 130.8 * t)
                + 0.28 * np.sin(2.0 * np.pi * 164.8 * t)
                + 0.22 * np.sin(2.0 * np.pi * 196.0 * t)
                + 0.15 * np.sin(2.0 * np.pi * 261.6 * t)
            )
            fade = np.clip(1.0 - t / duration * 0.8, 0.0, 1.0)
            swell = 0.6 + 0.4 * np.sin(2.0 * np.pi * 0.08 * t)
            signal = chord * swell * fade * 0.06

        else:
            room_num = int(track_type[-1]) if track_type[-1].isdigit() else 1
            profile = ROOM_PROFILES[room_num]
            base_hz = profile["base_hz"]

            chord_a = (
                0.4 * np.sin(2.0 * np.pi * base_hz * t)
                + 0.28 * np.sin(2.0 * np.pi * base_hz * 1.26 * t)
                + 0.2 * np.sin(2.0 * np.pi * base_hz * 1.5 * t)
            )
            chord_b = (
                0.35 * np.sin(2.0 * np.pi * base_hz * 0.89 * t)
                + 0.25 * np.sin(2.0 * np.pi * base_hz * 1.12 * t)
                + 0.2 * np.sin(2.0 * np.pi * base_hz * 1.33 * t)
            )
            blend = 0.5 - 0.5 * np.cos(2.0 * np.pi * t / duration)
            swell = 0.65 + 0.35 * np.sin(2.0 * np.pi * 0.1 * t + room_num * 0.5)
            signal = (chord_a * (1.0 - blend) + chord_b * blend) * swell * 0.05

        # Subtle reverb for music
        reverb = _reverb_tail(count, decay=0.0015, density=25)
        signal = signal * 0.7 + _convolve_simple(signal, reverb) * 0.3

        return _stereo_spread(signal.astype(np.float32), width=0.6)

    # Gameplay cues
    env = _envelope(t, duration)

    if name == "bolt":
        signal = (
            0.75 * _chirp(t, duration, 1800.0, 180.0)
            + 0.15 * np.sin(2.0 * np.pi * 3200.0 * t) * np.exp(-t * 25.0)
            + 0.1 * noise
        )
        env = np.exp(-t * 18.0) * np.minimum(1.0, t * 120.0)

    elif name == "shatter":
        signal = (
            0.45 * noise * np.exp(-t * 30.0)
            + 0.35 * np.sin(2.0 * np.pi * 2200.0 * t) * np.exp(-t * 8.0)
            + 0.2 * np.sin(2.0 * np.pi * 3400.0 * t) * np.exp(-t * 12.0)
        )
        env = np.exp(-t * 10.0) * np.minimum(1.0, t * 150.0)

    elif name == "dash":
        window = 32
        whoosh = _moving_average(noise, window)
        whoosh = np.pad(whoosh, (window, 0), mode="edge")[:len(noise)]
        signal = (
            0.6 * whoosh
            + 0.4 * _chirp(t, duration, 140.0, 580.0)
        )
        env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.65

    elif name == "land":
        signal = (
            0.8 * np.sin(2.0 * np.pi * (65.0 * t - 35.0 * t * t))
            + 0.2 * noise
        )
        env = np.exp(-t * 14.0) * np.minimum(1.0, t * 140.0)

    elif name == "hurt":
        signal = (
            0.45 * np.sin(2.0 * np.pi * 220.0 * t)
            + 0.35 * np.sin(2.0 * np.pi * 294.0 * t)
            + 0.2 * np.sin(2.0 * np.pi * 370.0 * t)
            + 0.1 * noise
        )

    elif name == "bleach":
        signal = (
            0.65 * _chirp(t, duration, 550.0, 65.0)
            + 0.25 * _chirp(t, duration, 1100.0, 130.0)
            + 0.1 * noise
        )
        env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.5

    elif name == "grab":
        signal = (
            0.75 * np.sin(2.0 * np.pi * 130.0 * t)
            + 0.25 * noise
        )
        env = np.exp(-t * 18.0) * np.minimum(1.0, t * 140.0)

    elif name == "rotate":
        signal = (
            0.55 * _chirp(t, duration, 320.0, 880.0)
            + 0.3 * np.sin(2.0 * np.pi * 1320.0 * t)
        )
        env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.7

    elif name == "relight":
        signal = (
            0.65 * _chirp(t, duration, 220.0, 820.0)
            + 0.25 * np.sin(2.0 * np.pi * 1.5 * t * 880.0)
            + 0.1 * np.sin(2.0 * np.pi * 2.0 * t * 440.0)
        )
        env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.6

    elif name == "exit":
        chord = (
            0.35 * np.sin(2.0 * np.pi * 261.6 * t)
            + 0.28 * np.sin(2.0 * np.pi * 329.6 * t)
            + 0.22 * np.sin(2.0 * np.pi * 392.0 * t)
            + 0.15 * np.sin(2.0 * np.pi * 523.3 * t)
        )
        signal = chord + 0.03 * noise
        env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.5

    elif name == "block_slide":
        window = 24
        scrape = _moving_average(noise, window)
        scrape = np.pad(scrape, (window, 0), mode="edge")[:len(noise)]
        signal = (
            0.7 * scrape * np.sin(2.0 * np.pi * 85.0 * t)
            + 0.3 * np.sin(2.0 * np.pi * 170.0 * t)
        )
        env = _envelope(t, duration, attack=0.02, release=0.15)

    elif name == "wall_hit":
        signal = (
            0.8 * np.sin(2.0 * np.pi * 70.0 * t) * np.exp(-t * 40.0)
            + 0.2 * noise * np.exp(-t * 60.0)
        )
        env = np.exp(-t * 35.0) * np.minimum(1.0, t * 200.0)

    elif name == "exit_pulse":
        pulse = 0.5 + 0.5 * np.sin(2.0 * np.pi * 1.2 * t)
        signal = (
            0.6 * np.sin(2.0 * np.pi * 330.0 * t) * pulse
            + 0.4 * np.sin(2.0 * np.pi * 495.0 * t) * pulse
        )
        env = _envelope(t, duration, attack=0.3, release=0.4)

    else:
        raise ValueError(f"unknown sound {name!r}")

    rendered = signal * env

    # Normalize peak
    peak = float(np.max(np.abs(rendered)))
    if peak > 0.0:
        rendered *= 0.7 / peak

    # Make stereo with slight width
    return _stereo_spread(rendered.astype(np.float32), width=0.25)


def wav_bytes(name: str) -> bytes:
    """Encode a generated cue as canonical little-endian stereo PCM16 WAV."""
    samples = np.clip(synthesize(name), -1.0, 1.0)
    pcm = (samples * 32767.0).astype("<i2").tobytes()
    stream = io.BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(pcm)
    return stream.getvalue()


def generate() -> int:
    """Write all generated WAV files and return their combined byte size."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    total = 0
    for name in ALL_SOUNDS:
        data = wav_bytes(name)
        (OUTPUT_DIR / f"{name}.wav").write_bytes(data)
        total += len(data)
        print(f"  {name}.wav: {len(data):,} bytes")
    return total


def selftest() -> None:
    """Verify deterministic synthesis, installed assets, and loop seams."""
    total = 0
    for name in ALL_SOUNDS:
        first = wav_bytes(name)
        second = wav_bytes(name)
        if first != second:
            raise SystemExit(f"AUDIO_GEN_TEST_FAIL nondeterministic output: {name}")
        path = OUTPUT_DIR / f"{name}.wav"
        if not path.is_file() or path.read_bytes() != first:
            raise SystemExit(f"AUDIO_GEN_TEST_FAIL {path} differs; run python tools/gen_audio.py")
        total += len(first)

    # Check loop seams for ambience and music
    seam_deltas = {}
    for name in (*ROOM_AMBIENCES, *MUSIC_TRACKS):
        loop = synthesize(name)
        seam_delta = float(np.mean(np.abs(loop[0] - loop[-1])))
        seam_deltas[name] = seam_delta
        if seam_delta > 0.005:
            raise SystemExit(f"AUDIO_GEN_TEST_FAIL {name} seam delta is {seam_delta:.5f}")

    print(
        f"AUDIO_GEN_TEST_OK cues={len(CUES)} ambiences={len(ROOM_AMBIENCES)} music={len(MUSIC_TRACKS)} "
        f"bytes={total} seed={SEED} sr={SAMPLE_RATE} "
        f"ambient_seam={seam_deltas.get('ambient_room1', 0):.5f} music_seam={seam_deltas.get('music_room1', 0):.5f}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate procedural audio assets")
    parser.add_argument("--selftest", action="store_true", help="Run deterministic synthesis checks")
    args = parser.parse_args()

    if args.selftest:
        selftest()
    else:
        total = generate()
        print(f"Generated {len(ALL_SOUNDS)} WAV files, {total:,} bytes total")
