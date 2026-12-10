# PLAN.md — Light-Bender

> **Living document.** Any structural change must be recorded here **in the same commit** as the code. See `RULES.md`.
> **Manager:** this session (synchronous between stages), not a concurrent agent.
> **Repo:** `C:\Users\ysmsb\Desktop\College\Semester 7\ComputerGraphics_ECE4701\Project`
> **Last updated:** 2026-12-10 (exit is a dark threshold, not a cyan beacon)

---

## 1. Locked design (immutable header)

| Area | Decision |
| --- | --- |
| Genre | Case C hybrid, **65% puzzle / 35% action**, structured as *puzzle setup → action payoff* |
| Camera | Fixed yaw 45°, pitch 52°, FOV 38°, distance 18u, spring follow k=7, 0.7s room-entry settle |
| Architecture | Low walls 0.8–1.2u in play space; tall towers as backdrop only; 1u grid |
| Shadow tech | **Planar 2D shadow volumes** → per-lamp lightmap; the same quads drive the CPU damage test |
| Lights | Static / sweeping / shatterable, max 6, spotlights only. **No guards** — `Hazard` protocol reserved |
| Verbs | Move (WASD) · Aim (mouse) · Bolt (LMB) · Grab+slide (RMB) · Rotate (wheel) · Dash (Space) |
| Exposure | 100 max, −30/s lit, −8/s penumbra, +30/s shadow after 0.6s, bleachout → respawn at 60 |
| Rooms | 1 Awakening · 2 The Seam · 3 The Dial · 4 The Sweep · 5 The Gate |
| Look | Chamfered prisms, zero external textures, baked base AO, depth+normal+ID edges, bloom >1.0 capped at 0.2, ACES |
| Audio | Procedural WAV via numpy, non-blocking miniaudio playback |
| Text | 5×7 bitmap font generated in code (no FreeType, no font assets) |
| Setting | The Last Lighthouse |
| Target | 60 fps @ 1600×900, dedicated laptop GPU |

### Room and world visual progression

- The rooms form a single drowned-lighthouse journey, not disconnected square
  arenas. Their bounds may differ in width and depth, and their wall silhouette
  may change shape, but each room is a self-contained tile of the same world.
- The playable tile is bounded only by geometry and `bounds`; the surrounding
  void is a drowned abyss. The current clear/foreground treatment is a
  placeholder: later art work will add a low-contrast deep-slate basin, distant
  drowned lighthouse fragments, suspended mist, and restrained cool rim light.
- The void must never imply a playable floor or safe shadow. It stays below and
  outside the floor truth, with no gameplay collision or `is_lit()` sampling.
- `bounds` is the gameplay truth. Floor meshes may extend 1u beyond a room only
  for visual continuity and must remain aligned to the room centre.
- Room 2 teaches that a block in the beam is a place you can walk; Room 3 teaches rotate and bolt;
  Room 4 teaches dash against a moving beam; Room 5 combines all verbs in a final
  shadow-doorway sequence.

**One-sentence pitch:** *You are the last shadow of a drowned lighthouse. The beam is lethal, the dark is your body, and every room is a shadow you have to carve before you can walk through it.*

**Room arc — one verb unlocked per room:**

| Room | Teaches | Core beat |
| --- | --- | --- |
| 1 Awakening | Light hurts / shadow heals; first shadow-extension puzzle | One static lamp and one movable block; extend its shadow to cross the lethal beam |
| 2 The Seam | Cover | Slide one block into the doorway beam and walk the shadow seam it cuts |
| 3 The Dial | Rotate + bolt | Swing a prism's shadow wedge; bolt a lamp to open a window |
| 4 The Sweep | Dash | Sweeping spotlight; dash between shadow islands |
| 5 The Gate | Everything | Carve a shadow doorway, walk out at 3% exposure |

**Three money shots to protect:** (1) Room 1 shadow wedge swings open like a gate, hold camera still 0.6s in silence. (2) Room 4 bolt shatters three chained lamps, dash the lit span as they snap back on. (3) Room 5 walk through the shadow doorway, core flares white, cut to black on the ping.

---

## 2. Dependency graph

```
D0 Manager ── owns PLAN.md / RULES.md / contracts.py / gates / merges
   │
   ├─> D1 Engine ──> D2 Shadow ──> D3 Gameplay ──> [GATE 3 : CONTRACT FREEZE]
   │                                                        │
   │                                 ┌──────────────────────┼──────────────────────┐
   │                                 ▼                      ▼                      ▼
   │                            D4 Levels             D6 UI/Story            D7 QA (after Gate 4)
   │
   └─> D5 Audio ── independent, may start Day 1 (no dependency on the spine)
```

**Rule:** parallelise *content*, never *foundations*. D1 → D2 → D3 is strictly sequential. Fan-out only after Gate 3.

---

## 3. Gates (manager runs these, in order)

| Gate | When | Acceptance |
| --- | --- | --- |
| 0 | Scaffold | `python main.py` opens 1600×900 core-profile window; ESC quits; `origin` points at the private repo and `main` is pushed |
| 1 | End Day 1 | Camera fixed 3/4 moves with spring follow; chamfered cubes render with edge outlines. **PASSED 2026-11-30** — selftest `scene_mean=0.2594 edge_coverage=1.23% 3.88ms/frame`, captured frame matches palette |
| 2 | End Day 2 | Visible pure-black shadows; standing in light starts exposure drain; F2 overlay works. **PASSED 2026-11-30** — lightmap `lit=6.9% black=93.1%`, CPU/GPU agreement `99.9%`, exposure 88.6→77.3 in 0.5 s while lit, F2 overlay verified in capture |
| 3 | End Day 3 | **PASSED 2026-11-30** — Room 1 start→exit with all five verbs; D3 interface frozen. `SELFTEST_OK ... ms_per_frame=4.02`; direct route bleaches, solved route wins with 100 exposure; live grab/slide reaches `(-7,-7)` and exits at 84.5; F2 is gameplay-state-neutral; respawn resets blocks/lamps/cooldowns |
| 4 | End Day 5 | Five rooms playable end-to-end; audio + text + HUD merged; no soft-locks |
| 5 | End Day 6 | 60 fps @ 1600×900; debug overlays hidden by default; polish pass done |
| 6 | Day 7 | README graphics theory + live demo script + backup recording; full rehearsal |

If a gate fails, **revert that department's last commit**. Do not debug forward into the next stage.

---

## 4. File ownership matrix

| Department | Owns | Forbidden (manager-only or other dept) |
| --- | --- | --- |
| D0 Manager | `PLAN.md`, `RULES.md`, `README.md`, `AGENTS.md`, `.gitignore`, `requirements.txt`, `main.py`, `src/lightbender/{app,config,contracts}.py` | everything else |
| D1 Engine | `src/lightbender/engine/**` except `audio.py`,`text.py`; `src/lightbender/core/**`; `shaders/core/**` | `config.py`, `contracts.py`, `render/**`, `world/**` |
| D2 Shadow | `src/lightbender/render/{lightmap,shadow_volume}.py`, `shaders/lightmap.*` | `engine/**`, `world/**`, `contracts.py` |
| D3 Gameplay | `src/lightbender/world/**`, `src/lightbender/game/{game_manager,states}.py`, `src/lightbender/tuning.py` | `render/**`, `engine/**`, `contracts.py` |
| D4 Levels | `levels/*.json`, `tools/validate_level.py`, `docs/LEVEL_FORMAT.md` | all `src/**` |
| D5 Audio | `tools/gen_audio.py`, `assets/audio/**`, `src/lightbender/engine/audio.py` | all other `src/**` |
| D6 UI/Story | `src/lightbender/game/hud.py`, `engine/text.py`, `assets/font/**`, `content/lore.md` | `world/**`, `render/**`, `config.py` |
| D7 QA | `tools/debug_overlay.py`, `docs/DEMO.md`, `tests/**`, `captures/` | all `src/**` |

Shared files (`app.py`, `config.py`, `contracts.py`, `main.py`) are **manager-only**. Departments request changes; they do not edit them.

**Gate-level integration note (2026-11-30):** for Gate 2 the manager performed the wiring of D2 into `src/lightbender/render/renderer.py`, `src/lightbender/app.py`, `shaders/core/geometry.frag` and `shaders/core/composite.frag`, and owns `docs/D2_INTERFACE.md`. D2 owns only `shadow_volume.py`, `lightmap.py` and `shaders/lightmap/**`. D7 owns `debug_draw.py` and `shaders/debug/**`.

---

## 5. Departments

### D0 — Manager / Integration
**Objective:** hold the design, own the gates, freeze contracts, merge, cut scope, write the viva material.
**Depends on:** nothing. **Hands off to:** every department.

- [x] Repo scaffolded at the locked path; `git init -b main`; private `origin` added and `main` pushed
      → accepts: `git status` clean, `git remote -v` shows only `origin`, and `origin/main` matches local `main`
- [x] Virtualenv created and dependencies installed
      → accepts: `python -c "import glfw, OpenGL, glm, numpy, miniaudio; print('ok')"` prints `ok`
- [x] `PLAN.md` and `RULES.md` written with all eight departments
      → accepts: every checkbox in this file has an `→ accepts:` line
- [x] `contracts.py` written with `LightSource`, `Hazard`, `Renderable`, `Audio`, `Text`
      → accepts: `python -c "from lightbender.contracts import LightSource, Hazard"` succeeds
- [x] Gate 0 verified (black window + ESC)
      → accepts: `python main.py` runs with no traceback and the window closes on ESC
- [x] Gate 1 / 2 / 3 verified in order, reverting on failure
      → accepts: each gate's acceptance row in section 3 is checked off with the date
- [x] Contracts frozen at Gate 3
      → accepts: `docs/D3_INTERFACE.md` is frozen and included in the Gate 3 manager integration commit
      *2026-11-30 — entity, collision, verbs, state, and level interfaces reviewed; lamp shatter timing aligned to the implemented 4.0 s dark + 0.5 s flicker contract.*
- [x] D4 / D5 / D6 dispatched in parallel with explicit owned-file lists
      → accepts: each agent prompt contains its ownership row from section 4 verbatim
- [ ] Gate 4 / 5 verified after fan-out merges
      → accepts: full 5-room run completed twice without a crash or soft-lock
- [ ] `README.md` graphics theory section written (2D shadow volumes, lightmap truth, edge pass, bloom, ACES)
      → accepts: a TA unfamiliar with the project can explain the pipeline from the README alone
- [ ] `docs/DEMO.md` live script finalised: what to press, which room shows which technique, what to say
      → accepts: 60–90s backup recording exists in `captures/` and plays back cleanly
- [ ] Final commit + clean tree
      → accepts: `git status` clean, HEAD commit is a `D0:` commit

### D1 — Engine / Render core
**Objective:** everything that draws a pixel and advances a frame, except the lightmap and gameplay.
**Depends on:** D0 contracts. **Hands off to:** D2, D3.

- [x] GLFW window, GL 3.3 core profile, forward-compat, `KHR_debug` callback
      → accepts: `GL_VERSION` starts with `3.3`; no GL errors printed during a 60s idle run
      *2026-11-30 — `OpenGL: 3.3.0 - Build 32.0.101.7088`; debug callback held alive at module scope to avoid a GC segfault.*
- [x] Fixed-timestep loop (`dt = 1/60`, max 4 catch-up steps) and FPS counter
      → accepts: counter holds 60 after 5 minutes; no spiral of death after alt-tab
      *2026-11-30 — `core/loop.py`; accumulator clamped, title shows fps.*
      *2026-12-10 — the fps readout left the window title at the user's request; the window keeps `WINDOW_TITLE` verbatim and the F2 overlay is the only fps display.*
- [x] `Shader` class: file load, compile/link logs, uniform cache, hot-reload key
      → accepts: a deliberately broken shader prints the GLSL line number instead of a black screen
      *2026-11-30 — F5 reloads all five programs via `Renderer.reload_shaders`.*
- [x] `Mesh` class: VAO/VBO/EBO built from numpy `float32`, contiguous only
      → accepts: an assertion rejects any `float64` or non-contiguous array at construction
      *2026-11-30 — `MESH_TEST_OK`; float64 and strided ndarrays both raise `ValueError`.*
- [x] `make_chamfered_box(w,h,d,bevel)` with hard per-face normals
      → accepts: 1×1×1 box produces 6 faces + 12 chamfer faces; each face has a distinct normal
      *2026-11-30 — 96 verts / 132 indices = 6 quads + 12 chamfer quads + 8 corner tris.*
- [x] `extrude_polygon_2d(pts, height)` for L-walls and prism blocks
      → accepts: an L-shaped footprint produces a closed top, bottom and correctly wound sides
      *2026-11-30 — ear-clipping cap; concave L footprint → n−2 = 4 triangles, all indices in range.*
- [x] Pre-baked vertex AO attribute (`0.65 → 1.0` over 0.35u at bases)
      → accepts: wall bases visibly darker than tops with no light sources enabled
      *2026-11-30 — applied in chamfered box and extrusion vertex writers.*
- [x] Fixed camera: yaw 45°, pitch 52°, FOV 38°, distance 18u; view + projection matrices
      → accepts: a 1u cube at origin occupies the same screen area after every restart
      *2026-11-30 — fully deterministic from constants; no per-run state.*
- [x] 0.7s room-entry settle (wider/higher → gameplay framing)
      → accepts: room change shows a smooth ease, and input is accepted during the settle
      *2026-11-30 — `Camera.begin_settle`; R replays it in the harness.*
- [x] HDR FBO (`RGBA16F`) + normal/ID buffer + `D24`, resize-safe
      → accepts: `glCheckFramebufferStatus == GL_FRAMEBUFFER_COMPLETE` after 1280×720 → 1600×900
      *2026-11-30 — `SceneTarget` raises on incomplete; verified at 1600×900 and 320×180.*
- [x] Edge pass: depth + normal + ID with `fwidth`, no colour-only Sobel
      → accepts: cube silhouette is a crisp 1–2px dark line with no halo on flat faces
      *2026-11-30 — `edge_coverage=1.23%`, visible outlines on the cyan/violet forms.*
- [x] Quarter-res bloom: threshold >1.0, soft knee 0.8, two Gaussian passes, add capped 0.2
      → accepts: an emissive cyan core glows; a pure-black shadow pixel stays exactly black
      *2026-11-30 — half-res targets (= quarter area); amber lamps bloom, void stays black.*
- [x] ACES tonemap + cool tint mix 0.35 + vignette to default framebuffer
      → accepts: palette values in section 1 match sampled screenshot pixels within tolerance
      *2026-11-30 — composited frame captured and eyeballed against the locked palette.*
- [ ] Spring follow (k=7), velocity lead ≤2u, cursor look-ahead 0.8u
      → accepts: after a teleport the camera converges within 0.5s; no jitter at rest
      *Spring + lead done and used. **Cursor look-ahead deferred to D3**, because it needs the mouse→ground ray that D3 owns; `CAMERA_LOOK_AHEAD` is already reserved in `config.py`.*
- [ ] Instanced static geometry (`glDrawElementsInstanced`)
      → accepts: 200 walls render in ≤3 draw calls; fps does not drop below 60
      *Deferred deliberately: Gate 1 renders in 3.88 ms/frame unbatched at 1600×900. Instancing lands after D4 produces real level geometry, so the batching key matches the final data. Not a Gate 1 requirement.*

### D2 — Shadow / Light (core tech)
**Objective:** the standout feature. Planar 2D shadow volumes whose polygons are both the picture and the damage rule.
**Depends on:** D1 mesh/FBO/shader, D0 `LightSource`. **Hands off to:** D3, D4.

- [x] Silhouette edge extraction from a footprint polygon relative to lamp XZ
      → accepts: F2 overlay marks exactly the 2 silhouette edges of a square from any angle
      *2026-11-30 — `silhouette_edges`; diagonal lamp → 2, axis-aligned → 1 (correct).*
- [x] Extrude each silhouette edge away from the lamp to room bounds
      → accepts: the resulting quad lies strictly behind the block relative to the lamp
      *2026-11-30 — `shadow_quads`; 500-point test vs segment occlusion, 0 mismatches.*
- [x] Per-lamp light FBO: cone disc minus shadow quads; hard edges, no PCF
      → accepts: lit pixel = lamp colour, shadowed pixel = 0, zero acne at any angle
      *2026-11-30 — `lightmap.py`; `LIGHTMAP_TEST_OK shadow=0.000 lit=1.000`.*
- [x] Composite all lamp maps into one room lightmap by world-XZ UV
      → accepts: overlapping lamps add and clamp; no region gets darker from a second lamp
      *2026-11-30 — additive `GL_ONE,GL_ONE` accumulate per lamp.*
- [x] CPU `is_lit(point)` using **the same quads** as the render pass
      → accepts: 100 random points agree with a lightmap sample within 1/255
      *2026-11-30 — 40×40 grid, **99.9%** agreement (boundary texels only).*
- [x] Floor shader samples the lightmap; outside the map returns literal black
      → accepts: stepping into a black pixel starts exposure drain on the next frame
      *2026-11-30 — `geometry.frag` samples world-XZ; harness log drops exposure while lit.*
- [x] Dirty-flag rebuild on block/lamp change; numpy-vectorised ray tests
      → accepts: dragging a block updates its shadow in the same frame with <2ms CPU time
      *2026-11-30 — `Renderer.set_light_environment()` rebuilds on change, not per frame. CPU path is pure Python (fine for one player query); the numpy fast path is deferred to when many points are queried.*
- [x] F2 debug overlay: lamp cones, shadow quads, CPU hit result, lamp count
      → accepts: toggling F2 never changes gameplay state
      *2026-11-30 — `debug_draw.py`; `DEBUGBUILD_TEST_OK segments=23 pixels=688`; overlay toggles a flag only.*
- [ ] `LightSource` consumed as a component; max 6 lamps, 8 movable casters (blocks) enforced with a clear error. Walls are static occluders and do not count against the 8.
      → accepts: adding a 7th lamp raises `RuntimeError("MAX_LAMPS exceeded")`
      *Divergence, documented: D2 uses `shadow_volume.Cone` (the 2D floor projection). `contracts.LightSource` stays the 3D carry type; D3/D4 project it to a `Cone`. The max-6/max-8 guard is **not** implemented yet — assigned to D3.*
