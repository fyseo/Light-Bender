# Live Demo Script

**Status:** prepared as a rehearsal script, not a claim that a full live
playthrough has been performed. Timing and room-solution labels below are
unverified unless marked otherwise.

## Goal

Run the five-room sequence and show the shadow system, one verb per room,
the sweep/dash beat, and the final doorway. The script is designed for 60–90
seconds, but the [UNVERIFIED] timing is not a promise.

## Setup

From the project root:

```powershell
.venv\Scripts\python.exe main.py
```

Use a 1600×900 window if possible. If the window is not responsive or OpenGL
initialisation fails, follow the crash checklist below.
The game opens on a clean black title (no live level behind it). Click or press
`Enter` to start the camera crane-down reveal; the chapter card appears as the
room fades in, then auto-advances after a short hold (click to skip). `ESC`
opens the pause bar in play and backs out of the chapter card or Chapters menu.
The bar is icon-only (resume, restart, settings, leave, quit) and shows a label
when hovered; the gear opens a centered Settings panel for volume, mute, display
mode, resolution, refresh rate, and VSync. QUIT asks for confirmation before the
window closes. `P` also pauses/resumes.

No backup recording is present: do not play a recording instead of the live
demo. Existing PNG captures are still images, not a substitute for rehearsal.

## Controls

| Control | Action |
| --- | --- |
| WASD | Move |
| Mouse | Aim |
| Left mouse | Fire shadow bolt |
| Right mouse hold | Grab a block |
| Mouse wheel while holding right mouse | Rotate a grabbed block in 15° steps |
| Space | Dash; it requires a dark landing |
| Enter / click | Start from the clean title; confirm the chapter card |
| P | Pause/resume |
| ESC | Open/close the pause bar; back out of settings, the chapter card, or Chapters menu |
| Pause-bar icons | Hover for the label; resume, restart, settings, leave, quit |
| Settings keys | Up/Down row, Left/Right adjust, Enter/Space toggle, ESC close |
| R | Restart the current room |
| N | Skip to the next room |
| G | Toggle god mode |
| F2 | Toggle FPS/entity/lamp/shadow-quad/CPU-hit diagnostic |
| F3 | Toggle the cosmetic shadow-sense cue |
| F4 | Toggle the cosmetic drowned-basin backdrop fog and wall fade |
| F5 | Reload the current room and shaders from disk |
| M | Toggle global audio mute (persists to settings) |

`M` and the Settings panel's MUTE toggle share `Audio.toggle_mute()` and persist
the choice in the platform settings file. The live effect is **[UNVERIFIED]**
until a person or automated environment performs the following acceptance
check:

1. Press M while a cue or ambient pad is audible.
2. Confirm all subsequent cues and ambient output become silent.
3. Press M again and confirm audio resumes.
4. Advance to another room and repeat both checks.
5. Confirm shutdown and room transitions introduce no unmuted playback.

Do not claim the acceptance check above is complete until it has been observed.

## Five-Room Sequence

Room positions, names, and sequence order come from `config.ROOM_SEQUENCE`.
Specific solution moves and timings are [UNVERIFIED] until a live run records
them.

**Current build:** `ROOM_SEQUENCE` is Rooms 1–2 (`Awakening`, `The Seam`).
Rooms 3–4 are validated draft JSON outside the active sequence and Room 5 is an
unvalidated draft JSON; their beats below are future rehearsal notes, not
verified progress.

### 0–10 seconds — Room 1: Awakening

1. Start in the room.
2. Explain that the floor's exposure meter drains in light and refills in
   shadow.
3. Show F2 for 1–2 seconds, then hide it.
4. [UNVERIFIED] Hold right mouse and slide the movable block so it extends the
   static lamp's shadow toward the exit.
5. [UNVERIFIED] Walk through the dark route to the exit.

Talk: “The block is not just cover; its shadow is the same geometry used for
damage.”

### 10-20 seconds - Room 2: The Seam

1. Confirm the chapter card or Chapters menu names **THE SEAM**.
2. [UNVERIFIED] Walk the long dark way around the lamp to the plank by the broken wall.
3. [UNVERIFIED] Slide the plank into the beam; the doorway goes dark and a seam opens through it.
4. [UNVERIFIED] Walk the seam, then follow the dark route to the exit.

Talk: “The plank did not block the light. It made a place in it that you can stand.”

Not yet live-playtested end to end; the validator proves the route, not the feel.

