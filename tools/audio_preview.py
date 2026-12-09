#!/usr/bin/env python3
"""Interactive audio preview tool - plays all sounds with labels for A/B testing."""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import miniaudio


SAMPLE_RATE = 48000

ALL_SOUNDS = [
    "bolt", "shatter", "dash", "land", "hurt", "bleach",
    "grab", "rotate", "relight", "exit",
    "block_slide", "wall_hit", "exit_pulse",
    "ambient_room1", "ambient_room2", "ambient_room3", "ambient_room4", "ambient_room5",
    "music_title", "music_room1", "music_room2", "music_room3", "music_room4", "music_room5", "music_ending",
]

DURATIONS = {
    "bolt": 0.22, "shatter": 0.55, "dash": 0.38, "land": 0.28,
    "hurt": 0.42, "bleach": 1.1, "grab": 0.22, "rotate": 0.3,
    "relight": 0.75, "exit": 1.1, "block_slide": 0.45,
    "wall_hit": 0.2, "exit_pulse": 0.6,
    "ambient_room1": 8.0, "ambient_room2": 8.0, "ambient_room3": 8.0,
    "ambient_room4": 8.0, "ambient_room5": 8.0,
    "music_title": 12.0, "music_room1": 16.0, "music_room2": 16.0,
    "music_room3": 16.0, "music_room4": 16.0, "music_room5": 16.0,
    "music_ending": 12.0,
}

ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio"


def load_wav(name: str):
    import wave
    path = ASSET_DIR / f"{name}.wav"
    with wave.open(str(path), "rb") as wav:
        if wav.getnchannels() not in (1, 2) or wav.getsampwidth() != 2:
            raise ValueError(f"{name}: expected mono/stereo PCM16")
        nch = wav.getnchannels()
        source_rate = wav.getframerate()
        pcm = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    samples = pcm.astype(np.float32) / 32768.0
    if nch == 1:
        samples = samples.reshape(-1, 1)
    else:
        samples = samples.reshape(-1, 2)
    if source_rate != SAMPLE_RATE:
        target_size = max(1, round(samples.shape[0] * SAMPLE_RATE / source_rate))
        source_x = np.arange(samples.shape[0], dtype=np.float64)
        target_x = np.arange(target_size, dtype=np.float64) * source_rate / SAMPLE_RATE
        samples = np.column_stack([
            np.interp(target_x, source_x, samples[:, c]).astype(np.float32)
            for c in range(nch)
        ])
    return samples


class AudioPlayer:
    def __init__(self):
        self.device = miniaudio.PlaybackDevice(
            output_format=miniaudio.SampleFormat.SIGNED16,
            nchannels=2,
            sample_rate=48000,
            buffersize_msec=40,
        )
        self.current = None
        self.cursor = 0
        self.stream = self._make_stream()
        next(self.stream)
        self.device.start(self.stream)

    def _make_stream(self):
        frame_count = yield
        while True:
            data = self._mix(frame_count)
            frame_count = yield data

    def _mix(self, frame_count: int):
        if self.current is None:
            return np.zeros((frame_count, 2), dtype=np.int16)
        
        samples = self.current
        end = min(self.cursor + frame_count, samples.shape[0])
        chunk = samples[self.cursor:end]
        
        if chunk.shape[0] < frame_count:
            pad = np.zeros((frame_count - chunk.shape[0], 2), dtype=np.float32)
            chunk = np.vstack([chunk, pad])
            self.current = None
            self.cursor = 0
        else:
            self.cursor = end
        
        out = np.clip(chunk, -1.0, 1.0)
        out = (out * 32767.0).astype(np.int16)
        return out

    def play(self, name: str, volume: float = 1.0):
        samples = load_wav(name)
        self.current = samples * volume
        self.cursor = 0
        print("[PLAY] {} ({}s)".format(name, DURATIONS.get(name, "?")))

    def wait(self, seconds: float = None):
        if self.current is None:
            return
        if seconds is None:
            remaining = (self.current.shape[0] - self.cursor) / 48000
            time.sleep(max(0, remaining + 0.1))
        else:
            time.sleep(seconds)
        self.current = None
        self.cursor = 0


