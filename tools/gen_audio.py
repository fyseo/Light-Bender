"""Generate the D5 procedural sound library as deterministic mono PCM16 WAVs."""
from __future__ import annotations

import argparse
import io
import wave
from pathlib import Path

import numpy as np


SAMPLE_RATE = 16_000
SEED = 0xD5A0D10
CUES = ("bolt", "shatter", "dash", "land", "hurt", "bleach", "grab", "rotate", "relight", "exit")
AMBIENT = "ambient"
ALL_SOUNDS = (*CUES, AMBIENT, "music")
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio"
DURATIONS = {
    "bolt": 0.19,
    "shatter": 0.46,
    "dash": 0.36,
    "land": 0.25,
    "hurt": 0.38,
    "bleach": 0.88,
    "grab": 0.19,
    "rotate": 0.27,
    "relight": 0.64,
    "exit": 0.92,
    "ambient": 4.0,
    "music": 6.0,
}


def _envelope(t: np.ndarray, duration: float, attack: float = 0.01, release: float = 0.1) -> np.ndarray:
    """Return a short attack/release envelope for a clip."""
    attack_env = np.clip(t / max(attack, 1e-4), 0.0, 1.0)
    release_env = np.clip((duration - t) / max(release, 1e-4), 0.0, 1.0)
    return np.minimum(attack_env, release_env)


def _chirp(t: np.ndarray, duration: float, start_hz: float, end_hz: float) -> np.ndarray:
    slope = (end_hz - start_hz) / duration
    phase = 2.0 * np.pi * (start_hz * t + 0.5 * slope * t * t)
    return np.sin(phase)


