# 7. Start replays from the dashboard, one at a time

Date: 2027-01-02

## Status

Accepted. Adds to [ADR 6](0006-dashboard-shows-never-decides.md).

## Context

Showing an attack meant typing a command in another terminal. Buttons on the page are easier, but they let a web page start work on the computer, and two replays at once would mix their aircraft in Black Picket.

## Decision

- The buttons call the same `replay.run` function as `python rc.py replay`, in a background thread of the dashboard server.
- Only one replay started from the page can run at a time. It can be stopped.
- The server refuses requests that come from other websites, and only answers to the names `127.0.0.1` and `localhost`.
- The page says whether its buttons use generated traffic or a recording.

## Consequences

- The page and the command line give the same results, and `python rc.py report` can score a run started from the page.
- A replay started in a terminal at the same time is not detected, and would still mix with one started from the page.
- Closing the dashboard ends its replay.
- Hosting the dashboard in Phase 3 means changing the allowed names and adding a login.