- [ ] Sweeping lamp support (continuous cone rotation)
      → accepts: a full 360° sweep shows no popping or frame skipping
      *Not started. `set_light_environment` already accepts moving cones, so this is a D3/D4 animation task, not a D2 rewrite.*
- [ ] Shatterable lamp: cone radius collapses over 0.15s, relights after 4.0s + 0.5s flicker
      → accepts: F2 shows the lightmap cone shrinking smoothly and returning on schedule
      *Not started. Needs D3's bolt; the lightmap rebuild path supports it.*
- [ ] Shadow-preview ghost for a held block
      → accepts: the translucent wedge matches the final committed shadow exactly
      *Not started; Gate 3 (needs grab).*
- [ ] Penumbra band (0.15u violet rim) rendered but **not** used for damage
      → accepts: damage uses the binary quad test only; rim is purely cosmetic
      *Shader hook `uPenumbra` exists and is pinned to 0; the visual band is deferred to polish. Damage is binary as required.*

### D3 — Gameplay / Logic
**Objective:** the five verbs, collision, exposure, state machine.
**Depends on:** D2 `is_lit`, D0 contracts. **Hands off to:** D4, D6.

- [x] `Entity → Player / Block / Lamp / Bolt` records with stable IDs and update methods
      → accepts: every world object has a stable `id` and obeys its update contract
      *2026-11-30 — common `Entity` base; a separate `DynamicEntity` layer was unnecessary for this slice.*
- [x] Circle-vs-OBB sliding collision
      → accepts: diagonal wall contact slides without snagging; 200 deterministic fuzz cases end penetration-free
      *2026-11-30 — oriented boxes also cover rotated blocks; `COLLISION_TEST_OK slide=5.40 penetrations=0`.*
- [x] Camera-relative WASD with accel 40 / decel 55 / speed 5.4
      → accepts: camera basis drives normalized movement; `VERBS_TEST_OK` includes slide/motion checks
- [x] Mouse ray → `y=0` plane with visible floor reticle
      → accepts: three real-camera round trips <1e-3; HUD reticle tracks the cursor
- [x] Grab (RMB, 1.6u), slide on 1u grid, release snap
      → accepts: legal placement excludes walls, blocks and player; full Room 1 grab/slide solved to `(-7,-7)`
- [x] Rotate 15° per wheel notch
      → accepts: 24 wheel notches return to the original orientation; colliding rotation rejected
      *Instant rotation shipped; the 0.1s tween remains polish, not a Gate 3 blocker.*
- [x] Shadow-bolt: 22u/s, costs 8 exposure, 12°/9u lamp snap
      → accepts: snap, cooldown, affordability, and shatter all covered by `VERBS_TEST_OK`; projectile is rendered
- [x] Lamp shatter timer delegated to D2; bolt has 0.6s life and generous +0.15u hitbox
      → accepts: bolt hit test shatters the lamp; range returns after dark + flicker interval
- [x] Shadow-dash: 4.5u / 0.18s, 1.2s cooldown, 18 exposure, requires dark landing
      → accepts: lit landing fizzles with no cost; dark dash moves 4.50u; cooldown blocks reuse
- [x] Exposure meter: −30/s full light, −8/s penumbra, +30/s shadow after 0.6s
      → accepts: full → zero takes ~3.33s in a beam; recovery from zero takes ~3.92s
      *The higher drain is the adopted playtest correction documented in §6b.*
- [x] Bleachout at 0: 1.5s freeze, respawn at room start with 60
      → accepts: respawn rebuilds the room, clearing block placement, lamp timers, held state, bolts and cooldowns
- [x] State machine: `TITLE / PLAYING / PAUSED / DEAD / VICTORY`
      → accepts: `STATE_TEST_OK transitions=7 rejected=5`; input gated outside PLAYING
- [ ] `Hazard.lethal_at()` consulted alongside `is_lit` (future-guard seam)
      → accepts: adding a dummy `Hazard` that always returns True kills the player in shadow
      *Deferred: Gate 3 has only lamp hazards; the protocol seam is reserved for Phase 2.*
- [ ] Tuning values live in `tuning.py`, not scattered in code
      → accepts: changing `MOVE_SPEED` there changes movement with no other edits
      *Deferred: the existing shared `config.py` remains the single source for the vertical slice.*

### D4 — Level content ("design")
**Objective:** data-driven rooms that can be tuned without touching code.
**Depends on:** D3 entity schema, D2 light schema. **Hands off to:** D0 manager.

- [x] JSON level schema: `bounds`, `spawn`, `exit`, `walls[]`, `blocks[]`, `lamps[]`, `name`, `hint`
      → accepts: `docs/LEVEL_FORMAT.md` documents every field with the validated Room 1 example
- [x] Level loader reports missing fields, out-of-bounds placement, overlapping walls
      → accepts: six corrupt fixtures produce precise errors; `LEVEL_TEST_OK errors=6`
- [ ] `F5` hot-reload of the current room from disk
      → accepts: editing a lamp position in JSON and pressing F5 applies it without restarting
      *F5 currently reloads shaders only; room hot-reload is not a Gate 3 requirement.*
- [x] Room 1 Awakening: one static lamp, one block, shadow extension is the solution
      → accepts: direct run bleaches; moved block leaves 76.8% of cone lit and permits the shadowed exit
- [ ] Room 2 The Seam: one block; the shadow seam is the only way through the doorway
      → accepts: two independent playtesters solve it without hints
- [ ] Room 3 The Dial: prism rotation + one shatterable lamp
      → accepts: bolt timing window is at least 3s wide
- [ ] Room 4 The Sweep: sweeping spotlight + three shadow islands + dash
      → accepts: money shot #2 is reproducible three times in a row
      *Validator PASS 2026-12-02 at sweep t=0/3s (2 dashes, 0 lit path cells); live money-shot rehearsal still pending. Promoted to `ROOM_SEQUENCE`.*
- [ ] Room 5 The Gate: all verbs, shadow doorway finale
      → accepts: money shot #3 lands and the ending card appears
      *Draft only, outside `ROOM_SEQUENCE`. The 2026-12-02 agent route was rejected: the first slide is clamped, Block 1 is outside grab range, and the claimed dash starts inside the gate wall.*
- [ ] "The Lockworks" standalone test level: signal/gate + aimable lamp mechanics
      → accepts: `tools/validate_level.py levels/lockworks.json` → PASS; no-action/dash/bypass routes all fail; intended solution replays at exposure 100 and 60; pickable from Levels Menu
      *Phase 0 design locked 2026-12-10 in `docs/DESIGN_JOURNAL.md` §13. New mechanics: signals (plate/switch/sensor/timer), gates (conditional casters), aimable lamps. Not a main-sequence room — a validation bed.*
      *Gemini V8 rebuild merged 2026-12-10: level JSON restored, validator PASS, switch/plate/timer/gate and closed-gate collision verified headlessly. Still open: `switch_thunk`/`plate_click`/`gate_*` WAVs (D5), the 60/100 replay and no-action/dash bypass runs, and a live playtest.*
- [ ] Solvability sanity check per room (a dark path exists from spawn to exit)
      → accepts: a grid flood-fill over dark tiles finds a path in every room
      *QA note (2026-12-01): room entry creates a fresh `ExposureMeter()` at 100; bleachout respawn is 60. Test routes from both values, including walk, dash, bolt/shatter, and dark waits long enough to trigger regen. Every current lamp is bolt-shatterable; validate practical bypasses, not only direct routes or JSON syntax.*
- [ ] Difficulty pass: exposure drain/regen tuned against all five rooms
      → accepts: full run completes in 10–15 min with 2–4 bleachouts for a first-timer
- [ ] `N` skip-room and `G` god mode usable from any room
      → accepts: both work during the room-entry settle and after bleachout
- [x] Explicit room play order and exit→next-room transition
      → accepts: `config.ROOM_SEQUENCE` drives load order; reaching a dark exit loads the next room and rebuilds world, lightmap and meshes; the last room ends in `VICTORY`. Verified 2026-12-01 (`ROOM_SEQ_TEST_OK transitions=1 skip_exit_race=1 terminal=VICTORY replay_hud=ok`).

### D5 — Audio
**Objective:** huge perceived polish, zero downloaded assets.
**Depends on:** nothing (start Day 1). **Hands off to:** D0 manager.

- [ ] Cue list frozen: `bolt`, `shatter`, `dash`, `land`, `hurt`, `bleach`, `grab`, `rotate`, `relight`, `exit`
      → accepts: `docs` or module docstring lists all cues and their intended feel
- [ ] `tools/gen_audio.py` synthesises each cue with numpy into WAV
      → accepts: running the script regenerates byte-identical files (fixed seed)
- [ ] Generated WAVs committed under `assets/audio/` (tiny, <500KB total)
      → accepts: a fresh clone can play audio without running any generator
- [ ] `engine/audio.py`: `play(cue, vol)` via miniaudio, non-blocking, no main-thread stall
      → accepts: 20 simultaneous plays add <2ms to a frame
- [ ] Volume ducking on bleachout and on room transition
      → accepts: ambient drops by ~6dB for 1s after bleachout
- [ ] Minimal ambient pad + slow music loop, generated rather than downloaded
      → accepts: loop has no click at the seam (crossfade or integer-period buffer)
- [ ] `M` mutes everything; mute state survives room changes
      → accepts: no sound after M, including on the next room
- [ ] Every audio call is guarded so missing files degrade to silence
      → accepts: deleting one WAV produces a warning, not a crash

### D6 — UI / Story / Text
**Objective:** make the rules readable and the world feel intentional.
**Depends on:** D0 contracts (`Text`), D3 HUD state. **Hands off to:** D7.

- [x] 5×7 bitmap font generated as a numpy array → texture atlas in code
      → accepts: glyphs A–Z, 0–9 and `.:!?-/` render without a font file; `TEXT_TEST_OK atlas=40x42 glyphs=43`
- [x] `engine/text.py` `draw(s, x, y, size, color)` with screen-space quads
      → accepts: text stays pixel-aligned at 1280×720 and 1600×900; hidden GL smoke passes at OpenGL 3.3
- [ ] Diegetic exposure ring around the player (3-part cyan core = bolt ammo)
      → accepts: ring shrinks as exposure drops; no numeric health bar needed
- [ ] Room name cards on entry ("THE SEAM") fading after 2s
      → accepts: cards never cover the exit or a lamp
- [ ] Title card + ending card + brief lore (3 lines, lighthouse framing)
      → accepts: `content/lore.md` contains the exact strings used in game
- [ ] Pause / restart prompts
      → accepts: prompts are visible within one frame of pausing
- [ ] Shadow-preview ghost label or icon so its meaning is obvious
      → accepts: a first-time player understands the ghost without explanation
- [ ] Minimum text size enforced; no text over the amber light palette
      → accepts: all HUD text passes a screenshot legibility check at 900p

### D7 — QA / Demo
**Objective:** stop the demo dying in front of the class.
**Depends on:** Gate 4 content. **Hands off to:** all `src/**`.

- [ ] F2 debug overlay: FPS, entity count, lamp count, shadow quads, CPU hit test
      → accepts: overlay stays under 1ms and can be toggled mid-room
- [ ] Cheat keys verified: `N` skip, `G` god mode, `F5` reload, `M` mute
      → accepts: all four work from `PLAYING` and after `VICTORY`
- [ ] Profile at 1600×900; resolution fallback if frame time exceeds 16.6ms
      → accepts: 60fps sustained for 5 minutes with 6 lamps active
- [ ] Soft-lock audit: every room can still be completed after a bleachout
      → accepts: no combination of block positions traps the player permanently
- [ ] Backward-compat check: no `glReadPixels` anywhere in `src/`
      → accepts: `grep -r glReadPixels src/` returns nothing
- [ ] `docs/DEMO.md` live script: exact keystrokes per room, timing, talking points
      → accepts: a person who has never played can run the demo from the script alone
- [ ] Backup 60–90s recording saved to `captures/`
      → accepts: the video shows money shots #1 and #2 back-to-back
- [ ] Crash checklist: what to do if GL init fails, window is black, or fps drops
      → accepts: checklist is in `docs/DEMO.md` and was actually tested once

---

## 6. Cut ladder (manager invokes only, top to bottom)

1. Bolt chain-reaction → single lamp only
2. Shimmer + fake bloom → emissive billboards only
3. Music → SFX only
4. Merge Room 5 into Room 4 → 4 rooms
5. Rotation → slide-only blocks
6. Last resort: shadow-dash → 2u teleport

**Never cut:** the shadow-preview ghost, the exposure HUD, or the F2 debug overlay.

---

## 6b. Tuning backlog (from first playtest, 2026-11-30)

Owner: manager, resolved during Gate 3/4 once real rooms exist. **Do not change
`config.py` for these without re-running the exposure and level self-tests.**

- **Light exposure is too forgiving.** At 22/s (4.55 s to bleachout) a 9 u cone
  crossed at 5.4 u/s cost ~33 and refilled in ~1.7 s of shadow, and **no
  crossing in a 24 u room could ever be lethal** — the player can walk through
  any light. Player feedback: "he would just be able to walk across any light."
  **Adopted 2026-11-30:** `EXPOSURE_DRAIN_FULL = 30.0` (3.33 s). A 24 u
  fully-lit crossing now costs 133 and kills at ~18 u, so Room 1's beam is
  mandatory. Regen/penumbra unchanged pending Room 2.
  Still to test in Room 2: escalating drain after ~1.0 s of continuous exposure
  (30 → 40/s) so sprint-through stays viable but lingering is fatal.
- **Lamps do not read as light sources.** Increase orb size (0.34 → ~0.55 u),
  push emissive well above the 1.0 bloom threshold, and add an additive
  billboard halo so a lamp is visible across the room. D6/D2 polish, not
  Gate 3 blocking.
- **Gate 3 recheck:** `EXPOSURE_TEST_OK bleedout_s=3.33 refill_s=3.92`;
  the unsolved spawn→exit run bleaches out at 0 exposure, while the solved
  route remains dark and reaches the exit at 100. Move speed, dash and bolt
  costs stay unchanged. Playtest whether the spawn-on-beam opening reads as
  intentional, and revisit lamp glow as a D6/D2 polish item.

---

## 6c. Post-Gate-3 playtest / bug backlog (2026-12-01)

These are follow-ups from the user's review after Gate 3. Keep them visible before expanding room content.

- [x] **Wall light occlusion — gameplay correctness.** Ordinary room walls currently appear not to block a lamp's light from reaching the player; the user reports being exposed and killed while standing behind a wall. Make walls participate in the planar shadow/lightmap path and in the matching CPU `is_lit()` exposure query. Keep rendered shadows and gameplay exposure in agreement.
  - **Accepts:** with a lamp and player separated by a normal wall, the intervening wall visibly shadows the player and prevents that lamp from draining exposure; moving clear of the wall restores exposure drain. Verify edges and multiple lamps for leaks, and preserve the existing block-caster behavior.
  - *2026-12-01 - `room_casters()` and `World.casters()` now prepend every wall footprint (CCW, axis-aligned) before block footprints, so the lightmap, `is_lit()`, and exposure read the same casters. Walls are static occluders; only blocks count against `MAX_CASTERS` (8). Room 1 still solves dark (`solved_lit=0.0%`), the direct route still bleaches. New level-test samples: behind a wall -> unlit, clear beside it -> lit.*
- [x] **Dark-scene readability — presentation / playability.** The user reports that geometry such as walls becomes impossible to see in shadow. Preserve the intended dangerous darkness, but provide enough visual information to identify walls and navigate. Do not assume textures alone solve this: completely black lighting may hide textured surfaces too. Evaluate a restrained ambient floor, silhouette/edge cues, or another non-gameplay-light cue.
  - **Accepts:** in the darkest intended gameplay view, players can distinguish walls and nearby obstacles without mistaking the cue for safe illumination; review a screenshot and a short navigation playtest. Keep visual treatment separate from `is_lit()`/exposure truth unless explicitly designed otherwise.
  - *2026-12-01 - "Shadow sense": `geometry.frag` adds a cool, player-proximity lift to non-floor geometry only, masked by `1 - lampLum`, so lit surfaces and the lightmap truth are untouched and floor shadow stays black. Tunables live in `config.py`; `F3` toggles it (diagnostic). Before/after captures: `captures/dark-before-*.png`, `captures/dark-after-v2-*.png`. Treated as a readability cue, not a safe zone. **Deliberate exception to B.17's pure-black shadow rule:** only non-floor geometry receives the lift; floor shadow pixels still tonemap to zero.*
- [x] **Bolt collision — gameplay correctness.** User reports that shadow-bolts/shots appear to pass through objects. Code review of `game/verbs.py::update_bolts()` found the current hit test checks lamp proximity only; no wall/block collision test is present. Add collision against solid room geometry so bolts cannot pass through walls or blocks, while retaining lamp-hit/shatter behavior.
  - **Accepts:** fire at a lamp with a wall or block between: the bolt is stopped/removed at the first solid obstruction and does not hit the lamp; with a clear path, it reaches and shatters the lamp. Include high-speed/small-step cases to rule out tunneling.
  - *2026-12-01 - `collision.segment_box_hit()` sweeps the bolt segment through oriented boxes; `update_bolts()` resolves the nearest hit among walls, live blocks, and padded lamp circles (solids win exact ties) and removes the bolt at contact. `_snap_lamp()` now also requires line of sight. The 0.6 u muzzle is clamped to the first solid contact so a thin wall in front of the player cannot be skipped, and the swept window is capped at the bolt's remaining lifetime. Verbs test covers wall/block obstruction, a muzzle-adjacent wall, a clear shot, a fast diagonal wall hit, an expiring moving bolt, and snap occlusion.*

---

## 6d. Visual identity brief (2026-12-01)

This is the persistent record for visual/design decisions, including work that
is **not implemented yet**. Update it when a choice is made; do not leave design
intent only in chat. The reference image the user shared is mood only (licensed
stock) — nothing is copied, and all geometry stays procedural per B.14.

