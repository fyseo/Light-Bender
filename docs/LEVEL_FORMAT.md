# Level format

One UTF-8 JSON object per room, loaded by
`lightbender.game.level.load_room(path)`. All coordinates are **world units**
(feet positions at `y = 0`), `+X` right, `+Z` toward the camera, `+Y` up.
Angles on disk are **degrees**; `angle_deg` is CCW around `+Y` and must be a
multiple of 15. `bounds` is `[xmin, xmax, zmin, zmax]`. Every field below is
**required** (an empty list is still required).

## Top level

| Field | Type | Units | Meaning |
|---|---|---|---|
| `name` | string | — | Room title (`"Awakening"`). |
| `hint` | string | — | One-line clue shown to the player. |
| `bounds` | `[float, float, float, float]` | world units | Playable rectangle: `xmin, xmax, zmin, zmax`. Requires `xmin < xmax` and `zmin < zmax`. |
| `spawn` | `[float, float]` | world units | Player start centre `[x, z]`; must lie inside `bounds`. |
| `exit` | object | — | Exit disk, see below. |
| `walls` | array of objects | — | Static walls, see below. No upper limit; Room 1 uses 7. |
| `blocks` | array of objects | — | Movable blocks, see below. At most `MAX_CASTERS` (8). |
| `lamps` | array of objects | — | Static spotlights, see below. At most `MAX_LAMPS` (6). |
| `signals` | array of objects | — | **Optional.** Signal sources (plates, switches, sensors, timers) that drive gates. Max 32. |
| `gates` | array of objects | — | **Optional.** Conditional walls that open when their required signals are satisfied. Max 32. |

### `exit`

| Field | Type | Units | Meaning |
|---|---|---|---|
| `x` | float | world units | Exit centre X. |
| `z` | float | world units | Exit centre Z. |
| `radius` | float | world units | Exit trigger radius; must be `> 0`. |

`(x, z)` must lie inside `bounds`.

### `walls[i]`

| Field | Type | Units | Meaning |
|---|---|---|---|
| `x` | float | world units | Wall-box centre X. |
| `z` | float | world units | Wall-box centre Z. |
| `w` | float | world units | Width along X; must be `> 0`. |
| `d` | float | world units | Depth along Z; must be `> 0`. |
| `h` | float | world units | Height along Y; must be `> 0`. Use `1.2` for low play-space walls. |

Each wall box must be **fully inside** `bounds`, and wall boxes must not overlap
each other (touching edges are allowed).

### `blocks[i]`

| Field | Type | Units | Meaning |
|---|---|---|---|
| `x` | float | world units | Block centre X. |
| `z` | float | world units | Block centre Z. |
| `w` | float | world units | Footprint width along local X; must be `> 0`. |
| `d` | float | world units | Footprint depth along local Z; must be `> 0`. |
| `angle_deg` | float | degrees | Rotation around the centre; must be a multiple of `15`. |

The rotated 4-corner footprint must be **fully inside** `bounds`. Blocks are the
only *movable* floor casters and count against `MAX_CASTERS`; walls are static
floor casters too, so a wall between the player and a lamp blocks that lamp's
light.

### `lamps[i]`

| Field | Type | Units | Meaning |
|---|---|---|---|
| `x` | float | world units | Lamp floor position X. |
| `z` | float | world units | Lamp floor position Z. |
| `dir` | `[float, float]` | — | 2D aim direction `[dx, dz]`; must be non-zero and need not be unit length. |
| `cone_deg` | float | degrees | **Full** cone angle; must be `1 .. 360`. |
| `range` | float | world units | Floor reach; must be `> 0`. |
| `color` | `[float, float, float]` | linear RGB | Three channels, each in `0 .. 1`. |
| `shatterable` | bool | — | Optional, default `true`. `false` makes the lamp armored: bolts pass through and it can never be extinguished. Use it when a room's solve depends on the lamp staying alive. |
| `aimable` | bool | — | Optional, default `false`. `true` makes the lamp rotatable by the player (RMB grab + wheel). |
| `aim_arc_deg` | float | degrees | Optional, default `120`. Total angular arc the lamp can sweep when aimable. Must be `0 .. 360`. |
| `aim_speed_deg` | float | degrees/s | Optional, default `90`. Rotation speed when aimable. Must be `> 0`. |

