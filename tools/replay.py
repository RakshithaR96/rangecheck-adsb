"""Replay a recording into Black Picket, optionally injecting spoofing attacks.

For every time step the replay sends two streams, like the real world would:
  1. ADS-B claims: what each aircraft broadcasts (attackers can change these)
  2. Ranges:       what the Range Station measures from the REAL aircraft
                   (true position + noise). Ghosts have no real aircraft, so no range.

Attacks (all positions are computed, nothing hard-coded):
  ghost  - a fake aircraft that doesn't exist, flying across the area
  jump   - a real aircraft's broadcast position suddenly shifts 15 km
  drift  - a real aircraft's position slides 15 km ALONG its range circle, slowly.
           Range stays the same and speed stays plausible, so v1's checks should
           MISS it. This is deliberate: it shows the limit of a single Range
           Station and motivates v3 (more Range Stations / ML).

What was injected, and when, is written to run/ground_truth.jsonl so the report
can score the detector.
"""
from __future__ import annotations

import json
import random
import statistics
import threading
import time
import urllib.request
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from geo import bearing, destination, ground_distance, slant_range

RANGE_NOISE_M = 150.0      # 1-sigma range noise
RANGE_MISS_PROB = 0.02     # fraction of interrogations that get no reply
JUMP_KM = 15.0

SCENARIOS = {
    "normal": "No attack. Expect no alerts (any alert is a false alarm).",
    "ghost": "Two fake aircraft appear and fly across the area.",
    "jump": "One aircraft's broadcast position jumps 15 km for 4 minutes.",
    "drift": "One aircraft's position slowly slides 15 km along its range circle. Expect no alert: one Range Station cannot see this.",
    "mixed": "One ghost plus one jump.",
}


@dataclass
class Attack:
    kind: str
    icao: str
    callsign: str
    start: float
    end: float
    detail: str
    params: dict = field(default_factory=dict)


def load(path: str) -> dict[float, list[dict]]:
    by_t: dict[float, list[dict]] = defaultdict(list)
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                r = json.loads(line)
                by_t[r["t"]].append(r)
    return dict(sorted(by_t.items()))


def _presence(steps: dict[float, list[dict]]) -> dict[str, list[dict]]:
    tracks: dict[str, list[dict]] = defaultdict(list)
    for rows in steps.values():
        for r in rows:
            tracks[r["icao"]].append(r)
    return tracks


def plan(scenario: str, steps: dict, range_station: tuple[float, float, float], seed: int = 42) -> list[Attack]:
    rng = random.Random(seed)
    times = list(steps)
    t0, t1 = times[0], times[-1]
    step = statistics.median([b - a for a, b in zip(times, times[1:])]) if len(times) > 1 else 5
    tracks = _presence(steps)
    used = set(tracks)
    attacks: list[Attack] = []

    def pick_victim(start: float, duration: float) -> dict | None:
        """A real airborne aircraft, 20-150 km from the Range Station, present for the whole attack."""
        best = []
        for icao, rows in tracks.items():
            ts = [r["t"] for r in rows]
            if ts[0] > start - 30 or ts[-1] < start + duration + 30:
                continue
            r = min(rows, key=lambda x: abs(x["t"] - start))
            d = ground_distance(range_station[0], range_station[1], r["lat"], r["lon"])
            if 20_000 < d < 150_000 and not r["on_ground"] and r["alt_m"] > 1000:
                best.append(icao)
        return tracks[rng.choice(sorted(best))][0] if best else None

    def ghost(start: float, n: int) -> None:
        for _ in range(n):
            while True:
                icao = f"c3{rng.randint(0, 0xffff):04x}"
                if icao not in used:
                    used.add(icao)
                    break
            callsign = f"{rng.choice(['ACA', 'WJA', 'POE'])}{rng.randint(3000, 3999)}"
            b = rng.uniform(0, 360)
            lat, lon = destination(range_station[0], range_station[1], b, 80_000)
            attacks.append(Attack("ghost", icao, callsign, start, start + 600,
                                  "fake aircraft with no real transponder",
                                  {"lat": lat, "lon": lon, "hdg": (b + 180 + rng.uniform(-30, 30)) % 360,
                                   "alt": 9500.0, "spd": 230.0, "step": step}))
            start += 60

    def shift(kind: str, start: float, duration: float) -> None:
        v = pick_victim(start, duration)
        if v is None:
            print(f"warning: no suitable aircraft for '{kind}' attack in this recording; skipped")
            return
        detail = (f"broadcast position shifted {JUMP_KM:.0f} km away from the Range Station"
                  if kind == "jump" else
                  f"position slides {JUMP_KM:.0f} km along its range circle (range unchanged)")
        attacks.append(Attack(kind, v["icao"], v["callsign"], start, start + duration, detail))

    span = t1 - t0
    if scenario == "ghost":
        ghost(t0 + min(300, span * 0.2), 2)
    elif scenario == "jump":
        shift("jump", t0 + min(600, span * 0.3), 240)
    elif scenario == "drift":
        shift("drift", t0 + min(600, span * 0.3), 480)
    elif scenario == "mixed":
        ghost(t0 + min(300, span * 0.2), 1)
        shift("jump", t0 + min(900, span * 0.5), 240)
    elif scenario != "normal":
        raise ValueError(f"unknown scenario {scenario}; choose from {', '.join(SCENARIOS)}")
    return attacks