def print_banner(text):
    print("\n" + "=" * 60)
    print("  {}".format(text))
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="Audio preview tool")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--cues", action="store_true")
    parser.add_argument("--ambient", action="store_true")
    parser.add_argument("--music", action="store_true")
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--interactive", action="store_true")
    args = parser.parse_args()

    player = AudioPlayer()
    
    try:
        if args.all or not any(vars(args).values()):
            print("Playing ALL sounds...")
            for name in ALL_SOUNDS:
                player.play(name)
                player.wait()
                time.sleep(1.0)
        
        if args.cues:
            for s in ["bolt", "shatter", "dash", "land", "hurt", "bleach", "grab", "rotate", "relight", "exit", "block_slide", "wall_hit", "exit_pulse"]:
                player.play(s)
                player.wait()
                time.sleep(1.5)
        
        if args.ambient:
            for s in ["ambient_room1", "ambient_room2", "ambient_room3", "ambient_room4", "ambient_room5"]:
                player.play(s)
                player.wait()
                time.sleep(3.0)
        
        if args.music:
            for s in ["music_title", "music_room1", "music_room2", "music_room3", "music_room4", "music_room5", "music_ending"]:
                player.play(s)
                player.wait()
                time.sleep(5.0)
        
        if args.compare:
            pairs = [
                ("grab vs block_slide", ["grab", "block_slide"]),
                ("land vs wall_hit", ["land", "wall_hit"]),
                ("hurt vs bleach", ["hurt", "bleach"]),
                ("rotate vs relight", ["rotate", "relight"]),
                ("exit vs relight", ["exit", "relight"]),
                ("ambient 1 vs 2", ["ambient_room1", "ambient_room2"]),
                ("ambient 3 vs 4", ["ambient_room3", "ambient_room4"]),
                ("music room1 vs room2", ["music_room1", "music_room2"]),
            ]
            for label, sounds in pairs:
                print_banner("COMPARE: {}".format(label))
                for s in sounds:
                    player.play(s)
                    player.wait()
                    time.sleep(1.0)
                print()
        
        if args.interactive:
            print_banner("INTERACTIVE MODE")
            print("Commands: play <name>, loop <name>, stop, list, quit\n")
            while True:
                cmd = input("audio> ").strip().split()
                if not cmd:
                    continue
                if cmd[0] == "quit":
                    break
                elif cmd[0] == "list":
                    for s in ALL_SOUNDS:
                        print("  {}".format(s))
                elif cmd[0] == "play" and len(cmd) > 1:
                    player.play(cmd[1])
                    player.wait()
                elif cmd[0] == "loop" and len(cmd) > 1:
                    print("Looping {} (Ctrl+C to stop)...".format(cmd[1]))
                    try:
                        while True:
                            player.play(cmd[1])
                            player.wait()
                    except KeyboardInterrupt:
                        print("\nStopped")
                elif cmd[0] == "stop":
                    player.current = None
                    print("Stopped")
                else:
                    print("Unknown command")
    
    finally:
        player.device.stop()
        player.device.close()


def print_banner(text):
    print("\n" + "=" * 60)
    print("  {}".format(text))
    print("=" * 60)


