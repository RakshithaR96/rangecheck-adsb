# 4. Accept that one Range Station misses slow drift until Phase 4

Date: 2027-01-02 (records a decision made during Phase 1)

## Status

Accepted

## Context

One Range Station measures distance, not direction. Every point on a circle around it gives the same range.

An attacker can slide an aircraft's claimed position slowly along that circle. The range still matches and the speed stays believable, so none of the three checks sees a problem. In testing, drift was caught 0 times out of 10.

Tighter thresholds would not fix this, because the measured range really does agree with the claim. They would mainly add false alarms.

## Decision

Accept this limit in Phase 1 and make it visible. The drift attack stays in the demo, its result is reported as missed, and a unit test records the behaviour. Phase 4 will add a second Range Station.

## Consequences

- The published results are honest about what the detector cannot do.
- `VERIFIED` means "the claim agrees with one measured range", not "the position is proven".
- Phase 4 has a clear target: catch the drift attack that Phase 1 misses.
- When Phase 4 is done, the unit test that expects a miss must change, and a new ADR should replace this one.