def _spoofed_position(a: Attack, r: dict, t: float, range_station) -> tuple[float, float]:
    """Where the attacker makes the aircraft APPEAR to be."""
    s_lat, s_lon = range_station[0], range_station[1]
    b = bearing(s_lat, s_lon, r["lat"], r["lon"])
    if a.kind == "jump":
        return destination(r["lat"], r["lon"], b, JUMP_KM * 1000)
    # drift: trapezoid offset (ramp 180 s, hold, ramp 180 s), rotated around the Range Station
    ramp = 180.0
    frac = min(1.0, (t - a.start) / ramp, (a.end - t) / ramp)
    dist = ground_distance(s_lat, s_lon, r["lat"], r["lon"])
    angle = (JUMP_KM * 1000 * max(0.0, frac)) / dist * 57.29578
    return destination(s_lat, s_lon, b + angle, dist)


def _line(r: dict, lat: float, lon: float) -> str:
    return (f"{r['icao']},{r['callsign']},{r['t']},{lat:.5f},{lon:.5f},{r['alt_m']},"
            f"{r['gs_mps']},{r['track_deg']},{str(r['on_ground']).lower()}")


def _post(url: str, body: str) -> None:
    if not body:
        return
    req = urllib.request.Request(url, data=body.encode(), method="POST", headers={"Content-Type": "text/plain"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        resp.read()


def run(target: str, recording: str, scenario: str, range_station: tuple[float, float, float],
        speed: float = 10.0, coverage_m: float = 200_000, seed: int = 42, run_dir: str = "run",
        stop: threading.Event | None = None, progress=None) -> dict:
    """Replay `recording` into Black Picket at `target`. speed<=0 means as fast as possible."""
    stop = stop or threading.Event()
    steps = load(recording)
    attacks = plan(scenario, steps, range_station, seed)
    by_icao = {a.icao: a for a in attacks if a.kind != "ghost"}
    ghosts = [a for a in attacks if a.kind == "ghost"]
    rng = random.Random(seed + 1)
    # Unique per run: two runs started in the same second must never share an id,
    # or the report would mix their alerts.
    run_id = f"{scenario}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"

    Path(run_dir).mkdir(exist_ok=True)
    times = list(steps)
    with open(Path(run_dir) / "ground_truth.jsonl", "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"event": "run", "run_id": run_id, "scenario": scenario, "recording": recording,
                             "t0": times[0], "t1": times[-1], "seed": seed}) + "\n")
        for a in attacks:
            fh.write(json.dumps({"event": "attack", "kind": a.kind, "icao": a.icao, "callsign": a.callsign,
                                 "start_t": a.start, "end_t": a.end, "detail": a.detail}) + "\n")

    _post(f"{target}/reset?run={run_id}", "x")
    wall0, sim0 = time.monotonic(), times[0]
    sent = 0
    for i, t in enumerate(times):
        if stop.is_set():
            break
        if speed > 0:  # keep sim time and wall time in step
            delay = (t - sim0) / speed - (time.monotonic() - wall0)
            if delay > 0 and stop.wait(delay):  # like sleep, but ends early if asked to stop
                break
        claims, ranges = [], []
        for r in steps[t]:
            lat, lon = r["lat"], r["lon"]
            a = by_icao.get(r["icao"])
            if a and a.start <= t <= a.end:
                lat, lon = _spoofed_position(a, r, t, range_station)
            claims.append(_line(r, lat, lon))
            # The measurement always comes from where the aircraft REALLY is
            true_r = slant_range(*range_station, r["lat"], r["lon"], r["alt_m"])
            if true_r <= coverage_m and rng.random() > RANGE_MISS_PROB:
                measured = max(0.0, true_r + rng.gauss(0, RANGE_NOISE_M))
                ranges.append(f"{r['icao']},{t},{measured:.1f}")
        for g in ghosts:
            if g.start <= t <= g.end:
                p = g.params
                lat, lon = destination(p["lat"], p["lon"], p["hdg"], p["spd"] * (t - g.start))
                claims.append(f"{g.icao},{g.callsign},{t},{lat:.5f},{lon:.5f},{p['alt']},{p['spd']},"
                              f"{p['hdg']:.1f},false")
        _post(f"{target}/adsb", "\n".join(claims))
        _post(f"{target}/range", "\n".join(ranges))
        sent += len(claims)
        if progress and i % 12 == 0:
            progress({"run_id": run_id, "step": i + 1, "steps": len(times), "sim_t": t, "claims_sent": sent})
    result = {"run_id": run_id, "scenario": scenario, "steps": len(times), "claims_sent": sent,
              "attacks": [a.__dict__ | {"params": {}} for a in attacks], "stopped": stop.is_set()}
    if progress:
        progress(result | {"step": len(times), "steps": len(times), "done": True})
    return result