if __name__ == "__main__":
    import argparse
    import time
    from pathlib import Path
    import sys
    import numpy as np
    import miniaudio

    SAMPLE_RATE = 48000
    ALL_SOUNDS = [
        "bolt", "shatter", "dash", "land", "hurt", "bleach",
        "grab", "rotate", "relight", "exit",
        "block_slide", "wall_hit", "exit_pulse",
        "ambient_room1", "ambient_room2", "ambient_room3", "ambient_room4", "ambient_room5",
        "music_title", "music_room1", "music_room2", "music_room3", "music_room4", "music_room5", "music_ending",
    ]
    DURATIONS = {
        "bolt": 0.22, "shatter": 0.55, "dash": 0.38, "land": 0.28,
        "hurt": 0.42, "bleach": 1.1, "grab": 0.22, "rotate": 0.3,
        "relight": 0.75, "exit": 1.1, "block_slide": 0.45,
        "wall_hit": 0.2, "exit_pulse": 0.6,
        "ambient_room1": 8.0, "ambient_room2": 8.0, "ambient_room3": 8.0,
        "ambient_room4": 8.0, "ambient_room5": 8.0,
        "music_title": 12.0, "music_room1": 16.0, "music_room2": 16.0,
        "music_room3": 16.0, "music_room4": 16.0, "music_room5": 16.0,
        "music_ending": 12.0,
    }
    ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio"

    parser = argparse.ArgumentParser(description="Audio preview tool")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--cues", action="store_true")
    parser.add_argument("--ambient", action="store_true")
    parser.add_argument("--music", action="store_true")
    parser.add_argument("--compare", action="store_true")
    parser.add_argument("--interactive", action="store_true")
    args = parser.parse_args()

    player = AudioPlayer()
    
    try:
        if args.all or not any(vars(args).values()):
            print("Playing ALL sounds...")
            for name in ALL_SOUNDS:
                player.play(name)
                player.wait()
                time.sleep(1.0)
        
        if args.cues:
            for s in ["bolt", "shatter", "dash", "land", "hurt", "bleach", "grab", "rotate", "relight", "exit", "block_slide", "wall_hit", "exit_pulse"]:
                player.play(s)
                player.wait()
                time.sleep(1.5)
        
        if args.ambient:
            for s in ["ambient_room1", "ambient_room2", "ambient_room3", "ambient_room4", "ambient_room5"]:
                player.play(s)
                player.wait()
                time.sleep(3.0)
        
        if args.music:
            for s in ["music_title", "music_room1", "music_room2", "music_room3", "music_room4", "music_room5", "music_ending"]:
                player.play(s)
                player.wait()
                time.sleep(5.0)
        
        if args.compare:
            pairs = [
                ("grab vs block_slide", ["grab", "block_slide"]),
                ("land vs wall_hit", ["land", "wall_hit"]),
                ("hurt vs bleach", ["hurt", "bleach"]),
                ("rotate vs relight", ["rotate", "relight"]),
                ("exit vs relight", ["exit", "relight"]),
                ("ambient 1 vs 2", ["ambient_room1", "ambient_room2"]),
                ("ambient 3 vs 4", ["ambient_room3", "ambient_room4"]),
                ("music room1 vs room2", ["music_room1", "music_room2"]),
            ]
            for label, sounds in pairs:
                print_banner("COMPARE: {}".format(label))
                for s in sounds:
                    player.play(s)
                    player.wait()
                    time.sleep(1.0)
                print()
        
        if args.interactive:
            print_banner("INTERACTIVE MODE")
            print("Commands: play <name>, loop <name>, stop, list, quit\n")
            while True:
                cmd = input("audio> ").strip().split()
                if not cmd:
                    continue
                if cmd[0] == "quit":
                    break
                elif cmd[0] == "list":
                    for s in ALL_SOUNDS:
                        print("  {}".format(s))
                elif cmd[0] == "play" and len(cmd) > 1:
                    player.play(cmd[1])
                    player.wait()
                elif cmd[0] == "loop" and len(cmd) > 1:
                    print("Looping {} (Ctrl+C to stop)...".format(cmd[1]))
                    try:
                        while True:
                            player.play(cmd[1])
                            player.wait()
                    except KeyboardInterrupt:
                        print("\nStopped")
                elif cmd[0] == "stop":
                    player.current = None
                    print("Stopped")
                else:
                    print("Unknown command")
    
    finally:
        player.device.stop()
        player.device.close()


def print_banner(text):
    print("\n" + "=" * 60)
    print("  {}".format(text))
    print("=" * 60)


if __name__ == "__main__":
    main()