`room_cones` converts each lamp to `shadow_volume.Cone(pos, dir, cone_deg, range)`.
`room_casters` returns every wall footprint and every starting block footprint
as CCW convex polygons in XZ.

## Optional sweeping lamps

Static lamps retain the existing fields. A lamp becomes sweeping by adding:

| Field | Type | Units | Meaning |
|---|---|---|---|
| `sweep_deg` | float | degrees | Total angular sweep around `dir`; `0` means static |
| `sweep_speed` | float | radians-like phase units/s | Required and positive when `sweep_deg > 0` |

Sweeping lamps oscillate around their base direction. The cone direction and
rendered floor truth use the same lamp state. No external art, downloaded
textures, or compatibility OpenGL path is added for sweep visuals.

---

## Optional signals (mechanics layer)

A **signal** is a named source of boolean state that can drive **gates**. Signals
are evaluated continuously (or on trigger for timers) and have no direct visual
representation — they are wired to gates via their `id`.

| Field | Type | Units | Meaning |
|---|---|---|---|
| `id` | string | — | **Required.** Unique identifier referenced by gates. |
| `type` | string | — | **Required.** One of `"switch"`, `"plate"`, `"sensor"`, `"timer"`. |
| `x` | float | world units | Centre X (for plate/sensor/switch). Default `0`. |
| `z` | float | world units | Centre Z (for plate/sensor/switch). Default `0`. |
| `radius` | float | world units | Interaction radius (for plate/sensor/switch). Default `1.0`. Must be `> 0`. |
| `mode` | string | — | Behaviour variant. Switch: `"latch"` (toggle) or `"momentary"` (hold). Plate: `"hold"`. Timer: `"oneshot"`. Default `"hold"`. |
| `want` | string | — | Sensor only: `"dark"` (true when point is unlit) or `"lit"` (true when lit). Default `"dark"`. |
| `seconds` | float | seconds | Timer only: duration the signal stays true after trigger. Default `4.0`. Must be `> 0`. |
| `trigger` | string | — | Timer only: signal `id` that starts the timer. Required for timers. |

Signal semantics:

- **Switch (`"switch"`):** Wall-mounted lever. `"latch"` toggles on/off each activation; `"momentary"` is true only while the player interacts.
- **Plate (`"plate"`):** Floor pressure disc. True while a block **or the player** stands within `radius`. False otherwise.
- **Sensor (`"sensor"`):** Light-level rune. Continuously evaluates `is_lit_at(x, z)`. `"dark"` = true when the point is in shadow; `"lit"` = true when lit. **Placement matters:** the sensor reads the *current* light truth, which excludes any gate it controls (to avoid feedback loops).
- **Timer (`"timer"`):** One-shot delay. When its `trigger` signal becomes true, the timer runs for `seconds`, then expires. Does not retrigger while running.

---

## Optional gates (mechanics layer)

A **gate** is a conditional wall box that participates in collision, shadow casting,
and the lightmap **only while closed**. When its required signals are satisfied
(`op = "and"` → all true; `op = "or"` → any true), the gate disappears from
the world, opening a passage.

| Field | Type | Units | Meaning |
|---|---|---|---|
| `x` | float | world units | Gate box centre X. |
| `z` | float | world units | Gate box centre Z. |
| `w` | float | world units | Width along X; must be `> 0`. |
| `d` | float | world units | Depth along Z; must be `> 0`. |
| `h` | float | world units | Height along Y; must be `> 0`. Use `1.2` for low walls. |
| `requires` | `[string, ...]` | — | **Required.** List of signal `id`s that control this gate. Empty = always open. |
| `op` | string | — | Logic over `requires`: `"and"` (all must be true) or `"or"` (any true). Default `"and"`. |

The gate box must be **fully inside** `bounds` and must not overlap other walls
(touching edges allowed). Every signal id in `requires` must exist in `signals[]`.

When closed, the gate is a full-height occluder for the lightmap and a solid
collision box. When open, it is removed from both. The lightmap signature
includes gate state, so opening/closing triggers an immediate rebuild.

---

## Optional sweeping lamps

Static lamps retain the existing fields. A lamp becomes sweeping by adding:

| Field | Type | Units | Meaning |
|---|---|---|---|
| `sweep_deg` | float | degrees | Total angular sweep around `dir`; `0` means static |
| `sweep_speed` | float | radians-like phase units/s | Required and positive when `sweep_deg > 0` |

