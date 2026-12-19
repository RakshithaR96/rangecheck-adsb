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

## Architecture (Phase 1-2)

```mermaid
flowchart LR
    OS[(OpenSky Network<br/>real ADS-B traffic)] --> REC[Recorder<br/>Python]
    REC --> FILE[(Recording<br/>JSON lines)]
    FILE --> REP[Replay + attack injector<br/>Python]
    REP -- "ADS-B claims<br/>(may be spoofed)" --> GS
    REP -- "DME ranges<br/>(from true positions)" --> GS
    subgraph GS[Ground station - Java]
        K[Kinematics check] --> R[Range reply check] --> M[Range match check]
    end
    GS --> AL[(Alert log)]
    AL --> SC[Scoring report<br/>Python]
    GS --> DB[Web dashboard<br/>FastAPI + Leaflet]
```

Phase 3 packages this with Docker and deploys it to AWS with OpenTofu and Ansible. Phase 4 adds more DME stations and an ML detector. See the [plan](docs/PLAN.md).

## Planned stack

Java (core ground station) · Python (recorder, replay, scoring, dashboard backend) · FastAPI + Leaflet · Docker · GitHub Actions · PostgreSQL/PostGIS · Prometheus + Grafana · AWS · OpenTofu · Ansible · scikit-learn

## Data

Real traffic comes from the [OpenSky Network](https://opensky-network.org) (non-commercial use). The repository ships only a synthetic sample and the recorder script.

## Disclaimer

This is a research and learning prototype built from public principles and public data. It is not a certified aviation system.

## Licence

[MIT](LICENSE)
