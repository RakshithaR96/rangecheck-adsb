# RangeCheck ADS-B

Detecting ADS-B spoofing by cross-checking each aircraft's claimed position against an independent range measurement.

> Status: **Phase 1 (core detection) is done.** Next: Phase 2, the dashboard. See [docs/PLAN.md](docs/PLAN.md) for the phase-by-phase plan.

## The problem

Aircraft broadcast their position over ADS-B with no encryption and no authentication. Anyone with an inexpensive radio can inject a fake aircraft, or make a real one appear somewhere it isn't.

## The idea

An independent range measurement shows how far away an aircraft really is, by timing a radio reply. An attacker can fake a broadcast, but faking a timed reply is much harder. RangeCheck compares the two, using two components:

- **Range Station:** the source of the independent range measurement. It is simulated by the replay tool.
- **Black Picket:** the Java detector. It checks every ADS-B claim against the measured ranges and raises alerts.

## Architecture

```mermaid
flowchart LR
    OS[(OpenSky Network<br/>real ADS-B traffic)] --> REC[Recorder<br/>Python]
    REC --> FILE[(Recording<br/>JSON lines)]
    FILE --> REP[Replay + attack injector<br/>Python]
    REP -- "ADS-B claims<br/>(may be spoofed)" --> BP
    REP -- "Range Station measurements<br/>(from true positions)" --> BP
    subgraph BP[Black Picket - Java]
        K[Kinematics check] --> R[Range reply check] --> M[Range match check]
    end
    BP --> AL[(Alert log)]
    AL --> SC[Scoring report<br/>Python]
```

For every time step the replay sends two streams, as the real world would: what each aircraft **claims** (which an attacker can change) and what the Range Station **measures** (always from the aircraft's true position, plus 150 m of noise, with 2% of replies lost). A ghost has no real transmitter, so it gets no measurement at all.

## How detection works

Black Picket keeps one track per aircraft and runs three checks:

| Check | Question | Flags | Threshold |
|---|---|---|---|
| Kinematics | Did it move faster than any airliner can? | `KINEMATIC_JUMP` | 400 m/s between reports |
| Range reply | Does anything answer our interrogations? | `NO_RANGE_REPLY` (ghost) | no reply for 20 s and 5 claims in a row |
| Range match | Does the measured slant range fit the claimed position? | `RANGE_MISMATCH` | median of last 3 residuals above 1 km |

An aircraft is `VERIFIED` once three measurements in a row agree with its claims, and goes back to `VERIFIED` (with a `RECOVERED` alert) when a spoof stops. Detection runs on recording time, not wall-clock time, so a 10x replay gives the same results as a 1x replay. Claims dated more than 60 s ahead of the clock are rejected, and only Range Station measurements move the clock once one has been heard, so a spoofed time cannot make the detector forget other aircraft.

## Results

30 minutes of synthetic traffic around Toronto Pearson (97 aircraft, about 35 at a time), 10 random seeds per scenario. Each seed changes which aircraft is attacked, where ghosts appear and the range noise.

| Scenario | What is injected | Caught | False alarms | Median time to detect |
|---|---|---|---|---|
| normal | nothing | - | 0 | - |
| ghost | 2 fake aircraft | 20/20 | 0 | 20 s |
| jump | real aircraft shifted 15 km | 10/10 | 0 | 0 s |
| drift | real aircraft slid 15 km along its range circle, slowly | **0/10** | 0 | - |
| mixed | 1 ghost + 1 jump | 20/20 | 0 | 20 s |

The same holds with irregular 10-second reports (closer to real OpenSky data): all ghosts and jumps caught, zero false alarms, jumps detected in a median of 5 s.

### Real traffic

First live recording: 10 minutes of OpenSky traffic around Toronto Pearson on 2 January 2027 (961 position reports, one run per scenario). The positions are real; the range measurements are still simulated from them.

| Scenario | Caught | False alarms | Time to detect |
|---|---|---|---|
| normal | - | 0 | - |
| mixed (1 ghost + 1 jump) | 2/2 | 0 | ghost 174 s, jump 4 s |

The ghost took longer than the usual 20 s most likely because the recording opens with about 6 minutes of sparse, old positions that OpenSky still returned for some aircraft. The replay only sends ghost reports at recorded times, so the detector had little to work with until regular traffic began. A synthetic recording with a similar sparse start showed the same delay (138 s, against 20 s without it).

### Known miss

**The drift attack is missed on purpose.** It keeps the aircraft's distance from the Range Station exactly right and moves slowly enough to look physically possible, so one Range Station cannot see it. Phase 4 adds a second Range Station, which can.

## Quick start

Needs JDK 17+ and Python 3.9+. No other dependencies to run.

```bash
python rc.py sample            # create data/sample_yyz.jsonl (synthetic, deterministic)
python rc.py picket            # terminal 1: build and run Black Picket, the Java detector
python rc.py replay mixed      # terminal 2: replay at 10x with one ghost and one jump, then score it
python rc.py demo --seeds 10   # every scenario over 10 seeds (takes about a minute)
```

Use `python3` on Linux/macOS if `python` isn't Python 3. Scenarios: `normal`, `ghost`, `jump`, `drift`, `mixed`.

### Real data

```bash
python rc.py record --minutes 60      # record real traffic around Toronto Pearson from OpenSky
python rc.py replay mixed --recording data/recording_yyz.jsonl
```

Anonymous OpenSky access works with lower limits. For more, create an API client in your OpenSky account and set `OPENSKY_CLIENT_ID` and `OPENSKY_CLIENT_SECRET`.

## Tests

```bash
cd black-picket && mvn test      # JUnit 5: geometry, message parsing, all three checks, the drift limitation
python -m pytest tests           # pytest: geometry, attack planning, report scoring
```

## Project layout

```
black-picket/  Black Picket, the Java detector (Maven project; rc.py builds it with plain javac)
tools/         recorder, sample generator, replay + attacks, report
tests/         Python tests
rc.py          command-line console
docs/PLAN.md   phase-by-phase plan
docs/adr/      architecture decision records: why key choices were made
```

## Data

Real traffic comes from the [OpenSky Network](https://opensky-network.org) (non-commercial use). The repository ships only the sample generator and the recorder script, no recorded data.

## Disclaimer

This is a research and learning prototype built from public principles and public data. It is not a certified aviation system.

## Licence

[MIT](LICENSE)