### Locked direction

- **One-level-first polish lock (2026-12-08):** Focus on **one room (`room01.json`)**
  until every core detail feels right—the player silhouette & cloak feel, fog &
  map-edge blending, controls (bolt, dash, grab), and basic UI—before designing
  or tuning further levels.
- **Player (locked 2026-12-10 — faceless phantom):** A modestly larger,
  grounded shadow phantom with a clearer forward cowl, no eyes or legs, and no
  separate mantle or decorative arc. Keep the body deep ink (`#05070B`), with
  a restrained ash-silver silhouette edge and the tight floor-hugging shadow
  aura attached beneath it. Preserve an irregular grounding core under the
  body at light boundaries; only the outer pool fringe fades into lit floor.
  No detached movement-wake circles, floating shards, or cyan glow. Damage
  should fray/erase the shadow from the hem upward, with only a tiny warm trace
  while the player is actually taking light
  damage—no broad orange fire, flicker, or embers. Base footprint <= 0.35 u;
  never casts a shadow (C.27).
- **Bolt (locked 2026-12-09):** A faceted dark void shard with a thin muted
  violet/ash rim and two short dark afterimages; remove the bright cyan core and
  trail glow. Preserve bolt speed, cost, targeting, collision, lamp shatter and
  impact behavior.
- **Palette roles:** obsidian/ash = player; violet = movable blocks; amber =
  lamps; slate = architecture; the exit is a void cut with a worn ash inlay
  (no cyan anywhere — cyan was dropped as a brand role on 2026-12-09). Enforce
  these roles in new content.
- **App icon (locked 2026-12-10 — "beam-cut grid"):** the icon is the thesis in
  three shapes: a warm amber lamp cone on an obsidian tile, a black lighthouse
  cut out of that cone, and the 45° floor grid surviving only where the light
  reaches it. One normalised spec in `src/lightbender/engine/icon.py` draws every
  surface (window icon at runtime, PNG exports, multi-size `.ico`), so the mark
  cannot drift between the taskbar and the store art. No quiet/near-black
  variant: on a dark Windows 11 taskbar a near-black mark disappears, so the
  amber cone carries the silhouette and the tower is the dark notch inside it.
  `tools/make_icon.py` writes `build/icon/*.png` + `build/icon/lightbender.ico`
  for an exe or store capsule; nothing is loaded from disk at runtime (B.14).
- **Shadow-sense:** cosmetic proximity lift on non-floor geometry only; never
  feeds `is_lit()`. Soft quadratic falloff, radius tuned in the 5.0–5.5 u range,
  low strength. `F3` toggles it.
  *2026-12-01: quadratic falloff shipped; 5.0 u chosen after comparing 5.0/5.5
  captures (`captures/sense-r5.*`). 5.5 remains a one-line fallback if 5.0 feels
  too dark in playtest.*
- **Exposure ring:** A thin screen-space exposure arc around the cursor, shown
  below 88% exposure or during a dash fizzle. It displays the remaining shared
  exposure meter and stays separate from shadow-sense; it must never imply
  "safe". The body remains visible across light boundaries; the floor pool
  retains a subtle attached core beneath it while its outer fringe fades away.
- **Blocks:** chamfered violet prisms with a top-face orientation mark so 15°
  rotation reads; held/valid-placement feedback. The shadow-preview ghost is
  still required and is on the "never cut" list.
- **Bolt:** dark void shard with restrained edge contrast; gameplay remains
  unchanged.
- **Exit:** the threshold — a circular cut in the floor with a pure-dark
  interior, the floor grid stopping at its edge, and a worn ash inlay that only
  catches light. No beacon and no cyan: the inlay lifts as an unlit player
  closes in and flares once on entry. The trigger is unchanged (the player must
  be unlit while standing on it).

### Open / not scheduled

- Final hood proportions and motion; live visual signoff for the new
  shadow-fray damage and dark void-shot.
- Lamp shatter collapse + flicker visuals (the gameplay timer already exists).
- **D6 first pass now in code:** room-entry name card at lower-right, fading over
  2s; the ending screen persists at sequence completion. Current copy is
  functional (`SEQUENCE COMPLETE`, `R TO RESTART FINAL ROOM`), not final lore.
  Remaining: title screen, final three-line lighthouse lore, card backing/ornament,
  and a legibility/obstruction check against all five room layouts.
- Ambient dust/mist particles.
- Second-pass palette/contrast work after Gate 4 rooms exist.
- **World backdrop — the drowned lighthouse:** deep-slate basin, distant drowned
  fragments, suspended mist layers, cool rim light. Backdrop only: never feeds
  `is_lit()`, exposure, collision, or the gameplay lightmap. Procedural geometry
  only. Not scheduled; build after the room layouts are locked.

### Decision log

- **2026-12-10:** user chose the **T1 "beam-cut grid"** icon: A's bright cone and
  black tower, with D's floor grid used only as texture *inside* the beam. The
  rejected blends (keyhole, halo, diamond-plinth, diamond-lantern, base ring) all
  either lost the lighthouse or vanished at 16 px; T1 keeps A's exact silhouette
  at 16 px and adds D's language only above ~48 px, where the grid survives
  downsampling. Bright only — the quiet pair stays an emblem idea, unscheduled.

- **2026-12-10:** user chose to move the exposure arc from the player to the
  cursor and to keep the body visible when crossing lit edges. Preserve
  light-boundary clipping only on the floor shadow pool; initialize player
  shader-light state during room load/restart so the intro cannot clip the
  character based on a default dark state.
- **2026-12-10:** user chose an attached grounding core beneath the player with
  only the outer floor-pool fringe fading into lit regions. Keep the core
  irregular and body-sized; do not restore detached/trailing circles or allow
  the entire pool to spill across the light boundary.
- **2026-12-10:** user rejected the detached movement-wake circles and crescent
  mantle on visual review. Remove both; keep only the player body and its
  attached floor shadow. Leave the void-shot and all gameplay behavior intact.
- **2026-12-09:** user chose a faceless phantom with an angular/arc-like
  obsidian mantle (not a fabric cape), a dark void-shard projectile, and
  shadow-fray damage with only a tiny warm trace. No eyes; preserve gameplay
  behavior and keep the player slightly larger while remaining grounded.
- **2026-12-01:** user approved the abstract hooded shadow-body direction;
  reference is mood only. Eyes: two faint cyan points (first option, tweak
  later). Exposure ring and shadow-sense stay separate. Sense falloff: softer
  quadratic. Radius under test at 5.0 and 5.5 u.
- **2026-12-01:** first pass implemented — shadow-body mesh + eye instances wired
  into `app.py`; sense radius set to 5.0 u. Silhouette refinement, chest core and
  cloak animation stay open above.
- **2026-12-01:** user review of the first pass — silhouette is acceptable for now;
  the **cyan eye colour is wrong**, it should be a **light grey** closer to the
  reference. Not changed yet; do it in the next visual pass. Silhouette detail is
  also deliberately deferred.
- **2026-12-01:** first room-sequence UI pass uses a lower-right room-number/name
  card with a 2s lifetime, keeping Room 1's lamp unobscured; sequence completion
  uses a centered `SEQUENCE COMPLETE` card and `R TO RESTART FINAL ROOM` prompt.
  Copy/layout are functional placeholders for the later D6 story/legibility pass.
- **2026-12-02:** **Backdrop implemented — cold slate.** Deep blue-grey basin,
  black water, amber rim highlights on distant drowned fragments. Procedural mist
  drift and water ripple. Rendered on a camera-relative far-plane quad behind
  room geometry; low walls (1.2 u) frame the view in every room.
  `shaders/core/backdrop.{vert,frag}`.
  Future chapter palette swaps (petrol teal, warm dusk, near-mono) noted but not
  scheduled.
- **2026-12-02:** Backdrop variant pass selected **suspended_layers** mist and
  **mirror_black** water, matching the design brief's layered atmosphere and
  black basin. The horizon tracks the camera relative to the world-Y=0 basin
  plane; the backdrop remains cosmetic only.

---

## 6e. Level design grammar (2026-12-02)

The design unit is the **operation**, not the shadow object. The persistent
record of the level-design thinking — why the old rooms felt thin, the operation
vocabulary, beat budgets, room briefs, the guard proposal, and the engine
constraints that shape puzzles — is `docs/DESIGN_JOURNAL.md`. Read it before
designing or reviewing a room.

Locked rules (mirrored here so they are not lost in a long document):

1. **Drop "one shadow shape per room".** Rooms are sequenced operations.
2. **Operations:** cover → join → aim → extinguish → cross → combine.
3. **Beat budget:** tutorial rooms 2–3 beats; later rooms 4–5 beats.
4. **After the tutorial, every room uses at least two operations.**
5. **Room cards name the operation** ("Join the shadows"), not the verb.
6. **A block in a beam is the core move.** Every puzzle is some arrangement of
   putting a caster between a lamp and the floor the player needs.
7. **Shadow a wide opening partially; keep the walking lane beside the caster,
   not behind it** (a caster in the gap fills the shadow it creates).
8. **Guards stay parked** until Gate 5; the simplest version is a slow patrol
   carrying a small cone, a shadow source rather than combat.

Room 2 candidate **"The Seam"** (broken wall + angled beam + block shadow) is
in progress under this grammar; see the journal for its probe evidence and open
questions. Room 5 redesign, audio, HUD and lore stay deferred until the grammar
is proven by the first rebuilt room.

---

## 7. Phase 2 stretch — guards (explicitly not built this week)

The seam already exists: `LightSource` is a component and `Hazard` is a protocol in `contracts.py`.

- [ ] `Drone` entity: patrol waypoints from JSON, speed 2u/s
- [ ] Attaches a `LightSource` (cone 40°, range 6u, amber)
- [ ] Implements `Hazard.lethal_at()` by delegating to `is_lit` on its own cone
- [ ] Alert state: pause 0.5s + brighten cone when player enters it
- [ ] One patrol route in Room 4 only
- [ ] Re-run Gate 4 and Gate 5 after merging

Do not start this before Gate 5 passes. It is a stretch, not a commitment.

---

## 8. Handoff note template (one per meaningful task boundary)

Write a handoff when a task is completed or paused before switching tools—not
after every prompt or file edit. Entries go in §9, oldest first. The handoff is
the shared cross-tool state; `DIARY.md` stays private and is not a substitute.

```markdown
### Handoff — <task> — <YYYY-MM-DD>
- Status: complete | paused
- Result: <goal → outcome>
- Files / git: <changed files, brief>; <committed <hash> | uncommitted | no changes>
- Notes: <decisions/constraints the next session must keep>
- Validation: `<command>` → <result>; or <not run — why>
- Next: <one concrete action>; blocked by <nothing | blocker>
- Tool/model: <only when the exact model is known; omit otherwise>
```

---

## 9. Handoff log

Entries are chronological, oldest first. Append new handoffs after the existing
entries.

### Handoff — D1/engine-core — 2026-11-30
- **Changed:** `src/lightbender/engine/{gl,shader,mesh,camera,fbo,window}.py`, `src/lightbender/core/{loop,input}.py`, `src/lightbender/render/renderer.py`, `src/lightbender/app.py`, `main.py`, `shaders/core/*.vert|frag`.
- **Acceptance:** `python main.py --selftest` → `SELFTEST_OK frames=90 scene_mean=0.2594 edge_coverage=1.23% ms_per_frame=3.88 size=1600x900`; mesh test `MESH_TEST_OK`; interactive `main.py` ran 4 s and was killed cleanly by the harness.
- **New assumptions for D2/D3:**
  - `Renderer.draw(instances, camera)` takes a flat `list[Instance]`; `Instance` carries `mesh, model, color, emissive, rim, id, mode`. D2 replaces the flat shading inside `geometry.frag` with the lightmap sample; **do not** restructure the pass order (geometry → edge → bloom threshold → blur H → blur V → composite).
  - `Renderer.reload_shaders()` is the F5 path; every new program must be added to that tuple.
  - `Camera.forward_xz()/right_xz()` are the screen-relative basis; `Camera.follow(desired, velocity, dt)` assumes a `y≈0.9` focus height.
  - Floor grid is a shader mode (`Instance.mode == 1`) on `make_floor(size)`, not a texture.
  - Mesh vertex layout is fixed at **10 floats**: `pos3 normal3 color3 ao1`. D2's shadow quads should use their own small shader rather than this layout.
- **Blocked on:** nothing.
- **Cut taken:** none. Two D1 checklist items deferred by intent (cursor look-ahead → D3; instancing → after D4) and recorded inline above.

### Handoff — D2/shadow-light — 2026-11-30
- **Changed:** `render/shadow_volume.py`, `render/lightmap.py`, `shaders/lightmap/{lightmap.vert,cone.frag,shadow.frag,accumulate.frag}`, `render/debug_draw.py`, `shaders/debug/{line.vert,line.frag}`, `game/exposure.py`. Manager integration in `render/renderer.py`, `app.py`, `shaders/core/{geometry,composite}.frag`, `docs/D2_INTERFACE.md`.
- **Built by subagents, verified by manager:** D2-MATH, D2-GPU, D3-EXPOSURE, D7-DEBUG. Each has a headless self-test; the manager re-ran all four plus the full harness.
- **Acceptance:** `SHADOW_TEST_OK mismatches=0`; `LIGHTMAP_TEST_OK shadow=0.000 lit=1.000 agree=99.9%`; `EXPOSURE_TEST_OK bleedout_s=4.55 refill_s=3.92`; `DEBUGBUILD_TEST_OK segments=23 pixels=688`; `SELFTEST_OK ... lit=6.9% black=93.1% ms_per_frame=5.04`; no `glReadPixels` in `src/`.
- **New assumptions for D3/D4:**
  - Lamps are `shadow_volume.Cone(pos, facing, cone_deg, range)` in world XZ. Project `contracts.LightSource` onto the floor to get one.
  - After moving a block or changing a lamp, call `renderer.set_light_environment(cones, casters)`; it rebuilds the 1024² lightmap. Do **not** call it every frame unless lamps actually move.
  - `Renderer.screen_warn` (0..1) drives a border-only red pulse; keep centre pixels untouched so the pure-black shadow contract holds.
  - `DebugLines` + `shadow_debug_lines(cones, casters, bounds)` is the F2 path; `clear()/add()/draw()/destroy()`.
  - Exposure is `game/exposure.py::ExposureMeter`; bleachout is drain-only, `reset()` clears it.
- **Blocked on:** nothing.
- **Cut taken:** none. Still pending in D2: max-lamp guard, sweeping lamps, shatterable lamps, shadow-preview ghost, penumbra band. All recorded inline above; none are Gate 2 requirements.

### Handoff — D3/Gate-3 playable slice — 2026-11-30
- **Changed:** `src/lightbender/game/{entities,collision,verbs,state,level,world}.py`, `src/lightbender/app.py`, input/camera/renderer/HUD wiring, `levels/room01.json`, `docs/{D3_INTERFACE,LEVEL_FORMAT}.md`, `config.py`, `README.md`, and this plan.
- **Built by subagents, verified/integrated by manager:** CORE (`entities.py`, `collision.py`), LEVEL (schema, validator, mandatory-shadow solution), VERBS (`verbs.py`); manager owns integration, app, reset, HUD, renderer, tests and docs. All delegations completed; no active subagents remain.
- **Acceptance:** all six game tests plus shadow/lightmap/debug tests pass; `main.py --selftest` → `SELFTEST_OK frames=120 scene_mean=0.2661 edge_coverage=1.26% lit=66.1% black=33.9% ms_per_frame=4.02 size=1600x900`; direct route died at 0 exposure before exit; solved route reached exit with 100; live simulated grab/slide reached `(-7,-7)` and exit at 84.5; app transitioned to VICTORY; restart reset block/lamp/cooldowns; F2 changed no gameplay state; `glReadPixels` absent from `src/`; Room 1 screenshot captured at `captures/gate3-room01.png`.
- **New assumptions:** block placement and rotation change the lightmap immediately; Room 1 begins on the beam; full room reconstruction is the reset path; F5 reloads shaders only.
- **Blocked on:** none for Gate 3.
- **Cut taken:** instant rotation (0.1s tween deferred); no Hazard runtime seam, level hot-reload, lamp glow polish, or room beyond Room 1 in this gate.

### Handoff — D0/cross-tool handoff protocol — 2026-12-01
- **Status:** complete
- **Result:** Added an automatic session-start/end protocol for OpenCode and Copilot CLI, tightened the handoff template, and documented the log's oldest-first ordering.
- **Files / git:** `AGENTS.md` (new), `PLAN.md`; committed with this entry.
- **Notes:** `AGENTS.md` is loaded by both tools (`copilot instruction list` confirms). It is guidance, not an enforceable session hook; a first-turn task is what triggers it. `DIARY.md` remains private and is not the shared handoff. Template changes apply forward; the D1–D3 entries were left as written.
- **Validation:** `copilot instruction list` → `AGENTS.md`; a fresh Copilot CLI task read `RULES.md`, `PLAN.md` §8–end, and ran `git status`/`git diff`; `git diff --check` clean. No code paths changed, so no game tests were run.
- **Next:** Verify a fresh session appends a handoff on “wrap up,” then start the §6c fixes (wall light occlusion, bolt collision, dark readability); blocked by nothing.

### Handoff - Post-Gate-3 §6c fixes - 2026-12-01
- **Status:** complete
- **Result:** Fixed all three §6c backlog items: walls now occlude lamp light in the rendered lightmap and in CPU `is_lit()`/exposure, bolts stop at walls and live blocks instead of passing through, and a `F3`-toggleable shadow-sense cue makes unlit walls readable without changing the gameplay light truth.
- **Files / git:** `src/lightbender/game/{level,world,collision,verbs}.py`, `src/lightbender/render/renderer.py`, `src/lightbender/app.py`, `src/lightbender/config.py`, `shaders/core/geometry.frag`, `RULES.md`, `PLAN.md`, `README.md`, `docs/{LEVEL_FORMAT,D3_INTERFACE}.md`; committed with this entry.
- **Notes:**
  - Walls are static floor casters in both `room_casters()` and `World.casters()`; only movable blocks count against `MAX_CASTERS` (8). `RULES.md` B.11/B.17 and `docs/LEVEL_FORMAT.md` now state this.
  - `collision.segment_box_hit()` is the shared swept test. `update_bolts()` picks the nearest wall/block/padded-lamp-circle hit, solids win ties, the 0.6 u muzzle is clamped to the first solid contact, and only remaining lifetime is swept. `_snap_lamp()` requires line of sight.
  - Shadow-sense adds a cool proximity lift to **non-floor** geometry only, masked by `1 - lampLum`; floor shadow stays black and `is_lit()`/exposure are untouched. It is a documented, deliberate exception to B.17, not a safe zone.
  - A read-only Copilot review caught the bolt-muzzle bypass; that and an expiring-bolt travel edge were fixed and covered by tests before commit.
