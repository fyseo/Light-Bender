# D2 interface — frozen for Gate 2

> Owner: D0 Manager. **Do not edit.** Departments implement against this.
> Coordinates: gameplay is 2D in the XZ plane, `y` is up. Lamps and casters are
> described by their floor footprint only. This is deliberate: the camera never
> rotates, so a top-down light description matches what the player sees and lets
> the CPU truth and the GPU lightmap share one geometry.
>
> `Vec2 = tuple[float, float]`  (x, z)
> `Bounds = tuple[float, float, float, float]`  (xmin, xmax, zmin, zmax)

---

## 1. `src/lightbender/render/shadow_volume.py`  (D2 math, no OpenGL)

Pure Python + stdlib (`math`). **No GL, no glm, no numpy required.**

```python
Vec2 = tuple[float, float]
Bounds = tuple[float, float, float, float]

@dataclass(frozen=True)
class Cone:
    pos: Vec2          # lamp floor position
    facing: Vec2       # direction, need not be unit length
    cone_deg: float    # FULL cone angle (half = cone_deg/2)
    range: float       # floor radius in world units

def silhouette_edges(poly: Sequence[Vec2], lamp: Vec2) -> list[tuple[Vec2, Vec2]]:
    """Edges whose outward side faces the lamp (front-facing as seen from it).

    The polygon must be simple; convex squares are the common case. For a
    square with a lamp outside and off-axis, this returns exactly 2 edges.
    Returned edges keep the polygon's CCW order.
    """

def shadow_quad(edge: tuple[Vec2, Vec2], lamp: Vec2, extension: float) -> tuple[Vec2, Vec2, Vec2, Vec2]:
    """Quad = (a, b, b + db*extension, a + da*extension) where da=normalize(a-lamp)."""

def shadow_quads(poly: Sequence[Vec2], lamp: Vec2, bounds: Bounds, extension: float = 96.0) -> list[tuple[Vec2, Vec2, Vec2, Vec2]]:
    """One quad per silhouette edge, long enough to leave `bounds`."""

def point_in_convex(p: Vec2, poly: Sequence[Vec2]) -> bool:
    """True if p is inside or on a convex polygon (either winding)."""

def in_cone(p: Vec2, cone: Cone) -> bool:
    """dist(p, cone.pos) <= cone.range AND angle(p-pos, facing) <= cone_deg/2.
    A zero-length p-pos counts as lit. range<=0 or cone_deg<=0 means 'not lit'
    except p == pos."""

def lamp_lights(p: Vec2, cone: Cone, casters: Sequence[Sequence[Vec2]], bounds: Bounds) -> bool:
    """in_cone(p) AND p is not inside any shadow quad from any caster."""

def is_lit(p: Vec2, cones: Sequence[Cone], casters: Sequence[Sequence[Vec2]], bounds: Bounds) -> bool:
    """True if any cone lights p."""

def lit_count(p, cones, casters, bounds) -> int:
    """How many cones light p (used by the HUD / F2 overlay)."""

def segment_hits_polygon(a: Vec2, b: Vec2, poly: Sequence[Vec2]) -> bool:
    """Ground-truth occluder test. Used only by the self-test to prove the
    shadow quads are correct."""
```

**Self-test (`python -m ...shadow_volume`) must print exactly one line starting
`SHADOW_TEST_OK` containing these numbers:**

- square caster `[(0,0),(1,0),(1,1),(0,1)]`, lamp `(-5,-5)` → `len(silhouette_edges)==2`
- lamp `(-5, 0.5)` → `len(silhouette_edges)==1` (the whole front face is one edge; this is mathematically correct, do not force 2)
- `lamp_lights((3,0), cone_at_origin_facing_+x, [square_at_3])` is False (behind caster)
- a point 1u to the side of that caster is True
- **500 random points** (seed 1234) inside bounds, cone facing +x, range 20:
  for each point that is not inside a caster, assert
  `lamp_lights(p) == (in_cone(p) and not segment_hits_polygon(lamp, p, caster))`.
  Count mismatches; require `mismatches == 0`.
- print `SHADOW_TEST_OK mismatches=0 silhouette_diag=2 silhouette_axis=1`

## 2. `src/lightbender/render/lightmap.py`  (D2 GPU, built later by D2-GPU)

```python
class LightmapSystem:
    def __init__(self, bounds: Bounds, size: int = 1024) -> None
    @property
    def texture(self) -> int          # GL texture id of the room lightmap
    def world_to_uv(self, p: Vec2) -> tuple[float, float]   # 0..1
    def uv_to_world(self, uv: tuple[float, float]) -> Vec2
    def rebuild(self, cones, casters, ambient: float = 0.0) -> None
    def destroy(self) -> None
```

`rebuild` produces an RGB lightmap in world-XZ space:
`lightmap(xz) = ambient + sum_over_lamps( cone_mask(lamp, xz) * (0 if shadowed_by_any_caster else color) )`.
For Gate 2 each lamp is white; the renderer tints it. The room lightmap texture
is `GL_RGBA16F`, `GL_LINEAR`, `CLAMP_TO_EDGE`.

## 3. Exposure (D3, for Gate 2's "light hurts")

`src/lightbender/game/exposure.py`, class `ExposureMeter`, uses `config.py`
constants only. Contract:

```python
class ExposureMeter:
    value: float          # 0..EXPOSURE_MAX
    bleached: bool
    @property
    def fraction(self) -> float
    def update(self, dt: float, lit: bool, penumbra: bool = False) -> bool:
        """Advance one step. Returns True on the frame a bleachout starts."""
    def spend(self, amount: float) -> bool:
        """Deduct if affordable. Does not allow value below 0."""
    def reset(self, value: float = config.EXPOSURE_RESPAWN) -> None
```

Drain/regen must use `EXPOSURE_DRAIN_FULL`, `EXPOSURE_DRAIN_PENUMBRA`,
`EXPOSURE_REGEN`, `EXPOSURE_REGEN_DELAY`, `EXPOSURE_MAX` from `config.py`.
