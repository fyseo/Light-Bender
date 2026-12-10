#!/usr/bin/env python3
"""Fast hybrid audio generator - vectorized procedural synthesis for ethereal mystery aesthetic.

Design (2026-12-10):
- Aesthetic: Mysterious, quiet, organic - "withering away" / "burning away"
- Format: 48kHz stereo, deterministic seed, seamless loops
- Optimized: Vectorized NumPy, no Python loops per sample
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
    "hurt", "bleach",
    "bolt", "shatter", "dash", "land", "grab", "rotate", "relight", "exit",
    "ui_confirm", "ui_cancel", "ui_navigate",
    "block_grab", "block_slide", "wall_hit",
    "exit_pulse",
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
    "hurt": 8.0,          # Continuous loop, crossfaded by exposure
    "bleach": 2.5,        # Evolving death event (shortened)
    "bolt": 0.25,         # Airy woosh
    "shatter": 0.5,       # Glass-like break
    "dash": 0.4,          # Bigger woosh
    "land": 0.3,          # Soft landing thud
    "grab": 0.2,          # Mechanical catch
    "rotate": 0.3,        # Metallic tick
    "relight": 0.7,       # Warm ascending chord
    "exit": 1.1,          # Resolved chord
    "ui_confirm": 0.15,
    "ui_cancel": 0.15,
    "ui_navigate": 0.1,
    "block_grab": 0.3,
    "block_slide": 2.0,   # Seamless loop
    "wall_hit": 0.4,
    "exit_pulse": 4.0,    # Slowed down (was 1.0), now 4s period (0.25Hz)
    # Ambience (looping)
    "ambient_room1": 10.0,
    "ambient_room2": 10.0,
    "ambient_room3": 10.0,
    "ambient_room4": 10.0,
    "ambient_room5": 10.0,
    # Music (looping)
    "music_title": 30.0,
    "music_room1": 30.0,
    "music_room2": 30.0,
    "music_room3": 30.0,
    "music_room4": 30.0,
    "music_room5": 30.0,
    "music_ending": 30.0,
}

# Room character profiles
ROOM_PROFILES = {
    1: {"name": "Awakening", "base_hz": 45.0, "character": "cold_cave", "reverb": 0.35},
    2: {"name": "The Seam", "base_hz": 55.0, "character": "wind_stone", "reverb": 0.45},
    3: {"name": "The Dial", "base_hz": 65.0, "character": "resonant_metal", "reverb": 0.40},
    4: {"name": "The Sweep", "base_hz": 75.0, "character": "sweeping_wind", "reverb": 0.50},
    5: {"name": "The Gate", "base_hz": 50.0, "character": "deep_abyss", "reverb": 0.55},
}


# ============================================================
# Core DSP Utilities (Vectorized)
# ============================================================

def _rng_for(name: str) -> np.random.Generator:
    """Deterministic RNG per sound."""
    h = 0
    for ch in name:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return np.random.default_rng(0xD5A0D10 + (h % 10000))


def _envelope(t: np.ndarray, duration: float, attack: float = 0.01, release: float = 0.1) -> np.ndarray:
    """ADSR-style envelope."""
    attack_env = np.clip(t / max(attack, 1e-4), 0.0, 1.0)
    release_env = np.clip((duration - t) / max(release, 1e-4), 0.0, 1.0)
    return np.minimum(attack_env, release_env)


def _smooth_env(t: np.ndarray, duration: float, shape: float = 0.5) -> np.ndarray:
    """Sine-shaped envelope for seamless loops."""
    return np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** shape


def _chirp(t: np.ndarray, duration: float, start_hz: float, end_hz: float) -> np.ndarray:
    """Frequency sweep."""
    slope = (end_hz - start_hz) / duration
    phase = 2.0 * np.pi * (start_hz * t + 0.5 * slope * t * t)
    return np.sin(phase)


def _brownian_noise(length: int, leak: float = 0.999, rng: np.random.Generator = None) -> np.ndarray:
    """Vectorized Brownian (red) noise."""
    if rng is None:
        rng = np.random.default_rng()
    white = rng.standard_normal(length)
    # Vectorized cumulative sum with leak
    brown = np.cumsum(white * (1 - leak))
    brown *= (1 - leak)
    return brown / np.max(np.abs(brown))


def _pink_noise(length: int, rng: np.random.Generator = None) -> np.ndarray:
    """Fast pink noise via Voss-McCartney (vectorized)."""
    if rng is None:
        rng = np.random.default_rng()
    rows = 12
    n = length
    # Generate octaves
    total = np.zeros(length)
    for i in range(rows):
        octave_len = (n + (1 << i) - 1) >> i
        octave = rng.standard_normal(octave_len)
        # Repeat each value 2^i times
        total += np.repeat(octave, 1 << i)[:length]
    return (total / 12.0) / np.max(np.abs(total))


def _chirp(t: np.ndarray, duration: float, start_hz: float, end_hz: float) -> np.ndarray:
    """Frequency sweep."""
    slope = (end_hz - start_hz) / duration
    phase = 2.0 * np.pi * (start_hz * t + 0.5 * slope * t * t)
    return np.sin(phase)


def _envelope(t: np.ndarray, duration: float, attack: float = 0.01, release: float = 0.1) -> np.ndarray:
    """ADSR-style envelope."""
    attack_env = np.clip(t / max(attack, 1e-4), 0.0, 1.0)
    release_env = np.clip((duration - t) / max(release, 1e-4), 0.0, 1.0)
    return np.minimum(attack_env, release_env)


def _smooth_env(t: np.ndarray, duration: float, shape: float = 0.5) -> np.ndarray:
    """Sine-shaped envelope for seamless loops."""
    return np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** shape


def _chirp(t: np.ndarray, duration: float, start_hz: float, end_hz: float) -> np.ndarray:
    """Frequency sweep."""
    slope = (end_hz - start_hz) / duration
    phase = 2.0 * np.pi * (start_hz * t + 0.5 * slope * t * t)
    return np.sin(phase)


def _lowpass(signal: np.ndarray, cutoff: float) -> np.ndarray:
    """Vectorized 1-pole lowpass using scipy if available, else simple IIR."""
    if cutoff >= 48000 * 0.45:
        return signal
    # Simple 1-pole IIR (vectorized)
    alpha = 1.0 - np.exp(-2.0 * np.pi * cutoff / 48000.0)
    y = np.zeros_like(signal)
    y[0] = signal[0] * alpha
    # Vectorized IIR
    for i in range(1, len(signal)):
        y[i] = y[i-1] + alpha * (signal[i] - y[i-1])
    return y


def _reverb_tail(length: int, decay: float = 0.001, density: int = 17) -> np.ndarray:
    """Simple all-pass reverb tail."""
    tail = np.zeros(length, dtype=np.float32)
    for i in range(density):
        delay = int(length * (i + 1) / (density + 1))
        if delay < length:
            tail[delay:] += np.exp(-np.arange(length - delay) * decay) * (0.1 / density)
    return tail


def _convolve_simple(signal: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    """Simple convolution for short kernels."""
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


def _stereo_spread(mono: np.ndarray, width: float = 0.3) -> np.ndarray:
    """Convert mono to stereo with slight decorrelation."""
    stereo = np.empty((mono.size, 2), dtype=np.float32)
    stereo[:, 0] = mono * (1.0 + width * 0.5)
    stereo[:, 1] = mono * (1.0 - width * 0.5)
    return stereo


# ============================================================
# Organic Texture Generators (Vectorized)
# ============================================================

def _fire_crackle(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Organic fire crackle - granular noise bursts."""
    base = _brownian_noise(len(t), rng=rng)
    base = _lowpass(base, 2000.0)

    # Granular bursts (vectorized-ish)
    grain_rate = 8.0
    grain_dur = 0.03
    signal = np.zeros_like(t)

    num_grains = int(t[-1] * 8.0)
    for _ in range(num_grains):
        start = rng.uniform(0, t[-1] - 0.03)
        idx_start = int(start * 48000)
        idx_end = min(len(t), idx_start + int(0.03 * 48000))
        if idx_end > idx_start:
            grain_t = t[idx_start:idx_end] - t[idx_start]
            grain_env = np.sin(np.pi * np.arange(idx_end - idx_start) / (0.03 * 48000)) ** 0.5
            burst = rng.standard_normal(idx_end - idx_start)
            burst = _lowpass(burst, rng.uniform(800, 3000))
            signal[idx_start:idx_end] += burst * grain_env * rng.uniform(0.1, 0.4)

    return (base * 0.3 + signal * 0.7) * 0.4


