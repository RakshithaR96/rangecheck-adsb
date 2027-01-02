# RangeCheck ADS-B

Detecting ADS-B spoofing by cross-checking each aircraft's claimed position against an independent range measurement, which is simulated in this prototype.

> Status: **Phase 1 (core detection) is done.** Next: Phase 2, the dashboard. See [docs/PLAN.md](docs/PLAN.md) for the phase-by-phase plan.

## The problem

Aircraft broadcast their position over ADS-B with no encryption and no authentication. Anyone with an inexpensive radio can inject a fake aircraft, or make a real one appear somewhere it isn't.

## The idea

An independent range measurement shows how far away an aircraft really is, by timing a radio reply. An attacker can fake a broadcast, but faking a timed reply is much harder. RangeCheck compares the two, using two components:

- **Range Station:** the source of the independent range measurement. In this prototype it is simulated by the replay tool; no real ranging equipment is used.
- **Black Picket:** the Java detector. It checks every ADS-B claim against the measured ranges and raises alerts.

## Architecture

```mermaid
flowchart LR
    OS[(OpenSky Network<br/>real ADS-B traffic)] --> REC[Recorder<br/>Python]
    REC --> FILE[(Recording<br/>JSON lines)]
    FILE --> REP[Replay + attack injector<br/>Python]
    REP -- "ADS-B claims<br/>(may be spoofed)" --> BP
    REP -- "Simulated range measurements<br/>(from recorded positions)" --> BP
    subgraph BP[Black Picket - Java]
        K[Kinematics check] --> R[Range reply check] --> M[Range match check]
    end
    BP --> AL[(Alert log)]
    AL --> SC[Scoring report<br/>Python]
```

For every time step the replay sends two streams, as the real world would: what each aircraft **claims** (which an attacker can change) and what the Range Station **measures** (simulated from the aircraft's recorded position before any attack, plus 150 m of noise, with 2% of replies lost). A ghost is assumed to have nothing that can answer, so it gets no measurement at all.

## How detection works

Black Picket keeps one track per aircraft and runs three checks:

| Check | Question | Flags | Threshold |
|---|---|---|---|
| Kinematics | Did it move faster than any airliner can? | `KINEMATIC_JUMP` | 400 m/s between reports |
| Range reply | Does anything answer our interrogations? | `NO_RANGE_REPLY` (ghost) | no reply for 20 s and 5 claims in a row |
| Range match | Does the measured slant range fit the claimed position? | `RANGE_MISMATCH` | median of last 3 residuals above 1 km |

An aircraft is `VERIFIED` once three measurements in a row agree with its claims, and goes back to `VERIFIED` (with a `RECOVERED` alert) when a spoof stops. Detection runs on recording time, not wall-clock time, so a 10x replay gives the same results as a 1x replay. Claims dated more than 60 s ahead of the clock are rejected, and only Range Station measurements move the clock once one has been heard, so a spoofed time cannot make the detector forget other aircraft.

## Results

The range measurements are simulated in every test, so honest aircraft agree with them almost by design. These results check the detection logic. They do not validate it against an operational ranging system.

### Synthetic position reports, simulated range measurements

30 minutes of synthetic traffic around Toronto Pearson (97 aircraft, about 35 at a time), 10 random seeds per scenario. Each seed changes which aircraft is attacked, where ghosts appear and the range noise.

| Scenario | What is injected | Caught | False alarms | Median time to detect |
|---|---|---|---|---|
| normal | nothing | - | 0 | - |
| ghost | 2 fake aircraft | 20/20 | 0 | 20 s |
| jump | real aircraft shifted 15 km | 10/10 | 0 | 0 s |
| drift | real aircraft slid 15 km along its range circle, slowly | **0/10** | 0 | - |
| mixed | 1 ghost + 1 jump | 20/20 | 0 | 20 s |

The same holds with irregular 10-second reports (closer to real OpenSky data): all ghosts and jumps caught, zero false alarms, jumps detected in a median of 5 s.

### Real position reports, simulated range measurements

Two recordings of real position reports around Toronto Pearson, made with OpenSky on 2 January 2027. The range measurements and the attacks are simulated. Each scenario was run once per recording.

| | Recording 1 | Recording 2 |
|---|---|---|
| Length | 10 minutes | 30 minutes |
| Real position reports | 961 | 2,262 |
| Simulated range measurements | 936 | 2,218 |
| False alarms, normal scenario | 0 | 0 |
| False alarms, mixed scenario | 0 | 0 |
| Attacks caught, mixed scenario (1 ghost + 1 jump) | 2/2 | 2/2 |
| Time to detect the ghost | 174 s | 22 s |
| Time to detect the jump | 4 s | 6 s |

**Why the ghost took 174 s in recording 1:** most likely because it opens with about 6 minutes of sparse, old positions that OpenSky still returned for some aircraft. The replay only sends ghost reports at recorded times, so the detector had little to work with until regular traffic began. In recording 2, 18 old position reports were removed from the start before the replay. The recorder now skips positions more than 60 s old, so new recordings do not need this step.

**Drift** has only been tested on synthetic position reports. Recording 2 had no aircraft suitable for the attack.

### Known miss

**The drift attack is missed on purpose.** It keeps the aircraft's distance from the Range Station exactly right and moves slowly enough to look physically possible, so one Range Station cannot see it. Phase 4 adds a second Range Station, which can.

## Quick start

Needs JDK 17+ and Python 3.9+. Only the live map needs extra packages.

```bash
python rc.py sample            # create data/sample_yyz.jsonl (synthetic, deterministic)
python rc.py picket            # terminal 1: build and run Black Picket, the Java detector
python rc.py replay mixed      # terminal 2: replay at 10x with one ghost and one jump, then score it
python rc.py demo --seeds 10   # every scenario over 10 seeds (takes about a minute)
```

Use `python3` on Linux/macOS if `python` isn't Python 3. Scenarios: `normal`, `ghost`, `jump`, `drift`, `mixed`.

### Live map

```bash
python -m pip install -r requirements.txt   # once
python rc.py picket                         # terminal 1
python rc.py dashboard                      # terminal 2: then open http://127.0.0.1:8000
```

Click a scenario to start it. The buttons replay the synthetic sample; to use a recording of real position reports, start the dashboard with `--recording data/recording_yyz.jsonl`.

| On the map | Status | Meaning |
|---|---|---|
| Green | `VERIFIED` | Position matches the range measurement |
| Grey | `PENDING` | Not enough evidence yet |
| Orange, dashed ring | `UNVERIFIED` | No range reply: possible ghost |
| Red, solid ring | `SUSPECT` | Contradicts the evidence |

The page also lists every alert in the run. It only displays what Black Picket decides. The background map needs internet access.

### Real data

```bash
python rc.py record --minutes 60      # record real traffic around Toronto Pearson from OpenSky
python rc.py replay mixed --recording data/recording_yyz.jsonl
```

Anonymous OpenSky access works with lower limits. For more, create an API client in your OpenSky account and set `OPENSKY_CLIENT_ID` and `OPENSKY_CLIENT_SECRET`.

## Tests

```bash
cd black-picket && mvn test      # JUnit 5: geometry, message parsing, all three checks, the drift limitation
python -m pip install -r requirements-dev.txt
python -m pytest tests           # pytest: geometry, recorder, dashboard server, attack planning, report scoring
```

## Project layout

```
black-picket/  Black Picket, the Java detector (Maven project; rc.py builds it with plain javac)
dashboard/     live map: FastAPI server and web page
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
