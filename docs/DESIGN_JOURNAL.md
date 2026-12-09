# Design Journal — Light-Bender

Working record of design thinking: decisions, alternatives we rejected, and ideas
that are **not implemented yet**. `PLAN.md` §6d stays the locked visual spec;
this file keeps the *reasoning* so a future session can pick a thread back up
without re-litigating it.

Status tags: **[locked]** = decided, **[wip]** = being built, **[idea]** = not
scheduled, **[parked]** = deliberately deferred, **[open]** = needs a decision.

---

## 1. The problem we are solving

The first build shipped four rooms. Playing it felt thin:

- Four rooms is too small for the game to feel finished.
- Each room was one gesture: "one thing and I'm in the next room". No room asked
  the player to plan, recover from a wrong placement, or combine two ideas.
- Shipping every level is optional, but the game must feel **complete and fun**,
  not slapped together.

Target model: **Monument Valley** — a handful of authored chapters, each with
several puzzle steps, a clear visual idea, and a mechanic that returns later in
harder combinations. A 2–3 beat tutorial chapter is fine; after the tutorial,
mechanics must recur.

**One-level-first polish lock (2026-12-08):** Before designing or tuning further
rooms, focus on **one level (`room01.json`)** until every core detail feels
right—the player look/cloak feel, fog & map-edge blending, controls (bolt, dash,
grab), and basic UI. Only expand to subsequent rooms once this single-room
vertical slice feels cohesive and intentional.

---

## 2. Core loop and verbs

Five verbs until Gate 5: **move, aim, bolt, grab/slide, dash**. Rotation is a
modifier of grab, not a sixth verb.

The loop is: read the light → decide where the dark should be → move a caster
(block) or remove a lamp → walk the dark. Exposure is both health and ammo:
standing in light drains the same meter that pays for bolts and dashes.

Design consequence: **darkness is the resource, and blocks are how you make it.**
Every puzzle is some arrangement of "put a solid thing between a lamp and the
floor you need".

---

## 3. Puzzle grammar — the operation is the design unit

The old rule was "one shadow shape per room". That is an *object* rule and it
made rooms thin: once the shape was made, the room was over. Replaced by an
*operation* vocabulary. A room is a sequence of operations, and the room card
names the operation, not the verb.

| Operation | Meaning | Example beat |
|---|---|---|
| **Cover** | Put a caster between a lamp and a spot you must stand on | Block slides into a beam; a dark pocket appears |
| **Join** | Make two shadows touch so the dark is continuous | Block shadow meets a wall shadow at a wall end |
| **Aim** | Point a lamp (or a shatter) at the place you need dark | Rotate a prism so the beam sweeps the exit |
| **Extinguish** | Remove a light source for good | Bolt a lamp; the room goes dark |
| **Cross** | Traverse a gap that is only safe while a shadow is held | Dash between two shadow islands |
| **Combine** | Two of the above in one committed arrangement | Shadow a doorway, then shatter the lamp behind it |

Rules of thumb agreed so far:

- **[locked]** Drop "one shadow shape per room". The unit is the operation.
- **[locked]** Tutorial rooms: 2–3 beats. Later rooms: 4–5 beats.
- **[locked]** After the tutorial, every room uses at least two operations.
- **[locked]** Room cards name the operation ("Join the shadows"), not the verb
  ("Slide the block").
- **[idea]** A later "mastery" room may ask for the same operation three times
  under time pressure, instead of adding a new one.

---

## 4. Room briefs

### Room 1 — "Awakening" (shipped)
Teaches **cover** in its simplest form: one lamp, one block, one dark corridor.
Kept as-is for now; it is the tutorial's first beat and it works.

### Room 2 — "The Lever" → candidate "The Seam" **[wip]**

**Why replace it.** The shipped room is a one-cell nudge: the block starts
grabbable at spawn and the whole puzzle is `(-5,4) → (-5,5)`. The player does not
learn anything about *why* the shadow works. It also has a hint that says "across
the chamber" for a one-cell move.

**The idea.** A broken wall with a doorway; a lamp pours a beam through it. The
beam splits the far side into west and east dark, and the doorway itself is the
only crossing — but it is lit. A block placed in the beam *before* the doorway
cuts a dark seam straight through the opening. The player walks the seam and is
through.

