"""Player exposure accumulation, drain, and bleachout state."""
from __future__ import annotations

from lightbender import config


class ExposureMeter:
    """Track exposure from light and recovery while sheltered in shadow."""

    def __init__(self, value: float = config.EXPOSURE_MAX) -> None:
        """Create a meter initialized to a clamped exposure value."""
        self.value = min(max(value, 0.0), config.EXPOSURE_MAX)
        self.bleached = False
        self._shadow_timer = 0.0

    @property
    def fraction(self) -> float:
        """Return exposure as a fraction of its configured maximum."""
        return self.value / config.EXPOSURE_MAX

    def update(self, dt: float, lit: bool, penumbra: bool = False) -> bool:
        """Advance the meter and return True only when bleachout begins."""
        if self.bleached:
            self.value = 0.0
            return False

        draining = lit or penumbra
        if lit:
            self.value -= config.EXPOSURE_DRAIN_FULL * dt
            self._shadow_timer = 0.0
        elif penumbra:
            self.value -= config.EXPOSURE_DRAIN_PENUMBRA * dt
            self._shadow_timer = 0.0
        else:
            self._shadow_timer += dt
            if self._shadow_timer >= config.EXPOSURE_REGEN_DELAY:
                self.value += config.EXPOSURE_REGEN * dt

        self.value = min(max(self.value, 0.0), config.EXPOSURE_MAX)
        if draining and self.value <= 0.0 and not self.bleached:
            self.bleached = True
            return True
        return False

    def spend(self, amount: float) -> bool:
        """Deduct an affordable amount without allowing exposure out of range."""
        if self.bleached or self.value < amount:
            return False
        self.value = min(max(self.value - amount, 0.0), config.EXPOSURE_MAX)
        return True

    def reset(self, value: float = config.EXPOSURE_RESPAWN) -> None:
        """Set exposure to a clamped value and clear bleachout and shadow time."""
        self.value = min(max(value, 0.0), config.EXPOSURE_MAX)
        self.bleached = False
        self._shadow_timer = 0.0


def _selftest() -> None:
    """Exercise drain, recovery, spending, and penumbra behavior."""
    dt = 1.0 / 60.0

    meter = ExposureMeter(config.EXPOSURE_MAX)
    frames = 0
    limit = 200000
    while not meter.update(dt, lit=True):
        frames += 1
        assert frames < limit
    frames += 1
    assert frames < limit
    bleedout_s = frames * dt
    expected_bleedout_s = config.EXPOSURE_MAX / config.EXPOSURE_DRAIN_FULL
    assert abs(bleedout_s - expected_bleedout_s) <= 0.05
    assert meter.bleached
    assert meter.value == 0.0

    meter.reset(0.0)
    frames = 0
    while meter.value < config.EXPOSURE_MAX:
        meter.update(dt, lit=False)
        frames += 1
        assert frames < limit
    refill_s = frames * dt
    expected_refill_s = (
        config.EXPOSURE_MAX / config.EXPOSURE_REGEN
        + config.EXPOSURE_REGEN_DELAY
    )
    assert abs(refill_s - expected_refill_s) <= 0.10
    assert not meter.bleached

    meter.reset(50.0)
    assert meter.spend(8)
    assert meter.value == 42
    assert not meter.spend(1000)
    assert meter.value == 42

    meter.reset(50.0)
    meter.update(1.0, lit=False, penumbra=True)
    assert abs(meter.value - (50.0 - config.EXPOSURE_DRAIN_PENUMBRA)) < 1e-9

    print(f"EXPOSURE_TEST_OK bleedout_s={bleedout_s:.2f} refill_s={refill_s:.2f}")


if __name__ == "__main__":
    _selftest()
