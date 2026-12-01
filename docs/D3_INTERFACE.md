# D3 Interface — Gate 3 contract (FROZEN 2026-11-30)

**Owner:** D0 Manager. Department agents implement against this file; they do not
edit it and do not negotiate it.

Gate 3 deliverable: **Room 1 playable start → exit with all five verbs**
(move, aim, bolt, grab/slide, dash), on top of the Gate 2 shadow truth.

Everything below is **headless-testable**: no OpenGL, no window, no file I/O
except the level loader. If a module needs the GPU to be tested, the design is
wrong.

---

## 0. Conventions

- **World axes.** +X right, +Z toward the camera-ish "down" on screen, +Y up.
  All gameplay positions are **feet positions at y = 0** unless stated.
- **1 unit = 1 grid cell.** A block occupies a whole cell when released.
- **Angles:** radians, CCW when viewed from +Y. `facing` is the direction the
  entity looks, as an angle where `(sin a, cos a)` = (x, z).
- **Polygons** (footprints, casters) are **CCW in XZ** and **convex**.
- `shadow_volume.Cone(pos, facing_xy, cone_deg, range)` is the only light type
  for the floor. `facing_xy` is a 2D direction `(dx, dz)`, not an angle.
- Ids are stable, unique, positive integers for the lifetime of a room.

---

## 1. `game/entities.py` — owner D3

Pure data + per-entity state. **No rendering, no collision resolution, no input
handling.** `update()` may advance timers only.

```python
@dataclass(slots=True)
class Entity:
    id: int
    pos: glm.vec3          # feet; y must be 0 for floor entities
    radius: float = 0.0
    alive: bool = True

    def update(self, dt: float, world: "WorldView") -> None: ...
```

`WorldView` is a duck-typed object with at least:

```python
player: Player
blocks: list[Block]
lamps: list[Lamp]
bolts: list[Bolt]
walls: list[Box]
def is_lit_at(self, x: float, z: float) -> bool
def light_level_at(self, x: float, z: float) -> float   # 0..1, sum of cones, clamped
```

`is_lit_at` is the CPU shadow truth (Gate 2). Never sample the GPU lightmap
from gameplay.

### Player

```python
@dataclass(slots=True)
class Player(Entity):
    velocity: glm.vec3
    facing: float                 # radians
    spawn: glm.vec3
    meter: ExposureMeter
    bolt_cooldown: float = 0.0    # seconds until next bolt allowed
    dash_left: float = 0.0        # > 0 while dashing
    dash_cooldown: float = 0.0
    dash_dir: glm.vec3 = ...      # unit XZ direction, set when dash starts
    held: int | None = None       # id of the grabbed Block
    respawn_freeze: float = 0.0   # > 0 during the bleachout freeze

    def reset(self) -> None       # pos = spawn, velocity = 0, cooldowns 0,
                                  # held = None, meter.reset(), alive = True
```

`Player.update()` decrements `bolt_cooldown`, `dash_cooldown`, `dash_left`,
`respawn_freeze`. It does **not** integrate position; verbs do that so they can
collide.

### Block

```python
@dataclass(slots=True)
class Block(Entity):
    size: tuple[float, float]     # (width_x, depth_z) at angle 0
    angle: float                  # radians, always a multiple of 15 deg
    cell: tuple[int, int]         # grid cell it is snapped to
    held: bool = False

    def footprint(self) -> list[tuple[float, float]]   # 4 CCW corners, world XZ
    def aabb(self) -> tuple[float, float, float, float]  # (minx, minz, maxx, maxz)
```

`footprint()` must be convex and CCW for every 15° increment — the shadow system
depends on it. `radius` for blocks is the bounding-circle radius.

### Lamp

```python
@dataclass(slots=True)
class Lamp(Entity):
    source: LightSource           # contracts.LightSource (3D carry type)
    base_range: float
    shatter_left: float = 0.0     # > 0 means healing animation running
    flicker_left: float = 0.0

    def cone(self) -> Cone        # current floor cone; range 0 while dark
    def shatter(self) -> None     # start collapse: shatter_left = 4.0 + 0.5
```