Sweeping lamps oscillate around their base direction. The cone direction and
rendered floor truth use the same lamp state. No external art, downloaded
textures, or compatibility OpenGL path is added for sweep visuals.

---

## Optional backdrop

An optional `backdrop` object tunes the drowned-basin atmosphere per room. It is
**cosmetic only**: it never affects `is_lit()`, exposure, or collision.

| Field | Type | Units | Meaning |
|---|---|---|---|
| `fog_start` | float | world units | Distance **outside** the room bounds where the water fog begins. `0` starts at the perimeter. Clamped `0..20`. Default `0.25`. |
| `fog_end` | float | world units | Distance **outside** the room bounds where the fog is fully opaque. Clamped `0.25..40`; forced above `fog_start`. Default `6.0`. |
| `wall_fade` | float | world units | Height below the wall top (`0..1.2`) over which wall tops and exterior edges fade into the shared mist colour. `0` disables the top fade. Default `0.0`; Rooms 1-2 use `0.8`. |

The fog and water are world-anchored to the map plane (never camera-locked):
the primary mist layer and bounds distance field intersect `y = 0` so they move
1:1 with the floor and walls, while the sunken mirror-black basin water and
deeper mist layer sit at `y = -0.8` for subtle background depth parallax. The
water dissolves smoothly into the mist by `fog_end`, avoiding any dark disc or
amber ring. Perimeter walls fade into that same mist colour and soften their
exterior edge outlines when `wall_fade > 0`; shadowed floor pixels remain
exactly black (`RULES.md` B.17). Invalid `backdrop` field types raise
`LevelError` (`RULES.md` D.34).

```json
"backdrop": {"fog_start": 0.25, "fog_end": 6.0, "wall_fade": 0.8}
```

## Validation and limits

`validate_room(data)` raises `LevelError` with the offending field and value for:
missing keys, wrong types, spawn/exit outside `bounds`, walls or rotated block
footprints outside `bounds`, overlapping walls, more than `MAX_LAMPS` lamps or
`MAX_CASTERS` blocks, `cone_deg` outside `1..360`, `range <= 0`, a zero `dir`,
an out-of-range `color`, or an `angle_deg` that is not a multiple of 15.

Additional validation for new mechanics (Phase 1+):
- `signals[]`: max 32; each must have unique `id`; `type` must be valid;
  `mode`/`want`/`seconds`/`trigger` must match `type`.
- `gates[]`: max 32; must be inside `bounds`; `requires` items must reference
  existing signal `id`s; `op` must be `"and"` or `"or"`.
- `lamps[i].aimable`: boolean; if `true`, `aim_arc_deg` in `0..360`,
  `aim_speed_deg > 0`.

## Complete example: `levels/room01.json`

```json
{
  "name": "Awakening",
  "hint": "Light burns. Shadow is the only shelter.",
  "bounds": [-12.0, 12.0, -12.0, 12.0],
  "spawn": [-6.0, -6.0],
  "exit": {"x": 10.0, "z": 10.0, "radius": 1.4},
  "walls": [
    {"x": 0.0, "z": 11.75, "w": 24.0, "d": 0.5, "h": 1.2},
    {"x": 0.0, "z": -11.75, "w": 24.0, "d": 0.5, "h": 1.2},
    {"x": -11.75, "z": 0.0, "w": 0.5, "d": 23.0, "h": 1.2},
    {"x": 11.75, "z": 0.0, "w": 0.5, "d": 23.0, "h": 1.2},
    {"x": 4.0, "z": -8.0, "w": 5.0, "d": 0.5, "h": 1.2},
    {"x": 8.0, "z": 2.0, "w": 0.5, "d": 5.0, "h": 1.2},
    {"x": -4.0, "z": 6.0, "w": 5.0, "d": 0.5, "h": 1.2}
  ],
  "blocks": [
    {"x": 0.0, "z": -9.0, "w": 1.0, "d": 1.0, "angle_deg": 0}
  ],
  "lamps": [
    {"x": -11.0, "z": -11.0, "dir": [1.0, 1.0], "cone_deg": 60.0, "range": 30.0, "color": [1.0, 0.7, 0.36]}
  ],
  "backdrop": {"fog_start": 0.35, "fog_end": 5.0, "wall_fade": 0.8}
}
```
