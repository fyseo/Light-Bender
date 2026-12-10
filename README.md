# Light-Bender — The Last Lighthouse

> *You are the last shadow of a drowned lighthouse. The beam is lethal, the dark is your body, and every room is a shadow you have to carve before you can walk through it.*

**Light-Bender** is a real-time light-and-shadow puzzle-action game built from scratch in Python using **PyOpenGL 3.3 Core**, **GLFW**, **PyGLM**, **NumPy**, and **miniaudio**. Every mesh, shader, lightmap, and sound effect is procedurally generated in code—with zero external 3D models or audio packs.

---

## Gameplay Demo (Level 3 — *The Lockworks*)

<!--
  HOW TO ADD YOUR VIDEO ON GITHUB:
  1. Record a 30–60s MP4 playthrough of Level 3 (The Lockworks) (e.g. via OBS or Win+G).
  2. Open README.md in GitHub's web editor and drag-and-drop the MP4 right below this comment
     — GitHub automatically hosts it and renders an inline playable video player!
  (Alternatively, commit a short clip at `docs/lockworks_demo.mp4` and link it here.)
-->
*Gameplay recording of Level 3 (**The Lockworks**) — coming soon / replace this line by dragging your `.mp4` directly into GitHub's README editor for inline playback.*

---

## The Concept

In most stealth or puzzle games, light is decoration. In **Light-Bender**, **light is lethal and shadow is your lifeline**:

- Standing in direct light drains your **exposure meter** (3.3 s from full to bleachout) while triggering visual burning edges, a dynamic low-pass audio filter, and searing audio feedback.
- Standing in shadow regenerates exposure and lets you move safely—even across a room flooded with lighthouse beams—by **shattering lamps**, **sliding and rotating shadow-casting blocks**, **aiming mounted lamps**, **dashing between dark pockets**, and **operating switches, pressure plates, and dark-sensors**.
- **Single-source-of-truth lighting:** the exact 2D shadow-volume polygons rasterized into the GPU `1024×1024` world-XZ lightmap are evaluated by the CPU `is_lit()` test—what you see in shadow is mathematically guaranteed to match gameplay truth.
- **Lit exits stay sealed:** a room's exit portal remains dimmed (muted orange ring) and inactive while light falls on it; you must shade the threshold before it opens.

### Playable Chapters

1. **Chapter 1 — *Awakening*:** Learn movement, shadow-casting blocks, and carving a safe crossing through a lethal lighthouse beam.
2. **Chapter 2 — *The Seam*:** Carry shadow through a broken wall to extinguish the beam sealing the exit portal.
3. **Chapter 3 — *The Lockworks*:** A multi-zone drowned machine room combining lever switches, iron gates, rotating planks, pressure plates, aimable lamps, and dark-activated light sensors.

---

## Setup & Running

### Requirements
- Python **3.11+** (tested on Python 3.14)
- OpenGL **3.3 Core** compatible GPU/driver

### Quick Start (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

### Quick Start (macOS / Linux)

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 main.py
```

> **Windowed launch for testing/recording:** set `LIGHTBENDER_WINDOWED=1` before running `python main.py`. Display and audio settings are saved to your OS config directory (e.g. `%APPDATA%\Light-Bender\settings.json` on Windows), never inside the repository.

---

## Controls

All controls are also viewable in-game under **Pause (`ESC` / `P`) → Settings → Controls**.

### Gameplay

| Input | Action |
| --- | --- |
| `WASD` | Move (screen-relative, locked 3/4 isometric camera) |
| `Mouse` | Aim floor reticle |
| `LMB` | Fire **Shadow-Bolt** (shatters shatterable lamps for 4 s, costs 8 exposure) |
| `RMB` (hold) | Grab & slide shadow-casting blocks, or hold an aimable lamp |
| `Mouse Wheel` | Rotate held block (15° steps) or rotate held aimable lamp |
| `Space` | **Shadow-Dash** (requires a dark landing zone, costs 18 exposure) |
| `E` or `RMB` | Toggle nearby switch lever |
| `R` | Restart current room |
| `P` / `ESC` | Open/close pause bar; step back through menus |
| `M` | Toggle audio mute |

### Debug & Developer Controls

| Input | Action |
| --- | --- |
| `F2` | Toggle debug overlay (light cones, shadow quads, CPU hit state) |
| `F2` then `U` | Toggle **Unlock All Rooms** (works from Title, Chapters, or Play) |
| `G` | Toggle God Mode (invulnerability) |
| `N` | Skip to the next room (during play) |
| `F3` | Toggle shadow-sense proximity readability cue |
| `F4` | Toggle drowned-basin backdrop fog & wall-edge fade |
| `F5` | Hot-reload current room JSON and GLSL shaders from disk |

---

## Technical Highlights

- **Real-Time Planar 2D Shadow Volumes:** Per-lamp shadow quads are projected from every wall, gate, and rotatable block onto a `1024×1024` world-XZ lightmap FBO (`src/lightbender/render/lightmap.py`).
- **Custom OpenGL 3.3 Core Pipeline:** Geometry pass with normal/depth/ID edge detection, procedural chamfered prisms (`src/lightbender/engine/mesh.py`), player shadow-cloak shader, thresholded bloom, and ACES filmic tonemapping (`shaders/`).
- **Procedural Audio Engine:** Deterministic NumPy synthesis (`tools/gen_audio.py`) mixed in real time via a thread-safe stereo `miniaudio` callback (`src/lightbender/engine/audio.py`) with per-room dark-ambient music beds, room ambience, ambient ducking, and a continuous exposure-coupled low-pass filter.
- **Data-Driven Levels & Automated Validator:** Rooms are defined in JSON (`levels/`) and verified by unit tests and level validators (`tools/validate_level.py`).

---

## Verification & Self-Tests

```powershell
# Full 120-frame headless/live renderer smoke test
python main.py --selftest

# Audio asset determinism + mixer checks
python tools/gen_audio.py --selftest
$env:PYTHONPATH="src"
python -m lightbender.engine.audio --selftest

# Unit test suite
python -m unittest discover -s tests -v
```

---

## License & Rights

Copyright © 2026 Yousuf Islam. **All Rights Reserved — Academic & Evaluation License.**
Instructors, graders, and reviewers are permitted to clone, inspect, and run this repository for evaluation and non-commercial review. All rights to the game design, code, levels, audio, and assets remain reserved by the author. See [`LICENSE`](LICENSE) for full terms.