This teaches the real rule of the game: **a block in a beam makes a shadow you
can walk in**, and the shadow is a place, not a decoration.

**Design v2 (validator-passed 2026-12-02).** 30 × 24 room. Interior wall on
`z = 0` with a 4 u gap centred on `x = 0`. A lamp at `(0, -9)` fires straight
north through the gap: 30° cone, range 22, **armored** (`shatterable: false`).
The player spawns far east in the dark at `(12, -9)`; the exit is the far
north-west at `(-8, 9)`. A 3 × 1 plank starts in the dark at `(-4, -4)`; the
player walks to `(-3, -3)`, grabs, and slides it to `(-2, -2)`. The plank's
shadow covers the doorway's west half; the seam is the strip from `x = -2` to
`x ≈ -1`. Validator: no-move dark route none, no dash route, no bolt bypass,
solved route 37.0 u / 6.85 s, full-dark replay at exposure 100 and 60.

**Why this geometry.** Three failed shapes came first:

1. *Angled beam through the doorway.* The block could sit off the walking line,
   but the beam crossed the gap at a shallow angle, so the lit band was under
   1.5 u deep and a single dash cleared it. `_route(..., dash=True)` found a
   bypass through the wall's shadow sliver.
2. *Narrow 2 u gap.* Removed the walkable sliver but not the dash: the dash only
   needs a dark landing, and the wall always throws a dark wedge beside the gap.
3. *Straight beam, block in the doorway.* The block filled the opening it was
   supposed to shadow.

The passing shape is the third with the block **offset** to one side of a wide
doorway: the plank shadows the west half, the east half stays lit, and the player
walks the shadow *beside* the plank rather than through it. The lit crossing
stays ~4 u thick, so no 4.5 u dash can clear it. General rule for seam rooms:
**shadow a wide opening partially, and keep the walking lane beside the caster,
not behind it.**

**Beat list (4):**
1. Spawn in the dark east half; see the beam standing in the broken wall; the
   direct line to the exit is lit.
2. Walk the long dark way around the lamp (south, then west) to the doorway.
3. Find the plank; slide it once into the beam; the doorway's west half goes
   dark.
4. Walk the seam through the doorway, then the dark north-west route to the exit.

**Open on this room:** the 37 u route is 6.9 s of pure walking plus the manual
slide — check in a live playtest whether that reads as "a journey" or "a chore".
If it is a chore, shorten the spawn-to-plank leg before touching the seam
geometry. A second beat (drag the plank once more to widen the seam for a
side pocket) is possible but not needed for the tutorial.

### Room 3 — "The Dial" (shipped)
**Aim** + **extinguish**: rotate the prism so the beam stops covering the route,
then bolt the lamp. Existing validator passes. The 4 s window is not the binding
constraint.

### Room 4 — "The Sweep" (shipped)
**Cross** under a moving light: a sweeping cone, shadow islands, and a dash
route. Validated at sweep t = 0/3 s and a six-phase probe at 0.20 rad/s
(43.8 u, 2 dashes, 7.43 s, 0 lit cells). The money-shot rehearsal is still open.

### Room 5 — "The Gate" **[open]**
Intended **combine** finale (block + bolt/shatter + dash). The NIM agent's route
was rejected by the engine: first slide clamps, Block 1 is out of grab range,
and a claimed dash starts inside a wall. The current `levels/room05.json` is an
unvalidated draft outside `ROOM_SEQUENCE`. Redesign is deferred until the level
direction is settled.

### Chapter shape **[open]**
How many chapters/rooms total is undecided. Working assumption: tutorial chapter
= Rooms 1–2 (or 1–3), then chapters of 3–4 rooms that revisit the grammar in new
combinations. Not committed.

---

## 5. World backdrop — the drowned lighthouse **[locked]**

The world outside the play space is a drowned lighthouse in a deep-slate basin:

- wide, still black water / wet stone floor at the basin edge;
- distant **drowned fragments** — broken towers, arches and stair stubs half in
  the water, low-contrast silhouettes;
- **suspended mist** layers between the fragments for depth separation;
- a **cool rim light** on the far architecture, so the void reads as a place and
  not as a black clear-colour.