- **Validation:** `LEVEL_TEST_OK errors=6 direct_died=1 solved_left=100.0 solved_lit=0.0% cone_left=43.8%`; `COLLISION_TEST_OK slide=5.40 penetrations=0`; `VERBS_TEST_OK aim=ok grab=ok rotate=24 bolt=ok dash=4.50`; `ENTITY_TEST_OK`; `EXPOSURE_TEST_OK`; `SHADOW_TEST_OK mismatches=0`; `LIGHTMAP_TEST_OK ... agree=99.9%`; `DEBUGBUILD_TEST_OK segments=23 pixels=688`; `main.py --selftest` → `SELFTEST_OK frames=120 ... lit=54.1% black=45.9% ms_per_frame=5.02`. Screenshots (gitignored): `captures/dark-before-*.png` vs `captures/dark-after-v2-*.png`.
- **Next:** Manual playtest of Room 1 darkness/navigation and wall-shadow edges, then start Gate 4 room content; blocked by nothing.

### Handoff - Shadow-body first pass + sense tuning - 2026-12-01
- **Status:** complete
- **Result:** Replaced the placeholder cyan pillar with a procedural hooded shadow-body, added two cyan eye instances that carry the cyan→hot exposure shift, softened the shadow-sense falloff to quadratic, and reduced the sense radius from 7.0 to 5.0 u after comparing 5.0/5.5 captures.
- **Files / git:** `src/lightbender/engine/mesh.py` (`make_shadow_body`, `SHADOW_BODY_EYE_OFFSETS`), `src/lightbender/app.py` (player + eye instances, transforms, danger tint), `src/lightbender/config.py` (`SHADOW_SENSE_RADIUS = 5.0`), `shaders/core/geometry.frag` (quadratic falloff), `PLAN.md` §6d + this entry; committed with this entry.
- **Notes:**
  - Mesh: 576 verts / 192 tris, base radius 0.296 u (inside the 0.35 u collision radius), facing 0 = +Z. Eye anchors: `((-0.065, 1.405, 0.075), (0.065, 1.405, 0.075))`.
  - The cloth stays `CLOTH`; only the eyes shift cyan→hot with exposure. The player still never casts a shadow.
  - Sense is cosmetic and separate from the future D6 exposure ring; `F3` toggles it. 5.5 u remains a one-line fallback.
  - First pass only: shoulder flare, hood proportions, chest core, cloak sway and dash trail remain open in §6d.
- **Validation:** `MESH_TEST_OK vertices=576 triangles=192 base_radius=0.296`; all other module self-tests pass; `main.py --selftest` → `SELFTEST_OK frames=120 scene_mean=0.2623 edge_coverage=1.30% lit=54.1% black=45.9% ms_per_frame=5.59`. Screenshots (gitignored): `captures/shadowbody-spawn.png`, `captures/shadowbody-behind-wall.png`, closeups, and `captures/sense-r5.0-*` / `sense-r5.5-*`.
- **Next:** Manual playtest of the new silhouette and 5.0 u sense radius; then Gate 4 room content; blocked by nothing.

### Handoff — D0 room-sequence foundation + entry/ending cards — 2026-12-01
- **Status:** complete
- **Result:** Preserved and reviewed the interrupted room-sequence changes; added safe room progression, one-transition-per-frame handling, HUD reset on room load, procedural 5×7 text, a 2s lower-right entry card, and a persistent sequence-complete screen.
- **Files / git:** `src/lightbender/app.py`, `src/lightbender/config.py`, `src/lightbender/render/renderer.py`, `src/lightbender/engine/text.py`, `README.md`, `PLAN.md`; committed with this entry.
- **Notes:** `ROOM_SEQUENCE` currently contains only `room01.json`; the transition test uses Room 1 twice to exercise next-room and terminal behavior. Rooms 2–5 remain D4 content work. The card copy/layout are functional placeholders; final title/lore and obstruction checks remain in D6. Eye colour and silhouette were deliberately left unchanged per user request.
- **Validation:** `TEXT_TEST_OK atlas=40x42 glyphs=43 vertices=24`; `TEXT_GL_SMOKE_OK hidden OpenGL 3.3 context init/draw/destroy`; `ROOM_SEQ_TEST_OK transitions=1 skip_exit_race=1 terminal=VICTORY replay_hud=ok`; all game/render module self-tests pass; `main.py --selftest` → `SELFTEST_OK frames=120 scene_mean=0.2623 edge_coverage=1.30% lit=54.1% black=45.9% ms_per_frame=4.94`; `compileall -q src/lightbender` and `git diff --check` clean. Captures (gitignored): `captures/room-entry-card.png`, `captures/ending-card.png`.
- **Next:** Begin Gate 4 level content with Room 2 and Room 3 (D4), then verify the name-card placement against each layout; blocked by nothing.

### Handoff — D4 Room 2/3 content design — 2026-12-01
- **Status:** paused
- **Result:** Delegated Room 2 and Room 3 JSON design in parallel and reviewed drafts against movement, light, exposure, bolt, and perimeter behavior. Room 2's current draft retains a 180° cone: the author’s sampled searches found no no-block walk/shatter routes at exposure 60/100, while moving the block to `(5,-5)` gives a fully dark route. A 75° trial kept no-dash checks but produced an over-approximated dash candidate; no legal dash bypass was confirmed, so 180° was retained and dash risk remains. Room 3's current six-wall funnel has an intended 2.817s bolt crossing, but a no-bolt route after refilling remains. A scratch design reached the exit in 3.6s after shatter versus bleach at 3.583s live, but the actual block drag bleached from both starts; that candidate was not written. Both authors stopped without commits.
- **Files / git:** `levels/room02.json` and `levels/room03.json` remain untracked agent drafts; no D4 files were staged or committed. This paused status is recorded in the manager-only `PLAN.md` handoff commit.
- **Notes:** `config.ROOM_SEQUENCE` still lists only `room01.json`; do not integrate these drafts until their current contents and unresolved puzzle criteria are addressed. Both author subagents are stopped. Normal room entry starts at exposure 100 (`ExposureMeter()`); bleachout respawn is 60. All lamps are shatterable. Bounds do not stop walking; physical perimeter walls must close. `tools/validate_level.py` is absent; validate with `load_room()` and route checks. `captures/room02-spawn.png` and `captures/room02-block-target.png` are gitignored captures of the current 180° Room 2 layout.
- **Validation:** Manager reloaded both current files: `LEVEL_OK The Seam walls=4 blocks=1 lamps=1`; `LEVEL_OK The Dial walls=6 blocks=1 lamps=1`; `JSON_WHITESPACE_OK files=2`. Room 2 manager path check: no-block `MIN_LIT_PATH ... lit=20.08u lit_s=3.72 simulated=BLEACH`; moved-block `(5,-5,0)` path `lit=0.00`, plus `DARK_PATH ... distance=20.30`. The author’s 60/100 real-meter searches found no sampled no-block walk/shatter path and the block solution worked, but the over-approximated 75° dash candidate remains unresolved; 180° retained. Room 3 manager path search confirms a no-bolt alternate at 100 (`MIN_LIT_PATH ... total=36.61 lit=3.79 simulated=left=100.0`); the last scratch bolt-required layout was not saved because dragging the block bleached from both starts. `git diff --check -- PLAN.md` → clean.
- **Next:** Next CLI should review the current untracked drafts. Resolve whether the 75° Room 2 dash candidate is a legal gameplay path; if not, retain 180° only with an explicit art-direction decision. Room 3 needs a saved, validated block-drag + bolt route, and the no-bolt bypass should be removed or explicitly accepted against D4's criterion. Only then add Room 2/3 to `ROOM_SEQUENCE`. Blocked by these design/validation decisions.

### Handoff — D4 Room 2/3 current-step continuation — 2026-12-01
- **Status:** paused
- **Result:** Continued the paused D4 Room 2/3 design step without leaving the level-content gate. Room 2 retains a 180° lamp and a single movable 0.8 u block; direct movement has no dark exit path, while moving the block to `(5,-5)` creates a grid dark route. Room 3 now starts unsolved with a 75°-eligible 4.5 u prism at `(-3,-5)`, a central vertical-wall gate, and a shatterable lamp. Live-lamp grid routing has no dark exit path; after lamp shattering, a dark route exists. Both JSON files load successfully and `ROOM_SEQUENCE` contains Room 1, Room 2, and Room 3.
- **Files / git:** `levels/room02.json` and `levels/room03.json` remain untracked; `src/lightbender/config.py` is modified with the Room 2/3 sequence. `PLAN.md` records this handoff. No commits were created.
- **Notes:** This is a route-mechanics checkpoint, not a completed Room 2/3 acceptance pass. The 75° Room 3 solution is represented by the unsolved block at `(-3,-5, angle 0)` and a candidate solved position at `(-5,-5, angle 75)` in the final validation script. No final bolt timing, no-bolt bypass, wall-funnel movement, exposure 60/100 live run, or two-playtester check has been completed. Room 3's wall layout was corrected after validation found perimeter overlap.
- **Validation:** `PYTHONPATH=src .venv/Scripts/python.exe -c "load_room(...)"` loaded both Room 2 and Room 3. `level.py` → `LEVEL_TEST_OK errors=6 direct_died=1 solved_left=100.0 solved_lit=0.0% cone_left=43.8%`. Grid checks: Room 2 no move `dark_path=False`; moved block `(5,-5)` `dark_path=True`; Room 3 initial live `dark_path=False`; initial shatter `dark_path=True`; Room 3 `(75° at -5,-5)` live `dark_path=False`, shatter `dark_path=True`; `git diff --check` clean.
- **Next:** Complete Room 3 with a real live bolt-flight and exposure crossing simulation, including a 60/100-exposure run and a documented timing window. Then run Room 2/3 player-route checks and add any accepted puzzle fixes before committing the D4 files and sequence.
- **Blocked by:** A live bolt/crossing acceptance run and final no-bolt/puzzle decision; not blocked by missing code or dependencies.

### Handoff — D4 full mechanic progression + world visual brief — 2026-12-01
- **Status:** paused
- **Result:** Added the repository-level world visual brief and full Room 1–5 progression. Room 2 is a longer lever/slide layout, Room 3 combines rotate and bolt, Room 4 introduces a moving spotlight and dash island route, and Room 5 combines blocks, both bolt/shatter and dash mechanics. Added non-square room support to the floor mesh and optional sweeping-lamp fields to the frozen level contract adaptation.
- **Files / git:** `PLAN.md`, `docs/LEVEL_FORMAT.md`, `src/lightbender/config.py`, `src/lightbender/app.py`, `src/lightbender/engine/mesh.py`, `src/lightbender/game/{level,entities,world}.py`, and untracked `levels/room02.json` through `levels/room05.json`. No commits were created.
- **Notes:**
  - Room dimensions now vary: Room 1 24×24, Room 2 32×32, Room 3 32×24, Room 4 36×28, Room 5 40×32.
  - The drowned-lighthouse void is documented as a future visual system: deep-slate basin, distant drowned fragments, suspended mist, and cool rim light. It remains outside gameplay truth.
  - Sweeping lamps use `sweep_deg`/`sweep_speed` JSON fields and dirty-signature cone direction rebuilds.
  - Wall overlap audit found and fixed the Room 3 overlap. All five room JSON files load and have closed perimeters in the loader audit.
  - The room puzzle acceptance remains incomplete: real 60/100 exposure routes, practical bolt line-of-sight, 3-second Room 3 timing, Room 4 dash timing, Room 5 soft-lock checks, and a 1-minute successful-player route per room still need live verification.
- **Validation:** `ROOMS_OK count=5 names=Awakening,The Seam,The Dial,The Sweep,The Gate`; compileall passes; `main.py --selftest` → `SELFTEST_OK frames=120 scene_mean=0.2623 edge_coverage=1.30% lit=54.1% black=45.9% ms_per_frame=5.08 size=1600x900`; level/exposure/collision/verbs/shadow/entity self-tests all pass; `git diff --check` clean.
- **Next:** Perform a live 60/100 exposure run and save a confirmed solution for each room, then test no-bolt/no-dash bypasses and commit only after every route passes. Blocked by live gameplay verification and final puzzle tuning.

### Handoff — D4 pre-commit playability audit — 2026-12-01
- **Status:** paused
- **Result:** Reviewed the full uncommitted Room 2–5 and sweep/floor work before the requested commit/push. Rendering smoke and module tests pass, but the new rooms do not meet the D4 playability/mechanic acceptance and were not committed or pushed.
- **Files / git:** Existing uncommitted changes retained across `PLAN.md`, `docs/LEVEL_FORMAT.md`, `src/lightbender/{app,config,engine/mesh,game/entities,game/level,game/world}.py`, and untracked `levels/room02.json`–`room05.json`. No files were staged; no commit/push.
- **Notes:**
  - Room 2 spawn `(-15,15)` overlaps its starting block at `(-14,14)` with player radius 0.35. The advertised `(5,-5)` block target does not create a collision-aware dark path in the current revised layout.
  - Room 3 has two movable blocks although the plan specifies one prism. At initial sweep angle, collision-aware routing found no live-lamp dark route; after removing the lamp, a 33.8u path exists, so rotation is not established as necessary and a bolt-at-spawn bypass remains plausible.
  - Room 4 has no collision-aware route to the exit at tested sweep times 0s and 3s; its current barriers/islands do not implement a verified dash crossing.
  - Room 5 has no collision-aware route with its lamps live; a 46.6u route appears only when both lamps are removed from the lighting model. Its final doorway mechanic is unverified.
  - The simulation used a 1u grid and current `World.is_lit_at()` plus player-radius collision checks; this is a useful failure signal, not a substitute for live playtesting. Room 2–5 do load; static wall-overlap checks pass.
  - Do not mark the D4 room or Gate 4 checkboxes complete based on the renderer smoke test.
- **Validation:** Room loader: all five names load. `LEVEL_TEST_OK`, `ENTITY_TEST_OK`, `EXPOSURE_TEST_OK`, `COLLISION_TEST_OK`, `VERBS_TEST_OK`, `SHADOW_TEST_OK`; `main.py --selftest` passes at 5.08 ms/frame on Room 1. Room 4 app selftest passes at 5.77 ms/frame. Collision-aware 1u route audit failed Room 2 (starting block collision and no path at `(5,-5)`), Room 3 live, Room 4 at 0s/3s, and Room 5 live; Room 3 all-lamps-off and Room 5 all-lamps-off routes exist. `git diff --check` clean.
- **Next:** Redesign and verify each room's actual movement, exposure, bolt, and dash solution (including bypass tests and spawn-clearance) before the D4 content commit. Blocked by level puzzle failures; requested commit/push intentionally withheld.

### Handoff — D0/Gate-4 implementation signoff — 2026-12-01
- Status: paused
- Result: Stopped the D4, D5, and D7 follow-ups at the user's request; integrated the current audio, HUD/story, input, and QA work. Gate 4 is **not passed** because Room 3's revised validator was not rerun, Room 4 timing is unverified, Room 5 has no validated solution, and no full live run occurred.
- Files / git: Uncommitted and unstaged work remains across `PLAN.md`, `README.md`, `main.py`, `docs/LEVEL_FORMAT.md`, `docs/DEMO.md`, `levels/room02.json`–`room05.json`, `src/lightbender/{app,config,engine/audio,engine/mesh,game/{entities,hud,level,world}}.py`, `assets/audio/*.wav`, `content/lore.md`, `tests/test_demo_qa.py`, `tools/{debug_overlay,gen_audio,validate_level}.py`. No commit or push.
- Notes:
  - All launched subagents are idle/stopped. D4's last report: Room 2's earlier `(-5, 5)` route passed at exposures 100 and 60, and its tested walk/dash and spawn-shot bypasses failed, but the latest validator edits were not rerun. Room 3's earlier rotate-then-bolt route showed a 4-second dark window but had a possible dash bypass; its changed validator was not rerun. Room 4 timing remains unverified; Room 5 remains blocked.
  - D0 wired global `P`/`Enter`, `R`, `N`, `G`, `F5`, and `M`; audio cues, mute, ambient ducking, and shutdown; and D6's HUD frame into the app. `Audio.start_ambient()` starts both generated ambient and music loops. These runtime paths have only render/headless checks, not interactive play verification.
  - `docs/DEMO.md` includes an inconsistency: its setup says Enter begins the game, while the app starts gameplay immediately and Enter only dismisses the title card (or resumes pause). Correct this before rehearsal.
  - No live 1-minute-per-room playtest, five-minute profile, two independent playtests, or backup recording was performed. A second interactive app launch was blocked by the computer-use safety policy; no alternate launch path was used.
  - Do not mark the Gate 4 checklist accepted, commit, or push until room routes and a full five-room run are verified.
- Validation: `python main.py --selftest` → `SELFTEST_OK frames=360 ... ms_per_frame=4.91 size=1600x900`; `python -m unittest discover -s tests -v` → 9 passed; `python -m lightbender.engine.audio --selftest` → 20 voices, 0.187 ms, duck ratio 0.501, mute silent; `python tools/gen_audio.py --selftest` → 10 cues, 2 loops, 465,808 bytes, ambient/music seam checks passed; `python -m lightbender.game.hud` → `HUD_TEST_OK`; `compileall` passed. No final interactive route validation.
- Next: Resume with the D4 route validator and Room 3–5 fixes, then resolve the demo-card wording and perform live five-room verification; blocked by unverified room mechanics and interactive playtesting.

