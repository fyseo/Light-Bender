"""Procedural audio asset generator for Light-Bender.

Synthesizes deterministic, seamless stereo PCM16 WAV assets for:
- Gameplay SFX cues (including Lockworks switch/gate/plate cues)
- Audible tactile UI cues (confirm, cancel, navigate)
- Room-specific atmospheric ambience beds
- Warm dark-ambient music pads with distinct key/mood per room (zero pure-sine ringing)

Usage:
    python tools/gen_audio.py            # Regenerate all assets/audio/*.wav
    python tools/gen_audio.py --selftest # Verify determinism, disk parity, and loop seams
"""
from __future__ import annotations

import argparse
import io
from pathlib import Path
import wave

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "assets" / "audio"
SAMPLE_RATE = 44100
BASE_SEED = 0xD5A0D10

CUES: tuple[str, ...] = (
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

ROOM_AMBIENCES: tuple[str, ...] = (
    "ambient_room1",
    "ambient_room2",
    "ambient_room3",
    "ambient_room4",
    "ambient_room5",
)

MUSIC_TRACKS: tuple[str, ...] = (
    "music_title",
    "music_room1",
    "music_room2",
    "music_room3",
    "music_room4",
    "music_room5",
    "music_ending",
)

ALL_SOUNDS: tuple[str, ...] = (*CUES, *ROOM_AMBIENCES, *MUSIC_TRACKS)

DURATIONS: dict[str, float] = {
    "hurt": 0.45,
    "bleach": 1.35,
    "bolt": 0.24,
    "shatter": 0.55,
    "dash": 0.28,
    "land": 0.16,
    "grab": 0.14,
    "rotate": 0.15,
    "relight": 0.42,
    "exit": 1.15,
    "ui_confirm": 0.18,
    "ui_cancel": 0.16,
    "ui_navigate": 0.09,
    "block_grab": 0.14,
    "block_slide": 1.60,
    "wall_hit": 0.18,
    "exit_pulse": 0.85,
    "switch_thunk": 0.24,
    "gate_open": 0.85,
    "gate_close": 0.72,
    "plate_click": 0.14,
    "ambient_room1": 12.0,
    "ambient_room2": 12.0,
    "ambient_room3": 12.0,
    "ambient_room4": 12.0,
    "ambient_room5": 12.0,
    "music_title": 24.0,
    "music_room1": 24.0,
    "music_room2": 24.0,
    "music_room3": 24.0,
    "music_room4": 24.0,
    "music_room5": 24.0,
    "music_ending": 24.0,
}


# ============================================================
# DSP Helpers (Single Clean Definitions)
# ============================================================

def _rng_for(name: str) -> np.random.Generator:
    h = 0
    for ch in name:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return np.random.default_rng(BASE_SEED + (h % 10000))


def _envelope(t: np.ndarray, attack: float, decay: float) -> np.ndarray:
    att = np.clip(t / max(attack, 1e-4), 0.0, 1.0)
    rel = np.exp(-np.maximum(0.0, t - attack) / max(decay, 1e-4))
    fade_out = np.clip((t[-1] - t) / 0.015, 0.0, 1.0) if len(t) > 1 else 1.0
    return att * rel * fade_out


def _chirp(t: np.ndarray, f0: float, f1: float) -> np.ndarray:
    dur = max(float(t[-1]), 1e-4)
    k = (f1 - f0) / dur
    phase = 2.0 * np.pi * (f0 * t + 0.5 * k * t * t)
    return np.sin(phase)


def _fft_filter(
    signal: np.ndarray,
    *,
    low_hz: float | None = None,
    high_hz: float | None = None,
    slope: float = 2.0,
) -> np.ndarray:
    """Smooth frequency-domain low-pass / high-pass / band-pass filter."""
    n = len(signal)
    freqs = np.fft.rfftfreq(n, d=1.0 / SAMPLE_RATE)
    spec = np.fft.rfft(signal)
    gain = np.ones_like(freqs)
    if high_hz is not None:
        gain /= np.sqrt(1.0 + (freqs / max(high_hz, 1.0)) ** (2.0 * slope))
    if low_hz is not None:
        safe_f = np.maximum(freqs, 1e-3)
        gain /= np.sqrt(1.0 + (low_hz / safe_f) ** (2.0 * slope))
        gain[0] = 0.0
    return np.fft.irfft(spec * gain, n=n)


def _seamless_noise(
    n: int,
    rng: np.random.Generator,
    *,
    low_hz: float,
    high_hz: float,
) -> np.ndarray:
    """Generate perfectly loopable band-limited noise via circular FFT filtering."""
    raw = rng.standard_normal(n)
    filtered = _fft_filter(raw, low_hz=low_hz, high_hz=high_hz, slope=2.0)
    peak = float(np.max(np.abs(filtered))) + 1e-9
    return filtered / peak


def _reverb_tail(signal: np.ndarray, wet: float = 0.25) -> np.ndarray:
    """Lightweight multi-tap feedback-free room ambience."""
    out = signal.copy()
    taps = ((int(0.029 * SAMPLE_RATE), 0.42), (int(0.053 * SAMPLE_RATE), 0.28), (int(0.089 * SAMPLE_RATE), 0.16))
    acc = np.zeros_like(signal)
    for delay, gain in taps:
        if delay < len(signal):
            acc[delay:] += signal[:-delay] * gain
    acc = _fft_filter(acc, high_hz=2600.0)
    return out * (1.0 - wet) + acc * wet


def _stereo_spread(mono: np.ndarray, width: float = 0.35, *, loop: bool = False) -> np.ndarray:
    """Create a natural stereo image without breaking loop seams."""
    delay = max(1, int(round(width * 0.008 * SAMPLE_RATE)))
    if loop:
        right = np.roll(mono, delay)
        left = np.roll(mono, -delay // 2)
    else:
        right = np.zeros_like(mono)
        if delay < len(mono):
            right[delay:] = mono[:-delay]
        left = mono
    stereo = np.stack([left, right], axis=1)
    return np.clip(stereo, -0.98, 0.98).astype(np.float32)


def _normalize_rms(signal: np.ndarray, target_rms: float, max_peak: float = 0.85) -> np.ndarray:
    rms = float(np.sqrt(np.mean(signal * signal))) + 1e-9
    scaled = signal * (target_rms / rms)
    peak = float(np.max(np.abs(scaled)))
    if peak > max_peak:
        scaled *= max_peak / peak
    return scaled


def _warm_pad_voice(
    t: np.ndarray,
    duration: float,
    freq_hz: float,
    detune_cents: tuple[float, ...] = (-6.0, 0.0, 6.0),
    harmonics: tuple[tuple[int, float], ...] = ((1, 1.0), (2, 0.42), (3, 0.18), (4, 0.08)),
    cutoff_hz: float = 750.0,
) -> np.ndarray:
    """Synthesize a lush, seamless loopable warm analog-style pad voice.

    Quantizes all partial frequencies to integer cycles over `duration` so
    the loop seam is mathematically zero-click.
    """
    sig = np.zeros_like(t)
    for cents in detune_cents:
        detuned = freq_hz * (2.0 ** (cents / 1200.0))
        for mult, amp in harmonics:
            f = detuned * mult
            # Quantize to integer number of cycles over duration for exact loop wrap
            cycles = max(1, round(f * duration))
            q_f = cycles / duration
            phase_offset = (cycles * 0.61803398875) % 1.0 * 2.0 * np.pi
            sig += (amp / len(detune_cents)) * np.sin(2.0 * np.pi * q_f * t + phase_offset)
    return _fft_filter(sig, low_hz=32.0, high_hz=cutoff_hz, slope=2.0)


# ============================================================
# SFX Cue Synthesis
# ============================================================

def synthesize_hurt(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Short, clear solar-burn sizzle + warm low pulse when standing in light."""
    env = _envelope(t, 0.025, 0.16)
    sizzle = _fft_filter(rng.standard_normal(len(t)), low_hz=1100.0, high_hz=4200.0)
    crackle = _fft_filter(rng.standard_normal(len(t)), low_hz=350.0, high_hz=1100.0)
    pulse = np.sin(2.0 * np.pi * 135.0 * t) * 0.45 + np.sin(2.0 * np.pi * 202.0 * t) * 0.25
    sig = (sizzle * 0.50 + crackle * 0.35 + pulse * 0.45) * env
    sig = _normalize_rms(sig, 0.22, max_peak=0.72)
    return _stereo_spread(sig, width=0.25)


def synthesize_bleach(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Dramatic light-overwhelm swell + dissolving whoosh on death."""
    env = _envelope(t, 0.08, 0.45)
    swell = _chirp(t, 180.0, 520.0) * 0.35 + _chirp(t, 90.0, 62.0) * 0.40
    hiss = _fft_filter(rng.standard_normal(len(t)), low_hz=600.0, high_hz=3800.0) * 0.55
    sig = _reverb_tail((swell + hiss) * env, wet=0.35)
    sig = _normalize_rms(sig, 0.28, max_peak=0.85)
    return _stereo_spread(sig, width=0.55)


def synthesize_bolt(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Airy shadow-bolt whoosh (800 -> 160 Hz) with crisp transient."""
    env = _envelope(t, 0.008, 0.08)
    whoosh = _fft_filter(rng.standard_normal(len(t)), low_hz=300.0, high_hz=2600.0) * 0.55
    sweep = _chirp(t, 760.0, 155.0) * 0.45
    sig = (whoosh + sweep) * env
    sig = _normalize_rms(sig, 0.24, max_peak=0.78)
    return _stereo_spread(sig, width=0.22)


def synthesize_shatter(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Crisp lantern glass shatter with glittering high transients."""
    env = _envelope(t, 0.004, 0.14)
    burst = _fft_filter(rng.standard_normal(len(t)), low_hz=1800.0, high_hz=7200.0) * 0.70
    shards = np.zeros_like(t)
    for delay, freq in ((0.0, 2420.0), (0.028, 3190.0), (0.065, 2810.0), (0.11, 3650.0)):
        mask = t >= delay
        dt = np.maximum(0.0, t - delay)
        shards += mask * np.sin(2.0 * np.pi * freq * dt) * np.exp(-dt / 0.045) * 0.28
    thud = _chirp(t, 220.0, 75.0) * np.exp(-t / 0.06) * 0.45
    sig = _reverb_tail((burst * env + shards + thud), wet=0.25)
    sig = _normalize_rms(sig, 0.28, max_peak=0.85)
    return _stereo_spread(sig, width=0.45)


def synthesize_dash(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Deep shadow-step whoosh with strong low-end push."""
    env = _envelope(t, 0.012, 0.095)
    air = _fft_filter(rng.standard_normal(len(t)), low_hz=180.0, high_hz=1900.0) * 0.65
    sub = _chirp(t, 220.0, 62.0) * 0.60
    sig = (air + sub) * env
    sig = _normalize_rms(sig, 0.28, max_peak=0.82)
    return _stereo_spread(sig, width=0.35)


def synthesize_land(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Soft stone footfall thud."""
    env = _envelope(t, 0.004, 0.045)
    thud = _chirp(t, 130.0, 48.0) * 0.75
    grit = _fft_filter(rng.standard_normal(len(t)), low_hz=200.0, high_hz=1200.0) * 0.30
    sig = (thud + grit) * env
    sig = _normalize_rms(sig, 0.20, max_peak=0.70)
    return _stereo_spread(sig, width=0.18)


def synthesize_grab(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Tactile stone-grip click."""
    env = _envelope(t, 0.003, 0.038)
    click = _chirp(t, 280.0, 115.0) * 0.65
    grit = _fft_filter(rng.standard_normal(len(t)), low_hz=400.0, high_hz=2200.0) * 0.40
    sig = (click + grit) * env
    sig = _normalize_rms(sig, 0.22, max_peak=0.72)
    return _stereo_spread(sig, width=0.16)


def synthesize_rotate(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Short stone/iron ratchet turn."""
    env = _envelope(t, 0.006, 0.05)
    grind = _fft_filter(rng.standard_normal(len(t)), low_hz=180.0, high_hz=1100.0) * 0.60
    clack = np.sin(2.0 * np.pi * 240.0 * t) * np.exp(-t / 0.025) * 0.45
    sig = (grind + clack) * env
    sig = _normalize_rms(sig, 0.22, max_peak=0.72)
    return _stereo_spread(sig, width=0.20)


def synthesize_relight(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Warm lantern reignition bloom."""
    env = _envelope(t, 0.03, 0.16)
    bloom = _chirp(t, 260.0, 520.0) * 0.45 + np.sin(2.0 * np.pi * 390.0 * t) * 0.25
    flare = _fft_filter(rng.standard_normal(len(t)), low_hz=500.0, high_hz=2400.0) * 0.35
    sig = _reverb_tail((bloom + flare) * env, wet=0.25)
    sig = _normalize_rms(sig, 0.20, max_peak=0.72)
    return _stereo_spread(sig, width=0.32)


def synthesize_exit(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Warm ascending harmonic chord on clearing a room."""
    env = _envelope(t, 0.04, 0.48)
    chord = (
        np.sin(2.0 * np.pi * 220.0 * t) * 0.40
        + np.sin(2.0 * np.pi * 330.0 * t) * 0.32
        + np.sin(2.0 * np.pi * 440.0 * t) * 0.24
        + np.sin(2.0 * np.pi * 554.37 * t) * 0.18
    )
    air = _fft_filter(rng.standard_normal(len(t)), low_hz=400.0, high_hz=1800.0) * 0.12
    sig = _reverb_tail((chord + air) * env, wet=0.40)
    sig = _normalize_rms(sig, 0.25, max_peak=0.80)
    return _stereo_spread(sig, width=0.55)


def synthesize_ui_confirm(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Crisp, warm two-note glass/stone UI confirmation chime."""
    n1 = np.sin(2.0 * np.pi * 523.25 * t) * _envelope(t, 0.004, 0.065) * 0.55
    dt2 = np.maximum(0.0, t - 0.045)
    n2 = (t >= 0.045) * np.sin(2.0 * np.pi * 659.25 * dt2) * np.exp(-dt2 / 0.075) * 0.55
    click = _fft_filter(rng.standard_normal(len(t)), low_hz=1200.0, high_hz=3500.0) * np.exp(-t / 0.012) * 0.18
    sig = _reverb_tail(n1 + n2 + click, wet=0.22)
    sig = _normalize_rms(sig, 0.24, max_peak=0.75)
    return _stereo_spread(sig, width=0.22)


def synthesize_ui_cancel(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Soft descending UI back/cancel chime."""
    n1 = np.sin(2.0 * np.pi * 440.0 * t) * _envelope(t, 0.004, 0.055) * 0.50
    dt2 = np.maximum(0.0, t - 0.040)
    n2 = (t >= 0.040) * np.sin(2.0 * np.pi * 329.63 * dt2) * np.exp(-dt2 / 0.065) * 0.55
    sig = _reverb_tail(n1 + n2, wet=0.20)
    sig = _normalize_rms(sig, 0.22, max_peak=0.72)
    return _stereo_spread(sig, width=0.20)


def synthesize_ui_navigate(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Subtle, crisp UI hover/step tick."""
    env = _envelope(t, 0.002, 0.028)
    tone = np.sin(2.0 * np.pi * 587.33 * t) * 0.60 + np.sin(2.0 * np.pi * 880.0 * t) * 0.20
    tick = _fft_filter(rng.standard_normal(len(t)), low_hz=1500.0, high_hz=4200.0) * np.exp(-t / 0.008) * 0.25
    sig = (tone + tick) * env
    sig = _normalize_rms(sig, 0.20, max_peak=0.68)
    return _stereo_spread(sig, width=0.14)


def synthesize_block_grab(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    return synthesize_grab(t, rng)


def synthesize_block_slide(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Seamless loopable stone-on-stone heavy scraping bed."""
    n = len(t)
    dur = DURATIONS["block_slide"]
    rumble = _seamless_noise(n, rng, low_hz=65.0, high_hz=260.0) * 0.65
    grit = _seamless_noise(n, rng, low_hz=260.0, high_hz=1100.0) * 0.45
    # Gentle rhythmic stone-texture modulation quantized to loop length
    mod = 0.80 + 0.20 * np.sin(2.0 * np.pi * (3.0 / dur) * t)
    sig = (rumble + grit) * mod
    # Smooth 15ms endpoint taper for guaranteed zero-click loop seam
    fade = min(660, n // 8)
    win = 0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, fade))
    sig[:fade] *= win
    sig[-fade:] *= win[::-1]
    sig = _normalize_rms(sig, 0.24, max_peak=0.75)
    return _stereo_spread(sig, width=0.25, loop=False)


def synthesize_wall_hit(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Dull stone bump / dash fizzle thud."""
    env = _envelope(t, 0.003, 0.055)
    thud = _chirp(t, 150.0, 52.0) * 0.75
    knock = _fft_filter(rng.standard_normal(len(t)), low_hz=160.0, high_hz=900.0) * 0.40
    sig = (thud + knock) * env
    sig = _normalize_rms(sig, 0.24, max_peak=0.76)
    return _stereo_spread(sig, width=0.18)


def synthesize_exit_pulse(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Gentle warm beacon hum when near the room exit."""
    env = np.sin(np.pi * np.clip(t / max(float(t[-1]), 1e-4), 0.0, 1.0)) ** 1.6
    tone = (
        np.sin(2.0 * np.pi * 293.66 * t) * 0.50
        + np.sin(2.0 * np.pi * 440.0 * t) * 0.30
        + np.sin(2.0 * np.pi * 587.33 * t) * 0.14
    )
    sig = _reverb_tail(tone * env, wet=0.35)
    sig = _normalize_rms(sig, 0.14, max_peak=0.50)
    return _stereo_spread(sig, width=0.45)


def synthesize_switch_thunk(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Heavy mechanical iron lever clunk + resonant latch lock (Lockworks)."""
    thump = _chirp(t, 190.0, 58.0) * _envelope(t, 0.003, 0.065) * 0.80
    dt_latch = np.maximum(0.0, t - 0.055)
    latch = (
        (t >= 0.055)
        * (
            np.sin(2.0 * np.pi * 420.0 * dt_latch) * 0.40
            + np.sin(2.0 * np.pi * 680.0 * dt_latch) * 0.28
        )
        * np.exp(-dt_latch / 0.032)
    )
    metal = _fft_filter(rng.standard_normal(len(t)), low_hz=450.0, high_hz=2600.0) * np.exp(-t / 0.045) * 0.45
    sig = _reverb_tail(thump + latch + metal, wet=0.20)
    sig = _normalize_rms(sig, 0.28, max_peak=0.84)
    return _stereo_spread(sig, width=0.24)


def synthesize_gate_open(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Heavy iron/stone gate grinding down into the floor (Lockworks)."""
    env = _envelope(t, 0.04, 0.36)
    grind = _fft_filter(rng.standard_normal(len(t)), low_hz=80.0, high_hz=680.0) * 0.65
    gear = _chirp(t, 92.0, 138.0) * 0.45 + _chirp(t, 184.0, 276.0) * 0.18
    clank = np.sin(2.0 * np.pi * 310.0 * t) * np.exp(-t / 0.045) * 0.30
    sig = _reverb_tail((grind + gear) * env + clank, wet=0.28)
    sig = _normalize_rms(sig, 0.26, max_peak=0.82)
    return _stereo_spread(sig, width=0.40)


def synthesize_gate_close(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Heavy iron gate rising and slamming shut (Lockworks)."""
    env = _envelope(t, 0.02, 0.28)
    grind = _fft_filter(rng.standard_normal(len(t)), low_hz=70.0, high_hz=560.0) * 0.60
    drop = _chirp(t, 140.0, 56.0) * 0.55
    dt_slam = np.maximum(0.0, t - 0.34)
    slam = (
        (t >= 0.34)
        * (_chirp(dt_slam, 125.0, 42.0) * 0.85 + _fft_filter(rng.standard_normal(len(t)), low_hz=120.0, high_hz=900.0) * 0.45)
        * np.exp(-dt_slam / 0.085)
    )
    sig = _reverb_tail((grind + drop) * env + slam, wet=0.25)
    sig = _normalize_rms(sig, 0.28, max_peak=0.85)
    return _stereo_spread(sig, width=0.38)


def synthesize_plate_click(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Crisp stone pressure-plate depress/release click (Lockworks)."""
    env = _envelope(t, 0.002, 0.036)
    stone = _chirp(t, 340.0, 140.0) * 0.65
    click = _fft_filter(rng.standard_normal(len(t)), low_hz=700.0, high_hz=3200.0) * np.exp(-t / 0.018) * 0.55
    sig = _reverb_tail((stone + click) * env, wet=0.16)
    sig = _normalize_rms(sig, 0.24, max_peak=0.76)
    return _stereo_spread(sig, width=0.20)


# ============================================================
# Seamless Room Ambience Beds (Filtered Organic Air/Space)
# ============================================================

AMBIENT_PROFILES: dict[int, dict[str, float]] = {
    1: {"low": 45.0, "high": 320.0, "drone_hz": 55.0, "swell_cycles": 1.0},    # Deep lighthouse masonry
    2: {"low": 60.0, "high": 480.0, "drone_hz": 65.41, "swell_cycles": 2.0},   # Drafty mid-tower wind
    3: {"low": 50.0, "high": 620.0, "drone_hz": 73.42, "swell_cycles": 2.0},   # Drowned Lockworks resonance
    4: {"low": 70.0, "high": 540.0, "drone_hz": 82.41, "swell_cycles": 3.0},   # High-tower gale
    5: {"low": 38.0, "high": 280.0, "drone_hz": 49.00, "swell_cycles": 1.0},   # Deep lantern chamber
}


def synthesize_ambient(t: np.ndarray, rng: np.random.Generator, room: int) -> np.ndarray:
    """Generate a seamless room-specific filtered air/resonance bed (no harsh sine rings)."""
    dur = DURATIONS[f"ambient_room{room}"]
    n = len(t)
    prof = AMBIENT_PROFILES.get(room, AMBIENT_PROFILES[1])

    air = _seamless_noise(n, rng, low_hz=prof["low"], high_hz=prof["high"])
    sub_air = _seamless_noise(n, rng, low_hz=30.0, high_hz=110.0)
    drone = _warm_pad_voice(
        t,
        dur,
        prof["drone_hz"],
        detune_cents=(-4.0, 4.0),
        harmonics=((1, 1.0), (2, 0.28)),
        cutoff_hz=260.0,
    )
    swell = 0.72 + 0.28 * np.sin(2.0 * np.pi * (prof["swell_cycles"] / dur) * t)
    sig = (air * 0.55 + sub_air * 0.35 + drone * 0.35) * swell
    sig = _normalize_rms(sig, 0.08, max_peak=0.35)
    return _stereo_spread(sig, width=0.65, loop=True)


# ============================================================
# Warm Dark-Ambient Music Beds (Distinct Key/Mood per Room)
# ============================================================

def synthesize_music(t: np.ndarray, rng: np.random.Generator, track: str) -> np.ndarray:
    """Generate warm dark-ambient music pads with zero piercing pure-sine ringing.

    Each track has a distinct musical key, chord progression, harmonic color,
    and rhythmic swell cadence, quantized to exact loop cycles for zero-click looping.
    """
    dur = DURATIONS[track]
    n = len(t)
    # Slow crossfade curve between chord A and chord B over the 24s loop
    morph_a = 0.5 + 0.5 * np.cos(2.0 * np.pi * t / dur)
    morph_b = 1.0 - morph_a

    def build_chord(notes_hz: tuple[float, ...], cutoff: float, harmonics=((1, 1.0), (2, 0.42), (3, 0.16))) -> np.ndarray:
        acc = np.zeros_like(t)
        for idx, hz in enumerate(notes_hz):
            weight = 1.0 / (1.0 + 0.25 * idx)
            acc += weight * _warm_pad_voice(t, dur, hz, harmonics=harmonics, cutoff_hz=cutoff)
        return acc

    if track == "music_title":
        # Title: Expansive, solitary D-minor 9th -> B-flat major 7th (warm, cinematic, zero high sine)
        chord_a = build_chord((73.42, 110.00, 174.61, 220.00, 329.63), cutoff=720.0)
        chord_b = build_chord((58.27, 116.54, 174.61, 220.00, 293.66), cutoff=680.0)
        breath = 0.75 + 0.25 * np.sin(2.0 * np.pi * (2.0 / dur) * t)
        velvet = _seamless_noise(n, rng, low_hz=90.0, high_hz=420.0) * 0.08
        sig = (chord_a * morph_a + chord_b * morph_b) * breath + velvet

    elif track == "music_room1":
        # Room 1 (The Threshold): Intimate, warm A-minor -> F-major9 (low, grounded, contemplative)
        chord_a = build_chord((55.00, 110.00, 130.81, 164.81, 246.94), cutoff=580.0)
        chord_b = build_chord((43.65, 87.31, 130.81, 164.81, 196.00), cutoff=540.0)
        breath = 0.78 + 0.22 * np.sin(2.0 * np.pi * (1.0 / dur) * t + 0.4)
        velvet = _seamless_noise(n, rng, low_hz=60.0, high_hz=260.0) * 0.06
        sig = (chord_a * morph_a + chord_b * morph_b) * breath + velvet

    elif track == "music_room2":
        # Room 2 (Crossing Beams): Tense, airy C-minor -> G-minor7 (wider voicing, gentle pulse)
        chord_a = build_chord((65.41, 130.81, 155.56, 196.00, 293.66), cutoff=820.0)
        chord_b = build_chord((49.00, 98.00, 146.83, 174.61, 233.08), cutoff=760.0)
        breath = 0.70 + 0.30 * np.sin(2.0 * np.pi * (3.0 / dur) * t + 0.8)
        air = _seamless_noise(n, rng, low_hz=140.0, high_hz=640.0) * 0.09
        sig = (chord_a * morph_a + chord_b * morph_b) * breath + air

    elif track == "music_room3":
        # Room 3 (The Lockworks): Preserves the resonant metallic D-minor atmosphere the user liked,
        # replacing the raw 880Hz sine with a warm filtered metallic harmonic pad.
        harm_metal = ((1, 1.0), (2, 0.45), (3, 0.26), (5, 0.10))
        chord_a = build_chord((73.42, 110.00, 146.83, 174.61, 261.63), cutoff=960.0, harmonics=harm_metal)
        chord_b = build_chord((65.41, 110.00, 146.83, 196.00, 293.66), cutoff=920.0, harmonics=harm_metal)
        # Gentle filtered bell-like harmonic shimmer (softly modulated, never a raw continuous sine)
        shimmer_env = (0.5 - 0.5 * np.cos(2.0 * np.pi * (4.0 / dur) * t)) ** 2
        shimmer = _warm_pad_voice(
            t,
            dur,
            440.0,
            detune_cents=(-8.0, 8.0),
            harmonics=((1, 0.7), (2, 0.25)),
            cutoff_hz=1100.0,
        ) * shimmer_env * 0.14
        breath = 0.72 + 0.28 * np.sin(2.0 * np.pi * (2.0 / dur) * t + 0.3)
        sig = (chord_a * morph_a + chord_b * morph_b) * breath + shimmer

    elif track == "music_room4":
        # Room 4: Sweeping E-minor -> C-major7 with richer motion
        chord_a = build_chord((82.41, 123.47, 164.81, 196.00, 293.66), cutoff=860.0)
        chord_b = build_chord((65.41, 130.81, 164.81, 196.00, 246.94), cutoff=820.0)
        breath = 0.68 + 0.32 * np.sin(2.0 * np.pi * (3.0 / dur) * t + 1.1)
        sig = (chord_a * morph_a + chord_b * morph_b) * breath

    elif track == "music_room5":
        # Room 5: Deep abyssal E1-minor -> F1-major7
        chord_a = build_chord((41.20, 82.41, 123.47, 164.81, 196.00), cutoff=520.0)
        chord_b = build_chord((43.65, 87.31, 130.81, 164.81, 220.00), cutoff=480.0)
        breath = 0.76 + 0.24 * np.sin(2.0 * np.pi * (1.0 / dur) * t + 1.5)
        sig = (chord_a * morph_a + chord_b * morph_b) * breath

    elif track == "music_ending":
        # Ending: Luminous, resolved A-major9 -> D-major9
        chord_a = build_chord((110.00, 164.81, 220.00, 277.18, 329.63), cutoff=1050.0)
        chord_b = build_chord((73.42, 146.83, 220.00, 277.18, 369.99), cutoff=1000.0)
        breath = 0.78 + 0.22 * np.sin(2.0 * np.pi * (2.0 / dur) * t + 0.5)
        sig = (chord_a * morph_a + chord_b * morph_b) * breath

    else:
        raise ValueError(f"unknown music track {track!r}")

    sig = _normalize_rms(sig, 0.14, max_peak=0.55)
    return _stereo_spread(sig, width=0.72, loop=True)


# ============================================================
# Main Synthesis Dispatcher
# ============================================================

_SFX_BUILDERS = {
    "hurt": synthesize_hurt,
    "bleach": synthesize_bleach,
    "bolt": synthesize_bolt,
    "shatter": synthesize_shatter,
    "dash": synthesize_dash,
    "land": synthesize_land,
    "grab": synthesize_grab,
    "rotate": synthesize_rotate,
    "relight": synthesize_relight,
    "exit": synthesize_exit,
    "ui_confirm": synthesize_ui_confirm,
    "ui_cancel": synthesize_ui_cancel,
    "ui_navigate": synthesize_ui_navigate,
    "block_grab": synthesize_block_grab,
    "block_slide": synthesize_block_slide,
    "wall_hit": synthesize_wall_hit,
    "exit_pulse": synthesize_exit_pulse,
    "switch_thunk": synthesize_switch_thunk,
    "gate_open": synthesize_gate_open,
    "gate_close": synthesize_gate_close,
    "plate_click": synthesize_plate_click,
}


def synthesize(name: str) -> np.ndarray:
    """Render a cue deterministically to floating-point stereo samples."""
    duration = DURATIONS[name]
    count = round(duration * SAMPLE_RATE)
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    rng = _rng_for(name)

    if name in _SFX_BUILDERS:
        return _SFX_BUILDERS[name](t, rng)
    if name.startswith("ambient_room"):
        return synthesize_ambient(t, rng, int(name[-1]))
    if name.startswith("music_"):
        return synthesize_music(t, rng, name)
    raise ValueError(f"unknown sound {name!r}")


# ============================================================
# WAV Writing & Generation
# ============================================================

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

    seam_deltas = {}
    for name in ("block_slide", *ROOM_AMBIENCES, *MUSIC_TRACKS):
        loop = synthesize(name)
        seam_delta = float(np.mean(np.abs(loop[0] - loop[-1])))
        seam_deltas[name] = seam_delta
        if seam_delta > 0.01:
            raise SystemExit(f"AUDIO_GEN_TEST_FAIL {name} seam delta is {seam_delta:.5f}")

    print(
        f"AUDIO_GEN_TEST_OK cues={len(CUES)} ambiences={len(ROOM_AMBIENCES)} music={len(MUSIC_TRACKS)} "
        f"bytes={total} seed={hex(BASE_SEED)} sr={SAMPLE_RATE} "
        f"ambient_seam={seam_deltas['ambient_room1']:.5f} music_seam={seam_deltas['music_room1']:.5f}"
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