Rules: it is backdrop only. It never affects `is_lit()`, exposure or collision,
and it never adds a second light source to the gameplay lightmap. All geometry
and texture stay procedural (RULES B.14). The first-pass visual is locked to
cold slate with suspended mist layers and mirror-black water; future chapter
palette swaps remain unscheduled.

**Why it matters for level design:** the backdrop is what makes a room read as a
place. Rooms currently end at a wall; the basin should be visible over/through
the low walls so each room feels suspended in the same world.

---

## 6. Character feel **[locked direction, detail open]**

- A faceless **shadow phantom**, not a humanoid. No eyes or legs; use a clear
  forward cowl (+Z at facing 0) and a grounded, tapering body rather than a
  fabric robe.
- **2026-12-10 visual revision:** remove the detached crescent mantle entirely;
  its aim-following arc distracted from the silhouette. Keep the avatar
  modestly larger than the previous pass, with a readable ash-silver edge and
  only the tight floor shadow attached beneath the body.
- The shadow stays deep ink (`#05070B`). No detached movement-wake circles,
  floating shards, decorative arc, or cyan player glow.
- Exposure damage should fray/erase the shadow from the hem upward. Keep only a
  very small warm trace while the player is actually taking damage; no broad
  orange fire, flicker, or embers.
- The shot is a faceted **void shard** with a restrained muted-violet/ash rim
  and short dark afterimages, not a bright cyan projectile. Its gameplay effect
  and timing remain unchanged.
- Movement should not leave separate circular floor-wake stamps. The small
  shadow pool remains attached directly beneath the body.
- No floating cyan blocks or crown above the hood; the exposure response stays
  on the shadow fray and subtle ring, not on facial features or bright cloth.
- Base footprint ≤ the 0.35 u collision radius.
- The player never casts a shadow (RULES C.27). Self-cover would break the
  lightmap truth.
- **Shadow-sense** is cosmetic: a soft quadratic proximity lift on non-floor
  geometry, radius 5.0 u (5.5 is a one-line fallback), `F3` toggles it. It must
  never imply "safe" — the real safe zone is only `is_lit() == false`.
- Still open: shoulder flare, hood proportions, chest core, cloak sway/bob, dash
  trail.

The feel target: a quiet, slightly wrong thing moving through a place that is
afraid of the light. The silhouette and void-shot read come before animation.

---

## 7. The guard **[parked]**

Parked as "Topic 3" until the level grammar settles. Simplest version, not
combat:

- a **slow patrol** (waypoints from JSON, ~2 u/s) carrying a **small light cone**
  (40°, 6 u, amber);
- the cone is a *shadow source*, not a damage source: it changes where the dark
  is, and the player solves around it;
- alert state = pause 0.5 s + brighten, no chasing;
- one patrol in one room only, as a proof of concept.

Explicitly **not v1** (RULES C.22): no guards until Gate 5. The `Hazard` seam in
`contracts.py` stays intact so this can be added without touching the shadow
system.

---

## 8. Engine constraints that shape design

These came out of reading the engine and building the probe. They are the
"physics" of the puzzle grammar — design against them, not against intuition.

1. **The truth is 2D, binary and infinite-height.** A point is lit iff it is in a
   lamp cone and not in any caster shadow. Walls are full-height occluders at
   1.2 u. No over/under, no penumbra damage, no player radius in `is_lit_at`
   (only the centre is tested, so a body can overlap a lit fringe).
2. **Only blocks are movable dark.** Walls are static; lamps are static (except
   sweeps). A room's dark topology changes only when a block moves or a lamp is
   shattered.
3. **The 1 u block lattice vs 0.5 u walls.** A block cannot sit flush against the
   long side of a half-thickness wall: the wall face is at `k ± 0.25`, so the
   adjacent cell either overlaps or leaves a **0.25 u light slit**. Sealed joins
   need wall ends, 1 u-thick walls, or half-integer wall faces.
4. **Grab has no line of sight.** `try_grab` only checks distance (1.6 u) and the
   cursor. You can grab through a wall. The design must not rely on "the player
   can't reach it" unless geometry also blocks the grab cell.