### 20–35 seconds — Room 3: The Dial

1. Confirm **THE DIAL**.
2. [UNVERIFIED] Grab and rotate the prism with the mouse wheel.
3. [UNVERIFIED] Aim at the amber lamp and left-click to shatter it.
4. [UNVERIFIED] Cross through the carved/dark window before the lamp relights.

Talk: “Rotation changes the wedge; the bolt spends exposure and can change the
light for several seconds.”

Room 3's bolt timing and 3-second crossing are not currently verified. Do not
quote a specific timing window unless a live run establishes it.

### 35–55 seconds — Room 4: The Sweep

1. Confirm **THE SWEEP**.
2. Show F2 once to explain the moving lamp and shadow data.
3. [UNVERIFIED] Wait on a shadow island.
4. [UNVERIFIED] Repeatedly move and dash across the lit span only when a dark
   landing exists.

Talk: “A dash has no benefit on a lit landing; the three islands make the timing
readable.”

Room 4's collision-aware solution and money shot are not yet live-verified.

### 55–75 seconds — Room 5: The Gate

1. Confirm **THE GATE**.
2. [UNVERIFIED] Grab/rotate at least one prism.
3. [UNVERIFIED] Shatter the lamp(s) and use bolt/dash/movement together.
4. [UNVERIFIED] Enter the dark exit doorway and trigger the sequence ending card.

Talk: “The finale combines the techniques, but the exact sequence must be
replaced with a live-play-tested route.”

Room 5's doorway solution is not yet live-verified.

## Fallback for an interrupted run

Use `N` to skip ahead only for demonstration continuity. Use `G` to prevent an
exposure interruption while verifying rendering. Use `R` to reset a room.
These aids are manager-wired controls; do not describe a skip or god mode action
as normal puzzle progress.

## Crash/Failure Checklist

1. **GL/GLFW init failure:** stop and record the first exception and OpenGL
   version printed in the terminal. Do not improvise an OpenGL config change.
2. **Black window:** press F5 once to reload the room and shaders. Check the
   terminal for shader compile/link errors. If it stays black, stop the demo,
   switch to a known captured still, and request a manager/app fix.
3. **Shader compile error:** read the GLSL file and line number in terminal
   output. F5 reattempts reload; do not edit the shader during the presentation.
4. **Room does not load:** stop at the missing JSON/loader error. Do not edit
   `src/**`, `levels/**`, or config during this D7 task.
5. **FPS drops:** press F2; if frame time is excessive, drop to 1280×720 only
   with the manager's current executable build. A 60 fps profile has not been
   performed.
6. **Soft lock:** press R to restart, or N to skip. A soft-lock reset has not
   been manually audited for Rooms 2–5.
7. **Blank HUD/text:** press F2/F3 and then hide diagnostics; if text remains
   unreadable, stop rather than claiming UI acceptance.
8. **Unexpected M behavior:** press M twice and check for a silent, then
   resumed, state. Live mute behavior is [UNVERIFIED]; if playback continues,
   stop the demo and request a D0/D5 audio integration check. Do not claim
   silence across room transitions without observing it.
9. **Room-entry card unreadable:** the card is in the lower-right and uses
   fallback UI copy; Room 2–5 placement is not live-verified.

## Verification State

### Completed in this D7 pass

- Added a headless `tools/debug_overlay.py` line formatter.
- Added headless unittest coverage for formatting and repository D7 checks.
- Wrote this truthful live-demo structure and crash checklist.
- Confirmed in source inspection that F2, P, R, N, G, F5, F3, pause state, the
  icon pause bar, quit confirmation, and the Settings panel wiring exist.
- Confirmed in source inspection that D0 wired global M to
  `Audio.toggle_mute()` and that M and Settings share persisted mute state;
  live mute behavior remains unverified.
- Confirmed no backup recording or placeholder video was created.

### Environment-limited

- No live interactive playthrough was performed in this pass.
- No live fullscreen/resolution/VSync switch or volume-slider listen check was
  performed; the settings flow is headless-verified only.
- No 1600×900 5-minute performance profile was performed.
- No live 60–90 second recording was created.
- No Room 2–5 solution, bolt timing, sweep timing, or ending claim is verified.

### Still blocked

- D4 route corrections and live acceptance for Rooms 2–5.
- Gate 4 full five-room live run and two independent playtests.
- A real backup recording after the live route is confirmed.