### Handoff — Gate 4 salvage: freeze provisional systems, promote Rooms 1–3 — 2026-12-02
- **Status:** paused
- **Result:** Recovered the interrupted Gate 4 work and made the build runnable again. Rooms 2–3 pass the current D4 validator and are promoted; Rooms 4–5 are committed as drafts but removed from `ROOM_SEQUENCE` so the game cannot soft-lock. Audio, HUD and lore are frozen as provisional first-pass placeholders with no design acceptance.
- **Files / git:** `config.py` sequence now Rooms 1–3; the QA test checks the active sequence plus draft files; README status corrected. Commits: `d0071a7` D4 rooms 2–3 + validator/sweep, `231c921` D4 draft rooms 4–5, `560f496` D5 provisional audio, `2c45455` D6 provisional HUD/lore, `be69a14` D0 app/main/README wiring, `94e241a` D7 demo/QA. Safety snapshot `refs/salvage/gate4` = `3c6af2d`. No push.
- **Notes:**
  - **Audio/HUD/lore are provisional only.** Do not iterate on them or treat them as approved. Real audio work is gated on at least 10 design questions answered by the user; HUD/lore need a separate design discussion.
  - **No Copilot API subagents.** Use the configured NVIDIA NIM / Groq providers, routed per task; the manager validates all claims (user instruction 2026-12-02).
  - Rooms 4–5 remain drafts outside the sequence. Room 4's 60.7u dash route bleaches at sweep t=0/3s; Room 5 has no validated combined route (both-lamps-off route 8.81s vs a 4s window).
  - Room 3's validator PASS is route-specific: there is no live-lamp dark route from the firing spot and the dash candidate dies after three dashes, but the 4s window is not the binding constraint (the post-shot route is dark past relight).
  - Room 2's hint says "across the chamber" while the validated solve nudges the block `(-5,4)` → `(-5,5)`; revisit copy/layout in the level pass.
- **Validation:** `tools/validate_level.py levels/room02.json levels/room03.json` → both PASS; full validator → Rooms 4–5 FAIL (expected); `python -m unittest discover -s tests -v` → 9 passed; `main.py --selftest` → `SELFTEST_OK frames=120 scene_mean=0.2626 edge_coverage=1.32% lit=54.1% black=45.9% ms_per_frame=9.25 size=1600x900`; `git diff --check` clean.
- **Next:** Room 4 sweep/dash redesign, then Room 5 finale, then the live five-room acceptance. Audio and HUD wait for their design passes.

### Handoff — D4 Room 4 promotion + Room 5 rejection — 2026-12-02
- **Status:** paused
- **Result:** Fixed the validator’s free-dash routing bug, used it to validate Room 4, slowed the sweep to a readable speed, and promoted Room 4 into `ROOM_SEQUENCE`. Room 5 was **not** accepted: the NIM agent’s claimed route fails the real engine at its first slide and cannot grab its second prism.
- **Files / git:** `tools/validate_level.py` (Dijkstra route search with a 40-point dash penalty), `levels/room04.json` (`sweep_speed` 0.62 → 0.20), `src/lightbender/config.py` (sequence 1–4), `tests/test_demo_qa.py`, `README.md`, `docs/DEMO.md`, `PLAN.md`; committed with this entry. No push.
- **Notes:**
  - The old BFS treated every 4.5u dash as free and returned 13-dash wall highways. The new search prefers walking, then the fewest useful dashes; `_replay_path` remains the exposure truth.
  - Room 4 now passes at sweep t=0.0s and t=3.0s: 43.8u, 2 dashes, 7.43s, 0 lit path cells, replay at exposure 60 ends at 100 (fully dark regen). A six-phase probe (0/1.5/3/4.5/6/7.5s) also passes at 0.20 rad/s; 0.22 starts failing at 7.5s.
  - Room 4’s live money-shot rehearsal and the two-playtester Room 2/3 checks remain open; the D4 checkboxes are intentionally still unchecked.
  - **Room 5 agent route rejected.** Evidence: at player `(-14,-7.5)` aiming `(-14,-4)`, the slide clamps to the block’s current cell; Block 1 is 3.81u from `(11,2)` and 2.0u from `(9.5,0.5)` against a 1.6u grab range; the claimed dash at `(13,14)` starts inside the gate wall and `try_dash` returns False. `levels/room05.json` is still the agent’s unverified draft and is outside the sequence.
  - Room 5’s validator check is still a hardcoded failure, not a route test. Do not treat a Room 5 PASS as possible until that check is replaced with a real combined-route replay.
  - The Room 4 NIM agent stopped without touching the repo; its scratch candidates are in `%TEMP%\opencode`.
- **Validation:** `tools/validate_level.py levels/room04.json` → `PASS room04.json`; Rooms 2–3 still PASS; Room 5 still FAIL (expected, draft); six-phase Room 4 probe → 6/6 at 0.20 rad/s; `python -m unittest discover -s tests -v` → 9 passed; `main.py --selftest` → `SELFTEST_OK`; `git diff --check` clean.
- **Next:** Rebuild Room 5 as a two-stage finale (validated Room 3-style shadow doorway, then a dash exit), replace the hardcoded Room 5 validator check with a real route replay, then run the five-room live pass. Blocked by Room 5 design/route validation.

### Handoff - design record: grammar + world/character direction - 2026-12-02
- **Status:** complete
- **Result:** Wrote the missing design-thinking record so it survives outside chat: the operation grammar and beat budget, why the first four rooms felt thin, room briefs including the in-progress "The Seam", the drowned-lighthouse backdrop, the character-feel notes, the parked guard, and the engine constraints that shape puzzles.
- **Files / git:** `docs/DESIGN_JOURNAL.md` (new), `PLAN.md` (§6d backdrop bullet, new §6e grammar summary, this entry); committed with this entry.
- **Notes:**
  - `PLAN.md` §6d remains the locked visual spec; the new journal holds reasoning and rejected alternatives. §6e points at it and mirrors the eight locked rules.
  - The journal records open questions explicitly: chapter/room count, guard rules, audio (needs 10+ user answers), HUD/lore, lamp-sniping policy, and whether "The Seam" is Room 2 or Room 3.
  - No code or level JSON changed in this commit. The Seam candidate is probe-verified only and is **not** validator-passed yet.
- **Validation:** documentation-only change; `git diff --check` clean; no game tests run.
- **Next:** Finish "The Seam" against `tools/validate_level.py` (real grab from a dark stand cell, dark route >5s, exposure replays at 100/60), then rewrite the Room 2 validator branch as a per-beat check.

### Handoff - D4 Room 2 rebuilt as "The Seam" - 2026-12-02
- **Status:** complete
- **Result:** Replaced Room 2 "The Lever" (one-cell nudge) with "The Seam": a broken wall with a 4u doorway, a lamp firing straight through it, and a 3x1 plank that shadows the doorway's west half so the player can walk a dark seam through it. Added an armored-lamp level flag so a lamp that must stay alive cannot be bolt-sniped, and rewrote the hardcoded Room 2 validator branch as a real beat check.
- **Files / git:** `levels/room02.json`, `tools/validate_level.py`, `src/lightbender/game/{entities,level,world,verbs}.py`, `docs/{LEVEL_FORMAT,DEMO,DESIGN_JOURNAL}.md`, `PLAN.md`; committed with this entry.
- **Notes:**
  - Geometry: bounds 30x24, spawn `(12,-9)`, exit `(-8,9)`, lamp `(0,-9)` aiming north (30 deg, range 22, `shatterable:false`), plank 3x1 start `(-4,-4)`, stand `(-3,-3)`, seat `(-2,-2)`.
  - Three earlier shapes failed and are recorded in `docs/DESIGN_JOURNAL.md`: an angled beam (lit crossing <1.5u, dash bypass), a 2u gap (wall-shadow wedge still dashable), and a plank centred in the doorway (fills the gap it must open). The passing rule: shadow a wide opening partially, walk beside the caster.
  - `shatterable` defaults to `true`; only Room 2 sets `false`. `update_bolts` skips armored lamps, so bolts pass through them. Room 3's shatterable lamp is unchanged.
  - The Room 2 validator now finds a dark, clear, reachable stand cell within grab range that can seat the block at `(-2,-2)`, then checks placement, a >5s route, and replays at exposure 100/60. The old `(-5,5)` assumption is gone.
  - Not live-playtested. The main feel risk is the 37u / 6.9s walk; shorten the spawn-to-plank leg first if it reads as a chore.
- **Validation:** `tools/validate_level.py levels/room02.json levels/room03.json levels/room04.json` -> all PASS (Room 2: no-move/dash route none, no bolt bypass, seam 37.0u 6.85s, replays 100/60 true with 0 lit cells); `python -m unittest discover -s tests -v` -> 9 passed; `main.py --selftest` -> `SELFTEST_OK frames=120 ... ms_per_frame=5.28`; `compileall -q src/lightbender` clean; `git diff --check` clean.
- **Next:** Live-playtest The Seam for feel and walk length, then settle the guard question (Topic 3); blocked by nothing.

### Handoff - D2 backdrop depth fix - 2026-12-02
- **Status:** complete
- **Result:** Fixed the cold-slate backdrop covering the whole game. The fullscreen backdrop quad wrote NDC depth 0.5 while being drawn first with depth writes enabled, so it occluded every room fragment behind that depth; the player saw only the backdrop image. The quad now sits at the far plane and the pass disables depth test/write, so geometry always draws over it.
- **Files / git:** `shaders/core/backdrop.vert`, `src/lightbender/render/renderer.py`, `PLAN.md`; committed with this entry.
- **Notes:** The backdrop is now a background layer, not a skybox competing with room depth. It is drawn first with `GL_DEPTH_TEST` off and `glDepthMask(false)`, then both are restored before room geometry. `edge_coverage` is the regression signal: it fell to `0.00%` when the bug shipped and returns to `1.22-1.32%` with the fix. Room 1 content and spawn were left untouched in this commit.
- **Validation:** `main.py --selftest` -> `SELFTEST_OK frames=120 scene_mean=0.2714 edge_coverage=1.32%`; `tools/validate_level.py levels/room01.json levels/room02.json` -> both PASS; `python -m unittest discover -s tests -v` -> 9 passed; `git diff --check` clean.
- **Next:** Same as before: live-playtest The Seam, then the guard question; blocked by nothing.
### Handoff - Backdrop variant generation & depth fix - 2026-12-02
- **Status:** complete (depth fix) / in progress (variant generation via subagent)
- **Result:**
  1. Fixed backdrop occluding room geometry: fullscreen quad was drawn first with depth test/write on at NDC z=0.5, so it covered everything. Fix: quad at far plane (z=1.0), backdrop pass disables depth test/write, then restores for room geometry. `edge_coverage` recovered from 0.00% → 1.32%.
  2. ROOM_SEQUENCE trimmed to rooms 1-2 only (Awakening → The Seam).
  3. Subagent launched to generate 48 backdrop variants (4 mist × 4 water × 3 cameras) for visual review.
- **Files / git:** `shaders/core/backdrop.vert`, `src/lightbender/render/renderer.py`, `PLAN.md` committed in `36c7767`; `tools/backdrop_variants.py` created (not committed, subagent will finalize).
- **Notes:**
  - Current live backdrop: cold slate (deep blue-grey stone, black water, amber rim), subtle 2-layer mist drift, gentle water ripple, horizon follows camera.
  - Variant matrix for review:
    - Mist: ground_hug, suspended_layers, reactive_thin, volumetric_shafts
    - Water: mirror_black, living_surface, deep_opaque, petrol_sheen
    - Cameras: Room 1 spawn (-6,-6), Room 1 exit (10,10), Room 2 doorway (0,0)
  - Horizon should follow camera (world Y=0 = water plane), not fixed screen-space.
  - Mist should feel like it wraps the basin, not a flat overlay.
  - Water read at gameplay distance: mirror-black with amber rim catches is the baseline; living surface as alternative.
  - All changes are cosmetic only — never affect `is_lit()`, exposure, or gameplay.
- **Validation:** `main.py --selftest` → `SELFTEST_OK frames=120 scene_mean=0.2714 edge_coverage=1.32%`; `tools/validate_level.py levels/room01.json levels/room02.json` → both PASS; `python -m unittest discover -s tests -v` → 9 passed; `git diff --check` clean.
- **Next:** Review variant screenshots in `captures/` when subagent completes; pick mist/water combo; wire final shader into renderer with depth-aware pass; then live-playtest The Seam and settle guard question (Topic 3).
- **Blocked by:** variant screenshots (subagent running).

### Handoff — Backdrop variants generated — 2026-12-02
- Status: paused
- Result: Fixed the local variant-capture tool's matrix upload and mist shader issues; generated all 48 requested combinations and camera views. Selected the design-brief default (`suspended_layers` + `mirror_black`) when the user was unavailable, then wired a camera-relative far-plane backdrop with a world-Y=0 basin horizon.
- Files / git: `src/lightbender/render/renderer.py`, `shaders/core/backdrop.{vert,frag}`, `docs/DESIGN_JOURNAL.md`, `PLAN.md`, and `tools/backdrop_variants.py`; captures/contact sheets are gitignored. Existing unrelated local edits retained; no commit.
- Notes: Variant sheets are backdrop-only mockups, not Room 1/2 composites. The render pass keeps depth test/write disabled only for the backdrop, then restores both before room geometry. Interactive visual confirmation through both rooms remains outstanding.
- Validation: 48 variant captures at 1600×900; `python -m py_compile tools/backdrop_variants.py`; package compile; Room 1/2 validators PASS; all 9 unit tests pass; final `main.py --selftest` → `SELFTEST_OK frames=120 scene_mean=0.2721 edge_coverage=1.32% lit=54.1% black=45.9% ms_per_frame=9.27 size=1600x900`. Whole-worktree `git diff --check` still flags trailing whitespace in the pre-existing local `tools/backdrop_mock.py` edit.
- Next: Live-check the backdrop through low walls in Rooms 1 and 2, then playtest The Seam and settle the guard question (Topic 3); blocked by the interactive-app safety restriction recorded in the prior handoff.

### Handoff — Signoff / Windows Python launcher — 2026-12-02
- Status: paused
- Result: Diagnosed the user's `py main.py` launch failure without changing the environment: the Windows `py.exe` launcher fails when dispatching to this workspace's activated `.venv`; invoking the venv interpreter through `python` succeeds.
- Files / git: `PLAN.md` handoff only; prior unstaged backdrop work and unrelated local edits retained; no commit.
- Notes: With `.venv` active, use `python main.py` or `.\.venv\Scripts\python.exe main.py`. Backdrop implementation is in place, but visual low-wall confirmation and the live Seam playtest remain open.
- Validation: Reproduced `py --version` failure when `VIRTUAL_ENV` points to the project path; `python --version` resolved to `.venv\Scripts\python.exe` and succeeded. Existing whole-tree `git diff --check` warning is the trailing whitespace in the local `tools/backdrop_mock.py` edit.
- Next: Resume the interactive Room 1/2 visual check and The Seam playtest when available; blocked by the previously recorded interactive-app safety restriction.
### Handoff - Backdrop bounds-aware fog + wall fade - 2026-12-02
- **Status:** complete
- **Result:** Implemented per-room bounds-aware fog that thickens past room bounds, and wall-top fade into mist. The backdrop shader now computes world XZ per fragment and applies fog based on distance from room bounds (inside = clear, outside = progressively thicker). Wall geometry fades into mist color at its top when `wall_fade > 0`.
- **Files / git:** `shaders/core/backdrop.{vert,frag}`, `shaders/core/geometry.frag`, `src/lightbender/engine/shader.py` (added set_vec4), `src/lightbender/render/renderer.py`, `src/lightbender/game/level.py` (BackdropSpec + parsing), `src/lightbender/app.py` (calls set_backdrop_fog), `levels/room01.json`, `levels/room02.json` (backdrop settings), `tools/backdrop_variants.py` (variant generator); committed with this entry.
- **Notes:**
  - **Backdrop shader** (`backdrop.frag`): new uniforms `uRoomBounds`, `uFogStart`, `uFogEnd`, `uWallFade`. Computes `water_xz` (world XZ at water plane) and applies `bounds_fog = smoothstep(uFogStart, uFogEnd, dist_outside)`. Also adds vertical falloff for rays looking down at water. Total fog blends scene with mist color.
  - **Geometry shader** (`geometry.frag`): new uniform `uWallFade`. Vertical faces (|N.y| < 0.15) near height 1.2 fade into mist color over `uWallFade` units.
  - **Level format**: optional `"backdrop"` object with `fog_start`, `fog_end`, `wall_fade`. Defaults: `fog_start=0.5`, `fog_end=4.0`, `wall_fade=0.0`.
  - **Room 1 (Awakening)**: `fog_start=0.5`, `fog_end=3.0`, `wall_fade=0.0` — tutorial, clear hard bounds.
  - **Room 2 (The Seam)**: `fog_start=0.0`, `fog_end=4.0`, `wall_fade=0.8` — walls fade into basin mist, fog starts at bounds.
  - **Room 3-5**: can be tuned per level when designed.
  - **Shader method**: added `Shader.set_vec4()` for vec4 uniforms.
- **Validation:** `main.py --selftest` -> `SELFTEST_OK frames=120 scene_mean=0.2843 edge_coverage=1.32%`; `tools/validate_level.py levels/room01.json levels/room02.json` -> both PASS; `python -m unittest discover -s tests -v` -> 9 passed; `git diff --check` clean.
- **Next:** Live-playtest The Seam to verify fog feel and wall fade; then guard question (Topic 3).