5. **Grab is instant and clamped.** `update_grab` teleports the block to a
   snapped cell within `1.6 + 0.5 = 2.1 u` of the player. There is no tween, so a
   "push it across the room" beat is really N discrete placements with a walk
   between each. Budget them.
6. **The caster blocks its own shadow entrance.** A block in a doorway shadows
   the doorway but also fills it. Seam rooms therefore shadow a *wide* opening
   partially and put the walking lane beside the caster, not behind it.
7. **Bolt range is finite: 0.6 s × 22 u/s = 13.2 u.** A lamp farther than that
   from any reachable cell cannot be sniped.
8. **Lamps are shatterable by default (`shatterable: true`), and shattering
   only ever adds dark.** A shatterable lamp is a *bypass* for any shadow puzzle
   unless it is out of bolt range, lacks line of sight, or is explicitly marked
   armored (`"shatterable": false`, introduced in Room 2 "The Seam").
9. **The validator's route is dark-only.** `_route` accepts a path only through
   clear, unlit 0.5 u nodes, with a 40-point dash penalty. `_replay_path` is the
   exposure truth. A room "passes" only if the no-action route is absent and the
   solved route survives exposure 100 and 60.
10. **Exposure budget.** 100 max, −30/s in light, −8/s penumbra, +30/s in shadow
    after 0.6 s. A full-light crossing costs 30 exposure per second; a bolt costs
    8, a dash 18. "Cross the lit strip" is affordable, "walk the lit corridor" is
    not.

---

## 9. Open questions

- **[open]** Chapter/room count and whether Rooms 1–2 or 1–3 are the tutorial.
- **[open]** Guard rules (§7) — confirm "light cone, no chase" before building.
- **[resolved 2026-12-09]** Audio: design answers collected (see §12).
- **[open]** HUD/lore: needs its own design discussion; current copy is
  placeholder.
- **[open]** Do we accept lamp-sniping, or add a "lamps are armored / out of
  range" rule to the level format?
- **[open]** Whether "The Seam" is the right Room 2 or should be Room 3, with a
  shorter teach-first room before it.

---

## 11. Backdrop locked — cold slate (2026-12-02)