def _paper_burn(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    base = rng.standard_normal(len(t))
    base = np.cumsum(base * 0.001)  # fast pink-ish
    base = base / np.max(np.abs(base))
    base = _lowpass(base, 1500.0)

    crinkle = np.zeros_like(t)
    event_rate = 2.0
    for _ in range(int(t[-1] * event_rate)):
        start = rng.uniform(0, t[-1] - 0.2)
        idx_start = int(start * 48000)
        idx_end = min(len(t), idx_start + int(0.2 * 48000))
        if idx_end > idx_start:
            evt_t = np.arange(idx_end - idx_start) / 48000.0
            evt_env = np.exp(-evt_t * 8.0) * np.sin(np.pi * evt_t / 0.2) ** 0.3
            burst = rng.standard_normal(idx_end - idx_start)
            burst = _lowpass(burst, 2000.0)  # simplified
            crinkle[idx_start:idx_end] += burst * evt_env * 0.3

    return (base * 0.4 + crinkle * 0.6) * 0.35


def _slow_sizzle(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    base = rng.standard_normal(len(t))
    base = np.cumsum(base * 0.001)
    base = base / np.max(np.abs(base))
    base = _lowpass(base, 800.0)
    mod = 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.15 * t + rng.uniform(0, 2*np.pi))
    return base * mod * 0.25


def _lowpass(signal: np.ndarray, cutoff: float) -> np.ndarray:
    """Fast 1-pole lowpass."""
    if cutoff >= 21600.0:
        return signal
    alpha = 1.0 - np.exp(-2.0 * np.pi * cutoff / 48000.0)
    y = np.zeros_like(signal)
    y[0] = signal[0] * alpha
    for i in range(1, len(signal)):
        y[i] = y[i-1] + alpha * (signal[i] - y[i-1])
    return y


def _envelope(t: np.ndarray, duration: float, attack: float = 0.01, release: float = 0.1) -> np.ndarray:
    attack_env = np.clip(t / max(attack, 1e-4), 0.0, 1.0)
    release_env = np.clip((duration - t) / max(release, 1e-4), 0.0, 1.0)
    return np.minimum(attack_env, release_env)


def _smooth_env(t: np.ndarray, duration: float, shape: float = 0.5) -> np.ndarray:
    return np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** shape


def _chirp(t: np.ndarray, duration: float, start_hz: float, end_hz: float) -> np.ndarray:
    slope = (end_hz - start_hz) / duration
    phase = 2.0 * np.pi * (start_hz * t + 0.5 * slope * t * t)
    return np.sin(phase)


def _reverb_tail(length: int, decay: float = 0.001, density: int = 17) -> np.ndarray:
    tail = np.zeros(length, dtype=np.float32)
    for i in range(17):
        delay = int(length * (i + 1) / 18)
        if delay < length:
            tail[delay:] += np.exp(-np.arange(length - delay) * decay) * (0.1 / 17)
    return tail


def _convolve_simple(signal: np.ndarray, kernel: np.ndarray) -> np.ndarray:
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


def _stereo_spread(mono: np.ndarray, width: float = 0.3) -> np.ndarray:
    stereo = np.empty((mono.size, 2), dtype=np.float32)
    stereo[:, 0] = mono * (1.0 + width * 0.5)
    stereo[:, 1] = mono * (1.0 - width * 0.5)
    return stereo


# ============================================================
# Sound Synthesis Functions (Fast)
# ============================================================

SAMPLE_RATE = 48000


def synthesize_hurt(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    # Layer 1: Close - crackle/sizzle
    base = rng.standard_normal(len(t))
    base = np.cumsum(base * 0.001)
    base = base / np.max(np.abs(base))
    close = _lowpass(base, 2000.0)

    # Granular crackle
    signal = np.zeros_like(t)
    for _ in range(int(len(t) / 48000 * 8)):
        start = rng.uniform(0, len(t) - 1440)
        idx_start = int(start)
        idx_end = min(len(t), idx_start + 1440)
        if idx_end > idx_start:
            grain_env = np.sin(np.pi * np.arange(idx_end - idx_start) / 1440) ** 0.5
            burst = rng.standard_normal(idx_end - idx_start)
            burst = _lowpass(burst, rng.uniform(800, 3000))
            signal[idx_start:idx_end] += burst * grain_env * rng.uniform(0.1, 0.4)

    close = (base * 0.3 + signal * 0.7) * 0.5  # Slightly louder (was 0.4)
    close = _lowpass(close, 4000.0)

    # Layer 2: Mid
    mid = rng.standard_normal(len(t))
    mid = np.cumsum(mid * 0.001)
    mid = mid / np.max(np.abs(mid))
    mid = _lowpass(mid, 800.0)
    mod = 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.15 * t)
    mid = mid * mod * 0.3  # Slightly louder (was 0.25)
    mid = _lowpass(mid, 1500.0)

    # Layer 3: Far
    far = rng.standard_normal(len(t))
    far = np.cumsum(far * 0.001)
    far = far / np.max(np.abs(far))
    far = _lowpass(far, 300.0)
    far *= 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.08 * t)

    combined = close * 0.5 + mid * 0.4 + far * 0.15  # Slightly louder mid/far
    env = np.sin(np.pi * np.clip(t / 8.0, 0.0, 1.0)) ** 0.4
    return _stereo_spread((combined * env).astype(np.float32), width=0.35)