### Handoff — Backdrop fog checkpoint (WIP) — 2026-12-03
- **Status:** paused
- **Result:** Checkpoint of the user-driven fog rework before the next visual pass. Fog is now near-black abyss + drifting mist wisps, world-projected from the room center; `fog_start` was redefined as a 0..1 fraction of the room half-extent and `fog_end` as units beyond the bounds. The look is **not signed off**: the user still sees the old screen-space "ruins" rectangles, reads the fog as camera-relative, and wants it darker/murkier with a dark water surface under it.
- **Files / git:** `shaders/core/backdrop.frag` (main rewritten: ground-plane world projection, radial fog, 4-octave parts, dimmed sky/water, dead `mist_layer` removed), `shaders/core/geometry.frag` (wall fade to abyss color), `src/lightbender/game/level.py` (`BackdropSpec` defaults/semantics + clamping), `src/lightbender/render/renderer.py` (defaults/docstring), `levels/room01.json` (0.35/5.0), `levels/room02.json` (0.25/6.0, wall_fade 0.8), `tools/capture_frame.py` (optional player x/z), `tools/analyze_frame.py`, `tools/analyze_regions.py` (new reviewers); `PLAN.md` this entry. Committed as a checkpoint; not pushed.
- **Notes:**
  - This is a WIP checkpoint, not D2 signoff. `docs/LEVEL_FORMAT.md` still has no `backdrop` section; document it in the signoff commit.
  - Confirmed from a live screenshot: the faint vertical rectangles are the screen-space `ruins` loop in `backdrop.frag` (`v_uv`-based) — camera-locked by construction and the main reason the backdrop still feels camera-relative. Planned: delete the loop, add a world-anchored near-black water plane with subtle texture that the fog blends into, lower the mist ceiling for a murkier read.
  - Captures used: `captures/frame_room2_center.png` (center hides far field), `captures/frame_room2_edge.png` (fog visible past the east wall), `captures/frame_room1_center.png`. Captures are gitignored.
- **Validation:** `main.py --selftest` -> `SELFTEST_OK frames=120 scene_mean=0.2655 edge_coverage=1.32%`; `tools/validate_level.py levels/room01.json levels/room02.json` -> both PASS; `python -m unittest discover -s tests -v` -> 9 passed; `git diff --check` clean.
- **Next:** Visual pass: remove the screen-space ruins, add world-anchored dark water + ripple, darken/murk the mist, verify world-anchoring from two nearby player positions, then document `backdrop` in `LEVEL_FORMAT.md` and commit D2 signoff. Blocked by nothing.

### Handoff — D2 dark world-anchored fog signoff — 2026-12-03
- **Status:** complete (headless verification); human live look still pending
- **Result:** Finished the backdrop visual pass. Deleted the camera-locked screen-space "ruins"; fog is now a near-black abyss of fine drifting grain, world-projected for density and sampled on a fixed mist layer for true parallax; a world-anchored near-black water plane sits under it. Replaced the low-frequency value-noise plates with five rotated/domain-warped octaves biased to the high frequencies, and added luminance-masked dither in the composite to stop the very dark gradient banding into fake geometry. The `backdrop` field is documented and the world-anchor test is in-repo.
- **Files / git:** `shaders/core/backdrop.frag`, `shaders/core/backdrop.vert`, `shaders/core/composite.frag` (dither), `docs/LEVEL_FORMAT.md` (backdrop contract), `docs/DESIGN_JOURNAL.md` (fog model + banding finding), `tools/verify_fog_world_anchor.py` (new), `tools/fog_diff.py` (new), `PLAN.md`; committed with this entry. No push.
- **Notes:**
  - **Judge visuals on the post-composite back buffer, not `capture_frame.py`.** The capture tool reads the HDR scene target and applies its own brighter tonemap; the live image is darker. `tools/verify_fog_world_anchor.py` is the world-anchoring check: it renders backdrop-only at player `(0,0)` and `(1,0)`, freezes shader time, and phase-correlates. `WORLD` requires ≥8 px; the current build measures ~96 px.
  - `fog_start` = 0..1 fraction of the room half-extent where fog begins; `fog_end` = units beyond the bounds where it is opaque. Room 1 `0.35/5.0/0.0`, Room 2 `0.25/6.0/0.8`.
  - The composite dither is masked by `smoothstep(0, 1.5/255, luminance)`, so an exactly-black shadowed floor pixel stays exactly 0 (RULES B.17). It ships only in `composite.frag`; the HDR capture path cannot show it.
  - The `backdrop` object is cosmetic only; it never touches `is_lit()`, exposure, or collision. Rooms 3–5 have no `backdrop` block yet and fall back to defaults.
  - Palette is deliberately very dark: live backdrop-only mean ≈ 19/255, room frames ≈ 13/255. If the user wants the wisps more visible, raise `MIST_COLOR` / the `wisp` multiplier first; do not raise exposure.
- **Validation:** `main.py --selftest` → `SELFTEST_OK frames=120 scene_mean=0.2612 edge_coverage=1.32% lit=54.1% black=45.9% ms_per_frame=7.64 size=1600x900`; `tools/verify_fog_world_anchor.py` → `FOG_ANCHOR_TEST shift_x=-95.92 shift_y=-97.01 confidence=0.998 anchor=WORLD`; live post-composite captures show dark fine fog with no ruins and no contour plates; `tools/validate_level.py levels/room01.json levels/room02.json` → both PASS; `python -m unittest discover -s tests -v` → 9 passed; `compileall -q src/lightbender` clean; `git diff --check` clean.
- **Next:** User live look at Rooms 1-2; if the fog reads too faint or too busy, tune `MIST_COLOR`, the `wisp` multiplier, or `fog_start`/`fog_end` in the room JSON. Gate 4 is still open (five-room live run, Room 5 solution, guard playtests). Blocked by nothing.

### Handoff - D2 level-anchored backdrop fog + wall-edge blend - 2026-12-08
- **Status:** complete (headless + live post-composite capture); human playtest still pending
- **Result:** Replaced the world-parallax fog with a level-anchored ground-plane backdrop. Removed the amber `horizon_catch` ring and the camera-centred density ring; fog and water now share a pattern anchored to the room centre, so walking does not slide the grain. The fog is five-octave domain-warped noise with a wide `ABYSS..MIST` range (many small parts), and the near water fades into the same fog by `fog_end`, removing the dark disc. Wall tops and exterior edges (wall IDs 10-99 only) blend to the shared mist colour; the shadowed floor stays exactly black (B.17).
- **Files / git:** `shaders/core/backdrop.frag`, `shaders/core/geometry.frag`, `src/lightbender/render/renderer.py`, `src/lightbender/game/level.py`, `levels/room01.json`, `docs/LEVEL_FORMAT.md`, `docs/DESIGN_JOURNAL.md`, `tools/verify_fog_world_anchor.py`, `PLAN.md`; committed with this entry. No push.
- **Notes:**
  - `fog_start` is now **units outside the room bounds** (not a fraction of half-extent); `fog_end` is units outside. Defaults `0.25/6.0`. Room 1 `0.35/5.0`, Room 2 `0.25/6.0`; both now use `wall_fade: 0.8`.
  - The locked camera is 52 degrees down, so the visible backdrop is the water/fog ground plane, not a sky band. The old `horizon_catch` and the dark water disc were mid-frame because of that.
  - `Renderer.mist_color` `(0.011, 0.015, 0.021)` is shared with `FOG_BASE` in `backdrop.frag`; keep them in sync. The wall fade only touches IDs 10-99; blocks, lamps, the player and the floor are unaffected.
  - `tools/verify_fog_world_anchor.py` now expects a near-zero shift (`STABLE`) because the pattern is level-anchored; a large shift means the grain is riding a nearby layer. It is a stability regression check, not the old world-parallax check.
  - Composite dither and the post-composite visual-review rule are unchanged.
- **Validation:** `main.py --selftest` -> `SELFTEST_OK frames=120 scene_mean=0.2621 edge_coverage=1.32% lit=54.1% black=45.9% ms_per_frame=7.41 size=1600x900`; `tools/verify_fog_world_anchor.py` -> `FOG_STABILITY_TEST shift_x=+0.00 shift_y=+0.00 confidence=1.000 result=STABLE`; `tools/validate_level.py levels/room01.json levels/room02.json` -> both PASS; `python -m unittest discover -s tests -v` -> 9 passed; `compileall -q src/lightbender` clean; `git diff --check` clean. Live post-composite captures at Rooms 1-2 spawn show dark fine fog with no amber ring, no dark disc, and a soft wall-top blend.
- **Next:** Human live look at Rooms 1-2 for fog density/grain and wall-edge feel; then Gate 4 five-room run (Room 5 solution still open). Blocked by nothing.

### Handoff — D2/D0 backdrop world-anchor fix + mismatch cleanup — 2026-12-08
- Status: complete (static/headless checks; live GL visual review pending on user machine)
- Result: Fixed the camera-locked fog regression and `uRoomBounds` swizzle bug, aligned wall-fade silhouettes with the edge pass, wired startup backdrop loading, `F5` backdrop shader reload, and `F4` backdrop toggle (`RULES.md` B.19), tightened `level.py` backdrop validation (`RULES.md` D.34), updated player eyes to light grey (`#C8D2DC`), added `backdrop` blocks to Rooms 3–5, and reconciled `README.md`, `docs/DEMO.md`, `docs/LEVEL_FORMAT.md`, `docs/DESIGN_JOURNAL.md`, `PLAN.md`, and `DIARY.md`.
- Files / git: `shaders/core/{backdrop,geometry,edge}.frag`, `src/lightbender/render/renderer.py`, `src/lightbender/app.py`, `src/lightbender/game/level.py`, `tools/verify_fog_world_anchor.py`, `levels/room0{3,4,5}.json`, `README.md`, `docs/{DEMO,LEVEL_FORMAT,DESIGN_JOURNAL}.md`, `PLAN.md`, `DIARY.md`; delivered as patch zip for user workspace.
- Notes:
  - `backdrop.frag` now intersects `y = 0` (`ground_xz`) for the bounds SDF and primary mist layer (1:1 with the map, zero sliding) and `y = -0.8` (`water_xz`) for the sunken mirror-black basin water and secondary mist layer (subtle slower depth parallax, never faster than the floor).
  - Fixed `room_center = vec2(uRoomBounds.x + uRoomBounds.y, uRoomBounds.z + uRoomBounds.w) * 0.5` in both `backdrop.frag` and `geometry.frag` (was `(xy + zw) * 0.5`, offsetting center to `(-12, +12)` in Room 1).
  - `geometry.frag` restricts `wall_fade` to perimeter walls (`uWallFade > 0`), `edge.frag` softens exterior wall-to-backdrop silhouettes by `uWallFade`, and `backdrop.frag` explicitly writes `layout(location = 1) out vec4 out_normal_id`.
  - `tools/verify_fog_world_anchor.py` now validates `WORLD_ANCHORED` (`25..85 px` shift on a 1u camera step), rejecting both `CAMERA_LOCKED` (`<= 8 px`) and `ELEVATED_SLIDE` (`> 85 px`).
- Validation: `python3 -m compileall -q src/lightbender` -> clean; `shadow_volume`, `exposure`, `state`, `level.py` backdrop validation tests, and JSON schema checks pass; live OpenGL `main.py --selftest` and `tools/verify_fog_world_anchor.py` to be run on the user's GPU machine.
- Next: Extract patch zip into repo root, run `python main.py --selftest`, `PYTHONPATH=src python tools/verify_fog_world_anchor.py`, and visually verify Rooms 1–2 (including `F4` and `F5`); then proceed with Gate 4 visual/design polish (Room 5, audio/HUD/lore design pass). Blocked by nothing.

### Handoff — One-level-first polish: player cloak, map edges, bolt & dash — 2026-12-08
- Status: complete (static/headless checks; live visual & feel check pending on user machine)
- Result: Locked the **one-level-first** polish strategy in `PLAN.md`, `docs/DESIGN_JOURNAL.md`, and `DIARY.md`. Removed the floating cyan `hud_core_instances` from above the player's head; rebuilt the player into a low (~1.02 u), crouched, dark-blending shadow-body with a floor-hugging cloak pool and dash afterimage trail; blended map edges by trimming the 1 u protruding floor shelf, fading perimeter floor grid lines, and adding a perimeter mist hug; upgraded the shadow-bolt into an oriented mid-height (`y = 0.52`) shard with a 3-segment trail; and fixed dash mid-path wall checks, aim-directed standing dash, and accidental exit-disc fizzle flashing.
- Files / git: `src/lightbender/engine/mesh.py`, `src/lightbender/app.py`, `src/lightbender/game/verbs.py`, `shaders/core/{backdrop,geometry}.frag`, `PLAN.md`, `docs/DESIGN_JOURNAL.md`, `DIARY.md`; delivered as patch zip for user workspace.
- Notes:
  - `make_shadow_body()` now sits below the 1.2 u walls (`hood_y = 0.80`, crown ~1.02 u, `base_radius <= 0.34`), paired with `make_shadow_cloak_pool()` hugging `y = 0.01..0.03` and deep obsidian cloth (`#10141C`, `emissive = 0.0`).
  - `hud_core_instances` are no longer submitted to `Renderer.draw()` so nothing blue floats above the hood; `hud.py` pure-data contract remains untouched.
  - `try_dash()` now checks `segment_box_hit` along `(px, pz) -> (lx, lz)` so thin intervening walls fizzle cleanly instead of spending 18 exposure on a wall slam, and standing-still `Space` dashes toward the mouse cursor (`aim`).
  - Floor mesh now matches `room.bounds` exactly (no 1 u shelf sticking out past perimeter walls), with perimeter grid fade in `geometry.frag` (shadowed floor remains strictly black, B.17) and a soft mist hug along `sdf ∈ [0, 2.2]` in `backdrop.frag`.
- Validation: `python3 -m compileall -q src/lightbender tools` -> clean; `shadow_volume`, `exposure`, `state`, `level`, and `test_demo_qa` (8 non-PyGLM tests) pass; live OpenGL `main.py --selftest`, `mesh.py`, and `verbs.py` self-tests to run on user GPU machine.
- Next: Extract zip, run `python main.py --selftest` and live-test Room 1 feel (player cloak/height, map edges, bolt visuals, dash responsiveness, basic UI); commit once satisfied. Blocked by nothing.

### Handoff — Living Shadow Wisp redesign + minimal fade-in UI — 2026-12-08
- Status: complete (headless geometry & QA checks; live visual review pending on user machine)
- Result: Replaced the old hooded cylinder with a minimalist Monument-Valley-style **living shadow wisp** (~0.68 u swept-back crest + soft shader-driven living cloak aura on the floor, `mode = 2`), fixed the shadow-sense wash bug that was lighting up the player at `sense_dist == 0`, excluded the cloak pool (ID 904) from hard edge outlines in `edge.frag`, and made the ultra-thin exposure ring stay hidden at 100% exposure (fading in only when exposed or spending energy).
- Files / git: `src/lightbender/engine/mesh.py`, `src/lightbender/app.py`, `shaders/core/{geometry,edge}.frag`, `PLAN.md`, `docs/DESIGN_JOURNAL.md`, `DIARY.md`; delivered as patch zip for user workspace.
- Notes:
  - `geometry.frag` now excludes player IDs `900..939` from shadow-sense so the pure-dark core (`#07090F`) genuinely merges into darkness, with a subtle Fresnel rim on ID 900 and a smooth radial living-cloak aura in `mode == 2` (`vAO` 1.0→0.0).
  - `edge.frag` skips ID 904 so the floor-level cloak pool stays soft and organic with no cartoon outline.
  - Exposure ring is omitted when `exposure_fraction >= 0.995` (zero UI clutter in safe shadow) and fades in smoothly with warm color shift as exposure drops.
- Validation: `compileall`, `SHADOW_BODY_OK`, `CLOAK_POOL_OK`, `shadow_volume`, `exposure`, `state`, and `test_demo_qa` (8 non-PyGLM tests) pass; live OpenGL check on user GPU machine pending.
- Next: Extract zip, verify `python main.py --selftest` and live Room 1 visual feel of the living shadow wisp & minimal UI, then commit. Blocked by nothing.

### Handoff — Robed Shadow Figure + Ink/Burn Shader + Flowing Scarf — 2026-12-08
- Status: complete (headless geometry & QA checks; live visual review pending on user machine)
- Result: Built the locked 12-point *Monument Valley* / *Journey* player redesign: slim 0.84 u conical robed figure (no eyes), 5-segment physics trailing scarf with glowing pale ash-silver tip, 8 orbiting/streaming shadow shards (converting to rising burning embers in lethal light), real-time shader-animated curling floor tendrils (`mode = 2`), dedicated pure-ink & searing-burn shader (`mode = 3`, fixing the solid-blob-in-light look), aim-pointing crest, idle settle-into-floor, movement wake wisps, flat shadow-streak dash, and ultra-minimal exposure ring (hidden above 88%).
- Files / git: `shaders/core/{geometry,edge}.frag`, `src/lightbender/render/renderer.py`, `src/lightbender/engine/mesh.py`, `src/lightbender/app.py`, `PLAN.md`, `docs/DESIGN_JOURNAL.md`, `DIARY.md`; delivered as patch zip for user workspace.
- Notes:
  - `renderer.py` now uploads `uTime` and `uPlayerDanger` to `sh_geometry` to drive real-time curling tendrils (`mode = 2`) and flickering edge burn (`mode = 3`).
  - `edge.frag` skips soft player FX IDs (`904`, `920..949`) while preserving crisp architectural outlines on the robed body (`900`) and scarf (`905..909`).
  - `SHADOW_BODY_EYE_OFFSETS` kept as empty tuple for import compatibility; eyes removed in favor of the pale-silver scarf edge.
- Validation: `compileall`, `SHADOW_BODY_OK` (`base_r=0.340`, `max_y=0.840`), `SCARF_OK`, `SHARD_OK`, `CLOAK_POOL_OK`, `shadow_volume`, `exposure`, `state`, and `test_demo_qa` (8 non-PyGLM tests) pass; live GPU check pending.
- Next: Extract zip, run `python main.py --selftest` and live Room 1 check (test idle settle, glide, turning scarf curve, stepping into amber light for burn/embers, and streak dash), then commit. Blocked by nothing.

