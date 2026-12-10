---
## 13. "The Lockworks" — standalone test level design lock (2026-12-10)

**Purpose:** A self-contained test level (pickable from the Levels Menu) that introduces and proves the new **signal/gate** and **aimable lamp** mechanics before they ship in the main sequence. Not a replacement for Rooms 1–2; a validation bed that can also be a good level.

**Theme:** The drowned lighthouse's machine room — a flooded gear-lock chamber where water pressure opens sluice gates. Gates are heavy chamfered slabs that sink into the floor; plates are pressure discs; switches are wall levers; sensors are floor runes that glow when lit. The "machinery" is the light: you manipulate beams to control the hydraulics.

**Beat budget:** 4 zones × 1–2 beats each + a combine finale = 5–6 beats (post-tutorial budget).

**Target feel:** First room where the block is a *dilemma*, not a key. Light is a tool you aim, not just a hazard. One "aha" per new mechanic, then a combine payoff.

---

### 13.1 Zone map & coordinates

**Room bounds:** `[-23, 23, -17, 17]` (46 × 34 u). Perimeter walls at bounds ±0.5 u. Low walls (1.2 u) throughout; the drowned basin is visible over them.

| Zone | X range | Z range | Gate | Exit |
|---|---|---|---|---|
| 0: Descent (teach switch) | `-20..-10` | `-15..-5` | G0 at `(-10, -10)` | — |
| A: Threshold (cover + rotate) | `-10..2` | `-15..5` | G1 at `(2, -5)` | — |
| B: The Weight (hold plate + extinguish + time) | `2..14` | `-15..5` | G2 at `(14, -5)` | — |
| C: The Signal (sensor + aimable lamp) | `14..22` | `-15..5` | G3 at `(22, -5)` | — |
| D: The Lockworks (combine) | `22..23` | `-15..17` | G4 at `(22, 15)` | Exit at `(22, 15)` r=1.1 |

**Spawn:** `(-18, -10)` — Zone 0 dark alcove.

**Interior walls** (axis-aligned, 1.2 u high, 0.5 u thick):
- Zone dividers: vertical walls at `x = -10`, `x = 2`, `x = 14`, `x = 22` with 2 u gaps at gate positions.
- Zone A beam corridor: vertical wall at `x = -4` from `z = -10` to `z = 5` with a 1 u gap — forces the plank shadow to cover both lamps.
- Zone B beam corridor: vertical wall at `x = 8` from `z = -10` to `z = 5` — the block shadows this when *not* on the plate.
- Zone C sensor corridor: open; the aimable lamp sits at `(18, -10)`.
- Zone D exit hall: vertical wall at `x = 22` from `z = -5` to `z = 15` with a 2 u gap at G4.

---

### 13.2 Signal map

| ID | Type | Location | Params | Drives |
|---|---|---|---|---|
| `s0` | switch (latch) | `(-15, -10)` | radius 1.0 | G0 |
| `p1` | plate (hold) | `(8, -10)` | radius 1.0 | G2 (and with `t1`) |
| `t1` | timer | triggers on `p1` press | 4.0 s | G2 (and with `p1`) |
| `r1` | sensor (want=dark) | `(19, -5)` | — | G3 |
| `p2` | plate (hold) | `(22, 5)` | radius 1.0 | G4 |
| `r2` | sensor (want=dark) | `(22, -5)` | — | G4 |