Timeline after `shatter()`: `shatter_left = 4.5`. For the first **4.0 s** the
range is 0 (dark). For the last **0.5 s** it flickers at `0.5 * base_range`,
then returns to full. `cone()` must reflect this exactly; the lightmap rebuild
reads it. (`flicker_left` is reserved for a future per-lamp random flicker and
is currently unused; the 0.15 s range-collapse ramp is a cosmetic D2 polish
item, not implemented — the dark state starts immediately.)

### Bolt

```python
@dataclass(slots=True)
class Bolt(Entity):
    vel: glm.vec3
    life: float                   # starts at 0.6 s
    owner_id: int

    def update(self, dt, world) -> None   # integrate pos, life -= dt
```

Gone when `life <= 0`. `alive = False` at that point.

---

## 2. `game/collision.py` — owner D3

```python
@dataclass(frozen=True, slots=True)
class Box:
    center: tuple[float, float]
    half: tuple[float, float]
    angle: float = 0.0

def box_from_block(block: Block) -> Box
def circle_penetration(pos: tuple[float, float], radius: float,
                       box: Box) -> tuple[tuple[float, float], float] | None
    # returns (normal, depth) pushing the circle *out* of the box, or None
def move_and_slide(pos: tuple[float, float], delta: tuple[float, float],
                   radius: float, boxes: Sequence[Box],
                   iterations: int = 4) -> tuple[float, float]
def overlaps_any(pos, radius, boxes) -> bool
def snap_to_cell(pos: tuple[float, float]) -> tuple[int, int]
```

`move_and_slide` semantics: move, push out of every overlapping box along the
penetration normal, remove that normal component from the remaining delta,
repeat up to `iterations`. Result must **never** leave the circle inside a box.
Sliding along a wall must not lose the tangential component (no snagging).

**Transitions:** if the start position already overlaps a box, push out along
the shortest escape instead of returning early.

---

## 3. `game/verbs.py` — owner D3

Five verbs as functions over the world. All pure w.r.t. the world object passed
in; no GL, no globals.

```python
def aim_point(camera, mouse_px, viewport) -> tuple[float, float] | None
    # viewport = (width, height); unproject ray, intersect y = 0.
    # None if the ray is parallel/behind.

def try_grab(world, aim) -> int | None
    # nearest unheld block whose footprint contains aim or whose centre is
    # within GRAB_RANGE of the player; sets player.held, block.held.

def update_grab(world, aim, dt) -> None
    # snap aim to the nearest 1u cell; move the held block there if the target
    # cell does not overlap a wall or another block. Never overlaps on release.

def release_grab(world) -> None
    # snap to cell, clear held flags.

def try_rotate(world, notches: int) -> bool
    # +15 deg per notch, 0.1 s tween. Reject if the rotated footprint would
    # overlap a wall/other block (no clipping through geometry).

def try_bolt(world, aim) -> Bolt | None
    # cost BOLT_COST, cooldown BOLT_COOLDOWN, direction = aim - player.
    # Snap to the nearest lamp inside BOLT_SNAP_CONE_DEG / BOLT_SNAP_RANGE
    # *only if* the lamp is the closest thing under the cursor cone.

def try_dash(world, direction) -> bool
    # 4.5 u over 0.18 s; costs DASH_COST; 1.2 s cooldown.
    # Landing point = player + normalize(direction) * DASH_DISTANCE.
    # Fizzle (return False, cost nothing) if the landing is lit, inside a box,
    # or outside the room bounds. Sets dash_left/dash_dir on success.
```

`try_bolt` returns `None` (no cost, no cooldown consumed) if the player cannot
afford it. A bolt that reaches a lamp calls `lamp.shatter()` with a **+0.15 u**
generous hit radius.

---