### Handoff — Player visual fix: ground-blended ink, fixed cloak winding, & burn-dissolve — 2026-12-08
- Status: complete (verified via 4-state software ACES/gamma raster preview + headless checks)
- Result: Fixed all five visual defects identified from the user's screenshot: (1) fixed inverted clockwise backface-culled winding on `make_shadow_cloak_pool()` so the animated floor shadow tendrils & ripples actually render; (2) calibrated `geometry.frag` Mode 2 & Mode 3 linear brightness for ACES + 2.2 gamma (`0.0008..0.025` instead of `0.14`) so the player is true dark ink melting into the floor (`ground_blend` at `y=0..0.24`), not bright grey; (3) rebuilt `make_shadow_body()` with smooth normals and a rounded draped mantle silhouette (no sharp cone or facet wireframe lines in `edge.frag`); (4) removed the 8 floating mid-air shards in favor of floor-hugging tendrils, a seamless glowing-tip scarf, and flat floor wake ripples; (5) added real `discard`-based progressive burn erosion in `geometry.frag` so parts of the cloak/scarf visibly tear away and disappear with searing amber cutout rims as exposure drops.
- Files / git: `shaders/core/{geometry,edge}.frag`, `src/lightbender/engine/mesh.py`, `src/lightbender/app.py`, `PLAN.md`, `DIARY.md`; delivered as patch zip for user workspace.
- Notes:
  - Visually verified all 4 states (shadow idle, shadow glide, 55% amber-light hurt, 20% critical dissolve) using an exact ACES+gamma+CCW-cull software renderer before packaging.
  - `make_shadow_cloak_pool()` now enforces upward `+Y` CCW winding per triangle so `GL_CULL_FACE` never culls it.
- Validation: `compileall`, `SHADOW_BODY_OK`, `CLOAK_POOL_OK` (all tris `+Y` CCW verified), `shadow_volume`, `exposure`, `state`, and `test_demo_qa` (8 non-PyGLM tests) pass.
- Next: Extract zip, run `python main.py --selftest` and live Room 1 check, then commit once approved. Blocked by nothing.

### Handoff — Player refinement: tattered cape, tight mist, shadow-conforming clip & smooth burn — 2026-12-08
- Status: complete (verified via 4-state ACES/gamma/CCW software preview + headless checks)
- Result: Addressed all 7 player feedback items: (1) shrunk and toned down the floor mist (`make_shadow_cloak_pool` radius `1.08 -> 0.58`, ~65% dimmer quiet dark-slate whisper); (2) added `uPlayerLit` in `renderer.py`/`geometry.frag` so spending exposure in darkness shrinks the player (`0.76 + 0.24 * fraction`) with zero fake orange burning; (3) when safe in shadow (`uPlayerLit == 0`), any outer cloak/cape fragment crossing into a lit beam cleanly clips (`discard`) so the shadow conforms/shape-shifts to the shadow boundary without turning orange; (4) switched burn noise to player-local coordinates with slow upward drift (`-uTime * 0.55`) to eliminate jitter when burning in light; (5) lowered and broadened `make_shadow_body()` (`max_y = 0.625`, `base_r = 0.343`) for a more grounded silhouette; (6) replaced the 5-segment scarf with a 3-tier notched/cut old cape (`make_scarf_segment` -> `cape_panel`) blending with the shoulders; (7) toned down movement wake frequency, scale, and lifetime.
- Files / git: `shaders/core/geometry.frag`, `src/lightbender/render/renderer.py`, `src/lightbender/engine/mesh.py`, `src/lightbender/app.py`, `PLAN.md`, `DIARY.md`; delivered as patch zip for user workspace.
- Validation: `compileall`, `SHADOW_BODY_OK`, `shadow_volume`, `exposure`, `state`, `test_demo_qa` (8 non-PyGLM tests), and 4-state visual raster preview pass.
- Next: While user is away from PC, work on design/non-visual items (minimal UI/title/lore/audio design questions or Room 1 feel/controls polish); live GPU check when user returns home. Blocked by nothing.

### Handoff — D6/D0 Monument Valley Minimalist UI, Level Intro Curtain, Top Pause Bar & Levels Menu — 2026-12-08
- Status: complete (static/headless QA verified; live interactive feel check pending on user machine)
- Result: Implemented the locked *Monument Valley*-inspired minimalist UI flow across `composite.frag`, `renderer.py`, and `app.py`: (1) slow dark Title screen (`LIGHT-BENDER / THE LAST LIGHTHOUSE`) with a subtle pulsing geometric diamond cue (no `"PRESS ENTER"` text) that fades into Room 1 on click/Enter; (2) Level Intro Curtain (`I AWAKENING` + atmospheric whisper) that starts dark (`0.88`), lightens gently (`0.44`) to reveal the live room behind it, and waits for click before fading into play; (3) zero persistent HUD bars in play, replaced by a single ultra-minimal top-left `||` pause glyph that opens a sleek `56 px` top bar (`X` resume, `RESTART`, `SOUND ON/MUTED`, and right-side `LEAVE LEVEL` — or `QUIT? YES / NO` when outside a level); (4) horizontal architectural **Levels Menu (`CHAPTERS`)** unveiled after completing Room 1 (or via Leave Level) over the live drowned-basin fog; (5) interactive minimal reticle (amber over lit floor, subtle expansion on grabbable/shatterable hover or grab, warm red pulse when taking light damage); (6) removed floating `"PREDICTED SHADOW / RELEASE TO PLACE"` text, keeping only a muted `SCROLL TO ROTATE` whisper on Room 1's first grab.
- Files / git: `shaders/core/composite.frag`, `src/lightbender/render/renderer.py`, `src/lightbender/app.py`, `PLAN.md`, `docs/DESIGN_JOURNAL.md`, `DIARY.md`; delivered as patch zip for user workspace.
- Validation: `compileall`, `shadow_volume`, `exposure`, `state`, and `test_demo_qa` (8 non-PyGLM tests) pass; `selftest()` bypasses the title veil so frame/edge metrics remain clean.
- Next: Extract zip, run `python main.py --selftest` and test the full Title -> Level Intro -> Play -> Top Pause Bar -> Levels Menu loop live in Room 1; commit once satisfied. Blocked by nothing.

### Handoff - D6/D0 clean title, crane reveal & ESC navigation - 2026-12-08
- Status: complete (headless flow + post-composite captures; live feel check pending on user machine)
- Result: Reworked the UI around the user's feedback. (1) The title is now a clean slate with no live level behind it (`TITLE_VEIL = 1.0`); only the wordmark, subtitle and breathing diamond show. (2) Clicking the title starts a `1.6 s` crane-down reveal (`CAMERA_REVEAL_LIFT = 6.0`): the camera descends from above while the veil lifts `1.0 -> 0.30` and the chapter card fades in. The card auto-advances after `2.8 s`; a click skips it. (3) `ESC` is now contextual menu navigation, never a direct quit: play -> pause bar, pause -> resume, chapter card -> origin, Chapters -> clean title, title -> pause/quit bar. (4) The Chapters menu and a pause bar opened from it/title hide the world and the reticle. (5) Fixed the exit-clear re-trigger: the exit check now requires `_fade_dir == 0`, so clearing a room fires the transition once instead of every frame while the player stands on the dark exit. (6) Slowed the veil fade to `config.UI_FADE_SPEED = 2.0`.
- Files / git: `src/lightbender/app.py`, `src/lightbender/config.py`, `src/lightbender/core/input.py`, `src/lightbender/engine/camera.py`, `shaders/core/composite.frag`, `src/lightbender/render/renderer.py`, `README.md`, `docs/DEMO.md`, `docs/DESIGN_JOURNAL.md`, `tests/test_demo_qa.py`, `PLAN.md`; committed with this entry. No push.
- Notes:
  - `_ui_mode` now has helper transitions: `_open_pause()`, `_resume_pause()`, `_open_title()`, `_leave_intro()`, `_continue_index()`. The chapter card remembers whether it came from the title or Chapters and backs out there on `ESC`.
  - Title click starts the first unlocked, uncompleted chapter (falls back to the last room). The camera reveal is a vertical eye lift only; yaw/pitch remain locked (RULES B.20).
  - Menu text cannot alpha-blend through the bitmap font, so `_faded_color()` lerps toward the veil colour to fade the title/chapter text.
  - Debug `N`/`F5`/`R` are now play-mode only so they cannot bypass the title flow. `G` and `M` remain global.
- Validation: `python -m compileall -q src/lightbender` clean; `python -m unittest discover -s tests` -> 9 passed; `main.py --selftest` -> `SELFTEST_OK frames=120 scene_mean=0.2613 edge_coverage=1.22% lit=54.1% black=45.9% ms_per_frame=8.77 size=1600x900`; `tools/validate_level.py levels/room01.json levels/room02.json` -> both PASS; `tools/verify_fog_world_anchor.py` -> `WORLD_ANCHORED shift_x=-38.06 shift_y=-27.03 confidence=0.979`; headless ESC/reveal/pause/chapters flow passed and the exit printed one `[room] cleared` line over 45 frames; post-composite captures show a clean title, crane reveal, chapter card, play, pause bar, and clean Chapters menu; `git diff --check` clean.
- Next: Live-test the title -> click -> crane -> chapter card -> play loop and `ESC` back-navigation on the user's GPU; then continue Gate 4 (Room 5 solution, five-room live run). Blocked by nothing.

### Handoff - D6/D0 icon pause bar & settings modal - 2026-12-08
- **Status:** complete (headless flow verified; live feel check pending on user machine)
- **Result:** Replaced the pause bar's text buttons with six procedural line icons (`UiShapes`: X/close, restart ring, gear/settings, leave door, power/quit) and drew labels only on hover in the bitmap font, so the bar stays a single architectural hairline in play. Added a centered Settings modal over a `0.62` veil: master-volume slider (drag or Left/Right), mute and VSync toggles, three display-mode chips (windowed / borderless / fullscreen), resolution and refresh steppers, and a BACK row. Display changes apply immediately through `engine.window.apply_display_settings()` and the render targets resize in place; every change persists to `%APPDATA%\Light-Bender\settings.json`. First launch defaults to borderless fullscreen at volume `0.8` with VSync on; `LIGHTBENDER_WINDOWED=1` keeps selftest and capture tools in a window. The 5x7 atlas has no `%` glyph, so the volume readout is a bare integer. ESC closes the modal one layer at a time, and QUIT now opens a YES/NO confirmation strip instead of closing the window on the first click.
- **Files / git:** `src/lightbender/app.py`, `src/lightbender/config.py`, `src/lightbender/core/settings.py` (new), `src/lightbender/engine/audio.py`, `src/lightbender/engine/window.py`, `src/lightbender/render/renderer.py`, `src/lightbender/render/ui_overlay.py` (new), `shaders/ui/ui.vert` (new), `shaders/ui/ui.frag` (new), `tests/test_settings.py` (new), `README.md`, `docs/DEMO.md`, `docs/DESIGN_JOURNAL.md`, `PLAN.md`; committed with this entry. No push.
- **Notes:**
  - `Renderer` now owns `UiShapes` and reloads it in `reload_shaders()` (F5 path).
  - `apply_display_settings()` handles windowed / borderless / exclusive fullscreen with immediate resize of scene/edge/bloom targets.
  - `Audio.set_volume()` / `volume` property drives master gain applied in the mixing callback; `Audio.toggle_mute()` is shared by global `M` key and the Settings panel.
  - Pause bar icon hit zones are computed from `config.UI_BAR_HEIGHT` / `UI_ICON_BUTTON` / `UI_ICON_SPACING`; hover labels use `_draw_text_centred_at()`.
  - Settings panel layout is computed in `_settings_layout()` with row hit-testing, keyboard navigation (Up/Down row, Left/Right adjust, Enter/Space toggle), and pointer drag on the volume slider.
  - `main.py` and capture tools force `LIGHTBENDER_WINDOWED=1` via env before creating `App()` so headless runs never steal the desktop.
- **Validation:** `compileall` clean; 13 unit tests pass (incl. 4 new `test_settings.py`); `main.py --selftest` -> `SELFTEST_OK frames=120 scene_mean=0.2613 edge_coverage=1.22% lit=54.1% black=45.9% ms_per_frame=12.57 size=1600x900`; `tools/validate_level.py levels/room01.json levels/room02.json` -> both PASS; `tools/verify_fog_world_anchor.py` -> `WORLD_ANCHORED shift_x=-38.06 shift_y=-27.03 confidence=0.979`; headless settings UI flow test (`tools/check_settings_ui.py`) -> all 20 CHECKs PASS; `git diff --check` clean.
- **Next:** Live-test the title -> click -> crane -> chapter card -> play -> pause bar (icons + hover labels) -> settings modal (volume, mute, display mode, resolution, refresh, VSync) -> quit confirmation loop on the user's GPU; then continue Gate 4 (Room 5 solution, five-room live run). Blocked by nothing.

### Handoff — D0 player crescent and void-shot redesign — 2026-12-09
- **Status:** complete (headless renderer and captures verified; live human feel check pending)
- **Result:** Replaced the fabric cape with a faceted open crescent mantle behind a faceless hooded phantom, made the upright body slightly larger while keeping its base footprint within 0.35 u and the mantle below the 1.2 u wall, replaced the cyan bolt/cylinder trail with a dark void shard and two dim afterimages, and changed the broad orange burn into controlled shadow fray with only a tiny warm trace during real light damage.
- **Files / git:** `src/lightbender/{app.py,engine/mesh.py}`, `shaders/core/geometry.frag`, `docs/DESIGN_JOURNAL.md`, `PLAN.md`; committed with this entry.
- **Notes:** User chose the faceless phantom/arc mantle, dark void shard, and shadow-fray direction. No eyes, cloth cape, cyan projectile core, or changes to bolt speed/cost/targeting/collision/lamp-shatter behavior. The dark shot retains a thin muted-violet/ash edge for readability.
- **Validation:** `$env:PYTHONPATH='src'; .\.venv\Scripts\python.exe -m lightbender.engine.mesh` → `MESH_TEST_OK vertices=181 triangles=340 base_radius=0.348 mantle_triangles=392`; `.venv\Scripts\python.exe -m unittest discover -s tests -v` → 13 passed; `.venv\Scripts\python.exe main.py --selftest` → `SELFTEST_OK frames=120 ... edge_coverage=1.22%`; `VERBS_TEST_OK aim=ok grab=ok rotate=24 bolt=ok dash=4.50`; compileall and `git diff --check` clean; gameplay-distance and close-up captures reviewed.
- **Next:** User live-review of the avatar and projectile in Room 1, then make any final art-only adjustment; blocked by human feel/signoff.

### Handoff — D0 remove mantle and movement wakes — 2026-12-10
- **Status:** complete (automated checks pass; live visual confirmation pending)
- **Result:** Removed the detached crescent mantle that followed aim and the periodic circular floor-wake stamps left behind while moving. The attached floor shadow, player body, void-shot, and gameplay behavior remain.
- **Files / git:** `src/lightbender/{app.py,engine/mesh.py}`, `docs/DESIGN_JOURNAL.md`, `PLAN.md`; committed with this entry.
- **Notes:** `make_shadow_mantle()` and `make_shadow_shard()` were exclusive to these effects and were removed. The smaller `player_cloak_pool` remains attached beneath the body; projectile and dash afterimages are unchanged.
- **Validation:** `python -m lightbender.engine.mesh` → `MESH_TEST_OK vertices=181 triangles=340 base_radius=0.348`; `python -m lightbender.game.verbs` → `VERBS_TEST_OK`; `python -m unittest discover -s tests -q` → 13 passed; `python main.py --selftest` → `SELFTEST_OK frames=120 ... edge_coverage=1.22%`; `compileall` and `git diff --check` clean.
- **Next:** User visually reviews the body and movement in Room 1; adjust only if requested. Blocked by nothing.

### Handoff — D0 reticle exposure arc and light-boundary visibility — 2026-12-10
- **Status:** complete (automated checks pass; live visual confirmation pending)
- **Result:** Moved the thin exposure indicator to a screen-space arc around the cursor, kept the player's body visible across lit edges while retaining floor-pool clipping, and initialized player-light shader state on room load/restart to prevent intro invisibility.
- **Files / git:** `src/lightbender/{app.py,game/hud.py}`, `shaders/core/geometry.frag`, `docs/DESIGN_JOURNAL.md`, `PLAN.md`; committed with this entry.
- **Notes:** The arc tracks remaining shared exposure, stays hidden above 88%, and can appear during dash fizzle. Existing unrelated `tools/gen_audio.py` work was left untouched and excluded.
- **Validation:** `.venv` HUD self-test → `HUD_TEST_OK`; `python -m unittest discover -s tests -q` → 13 passed; `compileall -q src/lightbender` clean; `main.py --selftest` → `SELFTEST_OK frames=120 ... edge_coverage=1.22%`; targeted `git diff --check` clean.
- **Next:** User live-review of the cursor arc and light-boundary behavior; blocked by nothing.

### Handoff — D4 "The Lockworks" design lock — 2026-12-10
- **Status:** complete (design document only; no code)
- **Result:** Locked the design for a standalone test level ("The Lockworks") that introduces and proves the new **signal/gate** and **aimable lamp** mechanics. Theme: drowned lighthouse machine room (flooded gear-lock chamber). 4 zones + combine finale, 5–6 beats. New schema: `signals[]` (plate/switch/sensor/timer), `gates[]` (conditional casters with and/or logic), `aimable` lamp flag. Full beat map, signal map, bypass list, acceptance criteria, and schema draft documented in `docs/DESIGN_JOURNAL.md` §13. Added checkbox to PLAN.md D4.
- **Files / git:** `docs/DESIGN_JOURNAL.md`, `PLAN.md`; uncommitted.
- **Notes:** This is a validation bed, not a main-sequence room. Dev-unlock via `_unlocked_rooms = len(ROOM_SEQUENCE)` in Phase 7. Audio session needs 4 cues (`gate_open`, `gate_close`, `plate_click`, `switch_thunk`). Player/HUD session unaffected (no new HUD). Only shared file touched will be `config.py` (ROOM_SEQUENCE) in Phase 7.
- **Validation:** Documentation-only; `git diff --check` clean.
- **Next:** Phase 1 — implement schema, parsing, and loud validation in `src/lightbender/game/level.py` and `docs/LEVEL_FORMAT.md`. Then a tiny lab room (`_lab.json`) to prove data loads. Blocked by nothing.

