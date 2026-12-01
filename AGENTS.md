# Agent session protocol

This file is loaded automatically. Do not wait for the user to ask for it.

Before your first repository action in every session—including answering a
question about status—do this in order:

1. Read `RULES.md`.
2. Read `PLAN.md` from the `## 8.` heading to the end. Do **not** read the whole
   file; it is long. That slice contains the handoff template, the log, and the
   latest handoff.
3. Run `git status --short --branch`, `git diff`, and `git diff --cached`.

If a file cannot be read, say so explicitly and do not proceed on assumptions.

At a meaningful completion or pause: run the relevant validation, check git
state, and append one handoff to `PLAN.md` §9 (oldest-first) using the §8
template. Update `DIARY.md` privately if useful; it is gitignored and must never
be committed.

Do not write a handoff after every prompt or file edit. Structural changes still
need their own `PLAN.md` update in the same commit as the code (`RULES.md` A.1).

If a previous session was interrupted: treat uncommitted work as suspect, run
the relevant tests, and record what you recovered in the next handoff. Never
force-push or discard uncommitted work just to get a clean tree.
