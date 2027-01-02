# 5. Let the Range Station set the clock, and reject claims too far ahead of it

Date: 2027-01-02

## Status

Accepted. Adds to [ADR 3](0003-recording-time.md).

## Context

ADR 3 made Black Picket trust the time in every message. One claim dated far in the future moved the clock forward, so every other track was dropped as stale and ghosts raised no alert.

Limiting how far ahead a claim may be is not enough if claims still move the clock. An attacker could send a claim 59 seconds ahead, then another 59 seconds after that, and walk the clock forward.

Recordings can also contain real gaps, so the clock must be able to jump when the time really has changed.

## Decision

- Reject a claim dated more than 60 seconds ahead of the clock, and count it in `rejected_lines`.
- Once a range measurement has been heard, only range measurements move the clock. They are independent evidence, while a claim can be spoofed.
- Until then, claims set the clock. The first range measurement replaces whatever time they set.

## Consequences

- One bad claim, or a series of them, can no longer make Black Picket forget other aircraft.
- After a real gap longer than 60 seconds, claims are rejected until the next range measurement confirms the new time. In a normal replay this costs one time step.
- If no aircraft answers the Range Station for more than 60 seconds, new claims are rejected until one does. A ghost that first appears in such a quiet sky could be missed.
- Until the first range measurement of a run arrives, a bad claim can still set the wrong time.
- A spoofed claim for a real aircraft, dated up to 60 seconds ahead, still makes Black Picket ignore that one aircraft's genuine claims until the time catches up. A smaller limit would shorten this, but would tolerate shorter gaps in the data.
- Range measurements are trusted completely. Anyone able to send to `/range` could still move the clock.