**Palette:** deep blue-grey stone (#0B0E16 floor, #1B2430 grid), black water, amber
(0.95, 0.65, 0.25) is the only warmth — lamps, exit pulse, ruin rim highlights.
The player remains deep obsidian with a restrained ash edge; there are no eyes or
cyan glow. The selected treatment is
**suspended mist layers + mirror-black water** with a restrained amber catch at
the basin edge and a cool rim on distant fragments. Mist drift and water ripple
are subtle, procedural, and backdrop-only (never feed `is_lit()` or exposure).

**Implementation:** `shaders/core/backdrop.{vert,frag}` rendered first in the
geometry pass on a camera-relative far-plane quad, with depth testing/writes
disabled for the pass and restored before room geometry. Its horizon is derived
from the camera and the world-Y=0 basin plane instead of a fixed screen row.
Low walls (1.2 u) let the basin/ruins show through the open view. Time uniform
is driven by `App.time` (fixed 1/60 steps). `F2`/`F3` unchanged — backdrop is
pure cosmetic.

**Fog model (2026-12-03, signed off):** the backdrop is a near-black abyss
with world-anchored radial fog. Each view ray is projected onto the `y=0`
ground plane for fog *density*: fog starts at `fog_start` (fraction of the room
half-extent) and becomes opaque `fog_end` units past the bounds, so the room
centre cannot see the far basin and fog thickens outward. The wisp *texture* is
sampled on a fixed-height mist layer (`y=3`) instead, so it has true world
parallax: the pattern slides with the world as you walk instead of riding the
camera. The fog itself is five rotated, domain-warped value-noise octaves biased
toward the higher frequencies, so it reads as fine drifting grain rather than a
flat sheet or large value-noise cells; wisp strength grows with radial distance.
Under it sits a world-anchored near-black water plane (ray/plane intersection,
ripple textured in world XZ) that the fog melts into at the horizon. The old
screen-space "ruins" rectangles were deleted: they were `v_uv`-based,
camera-locked, and read as random props rather than distant architecture.
Distant silhouettes, if wanted later, must be world-space.

**Fog model update (2026-12-08, level-anchored curtain):** live review rejected
the old model for four reasons. The amber `horizon_catch` read as a leftover
yellow ring. The near water was much darker than the fog, so it read as a dark
disc inside that ring. The upward-ray density used
`camera.xz + ray.xz * BASIN_RADIUS`, so the fog ring followed the player. And
the wisp texture sat on a 3 u mist layer, producing ~96 px of screen slide for a
1 u walk, which read as the pattern moving opposite to the player. The
replacement samples the whole backdrop on a **level-anchored ground plane**:
the plane distance still comes from the camera height for correct perspective,
but the pattern origin is the room centre, so a player step does not translate
the grain. The locked 52-degree camera means the visible backdrop is mostly that
water/fog plane, not a sky band, which is why the old amber "horizon" and the
dark water disc appeared mid-frame. The fog and water share that coordinate
frame. The fog is
five-octave domain-warped noise with a wide `ABYSS..MIST` colour range, so it
reads as many small parts rather than one flat sheet. The water fades into the
same fog by `fog_end`, removing the dark disc. The amber term is deleted. Walls
(IDs 10-99 only) fade at the top and on their outer edge to the same mist
colour, so the silhouette dissolves into the fog; the shadowed floor stays
exactly black (B.17). `fog_start` now means units outside the bounds (default
0.25) and `fog_end` units outside (default 6.0). The composite dither and the
post-composite review rule are unchanged.

**Dark-gradient banding (2026-12-03):** the final composite is so dark that an
8-bit framebuffer exposes only ~24 levels across the whole backdrop, turning the
smooth radial falloff into large contour plates that look like fake geometry.
The composite now adds sub-LSB interleaved-gradient-noise dither, masked by
luminance so an exactly-black shadowed floor pixel stays exactly 0 (RULES B.17).
Visual review must use the post-composite back buffer, not the HDR preview:
`tools/capture_frame.py` reads the pre-composite target and is brighter than the
live image. `tools/verify_fog_world_anchor.py` moves the player 1u (the camera
follows 1:1) and phase-correlates two backdrop-only captures; on the `y = 0..-0.8`
world-anchored plane, a `~25..85 px` shift (`WORLD_ANCHORED`) matches the floor
projection (0 px = camera-locked regression; >85 px = elevated foreground slide).

**Future per-chapter shifts:** the journal notes we may swap palettes for an
epilogue or late chapter (petrol teal, warm dusk, near-mono), but cold slate is
the baseline for the main journey.

**Validation:** `main.py --selftest` → `SELFTEST_OK frames=120
edge_coverage=1.32%`; all 9 unit tests pass; `tools/validate_level.py` Rooms 1
and 2 PASS. Variant-only captures cover 4 mist × 4 water × 3 camera positions;
full live visual playtest remains open.

---

## 12. Session log

- **2026-12-02** — Design direction locked: operation grammar, beat budget,
  room-card wording, guard parked, Room 5 deferred. "The Seam" chosen as the
  Room 2 candidate; probe confirmed a diagonal beam through a doorway is the
  only arrangement that yields a dark route on both sides of the wall.
- **2026-12-02** — "The Seam" rebuilt and validator-passed. Three geometries
  failed the dash/self-block checks before the centred-beam, offset-plank version
  passed (37.0 u, 6.85 s, 0 lit cells, replays at 100/60). The lamp is armored
  (`shatterable: false`) because every shatterable lamp in a shadow room is a
  bypass. Room 2's validator branch is now a real beat check (dark stand cell,
  grab, single placement, route duration, replays) instead of the old `(-5,5)`
  nudge.
- **2026-12-02** — Backdrop locked to cold slate. Shader renders at infinite
  depth behind room geometry; low walls frame the drowned basin and distant
  ruins in every room. Subtle mist drift and water ripple driven by `App.time`.
  Future chapter palette swaps noted but not scheduled.
- **2026-12-02** — First backdrop pass refined to a camera-relative far-plane
  quad with a world-Y=0 basin horizon. Selected suspended mist layers and
  mirror-black water after variant captures; live visual room review remains.