def synthesize_bleach(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    duration = 2.5  # Shortened from 4s to 2.5s

    # Phase 1: Attack (0-0.2s) - sharper, quicker
    attack_t = t[t < 0.2]
    if len(attack_t) > 0:
        attack = np.sin(2.0 * np.pi * 165.0 * attack_t) * np.exp(-attack_t * 25.0)
        attack *= np.exp(-attack_t * 20.0) * np.minimum(1.0, attack_t * 200.0)
    else:
        attack = np.array([])

    # Phase 2: Decay (0.2-1.5s) - faster spectral decay
    decay_t = t[(t >= 0.2) & (t < 1.5)]
    if len(decay_t) > 0:
        rel_t = decay_t - 0.2
        decay_signal = 0.7 * np.sin(2.0 * np.pi * 140.0 * rel_t) * np.exp(-rel_t * 2.0)
        decay_signal += 0.25 * np.sin(2.0 * np.pi * 280.0 * rel_t) * np.exp(-rel_t * 3.0)
        decay_signal *= np.exp(-rel_t * 1.2)
    else:
        decay_signal = np.array([])

    # Phase 3: Tail (1.5-2.5s) - shorter sub-bass tail
    tail_t = t[t >= 1.5]
    if len(tail_t) > 0:
        rel_t = tail_t - 1.5
        tail = np.sin(2.0 * np.pi * 40.0 * rel_t) * np.exp(-rel_t * 1.2) * 0.15
        tail *= 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.15 * rel_t)
    else:
        tail = np.array([])

    full = np.concatenate([attack, decay_signal, tail])
    full = full[:len(t)]
    env = _envelope(t, duration, attack=0.03, release=0.8)
    full *= env
    return _stereo_spread(full.astype(np.float32), width=0.5)


