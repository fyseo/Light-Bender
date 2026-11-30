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

`ESC` closes the window.

## Controls (locked design v1)

| Input | Action |
| --- | --- |
| `WASD` | Move (screen-relative; camera yaw is fixed) |
| Mouse | Aim (floor reticle) |
| `LMB` | Shadow-bolt — shatters a lamp for 4 s, costs 8 exposure |
| `RMB` (hold) | Grab / slide a block (snaps to 1 u grid) |
| Wheel (while holding) | Rotate a block in 15° steps |
| `Space` | Shadow-dash — needs a dark landing zone, costs 18 exposure |
| `F2` | Debug overlay (light cones, shadow quads, CPU hit test) |
| `F5` | Hot-reload (shaders now; current level JSON once D4 lands) |
| `R` | Replay the room-entry camera settle |
| `N` / `G` | Skip room / god mode (demo safety) |

## Status

**Gate 2 — D2 shadow / light.** Planar 2D shadow volumes are rendered per lamp into a 1024² world-XZ lightmap; the floor and blocks sample it, so cast shadows are literal black and unlit space is black. The same polygons drive the CPU `is_lit()` test, which feeds the exposure meter: standing in a lit pool drains you, shadow restores you. `F2` shows the cone rays and shadow quads.

```powershell
python main.py --selftest   # 120 frames; prints scene/edge/lightmap stats and ms/frame
```

Per-module self-tests:

```powershell
$env:PYTHONPATH="src"
python -m lightbender.render.shadow_volume   # SHADOW_TEST_OK
python -m lightbender.render.lightmap        # LIGHTMAP_TEST_OK
python -m lightbender.game.exposure          # EXPOSURE_TEST_OK
python -m lightbender.render.debug_draw      # DEBUGBUILD_TEST_OK
```

## Documentation

- `PLAN.md` — locked design, dependency graph, gates, and the eight department checklists. **Update it in the same commit as any structural change.**
- `RULES.md` — coding, file-ownership and AI-handoff rules. Read before touching anything.

### Graphics theory (D0, Day 7)

*To be written.* Will cover: planar 2D shadow volumes, lightmap-as-gameplay-truth, chamfered procedural prisms, depth/normal/ID edge detection, fake volumetrics, thresholded bloom and ACES tonemapping.