- **2026-12-03** — Live review rejected the bright backdrop and the screen-space
  "ruins" rectangles. Reworked the shader to a near-black abyss with
  world-anchored radial fog (starts just inside the perimeter, thickens past the
  bounds) built from five rotated, domain-warped noise octaves on a fixed-height
  mist layer, and added a world-anchored near-black water plane under it.
  `fog_start` redefined as a 0..1 fraction of the room half-extent; `fog_end`
  remains units beyond the bounds. Added composite dithering after discovering
  the dark gradient banded into fake-looking plates at 8 bits. The world-anchor
  test (1 u camera move) now measures ~96 px of fog shift, confidence 0.998.
- **2026-12-08** - Replaced the world-parallax fog with a level-anchored ground
  plane after live review: removed the amber horizon ring and the camera-centred
  density ring, matched the water to the fog base, and blended wall tops and
  exterior edges into the mist. The fog no longer slides opposite the player;
  the stability check now expects a near-zero screen shift instead of ~96 px of
  parallax.
- **2026-12-08 (Gemini audit & fix)** — Diagnosed why the 2026-12-08 fog was not
  anchored to the map: `water_xz` used `room_center + ray.xz * dist` (ignoring
  `uCameraPos.xz`), locking both grain and `rect_sdf` to the screen, and both
  `backdrop.frag` and `geometry.frag` had a `uRoomBounds` swizzle bug
  (`(xy + zw) * 0.5` instead of `(x+y, z+w) * 0.5`). Fixed world-anchoring on
  `y = 0` (mist + bounds) and `y = -0.8` (sunken basin water + deep mist),
  softened mist-faded wall silhouettes in `edge.frag`, added explicit MRT output
  to `backdrop.frag`, wired `App.__init__` backdrop loading, `F5` backdrop
  reload, `F4` backdrop toggle (`RULES.md` B.19), strict `level.py` backdrop
  validation, and light-grey player eyes.
- **2026-12-08 (Room 1 feel pass)** — Locked **one-level-first** polish focus.
  Removed floating blue bolt-core cubes from above the player's head, rebuilt
  the player lower (~1.02 u) and darker with a floor-hugging cloak pool and
  dash afterimage trail, blended map edges (trimmed protruding floor shelf,
  faded perimeter grid lines, added perimeter mist hug), upgraded the
  shadow-bolt to an oriented mid-height shard with a 3-segment trail, and
  hardened dash (mid-path wall check, cursor-aimed standing dash, removed
  accidental exit-disc fizzle flash).
- **2026-12-08 (Living Shadow Wisp redesign)** — Dropped the old hooded-cylinder
  placeholder completely. Locked a Monument-Valley-inspired **living shadow
  wisp**: a low (~0.68 u) swept-back shadow crest emerging from a soft,
  edge-free shader-driven **living cloak aura** (`mode = 2`) that pulses in idle
  and stretches behind movement/dash. Fixed the root cause of the player not
  blending into darkness (shadow-sense was applying 100% blue-grey lift at
  `sense_dist == 0` on the player itself). Made the ultra-thin exposure ring
  fade out completely at 100% exposure for zero UI clutter in safe shadow.
- **2026-12-08 (12-point player design locked & built)** — Replaced the wisp
  blob with a minimalist *Monument Valley* / *Journey* robed shadow (~0.84 u
  tall, no eyes): crisp 8-sided cloak, 5-segment physics trailing scarf with a
  pale ash-silver glowing edge, 8 low drifting shadow shards (rising burning
  embers in light), and real-time shader-animated curling floor tendrils
  (`mode = 2`). Added dedicated ink & burn shader (`mode = 3`) so the core
  stays matte black ink in light while edges/hem sear hot amber-white. Idle
  settles into the floor after 0.45 s; crest points toward cursor aim; dash
  collapses into a flat shadow streak; exposure ring stays hidden above 88%.
