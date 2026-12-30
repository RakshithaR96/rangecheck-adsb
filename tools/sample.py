"""Generate a realistic synthetic recording around Toronto Pearson for development.

It has the same format as recorder.py output, so everything downstream works the
same with synthetic or real data. Arrivals descend toward the airport, departures
climb away, and overflights cross at cruise altitude. Deterministic (seeded).
"""
from __future__ import annotations

import json
import random

from geo import bearing, destination, ground_distance

YYZ = (43.6777, -79.6248)
AIRLINES = ["ACA", "WJA", "POE", "TSC", "FLE", "JZA", "DAL", "UAL", "AAL", "BAW", "AFR", "DLH"]


def _icao(rng: random.Random, used: set[str]) -> str:
    while True:
        code = f"c{rng.randint(0, 0x3ffff):05x}" if rng.random() < 0.7 else f"a{rng.randint(0, 0xfffff):05x}"
        if code not in used:
            used.add(code)
            return code


def _flight(rng, used, kind, t_start, step):
    callsign = f"{rng.choice(AIRLINES)}{rng.randint(100, 2999)}"
    icao = _icao(rng, used)
    rows = []
    if kind == "arrival":
        b_in = rng.uniform(0, 360)
        lat, lon = destination(*YYZ, b_in, rng.uniform(90_000, 140_000))
        alt, speed = rng.uniform(3500, 6500), rng.uniform(160, 200)
        t = t_start
        while True:
            dist = ground_distance(lat, lon, *YYZ)
            if dist < 1500:
                break
            hdg = bearing(lat, lon, *YYZ)
            frac = min(1.0, dist / 120_000)
            target_speed = 75 + (speed - 75) * frac
            target_alt = max(0.0, alt * frac)
            rows.append(_row(t, icao, callsign, lat, lon, target_alt, target_speed, hdg, False))
            lat, lon = destination(lat, lon, hdg, target_speed * step)
            t += step
    elif kind == "departure":
        hdg = rng.choice([50, 60, 150, 230, 240, 330]) + rng.uniform(-5, 5)
        lat, lon = YYZ
        alt, spd, t = 0.0, 80.0, t_start
        while ground_distance(lat, lon, *YYZ) < 150_000:
            rows.append(_row(t, icao, callsign, lat, lon, alt, spd, hdg, alt < 10))
            alt = min(10_000.0, alt + 12 * step)
            spd = min(240.0, spd + 1.5 * step)
            lat, lon = destination(lat, lon, hdg, spd * step)
            t += step
    else:  # overflight: a chord across the area at cruise level
        b_in = rng.uniform(0, 360)
        lat, lon = destination(*YYZ, b_in, 140_000)
        hdg = (b_in + 180 + rng.uniform(-35, 35)) % 360
        alt, spd, t = rng.choice([10_360, 10_970, 11_580, 12_190]), rng.uniform(225, 260), t_start
        while ground_distance(lat, lon, *YYZ) <= 141_000:
            rows.append(_row(t, icao, callsign, lat, lon, alt, spd, hdg, False))
            lat, lon = destination(lat, lon, hdg, spd * step)
            t += step
    return rows


def _row(t, icao, callsign, lat, lon, alt, spd, hdg, on_ground):
    return {"t": int(t), "icao": icao, "callsign": callsign, "lat": round(lat, 5), "lon": round(lon, 5),
            "alt_m": round(alt, 1), "gs_mps": round(spd, 1), "track_deg": round(hdg, 1), "on_ground": on_ground}


def generate(out_path: str, minutes: float = 30, step: int = 5, seed: int = 7,
             t0: int = 1_766_150_400) -> int:
    rng = random.Random(seed)
    used: set[str] = set()
    rows: list[dict] = []
    duration = int(minutes * 60)
    # Some traffic already in the air at t0, then a steady flow
    for kind, per_min in (("arrival", 0.9), ("departure", 0.8), ("overflight", 0.5)):
        n = int(per_min * (minutes + 20))
        for _ in range(n):
            start = t0 + rng.randint(-20 * 60, duration)
            start -= (start - t0) % step
            rows += [r for r in _flight(rng, used, kind, start, step) if t0 <= r["t"] <= t0 + duration]
    rows.sort(key=lambda r: (r["t"], r["icao"]))
    with open(out_path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    return len(rows)