def synthesize(name: str) -> np.ndarray:
    """Render a cue deterministically to floating-point mono samples."""
    duration = DURATIONS[name]
    count = round(duration * SAMPLE_RATE)
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    rng = np.random.default_rng(SEED + ALL_SOUNDS.index(name) * 7919)
    noise = rng.standard_normal(count)

    if name == "ambient":
        swell = 0.64 + 0.36 * np.sin(2.0 * np.pi * 0.25 * t)
        tone = (
            0.42 * np.sin(2.0 * np.pi * 55.0 * t)
            + 0.25 * np.sin(2.0 * np.pi * 82.5 * t + 0.7)
            + 0.18 * np.sin(2.0 * np.pi * 110.0 * t + 1.4)
            + 0.10 * np.sin(2.0 * np.pi * 165.0 * t + 0.3)
            + 0.05 * np.sin(2.0 * np.pi * 220.0 * t + 2.1)
        )
        return (tone * swell * 0.055).astype(np.float32)
    if name == "music":
        harmony_phase = 2.0 * np.pi * t / duration
        blend = 0.5 - 0.5 * np.cos(harmony_phase)
        first_chord = (
            0.42 * np.sin(2.0 * np.pi * 110.0 * t)
            + 0.28 * np.sin(2.0 * np.pi * 138.0 * t)
            + 0.20 * np.sin(2.0 * np.pi * 165.0 * t)
            + 0.10 * np.sin(2.0 * np.pi * 220.0 * t)
        )
        second_chord = (
            0.34 * np.sin(2.0 * np.pi * 98.0 * t)
            + 0.30 * np.sin(2.0 * np.pi * 123.0 * t)
            + 0.22 * np.sin(2.0 * np.pi * 147.0 * t)
            + 0.14 * np.sin(2.0 * np.pi * 196.0 * t)
        )
        swell = 0.88 + 0.12 * np.cos(harmony_phase)
        return ((first_chord * (1.0 - blend) + second_chord * blend) * swell * 0.065).astype(np.float32)

    env = _envelope(t, duration)
    if name == "bolt":
        sound = 0.72 * _chirp(t, duration, 1150.0, 135.0) + 0.14 * noise
        env = np.exp(-t * 13.0) * np.minimum(1.0, t * 90.0)
    elif name == "shatter":
        sound = 0.40 * noise + 0.28 * np.sin(2 * np.pi * 1320 * t) + 0.19 * np.sin(2 * np.pi * 2230 * t)
        env = np.exp(-t * 6.5) * np.minimum(1.0, t * 110.0)
    elif name == "dash":
        whoosh = np.convolve(noise, np.ones(28) / 28.0, mode="same")
        sound = 0.56 * whoosh + 0.44 * _chirp(t, duration, 160.0, 520.0)
        env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.7
    elif name == "land":
        sound = 0.78 * np.sin(2 * np.pi * (72.0 * t - 45.0 * t * t)) + 0.22 * noise
        env = np.exp(-t * 12.0) * np.minimum(1.0, t * 130.0)
    elif name == "hurt":
        sound = 0.40 * np.sin(2 * np.pi * 245.0 * t) + 0.32 * np.sin(2 * np.pi * 317.0 * t) + 0.12 * noise
    elif name == "bleach":
        sound = 0.62 * _chirp(t, duration, 620.0, 78.0) + 0.20 * _chirp(t, duration, 1240.0, 156.0) + 0.09 * noise
        env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.55
    elif name == "grab":
        sound = 0.72 * np.sin(2 * np.pi * 148.0 * t) + 0.28 * noise
        env = np.exp(-t * 15.0) * np.minimum(1.0, t * 130.0)
    elif name == "rotate":
        sound = 0.52 * _chirp(t, duration, 360.0, 920.0) + 0.27 * np.sin(2 * np.pi * 1480.0 * t)
        env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.7
    elif name == "relight":
        sound = 0.62 * _chirp(t, duration, 260.0, 880.0) + 0.22 * np.sin(2 * np.pi * 2.0 * t * 900.0)
        env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.65
    elif name == "exit":
        chord = (
            0.34 * np.sin(2 * np.pi * 261.63 * t)
            + 0.28 * np.sin(2 * np.pi * 329.63 * t)
            + 0.24 * np.sin(2 * np.pi * 392.0 * t)
            + 0.17 * np.sin(2 * np.pi * 523.25 * t)
        )
        sound = chord + 0.035 * noise
        env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.5
    else:
        raise ValueError(f"unknown sound {name!r}")

    rendered = sound * env
    peak = float(np.max(np.abs(rendered)))
    if peak > 0.0:
        rendered *= 0.64 / peak
    return rendered.astype(np.float32)


def wav_bytes(name: str) -> bytes:
    """Encode a generated cue as canonical little-endian mono PCM16 WAV."""
    samples = np.clip(synthesize(name), -1.0, 1.0)
    pcm = (samples * 32767.0).astype("<i2").tobytes()
    stream = io.BytesIO()
    with wave.open(stream, "wb") as wav:
        wav.setnchannels(1)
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
    return total


def selftest() -> None:
    """Verify deterministic synthesis, installed assets, compactness, and loop seam."""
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
    if total >= 500_000:
        raise SystemExit(f"AUDIO_GEN_TEST_FAIL WAV set is too large: {total} bytes")
    seam_deltas = {}
    for name in (AMBIENT, "music"):
        loop = synthesize(name)
        seam_delta = abs(float(loop[0] - loop[-1]))
        seam_deltas[name] = seam_delta
        if seam_delta > 0.01:
            raise SystemExit(f"AUDIO_GEN_TEST_FAIL {name} seam delta is {seam_delta:.5f}")
    print(
        f"AUDIO_GEN_TEST_OK cues={len(CUES)} loops=2 bytes={total} seed={SEED} "
        f"ambient_seam_delta={seam_deltas[AMBIENT]:.5f} music_seam_delta={seam_deltas['music']:.5f}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true", help="check reproducibility and generated assets")
    args = parser.parse_args()
    if args.selftest:
        selftest()
    else:
        total = generate()
        print(f"Generated {len(ALL_SOUNDS)} WAV files ({total} bytes) in {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