- **2026-12-08 (Monument Valley minimal UI & chapter flow)** - Locked and built
  the D6/D0 UI flow: slow dark Title screen (`LIGHT-BENDER / THE LAST
  LIGHTHOUSE`) with pulsing geometric diamond cue (no `"PRESS ENTER"` text) ->
  smooth fade to Level Intro Curtain (`I AWAKENING` + whisper, starts dark and
  lightens gently to reveal the room, waits for click) -> active play with zero
  persistent bars, a single minimal top-left `||` pause glyph opening a `56 px`
  top bar (`X`, `RESTART`, `SOUND`, right-side `LEAVE LEVEL` / `QUIT`), an
  interactive/damage-aware minimal reticle, and a horizontal architectural
  Levels Menu (`CHAPTERS`) unveiled after Room 1.
- **2026-12-08 (clean title, crane reveal & ESC navigation)** - Removed the live
  level from behind the title and chapter menu. The title is now a pure slate
  (`TITLE_VEIL = 1.0`) with only the wordmark, subtitle, and breathing diamond.
  Clicking it starts a `1.6 s` crane-down reveal: the camera starts `6 u` high,
  the veil lifts from `1.0` to `0.30`, and the chapter card (`I AWAKENING` +
  whisper) fades in, then auto-advances after `2.8 s` (click skips). `ESC` is
  now menu navigation rather than a direct quit: play -> pause bar, pause ->
  resume, chapter card -> its origin screen, Chapters -> clean title, title ->
  pause/quit bar. The pause bar, chapter menu, and title hide the world and the
  shader reticle. Transition fades slowed to `2.0 / s`, and the exit-clear fade
  now guards `_fade_dir == 0` so the exit cannot re-fire every frame.
- **2026-12-08 (icon pause bar & settings modal)** - Replaced the pause bar's
  text buttons with six procedural line icons (`UiShapes`: X, restart ring,
  gear, leave door, power) and drew labels only on hover in the bitmap font, so
  the bar stays a single architectural hairline in play. Added a centered
  Settings modal over a `0.62` veil: master-volume slider (drag or Left/Right),
  mute and VSync toggles, three display-mode chips (windowed / borderless /
  fullscreen), resolution and refresh steppers, and a BACK row. Display changes
  apply immediately through `engine.window.apply_display_settings()` and the
  render targets resize in place; every change persists to
  `%APPDATA%\Light-Bender\settings.json`. First launch defaults to borderless
  fullscreen at volume `0.8` with VSync on; `LIGHTBENDER_WINDOWED=1` keeps
  selftest and capture tools in a window. The 5x7 atlas has no `%` glyph, so
  the volume readout is a bare integer. ESC closes the modal one layer at a
  time, and QUIT now opens a YES/NO confirmation strip instead of closing the
  window on the first click.
- **2026-12-09 (Audio design locked)** — Collected 12 design answers from the user,
  resolving the "10+ questions" gate. Key decisions:
  * **Aesthetic:** Ethereal mystery — sparse, harmonic, otherworldly.
  * **Diegetic/UI:** Hybrid — context-dependent (bolts/dash diegetic, menus abstract).
  * **Music:** Room-specific themes (5 rooms) + title track + ending track.
  * **Ambient:** Room-specific beds (water, wind, machinery per room).
  * **Exposure coupling:** Low-pass filter + pitch shift as exposure drops; no heartbeat.
  * **Bolt vs Shatter:** Differentiated by tail (bolt = electric crack decay; shatter = resonant glass ring).
  * **Spatialization:** Reverb zones per room area + slight distance attenuation; mostly center.
  * **Dynamic range:** Balanced — cues and ambient close in level.
  * **Missing cues:** Only important/subtle (block slide, wall hit, exit pulse); no footsteps.
  * **Format:** 48kHz stereo, no size limit; deterministic seed retained.
  * **Accessibility:** Minimal visual (HUD exposure ring + bolt core diamonds); mute silences all.
  * **Timbres:** No preference — synthesis driven by aesthetic.
  Next: rewrite `tools/gen_audio.py` for 48kHz, room-specific ambiences/music, exposure-coupled synthesis, and reverb modeling.
- **2026-12-10 (Player readability & exposure arc)** — Moved the thin exposure
  indicator from the player to a screen-space arc around the cursor, retaining
  its hidden-at-safe-exposure behavior and remaining-meter meaning. At light
  boundaries, the character stays visible while only the floor shadow pool is
  clipped to the dark region. Player light/danger uniforms are synchronized
  when loading or restarting a room so the intro uses actual spawn lighting.