**Gate logic:**
- G0: `s0` (latch — one press opens forever)
- G1: none (always open after Zone A's switch; or wire to a second switch if we want — for now G1 is open by default; the puzzle is the corridor)
- G2: `p1 AND t1` (plate held *and* timer running → 4 s window after stepping on plate)
- G3: `r1` (sensor dark → gate opens)
- G4: `p2 AND r2` (both must hold)

**Latch behaviour:** Switches toggle and stay. Plates are momentary (hold). Sensors are continuous. Timers are one-shot on trigger, then expire.

**Feedback protection:** Sensor rune at `(19, -5)` is placed *outside* G3's shadow when G3 is closed (G3 at `(22, -5)`, 2 u wide — sensor at 19 is 3 u away, safe). Same for r2 at `(22, -5)` — G4 is at `(22, 15)`, 20 u away, no interference.

---

### 13.3 Lamps & blocks

| Zone | Lamp | Pos | Dir | Cone | Range | Color | Shatterable | Aimable | Aim arc | Aim speed |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | L0 (ambient) | `(-18, -10)` | `[0,1]` | 90° | 10 | amber | no | no | — | — |
| A | L1 | `(-8, -10)` | `[0,1]` | 60° | 20 | amber | yes | no | — | — |
| A | L2 | `(-4, -2)` | `[1,0]` | 50° | 18 | amber | yes | no | — | — |
| B | L3 (beam corridor) | `(4, -10)` | `[0,1]` | 40° | 24 | amber | yes | no | — | — |
| C | L4 | `(18, -10)` | `[0,1]` | 70° | 25 | amber | **armored** | **yes** | 120° | 90°/s |
| D | L5 | `(14, 10)` | `[-1,0]` | 60° | 30 | amber | yes | no | — | — |
| D | L6 | `(26, 10)` | `[1,0]` | 50° | 20 | amber | yes | no | — | — |

**Blocks:**
| ID | Size | Start | Purpose |
|---|---|---|---|
| B0 | 3×1 plank | `(-6, -8)` | Zone A: rotate ~30–45°, slide to shadow both L1 and L2 across the doorway gap |
| B1 | 1×1 | `(6, -8)` | Zone B: either on plate p1 *or* in beam corridor at `(8, -5)` |
| B2 | 3×1 plank | `(18, -8)` | Zone C/D: flex — shadow L4 spill, or sensor r2, or L5/L6 in D |

**Notes:**
- L4 is **armored** (`shatterable: false`) so Zone C *cannot* be bypassed by bolting — the only way is to aim it away from the sensor.
- L0 in Zone 0 is just atmosphere; it doesn't gate anything.
- L5/L6 in Zone D create the final combine: exit hall is lit by two crossing beams; B2 must shadow the sensor r2 while B1 (or player) holds p2. The player dashes the remaining lit span (tuned ≤4.5 u).

---

### 13.4 Intended solution script (what the validator will replay)

**Zone 0 — The Descent (1 beat):**
1. Spawn in dark. Walk to switch `s0` at `(-15, -10)`. Press (click/Enter). G0 opens.
2. Walk through G0 into Zone A.

**Zone A — The Threshold (2 beats):**
3. See two crossing beams (L1 north, L2 east) lighting the doorway at G1.
4. Grab B0 (3×1 plank at `(-6, -8)`). Rotate to ~35° (wheel). Slide to `(-4, -5)` so its rotated shadow covers both beams across the 1 u gap in the `x = -4` wall.
5. Walk the joined dark seam through G1 into Zone B.

**Zone B — The Weight (2 beats):**
6. See plate `p1` at `(8, -10)` and beam corridor lit by L3 ahead. Block B1 starts at `(6, -8)`.
7. **Critical choice:** Put B1 on `p1` (G2 opens, timer `t1` starts 4 s) *and* shatter L3 → run dark corridor before relight.
   - If you instead put B1 in the corridor (shadowing L3), plate is empty → G2 stays closed → no exit.
   - If you put B1 on plate but don't shatter L3 → corridor lit → bleachout before G2.
8. After shatter, dash/walk through G2 into Zone C (4 s window, ~14 u corridor = doable at 5.4 u/s + dash).

**Zone C — The Signal (2 beats):**
9. See sensor rune `r1` at `(19, -5)` lit by aimable L4 at `(18, -10)`. G3 is closed.
10. RMB-grab L4 (cursor on lamp, within range). Rotate (wheel) to point at dead wall `x = 22` (angle ~0°). Sensor goes dark → G3 opens.
11. Walk through G3 into Zone D.

**Zone D — The Lockworks (combine, 1–2 beats):**
12. Exit hall lit by L5 (west) and L6 (south). Sensor `r2` at `(22, -5)` lit by L6. Plate `p2` at `(22, 5)` empty. G4 closed.
13. B2 (3×1) is at `(18, -8)`. Slide/rotate B2 to shadow `r2` (e.g., at `(20, -5)` angled).
14. Player stands on `p2` (or places B1 there if carried — but B1 is likely left in Zone B). `p2 AND r2` → G4 opens.
15. Dash the final lit span (tuned to ≤4.5 u from `p2` to exit) → escape.

**Total exposure checkpoints:**
- Zone A: ~0 (all dark if solved)
- Zone B: 0 if shatter + run in 4 s; ~30/s × 2 s = 60 if slow (dash saves)
- Zone C: 0 (aim is instant, walk is dark)
- Zone D: 1 dash (18) + ~1 s lit = ~48 max → survives at 100, tight at 60 (needs the dash)

---

### 13.5 Bypass list (must fail)

| Bypass attempt | Why it must fail | How we block it |
|---|---|---|
| Bolt L4 in Zone C | L4 is armored (`shatterable: false`) | Lamp spec |
| Dash Zone B corridor without shattering L3 | Corridor ~14 u > 4.5 u dash | Geometry |
| Grab L4 through wall in Zone C | No LOS needed for grab, but L4 is 8 u from wall — out of 1.6 u range | Distance |
| Put B1 in corridor *and* on p1 | One block, two places; grab is instant but you must walk between | Engine constraint |
| Bolt L3 then put B1 on p1, walk slow | L3 relights in 4.5 s (4 s shatter + 0.5 flicker); corridor is ~14 u = 2.6 s walk; tight but possible — *this is an intended skill expression, not a bypass* | Tuning (corridor length) |
| Bolt L5/L6 in Zone D instead of using B2 | L5/L6 are shatterable, but both must be dark simultaneously for r2; bolting one leaves the other lighting r2; G4 needs `p2 AND r2` | Signal logic |
| Player stands on p2, grabs B2 to shadow r2 from p2 | p2 at `(22,5)`, r2 at `(22,-5)` — 10 u apart, grab range 1.6 u | Geometry |
| Dash from p2 to exit without B2 on r2 | r2 lit → G4 closed | Gate logic |
| Walk around perimeter to exit | Perimeter walls close at bounds | Bounds walls |
| Shoot bolt at L0 in Zone 0 | L0 not gating anything; harmless | Design |

---

### 13.6 Acceptance criteria (per zone)

| Zone | Check |
|---|---|
| 0 | `s0` press → G0 opens; no-action route none; solved route dark; replay 100/60 passes |
| A | No unrotated B0 placement creates dark path; intended angle + position does; G1 passable; replay 100/60 passes |
| B | Plate empty → G2 closed; plate held + L3 alive → route fails; plate held + L3 shattered → route passes at 100 and 60 within 4 s; no bolt-only bypass; replay 100/60 passes |
| C | Default L4 angle → G3 closed; L4 aimed at dead wall → G3 open; dark route exists; no bolt bypass (L4 armored); replay 100/60 passes |
| D | `p2` alone → G4 closed; `r2` alone → G4 closed; both → G4 open; dark route from p2 to exit requires B2 on r2 + dash; replay 100/60 passes |

**Full-room acceptance:**
- `tools/validate_level.py levels/lockworks.json` → `PASS`
- No-action route (no blocks moved, no lamps shot, no dashes) → **none**
- No-dash route (blocks moved, bolts fired, no dash) → **none** (Zone D requires dash)
- Bolt-only bypass (shoot any lamp without moving blocks) → **none**
- Exposure replay at 100 and 60 on intended solution → **both pass**
- Live playtest: reads as a journey, not a chore; each zone teaches one new thing; combine feels earned.

---

### 13.7 Schema draft (for Phase 1 implementation)

```jsonc
{
  "name": "The Lockworks",
  "hint": "Water rises where light falls. Aim the beam, weight the plate, open the way.",
  "bounds": [-23, 23, -17, 17],
  "spawn": [-18, -10],
  "exit": {"x": 22, "z": 15, "radius": 1.1},
  "walls": [ /* array of wall boxes, per LEVEL_FORMAT.md */ ],
  "blocks": [ /* array of BlockSpec */ ],
  "lamps": [
    { /* existing fields */ "aimable": true, "aim_arc_deg": 120, "aim_speed_deg": 90 }
  ],
  "signals": [
    {"id": "s0", "type": "switch", "x": -15, "z": -10, "radius": 1.0, "mode": "latch"},
    {"id": "p1", "type": "plate", "x": 8, "z": -10, "radius": 1.0, "mode": "hold"},
    {"id": "t1", "type": "timer", "seconds": 4.0, "trigger": "p1"},
    {"id": "r1", "type": "sensor", "x": 19, "z": -5, "want": "dark"},
    {"id": "p2", "type": "plate", "x": 22, "z": 5, "radius": 1.0, "mode": "hold"},
    {"id": "r2", "type": "sensor", "x": 22, "z": -5, "want": "dark"}
  ],
  "gates": [
    {"x": -10, "z": -10, "w": 2.0, "d": 0.5, "h": 1.2, "requires": ["s0"], "op": "and"},
    {"x": 2, "z": -5, "w": 2.0, "d": 0.5, "h": 1.2, "requires": [], "op": "and"},
    {"x": 14, "z": -5, "w": 2.0, "d": 0.5, "h": 1.2, "requires": ["p1", "t1"], "op": "and"},
    {"x": 22, "z": -5, "w": 2.0, "d": 0.5, "h": 1.2, "requires": ["r1"], "op": "and"},
    {"x": 22, "z": 15, "w": 2.0, "d": 0.5, "h": 1.2, "requires": ["p2", "r2"], "op": "and"}
  ],
  "backdrop": {"fog_start": 0.25, "fog_end": 6.0, "wall_fade": 0.8}
}
```

**Signal `mode` values:**
- `switch`: `"latch"` (toggle) or `"momentary"` (hold while pressed)
- `plate`: `"hold"` (weight required) — player or block
- `timer`: `"oneshot"` on trigger signal (runs for `seconds`, then expires)
- `sensor`: `"want": "dark" | "lit"` — continuous evaluation

**Gate `op`:** `"and" | "or"` over `requires` list. Empty `requires` = always open.

---

### 13.8 Integration notes for other sessions

- **Audio session:** Needs 4 new cues: `gate_open` (heavy hydraulic), `gate_close`, `plate_click` (pressure engage/disengage), `switch_thunk` (lever). Reverb zone: "machine room" (longer tail). No music track needed yet — reuse Room 2 ambience or add a machine-room bed.
- **Player/HUD session:** Do not touch `app.py`'s UI flow. The new level just needs to be in `ROOM_SEQUENCE` and dev-unlocked. No new HUD elements — signals/gates are diegetic.
- **Both:** The only shared file this work touches is `config.py` (to add the room to `ROOM_SEQUENCE`). I'll make that edit in Phase 7 with a handoff.

---

### 13.9 Phase plan recap

| Phase | Focus | Est. risk |
|---|---|---|
| 0 | **This document** — design lock | Done |
| 1 | Schema + parsing + validation (`level.py`) | Low |
| 2 | Signal runtime + gates (lab room `_lab.json`) | **High** — feedback loops, lightmap signature |
| 3 | Aimable lamp (rotate via grab) | Medium |
| 4 | Visuals + audio hooks | Low–Medium |
| 5+6 | Level content + validator branch | High (iteration) |
| 7 | Integration, dev-unlock, live test | Low |

**Next:** Phase 1 — implement the schema, parsing, and loud validation in `src/lightbender/game/level.py` and `docs/LEVEL_FORMAT.md`. Then a tiny lab room to prove the data loads.

---
## 14. App icon — "beam-cut grid" (2026-12-10)

**The mark:** a warm amber lamp cone on a near-black rounded tile, a black
lighthouse cut straight out of the cone, and the 45° floor grid visible only
inside the light. Three shapes, no text, no ring, no badge.

**Why this and not a lighthouse glyph:** the game is not "look at the
lighthouse", it is "the light is the hazard and you are the absence in it". A
white tower with a beam says *beacon*; a black tower standing in a warm cone
says *shadow inside light*. The tower is a hole in the lamp, which is the
game's thesis in one silhouette.

**Why the grid:** the floor grid already exists as a shader mode and it only
exists where light falls. Using it as the icon's texture (D's language) ties the
mark to the renderer instead of decorating it. It is drawn at a fixed absolute
width, so it averages away below ~48 px and never muddies the 16 px read.

