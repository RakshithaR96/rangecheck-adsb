# 6. Build the dashboard with FastAPI and Leaflet, and let it only display

Date: 2027-01-02

## Status

Accepted

## Context

Phase 2 needs a live map in the browser. Black Picket already offers its tracks and counters as JSON, but it serves no web pages. Until now, the project needed no extra packages to run.

If the dashboard worked out its own statuses, the map and the scoring report could disagree.

## Decision

- A separate Python server, built with FastAPI, serves the page and passes on Black Picket's answers. It makes no detection decisions.
- The page is plain JavaScript with Leaflet for the map. There is no build step and no front-end framework.
- Leaflet is stored in the repository instead of being loaded from another website.
- The page asks for new data once a second.
- The server listens only on this computer (`127.0.0.1`).

## Consequences

- Black Picket stays the single source of truth, and no Java code had to change.
- FastAPI and Uvicorn must be installed for the dashboard. The detector, replay and report still run without them.
- Leaflet has to be updated by hand.
- The background map comes from OpenStreetMap and needs internet access. Without it, aircraft and range rings still appear on a plain background.
- Asking once a second is simple, but very fast replays skip positions between updates.
- There is no login, so the dashboard must not be exposed to a network as it is. Phase 3 has to address that.
