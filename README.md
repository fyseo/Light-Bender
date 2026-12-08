# Light-Bender — The Last Lighthouse

> *You are the last shadow of a drowned lighthouse. The beam is lethal, the dark is your body, and every room is a shadow you have to carve before you can walk through it.*

A real-time light-and-shadow puzzle-action game for a Computer Graphics lab final project. Built in Python with PyOpenGL 3.3 core + GLFW, PyGLM and numpy. No external art assets: every mesh, texture and sound is generated in code.

## Run

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python main.py
```

`ESC` opens the pause bar in play and backs out of menus. The bar is icon-only
(X, restart, gear, leave, power) with hover labels; the gear opens a centered
Settings panel (master volume, mute, display mode, resolution, refresh, VSync).
QUIT asks for confirmation.

## Controls (locked design v1)

| Input | Action |
| --- | --- |
| `WASD` | Move (screen-relative; camera yaw is fixed) |
| Mouse | Aim (floor reticle) |
| `LMB` | Shadow-bolt — shatters a lamp for 4 s, costs 8 exposure |
| `RMB` (hold) | Grab / slide a block (snaps to 1 u grid) |
| Wheel (while holding) | Rotate a block in 15° steps |
| `Space` | Shadow-dash — needs a dark landing zone, costs 18 exposure |
| `P` | Pause / resume (`Enter` resumes; `ESC` closes overlays) |
| `ESC` | Open/close the pause bar; back out of settings, the chapter card, or chapters menu |
| `Enter` / click | Start from the clean title; confirm the chapter card |
| Pause bar | Icon-only with hover labels: resume, restart, settings, leave, quit |
| Settings | `Up`/`Down` row, `Left`/`Right` adjust, `Enter`/`Space` toggle, `ESC` close |
| `F2` | Debug overlay (light cones, shadow quads, CPU hit test) |
| `F3` | Toggle shadow-sense readability cue (diagnostic) |
| `F4` | Toggle drowned-basin backdrop fog & wall-edge blend (diagnostic) |
| `F5` | Reload the current room and shaders |
| `R` | Restart the current room (restores block, lamps, cooldowns; exposure 60) |
| `N` | Skip to the next room (debug; play mode only) |
| `G` | Toggle invulnerability / god mode (debug) |
| `M` | Toggle audio mute (persists between rooms) |

## Status

**Gate 4 in progress — Rooms 1–2 active in sequence.** `config.ROOM_SEQUENCE`
currently runs Rooms 1–2 (`Awakening` -> `The Seam`). Rooms 3–4 exist as
validated JSON outside the active sequence while the level-design grammar and
atmosphere pass settle; Room 5 exists as an unvalidated draft JSON. Audio, HUD
and lore in this build are provisional first-pass placeholders, not final design.
Room 1, “Awakening,” is playable from spawn to exit. Slide the block to extend its shadow across the lethal beam; the direct route bleaches out before the exit. All five verbs are wired: move, aim, bolt, grab/slide, and dash (15° wheel rotation is a grab modifier). Planar 2D shadow volumes are rendered per lamp into a 1024² world-XZ lightmap; the same polygons drive the CPU `is_lit()` test and exposure meter. `F2` shows the cone rays and shadow quads.

The UI is a clean black title, a camera crane-down chapter reveal, an icon-only top pause bar with hover labels, a centered Settings panel, and a Chapters menu. `ESC` is menu navigation (pause/back), never a direct quit. Display and audio settings persist to the platform config directory (`%APPDATA%\Light-Bender\settings.json` on Windows), not the repo. First launch opens in borderless fullscreen; `LIGHTBENDER_WINDOWED=1` forces a window for captures and QA.

```powershell
python main.py --selftest   # 120 frames; prints scene/edge/lightmap stats and ms/frame
```

Per-module self-tests (no graphics window needed):

```powershell
$env:PYTHONPATH="src"
python -m lightbender.game.collision
python -m lightbender.game.entities
python -m lightbender.game.level
python -m lightbender.game.state
python -m lightbender.game.verbs
python -m lightbender.game.exposure
```

## Documentation

- `PLAN.md` — locked design, dependency graph, gates, and the eight department checklists. **Update it in the same commit as any structural change.**
- `RULES.md` — coding, file-ownership and AI-handoff rules. Read before touching anything.
- `docs/D3_INTERFACE.md` — frozen Gate 3 gameplay contracts and ownership boundary.
- `docs/LEVEL_FORMAT.md` — JSON room schema and the Room 1 solve.

### Graphics theory (D0, Day 7)

*To be written.* Will cover: planar 2D shadow volumes, lightmap-as-gameplay-truth, chamfered procedural prisms, depth/normal/ID edge detection, fake volumetrics, thresholded bloom and ACES tonemapping.