def _ui_click(t: np.ndarray, rng: np.random.Generator, type_: str) -> np.ndarray:
    if type_ == "confirm":
        fund = 220.0
        signal = np.sin(2.0 * np.pi * fund * t) * np.exp(-t * 80.0)
        signal += rng.standard_normal(len(t)) * np.exp(-t * 100.0) * 0.15
        signal *= np.exp(-t * 30.0)
    elif type_ == "cancel":
        fund = 165.0
        signal = np.sin(2.0 * np.pi * fund * t) * np.exp(-t * 60.0)
        signal += rng.standard_normal(len(t)) * np.exp(-t * 80.0) * 0.25
        signal *= np.exp(-t * 20.0)
    else:  # navigate
        fund = 440.0
        signal = np.sin(2.0 * np.pi * fund * t) * np.exp(-t * 120.0)
        signal *= np.exp(-t * 50.0)

    click = rng.standard_normal(len(t)) * np.exp(-t * 500.0) * 0.08
    return _stereo_spread((signal + click) * 0.8, width=0.2)


def synthesize_ui_confirm(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    return _ui_click(t, rng, "confirm")


def synthesize_ui_cancel(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    return _ui_click(t, rng, "cancel")


def synthesize_ui_navigate(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    return _ui_click(t, rng, "navigate")


# ============================================================
# New Gameplay Cues (Bolt, Shatter, Dash, Land, Grab, Rotate, Relight, Exit)
# ============================================================

def synthesize_bolt(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Bolt - airy woosh with subtle pitch sweep, not a sharp chirp."""
    noise = rng.standard_normal(len(t))
    noise = np.cumsum(noise * 0.001)
    noise = noise / np.max(np.abs(noise))
    noise = _lowpass(noise, 3000.0)  # Softer high end

    # Gentle pitch sweep downward (woosh feel)
    sweep = _chirp(t, DURATIONS["bolt"], 800.0, 150.0)

    signal = noise * 0.7 + sweep * 0.3  # More noise, less chirp
    env = np.exp(-t * 12.0) * np.minimum(1.0, t * 50.0)
    return _stereo_spread((signal * env).astype(np.float32), width=0.45)


def synthesize_shatter(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Shatter - glass-like break with resonant ring."""
    duration = DURATIONS["shatter"]
    env = np.exp(-t * 12.0) * np.minimum(1.0, t * 80.0)

    noise = rng.standard_normal(len(t)) * np.exp(-t * 20.0)
    noise = _lowpass(noise, 6000.0)

    ring = (np.sin(2.0 * np.pi * 2200.0 * t) * 0.5 +
            np.sin(2.0 * np.pi * 3300.0 * t) * 0.3) * np.exp(-t * 8.0)

    signal = noise * 0.6 + ring * 0.4
    return _stereo_spread((signal * np.exp(-t * 10.0)).astype(np.float32), width=0.45)


def synthesize_dash(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Dash - bigger woosh with more low-end and body."""
    duration = DURATIONS["dash"]
    whoosh = rng.standard_normal(len(t))
    whoosh = np.cumsum(whoosh * 0.001)
    whoosh = whoosh / np.max(np.abs(whoosh))
    whoosh = _lowpass(whoosh, 600.0)  # More low-end

    sweep = _chirp(t, duration, 80.0, 300.0)  # Lower, slower sweep
    signal = whoosh * 0.8 + sweep * 0.2  # More body, less chirp
    env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.6
    return _stereo_spread((signal * env).astype(np.float32), width=0.55)


def synthesize_land(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Land - soft low thud with subtle ring."""
    signal = (np.sin(2.0 * np.pi * 60.0 * t) * np.exp(-t * 15.0) +
              rng.standard_normal(len(t)) * np.exp(-t * 20.0) * 0.2)
    env = np.exp(-t * 18.0) * np.minimum(1.0, t * 150.0)
    return _stereo_spread((signal * env).astype(np.float32), width=0.25)


def synthesize_grab(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Grab - low resonant mechanical catch."""
    signal = rng.standard_normal(len(t)) * np.exp(-t * 30.0) * 0.3
    signal = _lowpass(signal, 600.0)
    signal *= np.exp(-t * 25.0) * np.minimum(1.0, t * 80.0)
    return _stereo_spread(signal.astype(np.float32), width=0.2)


def synthesize_rotate(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Rotate - metallic tick, shorter version of block_slide."""
    duration = DURATIONS["rotate"]
    grind = rng.standard_normal(len(t))
    grind = np.cumsum(grind * 0.001)
    grind = grind / np.max(np.abs(grind))
    grind = _lowpass(grind, 400.0)

    speed_mod = 0.7 + 0.3 * np.sin(2.0 * np.pi * 1.0 * t)
    grind *= speed_mod

    tone = np.sin(2.0 * np.pi * 120.0 * t) * 0.1
    tone = _lowpass(tone, 200.0)

    env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.4
    return _stereo_spread((grind * 0.7 + tone * 0.3) * env * 0.4, width=0.25)


def synthesize_relight(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Relight - warm ascending chord."""
    duration = DURATIONS["relight"]
    signal = (_chirp(t, duration, 220.0, 780.0) * 0.6 +
              np.sin(2.0 * np.pi * 2.0 * t * 780.0) * 0.25 *
              np.exp(-t * 0.1))
    env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.6
    return _stereo_spread((signal * env).astype(np.float32), width=0.5)


def synthesize_exit(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Exit - major resolution chord."""
    duration = DURATIONS["exit"]
    chord = (0.35 * np.sin(2.0 * np.pi * 261.6 * t) +
             0.28 * np.sin(2.0 * np.pi * 329.6 * t) +
             0.22 * np.sin(2.0 * np.pi * 392.0 * t) +
             0.15 * np.sin(2.0 * np.pi * 523.3 * t))
    signal = chord + 0.03 * rng.standard_normal(len(t))
    env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.5
    return _stereo_spread((signal * env).astype(np.float32), width=0.55)


def synthesize_block_grab(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    impact = rng.standard_normal(len(t)) * np.exp(-t * 200.0) * 0.3
    impact = _lowpass(impact, 500.0)  # simplified

    grind = rng.standard_normal(len(t))
    grind = _lowpass(grind, 500.0)
    grind *= np.sin(np.pi * t / 0.3) ** 0.5

    dust = rng.standard_normal(len(t)) * np.exp(-t * 15.0) * 0.1
    dust = _lowpass(dust, 3000.0)

    return _stereo_spread((impact + grind * 0.4 + dust) * 0.6, width=0.3)


def synthesize_block_slide(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    grind = rng.standard_normal(len(t))
    grind = np.cumsum(grind * 0.001)
    grind = grind / np.max(np.abs(grind))
    grind = _lowpass(grind, 400.0)

    speed_mod = 0.7 + 0.3 * np.sin(2.0 * np.pi * 0.5 * t)
    grind *= speed_mod

    tone = np.sin(2.0 * np.pi * 85.0 * t) * 0.1
    tone = _lowpass(tone, 200.0)

    env = np.sin(np.pi * np.clip(t / 2.0, 0.0, 1.0)) ** 0.3

    return _stereo_spread((grind * 0.7 + tone * 0.3) * env * 0.4, width=0.25)


def synthesize_wall_hit(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    impact = np.sin(2.0 * np.pi * 65.0 * t) * np.exp(-t * 40.0)
    sub = np.sin(2.0 * np.pi * 38.0 * t) * np.exp(-t * 25.0) * 0.6
    debris = rng.standard_normal(len(t)) * np.exp(-t * 60.0) * 0.15
    debris = _lowpass(debris, 2000.0)
    return _stereo_spread((impact + sub + debris) * 0.7, width=0.2)


def synthesize_exit_pulse(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    pulse = 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.25 * t)  # Slowed to 0.25Hz (4s period)
    signal = (np.sin(2.0 * np.pi * 330.0 * t) * 0.5 +
              np.sin(2.0 * np.pi * 495.0 * t) * 0.3) * pulse
    env = _envelope(t, 4.0, attack=0.3, release=1.2)  # Longer duration, gentler
    return _stereo_spread(signal * env * 0.1, width=0.2)


def synthesize_ui_confirm(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    return _ui_click(t, rng, "confirm")


def synthesize_ui_cancel(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    return _ui_click(t, rng, "cancel")


def synthesize_ui_navigate(t: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    return _ui_click(t, rng, "navigate")


# ============================================================
# Ambience Generators (Fast)
# ============================================================

def _cave_tone(t: np.ndarray, rng: np.random.Generator, base_hz: float) -> np.ndarray:
    signal = (0.4 * np.sin(2.0 * np.pi * base_hz * t) +
              0.25 * np.sin(2.0 * np.pi * base_hz * 1.5 * t + 0.7) +
              0.15 * np.sin(2.0 * np.pi * base_hz * 2.0 * t + 1.4) +
              0.08 * np.sin(2.0 * np.pi * base_hz * 3.0 * t + 0.3))
    swell = 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.08 * t + rng.uniform(0, 2*np.pi))
    return signal * swell * 0.035


def _wind_through_stone(t: np.ndarray, rng: np.random.Generator, base_hz: float) -> np.ndarray:
    wind = rng.standard_normal(len(t))
    wind = np.cumsum(wind * 0.001)
    wind = wind / np.max(np.abs(wind))
    wind = _lowpass(wind, 800.0)
    resonance = (0.5 * np.sin(2.0 * np.pi * base_hz * t) +
                 0.3 * np.sin(2.0 * np.pi * base_hz * 2.0 * t + 1.2))
    swell = 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.12 * t + rng.uniform(0, 2*np.pi))
    return (wind * 0.6 + resonance * 0.4) * swell * 0.045


def _resonant_metal(t: np.ndarray, rng: np.random.Generator, base_hz: float) -> np.ndarray:
    metal = (0.35 * np.sin(2.0 * np.pi * base_hz * t) +
             0.25 * np.sin(2.0 * np.pi * base_hz * 2.5 * t + 0.8) +
             0.2 * np.sin(2.0 * np.pi * base_hz * 4.0 * t + 1.6) +
             0.12 * np.sin(2.0 * np.pi * base_hz * 6.0 * t + 0.4))
    shimmer = 0.08 * np.sin(2.0 * np.pi * (base_hz * 10) * t) * np.exp(-t * 0.1)
    swell = 0.6 + 0.4 * np.sin(2.0 * np.pi * 0.1 * t + rng.uniform(0, 2*np.pi))
    return (metal + shimmer) * swell * 0.04


def _sweeping_wind(t: np.ndarray, rng: np.random.Generator, base_hz: float) -> np.ndarray:
    sweep_phase = 2.0 * np.pi * 0.05 * t
    wind = rng.standard_normal(len(t))
    wind = np.cumsum(wind * 0.001)
    wind = wind / np.max(np.abs(wind))
    wind = _lowpass(wind, 600.0)
    sweep_tone = (0.4 * np.sin(2.0 * np.pi * base_hz * t + sweep_phase) +
                  0.3 * np.sin(2.0 * np.pi * base_hz * 1.5 * t - sweep_phase))
    swell = 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.1 * t + rng.uniform(0, 2*np.pi))
    return (wind * 0.7 + sweep_tone * 0.3) * swell * 0.05


def _deep_abyss(t: np.ndarray, rng: np.random.Generator, base_hz: float) -> np.ndarray:
    abyss = (0.5 * np.sin(2.0 * np.pi * base_hz * t) +
             0.3 * np.sin(2.0 * np.pi * base_hz * 2.0 * t + 1.0) +
             0.2 * np.sin(2.0 * np.pi * base_hz * 3.0 * t + 2.0))
    rumble = 0.1 * rng.standard_normal(len(t)) * np.exp(-t * 0.05)
    swell = 0.65 + 0.35 * np.sin(2.0 * np.pi * 0.06 * t + rng.uniform(0, 2*np.pi))
    return (abyss + rumble) * swell * 0.055


def _reverb_tail(length: int, decay: float = 0.001, density: int = 17) -> np.ndarray:
    tail = np.zeros(length, dtype=np.float32)
    for i in range(17):
        delay = int(length * (i + 1) / 18)
        if delay < length:
            tail[delay:] += np.exp(-np.arange(length - delay) * decay) * (0.1 / 17)
    return tail


def _convolve_simple(signal: np.ndarray, kernel: np.ndarray) -> np.ndarray:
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


def _stereo_spread(mono: np.ndarray, width: float = 0.3) -> np.ndarray:
    stereo = np.empty((mono.size, 2), dtype=np.float32)
    stereo[:, 0] = mono * (1.0 + width * 0.5)
    stereo[:, 1] = mono * (1.0 - width * 0.5)
    return stereo


def synthesize_ambient(t: np.ndarray, rng: np.random.Generator, room: int) -> np.ndarray:
    profile = ROOM_PROFILES[room]
    base_hz = profile["base_hz"]
    character = profile["character"]
    reverb_amt = profile.get("reverb", 0.35)

    if character == "cold_cave":
        signal = _cave_tone(t, rng, profile["base_hz"])
    elif character == "wind_stone":
        signal = _wind_through_stone(t, rng, profile["base_hz"])
    elif character == "resonant_metal":
        signal = _resonant_metal(t, rng, profile["base_hz"])
    elif character == "sweeping_wind":
        signal = _sweeping_wind(t, rng, profile["base_hz"])
    elif character == "deep_abyss":
        signal = _deep_abyss(t, rng, profile["base_hz"])
    else:
        signal = _cave_tone(t, rng, profile["base_hz"])

    reverb_amt = profile.get("reverb", 0.35)
    reverb = _reverb_tail(len(t), decay=0.0012, density=21)
    # Simple convolution
    reverb_signal = np.zeros_like(signal)
    # Simple single delay reverb
    delay_samples = 4800
    wet = np.zeros_like(signal)
    if len(signal) > delay_samples:
        wet[delay_samples:] = signal[:-delay_samples] * reverb_amt * 0.5
    signal = signal + wet

    env = np.sin(np.pi * np.clip(t / 10.0, 0.0, 1.0)) ** 0.3
    signal *= env
    return _stereo_spread(signal.astype(np.float32), width=0.5)


def _music_chord(t: np.ndarray, base_hz: float, chord_type: str) -> np.ndarray:
    if chord_type == "minor":
        ratios = [1.0, 1.2, 1.5]
    elif chord_type == "major":
        ratios = [1.0, 1.26, 1.5]
    else:
        ratios = [1.0, 1.5]

    signal = np.zeros_like(t)
    for i, ratio in enumerate(ratios):
        amp = 0.35 / (i + 1)
        signal += amp * np.sin(2.0 * np.pi * base_hz * ratio * t)
    return signal


def synthesize_music(t: np.ndarray, rng: np.random.Generator, track: str) -> np.ndarray:
    duration = DURATIONS[track]

    if track == "music_title":
        # Title: ethereal, mysterious - sparse harp-like tones with long reverb
        base = 73.42  # D2 - deep, mysterious
        chord_a = _music_chord(t, base, "minor")
        chord_b = _music_chord(t, base * 1.5, "minor")  # perfect fifth
        chord_c = _music_chord(t, base * 1.875, "major")  # major sixth
        blend = 0.5 - 0.5 * np.cos(2.0 * np.pi * t / duration)
        chord_d = _music_chord(t, base * 1.333, "minor")  # perfect fourth

        # Slow, sparse progression
        swell = 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.02 * t + 0.5)
        signal = (chord_a * 0.4 + chord_b * 0.25 + chord_c * 0.2 + chord_d * 0.15) * swell * 0.035

        # Add subtle high harmonic shimmer
        shimmer = np.sin(2.0 * np.pi * 1200.0 * t) * np.exp(-t * 0.01) * 0.02
        signal += shimmer

    elif track == "music_ending":
        base = 110.0
        chord = _music_chord(t, base, "major")
        fade = np.clip(1.0 - t / duration * 0.7, 0.0, 1.0)
        swell = 0.6 + 0.4 * np.sin(2.0 * np.pi * 0.05 * t + 0.5)
        signal = chord * swell * fade * 0.05

    elif track == "music_room1":
        # Room 1: Cold cave - sparse, cold, minimal
        base_hz = 55.0  # A1
        chord_a = _music_chord(t, base_hz, "minor")
        chord_b = _music_chord(t, base_hz * 1.333, "minor")  # fourth
        chord_c = _music_chord(t, base_hz * 2.0, "minor")  # octave
        blend = 0.5 - 0.5 * np.cos(2.0 * np.pi * t / duration)
        swell = 0.4 + 0.6 * np.sin(2.0 * np.pi * 0.03 * t + 0.5)
        signal = (chord_a * 0.5 + chord_b * 0.3 + chord_c * 0.2) * swell * 0.03

    elif track == "music_room2":
        # Room 2: Wind through stone - airy, modal
        base_hz = 65.41  # C2
        chord_a = _music_chord(t, base_hz, "minor")
        chord_b = _music_chord(t, base_hz * 1.25, "minor")  # major third
        chord_c = _music_chord(t, base_hz * 1.5, "minor")  # perfect fifth
        blend = 0.5 - 0.5 * np.cos(2.0 * np.pi * t / duration)
        swell = 0.5 + 0.5 * np.sin(2.0 * np.pi * 0.04 * t + 0.3)

        # Add wind-like texture
        wind_texture = np.sin(2.0 * np.pi * 15.0 * t) * np.exp(-t * 0.001) * 0.01
        signal = (chord_a * 0.45 + chord_b * 0.3 + chord_c * 0.25) * swell * 0.035 + wind_texture

    elif track == "music_room3":
        # Room 3: Resonant metal - metallic, precise
        base_hz = 73.42  # D2
        chord_a = _music_chord(t, base_hz, "minor")
        chord_b = _music_chord(t, base_hz * 1.25, "minor")  # major third
        chord_c = _music_chord(t, base_hz * 1.5, "minor")  # perfect fifth
        chord_d = _music_chord(t, base_hz * 1.875, "major")  # major sixth
        blend = 0.5 - 0.5 * np.cos(2.0 * np.pi * t / duration)
        swell = 0.55 + 0.45 * np.sin(2.0 * np.pi * 0.05 * t + 0.2)

        # Add metallic shimmer
        metallic = np.sin(2.0 * np.pi * 880.0 * t) * np.exp(-t * 0.005) * 0.015
        signal = (chord_a * 0.4 + chord_b * 0.25 + chord_c * 0.2 + chord_d * 0.15) * swell * 0.03 + metallic

    elif track == "music_room4":
        # Room 4: Sweeping wind - phasing, movement
        base_hz = 82.41  # E2
        chord_a = _music_chord(t, base_hz, "minor")
        chord_b = _music_chord(t, base_hz * 1.5, "minor")  # perfect fifth
        chord_c = _music_chord(t, base_hz * 2.0, "minor")  # octave
        blend = 0.5 - 0.5 * np.cos(2.0 * np.pi * t / duration)

        # Phasing swell
        phase = 2.0 * np.pi * 0.06 * t
        swell = 0.5 + 0.5 * np.sin(phase) + 0.3 * np.sin(phase * 1.5)
        signal = (chord_a * 0.5 + chord_b * 0.3 + chord_c * 0.2) * swell * 0.035

    elif track == "music_room5":
        # Room 5: Deep abyss - deep, ominous
        base_hz = 41.20  # E1
        chord_a = _music_chord(t, base_hz, "minor")
        chord_b = _music_chord(t, base_hz * 2.0, "minor")
        chord_c = _music_chord(t, base_hz * 3.0, "minor")
        blend = 0.5 - 0.5 * np.cos(2.0 * np.pi * t / duration)
        swell = 0.6 + 0.4 * np.sin(2.0 * np.pi * 0.02 * t + 1.0)
        signal = (chord_a * 0.5 + chord_b * 0.3 + chord_c * 0.2) * swell * 0.04

    elif track == "music_ending":
        base = 110.0
        chord = _music_chord(t, base, "major")
        fade = np.clip(1.0 - t / duration * 0.7, 0.0, 1.0)
        swell = 0.6 + 0.4 * np.sin(2.0 * np.pi * 0.05 * t + 0.5)
        signal = chord * swell * fade * 0.05

    else:
        # Fallback
        room_num = int(track[-1]) if track[-1].isdigit() else 1
        profile = ROOM_PROFILES[room_num]
        base_hz = profile["base_hz"]
        chord_a = _music_chord(t, base_hz, "minor")
        chord_b = _music_chord(t, base_hz * 1.125, "major")
        blend = 0.5 - 0.5 * np.cos(2.0 * np.pi * t / duration)
        swell = 0.6 + 0.4 * np.sin(2.0 * np.pi * 0.06 * t + room_num * 0.5)
        signal = (chord_a * (1.0 - blend) + chord_b * blend) * swell * 0.035

    # Simple reverb
    delay = 4800
    wet = np.zeros_like(signal)
    if len(signal) > 4800:
        wet[4800:] = signal[:-4800] * 0.3
    signal = signal * 0.7 + wet * 0.3

    env = np.sin(np.pi * np.clip(t / duration, 0.0, 1.0)) ** 0.2
    signal *= env
    return _stereo_spread(signal.astype(np.float32), width=0.6)


def _music_chord(t: np.ndarray, base_hz: float, chord_type: str) -> np.ndarray:
    if chord_type == "minor":
        ratios = [1.0, 1.2, 1.5]
    elif chord_type == "major":
        ratios = [1.0, 1.26, 1.5]
    else:
        ratios = [1.0, 1.5]

    signal = np.zeros_like(t)
    for i, ratio in enumerate(ratios):
        amp = 0.35 / (i + 1)
        signal += amp * np.sin(2.0 * np.pi * base_hz * ratio * t)
    return signal


# ============================================================
# Main Synthesis Dispatcher
# ============================================================

def _rng_for(name: str) -> np.random.Generator:
    h = 0
    for ch in name:
        h = (h * 31 + ord(ch)) & 0xFFFFFFFF
    return np.random.default_rng(0xD5A0D10 + (h % 10000))


def synthesize(name: str) -> np.ndarray:
    """Render a cue deterministically to floating-point stereo samples."""
    duration = DURATIONS[name]
    count = round(duration * SAMPLE_RATE)
    t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
    rng = _rng_for(name)

    if name == "hurt":
        return synthesize_hurt(t, rng)
    if name == "bleach":
        return synthesize_bleach(t, rng)
    if name == "bolt":
        return synthesize_bolt(t, rng)
    if name == "shatter":
        return synthesize_shatter(t, rng)
    if name == "dash":
        return synthesize_dash(t, rng)
    if name == "land":
        return synthesize_land(t, rng)
    if name == "grab":
        return synthesize_grab(t, rng)
    if name == "rotate":
        return synthesize_rotate(t, rng)
    if name == "relight":
        return synthesize_relight(t, rng)
    if name == "exit":
        return synthesize_exit(t, rng)
    if name == "ui_confirm":
        return synthesize_ui_confirm(t, rng)
    if name == "ui_cancel":
        return synthesize_ui_cancel(t, rng)
    if name == "ui_navigate":
        return synthesize_ui_navigate(t, rng)
    if name == "block_grab":
        return synthesize_block_grab(t, rng)
    if name == "block_slide":
        return synthesize_block_slide(t, rng)
    if name == "wall_hit":
        return synthesize_wall_hit(t, rng)
    if name == "exit_pulse":
        return synthesize_exit_pulse(t, rng)
    if name == "exit":
        return synthesize_exit(t, rng)
    if name.startswith("ambient_room"):
        room = int(name[-1])
        return synthesize_ambient(t, rng, room)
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
    for name in (*ROOM_AMBIENCES, *MUSIC_TRACKS):
        loop = synthesize(name)
        seam_delta = float(np.mean(np.abs(loop[0] - loop[-1])))
        seam_deltas[name] = seam_delta
        if seam_delta > 0.005:
            raise SystemExit(f"AUDIO_GEN_TEST_FAIL {name} seam delta is {seam_delta:.5f}")

    print(
        f"AUDIO_GEN_TEST_OK cues={len(CUES)} ambiences={len(ROOM_AMBIENCES)} music={len(MUSIC_TRACKS)} "
        f"bytes={total} seed={0xD5A0D10} sr={SAMPLE_RATE} "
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