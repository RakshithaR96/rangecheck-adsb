# RangeCheck ADS-B

Detecting ADS-B spoofing by cross-checking each aircraft's claimed position against an independent DME-style range measurement.

> Status: **Phase 0, foundation.** See [docs/PLAN.md](docs/PLAN.md) for the phase-by-phase plan.

## The problem

Aircraft broadcast their position over ADS-B with no encryption and no authentication. Anyone with an inexpensive radio can inject a fake aircraft, or make a real one appear somewhere it isn't.

## The idea

A DME ground station measures how far an aircraft really is, by timing a radio reply. An attacker can fake a broadcast, but faking a timed reply to an independent station is much harder. RangeCheck compares the two:

- **Ghost aircraft:** broadcasting, but nothing answers the range interrogation.
- **Position jump:** the claimed position disagrees with the measured range, or moves impossibly fast.
- **Slow drift along the range circle:** invisible to one station; caught in Phase 4 with more stations and ML.

## Planned stack

Java (core ground station) · Python (recorder, replay, scoring, dashboard backend) · FastAPI + Leaflet · Docker · GitHub Actions · PostgreSQL/PostGIS · Prometheus + Grafana · AWS · OpenTofu · Ansible · scikit-learn

## Data

Real traffic comes from the [OpenSky Network](https://opensky-network.org) (non-commercial use). The repository ships only a synthetic sample and the recorder script.

## Disclaimer

This is a research and learning prototype built from public principles and public data. It is not a certified aviation system.
