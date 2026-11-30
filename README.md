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
| `F5` | Hot-reload current level JSON |
| `N` / `G` | Skip room / god mode (demo safety) |

## Status

**Gate 0 — scaffold.** The window opens and clears to obsidian. Everything else is a stub with its owner and acceptance test recorded in `PLAN.md`.

## Documentation

- `PLAN.md` — locked design, dependency graph, gates, and the eight department checklists. **Update it in the same commit as any structural change.**
- `RULES.md` — coding, file-ownership and AI-handoff rules. Read before touching anything.

### Graphics theory (D0, Day 7)

*To be written.* Will cover: planar 2D shadow volumes, lightmap-as-gameplay-truth, chamfered procedural prisms, depth/normal/ID edge detection, fake volumetrics, thresholded bloom and ACES tonemapping.