### Handoff — D0 attached grounding core at light boundaries — 2026-12-10
- **Status:** complete (geometry shader compiles; visual review pending)
- **Result:** Kept a subdued, irregular core of the attached floor pool beneath the body through light boundaries, while smoothly fading the outer fringe by lightmap intensity. The body and gameplay lighting behavior are unchanged.
- **Files / git:** `shaders/core/geometry.frag`, `PLAN.md`; committed with this entry.
- **Notes:** The grounding mask uses the pool mesh's existing radial AO so it follows the player; no new mesh, circle, or light/exposure rule was added. The concurrent Lockworks design commit landed as `f9fdf41`; its in-progress `level.py` and audio changes were left untouched.
- **Validation:** Hidden OpenGL context → `GEOMETRY_SHADER_OK`; `compileall -q src/lightbender` clean; `python -m unittest discover -s tests -q` → 12 passed, 1 failed because the concurrent `Room` schema change requires `signals` and `gates` in the validator. Main app selftest not run against that incomplete schema change.
- **Next:** User visual review of the player at a light boundary, then tune the core intensity/extent if needed; blocked by nothing.

### Handoff — D6/D0 menu cursor visibility — 2026-12-10
- **Status:** complete (post-composite readback verified; live click-through pending)
- **Result:** The geometric reticle is now the single cursor in every UI mode. The OS pointer stays hidden everywhere; title, level intro, pause bar, settings, chapters and victory draw the same ring+dot as a topmost UI-overlay layer (so the 0.97-alpha settings panel cannot cover it), and it grows on pause-bar/settings/quit/chapter hover.
- **Files / git:** `src/lightbender/app.py` (OS-cursor hide, reticle resets, hover states, overlay cursor in `_draw_ui_shapes`), `PLAN.md`. The code landed in `198083d` because the concurrent D4 commit staged the shared `app.py`; this handoff is committed separately to record it.
- **Notes:** The composite shader still owns the in-play reticle; the overlay owns non-playing modes. Keep the two in sync (radius `6.5`, hover `+3.0`, width `~1.9`). `renderer.reticle_interact` is the shared hover state. `want_cursor_hidden = True` is intentional: the reticle is the only pointer. Expect shared-file hunks to be absorbed by whichever session commits `app.py` first; check `git grep` before assuming a change is missing.
- **Validation:** `LIGHTBENDER_WINDOWED=1` post-composite `glReadPixels` at 1600x900 -> cursor patch `max_lum=183`, 73-88 bright px in title / paused / paused+settings; `main.py --selftest` -> `SELFTEST_OK frames=120 scene_mean=0.2611 edge_coverage=1.22% lit=54.1% black=45.9% ms_per_frame=10.58`; `python -m unittest discover -s tests -q` -> 13 passed; `compileall -q src/lightbender` clean.
- **Next:** Live click-through of title -> intro -> pause -> settings -> chapters and the victory card to confirm cursor feel; blocked by nothing.

### Handoff - D6 menu cursor shape - 2026-12-10
- **Status:** complete (offscreen + real-frame readback verified; live click-through pending)
- **Result:** The menu cursor now looks exactly like the in-play one. The low-poly `ui.ring`/`ui.circle` overlay triangles (which read as a chunky octagon) are gone; a dedicated SDF pass replays the composite reticle maths over the finished frame, so menus and gameplay share one anti-aliased 6.5 px ring + 1.9 px dot that grows on hover.
- **Files / git:** `shaders/ui/cursor.frag` (new), `src/lightbender/render/renderer.py` (`sh_cursor`, hot-reload list, `draw_cursor`), `src/lightbender/app.py` (`_draw_ui_shapes` ring removed; `draw_cursor` called after the UI overlay, text and debug stats), `PLAN.md`. The `app.py` hunks were again absorbed by the concurrent D4 commit `44efea1`; this commit carries the shader and renderer side. `44efea1` alone briefly referenced `draw_cursor` before it existed, so this commit must not be dropped.
- **Notes:** Keep `shaders/ui/cursor.frag` in sync with the `uReticle*` block in `shaders/core/composite.frag` (radius `6.5`, hover `+3.0`, dot `1.9`, hurt `-1.8`, alpha `0.55 + 0.30*interact`). `draw_cursor` uses `renderer.reticle` (framebuffer px, GL bottom-left origin), is scissored to a 32 px box around the pointer, and saves/restores blend, depth and scissor state. Menus keep `reticle_show = 0`, so there is never a double draw.
- **Validation:** Hidden-context shader check `CURSOR_OK` (ring mean radius 6.52 px, 24-sector outer spread 1.98 px, hover radius 9.48 px, 112 anti-aliased edge pixels); real 1600x900 frames peak 115-117 with 80-84 anti-aliased pixels in title / paused / paused+settings / levels (screenshots in `%TEMP%\opencode\cursor_check2`); `main.py --selftest` -> `SELFTEST_OK frames=120 ... ms_per_frame=10.66`; `python -m unittest discover -s tests -q` -> 13 passed; `compileall -q src/lightbender` clean.
- **Next:** Live click-through of title -> intro -> pause -> settings -> chapters and the victory card; blocked by nothing.

### Handoff - D6 exit threshold - 2026-12-10
- **Status:** complete (frame captures verified; live look pending)
- **Result:** The exit is no longer a glowing cyan disc. It is now a threshold: a circular cut in the floor whose interior is the darkest surface in the room, with the floor grid stopping at its edge and a worn ash inlay that only catches light. The inlay glints inside a lamp beam, lifts through the existing shadow-sense cue as an unlit player closes in, and flares once on entry. There is no self-illumination at rest, so the goal no longer contradicts "light is danger".
- **Files / git:** `shaders/core/geometry.frag` (new mode 5), `src/lightbender/render/renderer.py` (`Instance.aux`, per-instance `uInstancePos`/`uExitRadius`), `src/lightbender/app.py` (flat 40-sided disc, ash material, `mode=5`, proximity/entry `emissive`, `EXIT_CYAN` removed), `PLAN.md`.
- **Notes:** The disc is flush (top at `0.008`) and deliberately below the player's cloak rings (`0.011`) so the cloak stays visible while standing on the threshold. `Instance.aux` is the hole radius; `uInstancePos` is the model translation and is generic. The trigger is unchanged: the player's point must be unlit (`is_lit_at`), so a half-lit disc still works from its dark side. The strict "whole disc must be dim" rule stays unscheduled - Room 1's exit centre is currently lit, so it would need level work and a validator route first. At rest in a pitch-dark room the inlay is nearly invisible beyond ~3 u; the existing 2 Hz `exit_pulse` (< 6 u) carries discovery, and beams/fog reveal the cut from across a lit room.
- **Validation:** `main.py --selftest` -> `SELFTEST_OK frames=120 ... ms_per_frame=9.07`; `python -m unittest discover -s tests -q` -> 13 passed; `compileall -q src/lightbender` clean. Captures (1600x900, `%TEMP%\opencode\exit_new`): `seam_far` (dark room, 4.5 u: faint inlay), `seam_near` (1.9 u: worn ring, no beacon), `seam_entry` (standing on it: cloak visible, rim flare), `awakening_lit` (black cut in a lit floor with a glinting rim).
- **Next:** Live look at the Room 1 and Room 2 exits. Tune `0.15` (proximity lift), `0.38` (lamp response) or `2.0` (sense multiplier) in `geometry.frag` if the inlay reads too subtle or too loud; blocked by nothing.

### Handoff - D6 icon: the beam-cut grid mark - 2026-12-10
- **Status:** complete (HWND icon read back pixel-exact; live desktop/taskbar look pending)
- **Result:** The game finally has an icon. After ten concept renders and two accent rounds, the user picked **T1**: the warm lamp cone and black lighthouse tower of concept A with the 45-degree floor grid from concept D used as texture **inside the beam only**. It ships as one normalised spec (`src/lightbender/engine/icon.py`) that draws the live window icon, the exported PNG ladder and a 7-size `.ico`, so the taskbar mark and any store art cannot drift apart.
- **Files / git:** `src/lightbender/engine/icon.py` (new: numpy rasteriser, PNG writer, hand-written ICO writer), `src/lightbender/engine/window.py` (`_apply_window_icon` after window creation), `tools/make_icon.py` (new exporter), `tests/test_icon.py` (new, 9 headless tests), `PLAN.md` §6d + this entry, `docs/DESIGN_JOURNAL.md` §14. Committed with this entry.
- **Notes:**
  - Bright only by decision. A near-black value structure vanishes on a dark Windows 11 taskbar; the amber cone is the silhouette and the tower is the dark notch inside it. The quiet treatment stays an unscheduled emblem idea, not a second icon.
  - Geometry is normalised on a 512-design-unit tile (`CONE`, `TOWER`, `LANTERN`, `SLIT`, `TILE_RADIUS`, `GRID_STEP`, `GRID_HALF`). Change the mark only here.
  - The grid is drawn at a fixed absolute width, so `_grid()` returns an empty mask below ~43 px and the 16/24/32 px reads stay clean; it appears from 48 px up as a faint texture. That is the intended behaviour, not a bug.
  - `window_images()` feeds pyglfw's `(w, h, pixels)` path directly (nested lists, top-left row order per the GLFW docs). Call `glfw.set_window_icon(window, len(images), images)` — passing a count that does not match the list makes GLFW reject the icon with `Invalid image dimensions`.
  - `tools/make_icon.py` writes to `build/icon/` (gitignored): regenerate, never commit the exports. Nothing is loaded from disk at runtime (B.14).
  - The stale §6d palette line "cyan-white = exit" is gone; cyan is no longer a brand role after the exit-threshold rework.
- **Validation:** `python -m lightbender.engine.icon` -> `ICON_TEST_OK size=32 opaque=1012 warm_delta=139`; `python -m unittest discover -s tests -q` -> 22 passed (9 new); `compileall -q src/lightbender` clean; `main.py --selftest` -> `SELFTEST_OK frames=120 scene_mean=0.2611 edge_coverage=1.22% lit=54.1% black=45.9% ms_per_frame=14.37`; Win32 readback of `WM_GETICON`/`ICON_BIG` -> 32x32 bitmap identical to `render_icon(32)` (transparent `(0,0)` corner, opaque field at `(2,16)`, black `(0,0,0)` tower base at `(28,16)`), so the row order is right; `tools/make_icon.py` -> 9 PNGs + `lightbender.ico` (7 entries, 14519 B) and Pillow opens all seven sizes; comparison sheet `captures/icon_concepts/sheet_impl_vs_ref.png` matches the approved concept at 512/256/128/64/48/32/24/16.
- **Next:** User looks at the taskbar, titlebar and alt-tab on their own machine; then the `.ico` is already ready for whatever packaging step comes next. Blocked by nothing.
- **Note for the next session:** `main.py --selftest` prints a pre-existing `GLFWError: (65537) The GLFW library is not initialized` warning before `[window] OpenGL:`; it reproduces on `HEAD` without this change and is unrelated to the icon.

### Handoff - D6 icon: taskbar identity and show order - 2026-12-10
- **Status:** complete (titlebar icon verified on screen; taskbar grouping fixed by construction, live check left to the user)
- **Result:** The user reported that `python main.py` still showed the Python icon in the taskbar even though the window carried the icon. Two Windows behaviours caused it: the window was shown before `WM_SETICON` (Explorer builds the taskbar button image at first show), and the process had no explicit AppUserModelID, so the window was grouped into any pinned `python.exe` entry and that button drew Python's icon. `create_window` now creates the window hidden, claims `fyseo.Light-Bender`, sets the icon, and only then calls `glfw.show_window`.
- **Files / git:** `src/lightbender/engine/window.py` (`glfw.VISIBLE=False` + `show_window`, new `_claim_taskbar_identity`), `src/lightbender/config.py` (`TASKBAR_APP_ID`), `PLAN.md`. Committed with this entry.
- **Notes:**
  - AUMID is set on the process, not the window: it needs no shortcut to work, but it does mean the game gets its own taskbar button instead of being folded into a pinned Python pin. That is the intended trade.
  - The terminal/console window you launch from keeps the Python icon; only the game window's button and its alt-tab entry change.
  - `glfw.set_window_icon` cannot change the icon of `python.exe` itself, so an exe icon still requires a packaged build using `build/icon/lightbender.ico`.
  - Verified on screen: the icon appears at the left of the window's title bar (probe window, 1920x1080 at 125% scaling). The user's taskbar is auto-hidden, so a taskbar capture was not possible without changing their desktop settings.
- **Validation:** titlebar capture shows the amber cone + tower at 125% DPI; `GetCurrentProcessExplicitAppUserModelID` -> `fyseo.Light-Bender`; `WM_GETICON`/`ICON_BIG` on the real `create_window` window survives `apply_display_settings` (windowed); `glfw.get_window_attrib(VISIBLE)` and `IsWindowVisible` both true after `show_window`; `python -m unittest discover -s tests -q` -> 22 passed; `main.py --selftest` -> `SELFTEST_OK frames=120 ... ms_per_frame=8.79`.
- **Next:** User re-runs `python main.py` and checks the taskbar button (or alt-tab); if it still shows Python's icon, it is grouping from a pinned Python shortcut and the honest fix is a packaged exe with `build/icon/lightbender.ico`. Blocked by nothing.

### Handoff - D6 loop: window title drops the fps readout - 2026-12-10
- **Status:** complete
- **Result:** The window title no longer carries a live `| 59.9 fps` suffix. `core/loop.py` keeps its fixed-timestep accounting but no longer touches the title, so the bar reads `Light-Bender - The Last Lighthouse` for the whole session. The F2 diagnostic overlay still prints FPS/entities/lamps/shadow quads/CPU hit test; that is the only fps display left.
- **Files / git:** `src/lightbender/core/loop.py`, `PLAN.md` (D1 checklist note). Committed with this entry.
- **Notes:** Removing it also removed the per-frame `glfw.set_window_title` call (one less Win32 call every 0.5 s). Anything that looks the window up by title now finds a constant string instead of one that changes twice a second.
- **Validation:** `python -m unittest discover -s tests -q` -> 22 passed; `main.py --selftest` -> `SELFTEST_OK frames=120 ... ms_per_frame=8.74`; `compileall -q src/lightbender` clean; launched the real app for 8 s and enumerated the window text -> `len=34` with code point `8212` (the em dash), no `fps` substring.
- **Next:** Nothing pending; blocked by nothing.

### Handoff — D4 merge the Gemini V8 Lockworks rebuild — 2026-12-10
- **Status:** complete (headless validation and captures pass; live playtest pending)
- **Result:** Merged the Gemini V8 Lockworks rebuild without losing either side's work. `levels/lockworks.json` was restored — it had been deleted by `96824c1` (the D5 audio commit carried an over-broad stage), while `config.ROOM_SEQUENCE` still listed it, so the chapter was a live dangle. The level now loads and its switch → gate, plate → timer → gate chain, and closed-gate collision are proven headlessly. `app.py` gained the aimable-lamp housing, per-gate mesh sizing and sink depth, switch lever visuals, the `E` and right-click switch verbs, and the Lockworks whisper; the D5 audio fixes survived the merge intact.
- **Files / git:** `levels/lockworks.json`, `src/lightbender/app.py`, `src/lightbender/game/{entities,verbs,world}.py`, `tools/validate_level.py`, `PLAN.md`; committed with this entry. No push.
- **Notes:**
  - Merge method: 3-way `git merge-file` with the closest pre-drift base per file (`app.py` `09193f7`, `entities.py` `7436b0c`, `verbs.py`/`world.py` `198083d`, `validate_level.py` `7d301a4`). All five merged clean (0 conflict markers). A raw copy would have reverted the audio fixes; the merge removes no `audio.*` call.
  - `Signal.id` → `spec_id` and `Gate.height` come from the incoming side; `world.closed_gate_boxes()` is now the single source for gate collision, used by `collision_boxes()`, `_other_boxes()` (slide) and `_solid_boxes()` (bolts/snap). Closed gates therefore block gameplay for the first time.
  - `World._init_signals()` evaluates sensors/plates/latches before the first lightmap build, so a plate or sensor starts in the correct state instead of one frame late.
  - **Feel change, needs hands on the mouse:** lamp aim moved from `aim_speed_deg/60` per frame to a fixed step of `config.ROTATE_STEP_DEG` (15°) per wheel notch, and the aim sign was flipped to match `Ry(angle)`. Verified numerically only.
  - Known content gaps, left as authored: `switch_thunk` (and the other Lockworks cues) have no WAV yet, so `audio.play` warns once and continues silently; gate 2 requires `p1` **and** `t1`, so stepping off the plate closes it before the 4.5 s timer expires; gate 1 has `requires: []` and is permanently open as a doorway marker. All three are design/D5 questions, not merge defects.
  - `tools/capture_frame.py` still assumes the old instant-play flow; it now captures the title slate for every room. The captures below used a temporary script that sets `_ui_mode = "playing"` after `_load_room()`. Fixing the tool is unscheduled.
- **Validation:** `compileall -q src/lightbender` clean; `python -m unittest discover -s tests -q` -> 22 passed; `tools/validate_level.py levels/lockworks.json` -> `PASS lockworks.json` (`lockworks zones 0-D solved; Zone D dash route=7.2u`); rooms 01–04 still PASS (room 05 still FAILs its untouched draft); `main.py --selftest` -> `SELFTEST_OK frames=120 scene_mean=0.2611 edge_coverage=1.22% lit=54.1% black=45.9% ms_per_frame=9.13 size=1600x900`; headless mechanics probe -> 6 signals / 5 gates / 6 lamps (1 aimable), initial open `[False, True, False, False, False]`, switch `s0` toggles and opens gate 0, plate `p1` + timer `t1` opens gate 2 and closes again on leaving, 23 collision boxes = 17 walls + 3 blocks + 3 closed gates; captures (gitignored) `captures/lockworks_spawn2.png`, `captures/lockworks_zoneA.png`, `captures/room01_now2.png`.
- **Next:** Live playtest Lockworks end to end (wheel-aim feel, gate/signal feedback, the Zone D dash), then decide the three content questions above and give D5 the four missing cues; blocked by nothing.