## 4. `game/state.py` — owner D3

```python
class GameState(Enum):
    TITLE = "title"; PLAYING = "playing"; PAUSED = "paused"
    DEAD = "dead"; VICTORY = "victory"

class StateMachine:
    state: GameState
    def transition(self, to: GameState) -> bool   # logs every transition
    def update(self, dt: float) -> None           # DEAD timer, PAUSED freeze
```

Rules:
- `DEAD` lasts **1.5 s** (bleachout), then the manager respawns and transitions
  to `PLAYING`.
- No input is processed in `DEAD` or `PAUSED`.
- Every transition is printed as `[state] OLD -> NEW`.
- `VICTORY` requires the player to be inside the exit radius and not lit.

---

## 5. `levels/room01.json` + `game/level.py` — owner D4

Schema (all fields required unless marked optional):

```json
{
  "name": "Awakening",
  "hint": "Light burns. Shadow is the only shelter.",
  "bounds": [-12.0, 12.0, -12.0, 12.0],
  "spawn": [0.0, 0.0],
  "exit": {"x": 8.0, "z": 8.0, "radius": 1.4},
  "walls":  [{"x": 0.0, "z": -6.0, "w": 12.0, "d": 1.0, "h": 1.2}],
  "blocks": [{"x": 2.0, "z": 1.0, "w": 1.0, "d": 1.0, "angle_deg": 0}],
  "lamps":  [{"x": -4.0, "z": 0.0, "dir": [1.0, 0.0],
              "cone_deg": 50.0, "range": 9.0, "color": [1.0, 0.70, 0.36]}]
}
```

`load_room(path) -> Room` raises `LevelError(message)` with the **offending
field and value** on: missing key, wrong type, spawn/exit outside bounds, wall or
block out of bounds, overlapping walls, more than `MAX_LAMPS` lamps or
`MAX_CASTERS` movable blocks,
`cone_deg` outside 1..360, `range <= 0`.

`Room` exposes plain lists; the manager turns them into entities. `docs/LEVEL_FORMAT.md`
documents every field with this example.

---

## 6. Ownership / file map (Gate 3)

| File | Owner | Manager may edit |
|---|---|---|
| `game/entities.py`, `game/collision.py` | D3 | no |
| `game/verbs.py` | D3 | no |
| `game/state.py` | D3 | no |
| `game/level.py`, `levels/*.json`, `docs/LEVEL_FORMAT.md` | D4 | no |
| `game/exposure.py` | D3 (done, Gate 2) | no |
| `render/*`, `shaders/*` | D1/D2/D7 | integration only |
| `game/world.py` | D0 Manager | **yes** |
| `app.py`, `config.py`, `contracts.py`, `main.py` | D0 Manager | **yes** |
| `core/input.py`, `engine/camera.py` | D1 | manager may extend |

**Already extended by the manager (do not duplicate):**
- `Input.mouse_down(button)`, `Input.mouse_pressed(button)`, `Input.mouse_ndc()`.
  `mouse_ndc()` already flips Y for NDC.
- `Camera.ray_from_ndc(ndc_x, ndc_y, aspect)` and
  `Camera.ground_point(ndc_x, ndc_y, aspect) -> vec3 | None`; round-trip verified
  to < 1e-4 u. `verbs.aim_point` may simply call `ground_point`.

---

## 7. Gate 3 acceptance

1. Every module's self-test prints `*_TEST_OK ...` and exits 0.
2. `python main.py` starts in Room 1, player moves with WASD, mouse aims with a
   reticle, LMB fires a bolt, RMB grabs/slides/rotates a block, Space dashes.
3. Standing in light drains exposure and bleaches out into a 1.5 s freeze +
   respawn at spawn with 60 exposure.
4. Reaching the exit while unlit triggers `VICTORY`.
5. `F2` overlay still shows cones and shadow quads; toggling it changes nothing.
6. No `glReadPixels` in `src/`; `python main.py --selftest` still passes.
