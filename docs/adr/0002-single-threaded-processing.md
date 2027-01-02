# 2. Process messages on a single thread

Date: 2027-01-02 (records a decision made during Phase 1)

## Status

Accepted

## Context

The result of a check depends on the order of messages. For example, the speed check compares each claim with the previous one.

If several threads handled requests at once, the order could change between runs. Results would then vary, and the shared track data would need locks.

## Decision

Black Picket handles all HTTP requests on one thread, in the order they arrive. `HttpApi` sets this with `Executors.newSingleThreadExecutor()`. The `BlackPicket` class is deliberately not thread-safe.

## Consequences

- The same input in the same order gives the same alerts, so runs can be compared exactly.
- The code needs no locks and is easier to read and test.
- Throughput is limited to one CPU core. This is enough for the sample traffic of about 35 aircraft at a time; higher loads have not been measured.
- One slow request delays all the others, including `/health`.
- Any future code that calls `BlackPicket` from another thread must add its own protection. The Phase 3 traffic surge test should show whether this decision still holds.
