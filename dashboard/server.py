"""The dashboard's web server: serves the map page and passes on what Black Picket says.

It makes no decisions of its own. Every status shown on the map comes from Black Picket,
so the map and the scoring report can never disagree.

  GET /            the map page (files in dashboard/static)
  GET /api/state   Black Picket's summary and current tracks, in one answer
"""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

PICKET_URL = os.environ.get("RC_PICKET_URL", "http://127.0.0.1:8090")
STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="RangeCheck dashboard")


def ask_picket(path: str):
    """Fetch one of Black Picket's JSON answers, e.g. /tracks."""
    with urllib.request.urlopen(f"{PICKET_URL}{path}", timeout=3) as r:
        return json.loads(r.read())


@app.get("/api/state")
def state() -> dict:
    try:
        return {"connected": True, "summary": ask_picket("/summary"), "tracks": ask_picket("/tracks")}
    except (OSError, ValueError):  # not running, too slow, or not a JSON answer
        return {"connected": False}


# Must come last: it answers every path not handled above.
app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
