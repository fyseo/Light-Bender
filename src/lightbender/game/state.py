"""Game state machine: legal transitions, DEAD timer, and input gating.

Pure logic only: no OpenGL, no window, no input reading.  The manager owns
the 1.5 s bleachout respawn; this module merely measures the DEAD timer.
"""
from __future__ import annotations

import sys
from enum import Enum


class GameState(Enum):
    """The five mutually exclusive states the game can be in."""

    TITLE = "title"
    PLAYING = "playing"
    PAUSED = "paused"
    DEAD = "dead"
    VICTORY = "victory"


# Explicit transition table.  Anything absent is rejected.
_LEGAL: dict[GameState, frozenset[GameState]] = {
    GameState.TITLE: frozenset({GameState.PLAYING}),
    GameState.PLAYING: frozenset(
        {GameState.PAUSED, GameState.DEAD, GameState.VICTORY}
    ),
    GameState.PAUSED: frozenset({GameState.PLAYING}),
    GameState.DEAD: frozenset({GameState.PLAYING}),
    GameState.VICTORY: frozenset({GameState.PLAYING}),
}


class StateMachine:
    """Track the current game state and the time spent in DEAD."""

    def __init__(self, initial: GameState = GameState.TITLE) -> None:
        self._state = initial if isinstance(initial, GameState) else GameState.TITLE
        self._dead_time = 0.0

    @property
    def state(self) -> GameState:
        """Return the current state."""
        return self._state

    @property
    def dead_time(self) -> float:
        """Return seconds accumulated since entering DEAD (0 outside DEAD)."""
        return self._dead_time

    @property
    def accepts_input(self) -> bool:
        """Return True only while PLAYING."""
        return self._state is GameState.PLAYING

    def transition(self, to: GameState) -> bool:
        """Attempt a transition, logging and returning whether it succeeded."""
        old = self._state
        if to is old:
            # Same-state requests are no-ops: no log, no timer change.
            return False

        if not isinstance(to, GameState) or to not in _LEGAL.get(old, ()):
            name = to.name if isinstance(to, GameState) else str(to)
            print(f"[state] REJECTED {old.name} -> {name}")
            return False

        # Entering or leaving DEAD both clear the bleachout timer.
        if old is GameState.DEAD or to is GameState.DEAD:
            self._dead_time = 0.0

        self._state = to
        print(f"[state] {old.name} -> {to.name}")
        return True

    def update(self, dt: float) -> None:
        """Advance the DEAD timer; all other states ignore elapsed time."""
        if self._state is GameState.DEAD:
            self._dead_time += dt


def _selftest() -> None:
    """Exercise every legal path, rejections, and the DEAD timer."""
    accepted = 0
    rejected = 0

    try:
        sm = StateMachine()
        assert sm.state is GameState.TITLE
        assert not sm.accepts_input
        assert sm.dead_time == 0.0

        def ok(to: GameState) -> None:
            nonlocal accepted
            assert sm.transition(to), f"expected TITLE/chain transition to {to.name}"
            accepted += 1
            assert sm.state is to
            assert sm.accepts_input is (to is GameState.PLAYING)

        # Full legal chain: TITLE -> PLAYING -> PAUSED -> PLAYING -> DEAD
        #                  -> PLAYING -> VICTORY -> PLAYING
        ok(GameState.PLAYING)
        ok(GameState.PAUSED)
        ok(GameState.PLAYING)
        ok(GameState.DEAD)

        # The DEAD timer accumulates only while dead, and never auto-transitions.
        sm.update(1.0)
        sm.update(0.4)
        assert sm.dead_time >= 1.4
        assert sm.state is GameState.DEAD
        assert not sm.accepts_input
        ok(GameState.PLAYING)
        assert sm.dead_time == 0.0  # leaving DEAD clears the timer

        ok(GameState.VICTORY)
        ok(GameState.PLAYING)

        # Same-state requests are silent no-ops returning False.
        before = sm.state
        assert sm.transition(before) is False
        rejected += 1
        assert sm.state is before

        def illegal(start: GameState, to: GameState) -> None:
            nonlocal rejected
            probe = StateMachine(start)
            assert probe.transition(to) is False, f"{start.name} -> {to.name}"
            rejected += 1
            assert probe.state is start
            assert probe.dead_time == 0.0

        illegal(GameState.TITLE, GameState.VICTORY)
        illegal(GameState.PAUSED, GameState.DEAD)
        illegal(GameState.VICTORY, GameState.PAUSED)
        illegal(GameState.DEAD, GameState.VICTORY)

        # Entering DEAD also clears a stale timer (probe outside the counters).
        probe = StateMachine(GameState.PLAYING)
        assert probe.transition(GameState.DEAD)
        assert probe.dead_time == 0.0
    except Exception as exc:  # pragma: no cover - failure reporting only
        print(f"STATE_TEST_FAIL: {exc}")
        sys.exit(1)

    print(f"STATE_TEST_OK transitions={accepted} rejected={rejected}")


if __name__ == "__main__":
    _selftest()
