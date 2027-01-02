# 3. Use recording time instead of the real clock

Date: 2027-01-02 (records a decision made during Phase 1)

## Status

Accepted. The weakness with future times described below is addressed by [ADR 5](0005-range-station-sets-the-clock.md).

## Context

Several checks depend on time: speed between two claims, 20 seconds without a range reply, and dropping tracks after 60 seconds of silence.

Recordings are replayed faster than real time, so 30 minutes of traffic can be tested in seconds. With the computer's clock, those checks would give different answers at each replay speed.

## Decision

Every message carries its own time `t`, in seconds, taken from the recording. Black Picket uses only these times for detection. Its clock is the latest `t` it has seen.

The real clock is used only to label runs in the alert log.

## Consequences

- A replay gives the same detection results at any speed.
- Ten seeds of every scenario run in under a minute.
- Time only moves forward when messages arrive. If all traffic stops, nothing expires.
- Black Picket trusts the times it is given. A single message with a time far in the future moves the clock forward, and every other track is then dropped as stale. Until the next reset, checks on those aircraft can fail to raise alerts. Before using live or untrusted input, Black Picket should reject times that are too far ahead.
