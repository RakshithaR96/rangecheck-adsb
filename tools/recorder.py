"""Record real ADS-B traffic from the OpenSky Network into a JSON-lines file.

OpenSky data is free for research and non-commercial use. Read their terms:
https://opensky-network.org/about/terms-of-use

Anonymous access works with lower limits. For more, create an OpenSky account,
create an API client in your account page, and set:
    OPENSKY_CLIENT_ID / OPENSKY_CLIENT_SECRET   (environment variables)

Output format (one aircraft snapshot per line), the same as data/sample_yyz.jsonl:
    {"t": 1766150400, "icao": "c0ffee", "callsign": "ACA123", "lat": 43.7, "lon": -79.6,
     "alt_m": 3000.0, "gs_mps": 150.0, "track_deg": 240.0, "on_ground": false}

Standard library only.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://opensky-network.org/api/states/all"
TOKEN_URL = "https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token"

# Box around Toronto Pearson (CYYZ), roughly 150 km across
DEFAULT_BBOX = {"lamin": 42.95, "lamax": 44.40, "lomin": -80.70, "lomax": -78.55}

# OpenSky keeps listing an aircraft for minutes after its last position. Skip positions older than this.
MAX_AGE_S = 60


class TokenManager:
    """OAuth2 client-credentials token, refreshed shortly before it expires."""

    def __init__(self, client_id: str, client_secret: str) -> None:
        self.client_id, self.client_secret = client_id, client_secret
        self.token, self.expires = None, 0.0

    def get(self) -> str:
        if self.token and time.time() < self.expires - 60:
            return self.token
        body = urllib.parse.urlencode({
            "grant_type": "client_credentials",
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }).encode()
        req = urllib.request.Request(TOKEN_URL, data=body, method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read())
        self.token = data["access_token"]
        self.expires = time.time() + float(data.get("expires_in", 1800))
        return self.token


def fetch(bbox: dict, tokens: TokenManager | None) -> dict:
    url = API + "?" + urllib.parse.urlencode(bbox)
    headers = {"Authorization": f"Bearer {tokens.get()}"} if tokens else {}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def to_rows(snapshot: dict) -> list[dict]:
    """Convert OpenSky state vectors (positional arrays) into our row format, skipping old positions."""
    rows = []
    now = snapshot.get("time")  # OpenSky's own clock, so a wrong clock on this computer doesn't matter
    for s in snapshot.get("states") or []:
        # index: 0 icao24, 1 callsign, 3 time_position, 5 lon, 6 lat, 7 baro_alt,
        #        8 on_ground, 9 velocity, 10 true_track, 13 geo_alt
        if s[5] is None or s[6] is None or s[3] is None:
            continue
        if now is not None and now - s[3] > MAX_AGE_S:
            continue
        alt = s[13] if s[13] is not None else (s[7] if s[7] is not None else 0.0)
        rows.append({
            "t": int(s[3]),
            "icao": s[0].strip().lower(),
            "callsign": (s[1] or "").strip(),
            "lat": round(s[6], 5),
            "lon": round(s[5], 5),
            "alt_m": round(float(alt), 1),
            "gs_mps": round(float(s[9] or 0.0), 1),
            "track_deg": round(float(s[10] or 0.0), 1),
            "on_ground": bool(s[8]),
        })
    return rows


def record(out_path: str, minutes: float, interval: float, bbox: dict = DEFAULT_BBOX) -> None:
    cid, secret = os.environ.get("OPENSKY_CLIENT_ID"), os.environ.get("OPENSKY_CLIENT_SECRET")
    tokens = TokenManager(cid, secret) if cid and secret else None
    if tokens is None:
        print("No OPENSKY_CLIENT_ID/SECRET set: using anonymous access (lower limits).")
        interval = max(interval, 10.0)
    end = time.time() + minutes * 60
    seen: set[tuple[str, int]] = set()
    n_rows = n_polls = 0
    with open(out_path, "a", encoding="utf-8") as fh:
        while time.time() < end:
            try:
                rows = to_rows(fetch(bbox, tokens))
                new = 0
                for r in rows:
                    key = (r["icao"], r["t"])
                    if key in seen:  # OpenSky repeats a position until a new one arrives
                        continue
                    seen.add(key)
                    fh.write(json.dumps(r) + "\n")
                    new += 1
                fh.flush()
                n_rows += new
                n_polls += 1
                print(f"poll {n_polls}: {len(rows)} aircraft, {new} new positions, {n_rows} total", flush=True)
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    print("rate limited (429) - waiting 60 s; consider a longer --interval", flush=True)
                    time.sleep(60)
                    continue
                print(f"HTTP {e.code}: {e.reason}", file=sys.stderr)
            except Exception as e:  # network hiccup: keep recording
                print(f"error: {e}", file=sys.stderr)
            time.sleep(interval)
    print(f"saved {n_rows} positions to {out_path}")