**Value structure:** bright only. A near-black version reads as an empty
rounded square on a dark Windows 11 taskbar and disappears in the store grid.
The amber cone is the silhouette; the tower is the notch inside it. A quiet
treatment remains possible later as an in-game title/pause emblem, using the
same geometry with the values flipped.

**Spec:** all geometry lives in `src/lightbender/engine/icon.py` as normalised
0..1 coordinates on a 512-design-unit tile (cone apex behind the lantern,
tapered tower, lantern block, lit slit, 45° grid at `GRID_STEP`/`GRID_HALF`,
tile radius `88/512`). Colours are the material roles: field `#05070B`, amber
ramp `#FFBB74 → #744620`.

**Surfaces:** runtime window icon (`glfw.set_window_icon`, sizes 16/24/32/48/64),
generated PNGs and a 7-entry `.ico` via `tools/make_icon.py` into `build/icon/`
(gitignored — regenerate, do not commit), and any future store capsule that
composites the 1024 PNG.

**Rejected:** keyhole/halo/diamond-plinth/diamond-lantern blends (lost the
lighthouse), the base ring (reads as a bubble, gone at 16 px), a white
lighthouse tower with a beam (reads as "beacon", contradicts the hazard), and
the refraction mark (best pure logo, but advertises a mechanic the game does not
have).
