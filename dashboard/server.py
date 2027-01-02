"""The dashboard's web server: serves the map page, passes on what Black Picket says,
and starts replays when a scenario button is clicked.

It makes no detection decisions. Every status and alert on the page comes from Black Picket,
and replays use the same code as 'python rc.py replay', so the page and the command line agree.

  GET  /                the map page (files in dashboard/static)
  GET  /api/scenarios   which traffic the buttons use, and what each scenario does
  GET  /api/state       Black Picket's summary, tracks and alerts, plus the replay's progress
  POST /api/replay      start a replay: {"scenario": "ghost", "speed": 20}
  POST /api/stop        stop the running replay
"""
from __future__ import annotations

import json
import os
import sys
import threading
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import replay  # noqa: E402
import sample  # noqa: E402

PICKET_URL = os.environ.get("RC_PICKET_URL", "http://127.0.0.1:8090")
SAMPLE = ROOT / "data" / "sample_yyz.jsonl"

# Which attacks each scenario should contain. A short recording may have no suitable aircraft.
WANTED = {"normal": set(), "ghost": {"ghost"}, "jump": {"jump"}, "drift": {"drift"}, "mixed": {"ghost", "jump"}}


def ask_picket(path: str):
    """Fetch one of Black Picket's JSON answers, e.g. /tracks."""
    with urllib.request.urlopen(f"{PICKET_URL}{path}", timeout=3) as r:
        return json.loads(r.read())


class Replayer:
    """Runs one replay at a time in a background thread, so the page stays responsive."""

    def __init__(self) -> None:
        self.recording = SAMPLE
        self.status: dict = {"phase": "idle"}  # always replaced whole, never changed in place
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def start(self, scenario: str, speed: float) -> None:
        with self._lock:
            if self.status["phase"] == "running":
                raise HTTPException(409, "A replay is already running. Stop it first.")
            try:
                station = ask_picket("/summary")["range_station"]
            except (OSError, ValueError):
                raise HTTPException(503, "Black Picket is not running.")
            self._stop = threading.Event()
            self.status = {"phase": "running", "scenario": scenario, "percent": 0}
            threading.Thread(target=self._run, args=(scenario, speed, station, self._stop), daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self, scenario: str, speed: float, station: dict, stop: threading.Event) -> None:
        def progress(p: dict) -> None:
            if not p.get("done"):
                self.status = {"phase": "running", "scenario": scenario, "percent": 100 * p["step"] // p["steps"]}

        try:
            if self.recording == SAMPLE and not SAMPLE.exists():
                SAMPLE.parent.mkdir(exist_ok=True)
                sample.generate(str(SAMPLE))
            result = replay.run(PICKET_URL, str(self.recording), scenario,
                                (station["lat"], station["lon"], station["alt_m"]), speed=speed,
                                coverage_m=station["coverage_m"], run_dir=str(ROOT / "run"),
                                stop=stop, progress=progress)
            missing = WANTED[scenario] - {a["kind"] for a in result["attacks"]}
            self.status = {"phase": "stopped" if result["stopped"] else "finished", "scenario": scenario,
                           "missing_attacks": sorted(missing)}
        except Exception as e:  # show the problem on the page instead of dying silently
            self.status = {"phase": "failed", "scenario": scenario, "error": str(e)}


replayer = Replayer()


class ReplayRequest(BaseModel):
    scenario: str
    speed: float = Field(20, ge=1, le=120)


def traffic_source() -> str:
    """What the buttons replay, in words, so generated aircraft are never mistaken for real ones."""
    return "generated sample, not real aircraft" if replayer.recording == SAMPLE else f"recording {replayer.recording.name}"


def same_site_only(request: Request) -> None:
    """Refuse button clicks sent by some other website that happens to be open in the same browser."""
    origin = request.headers.get("origin")
    if origin and urlsplit(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "Requests from other websites are not allowed.")


app = FastAPI(title="RangeCheck dashboard")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.get("/api/scenarios")
def scenarios() -> dict:
    return {"traffic": traffic_source(), "scenarios": replay.SCENARIOS}


@app.get("/api/state")
def state() -> dict:
    try:
        return {"connected": True, "replay": replayer.status, "summary": ask_picket("/summary"),
                "tracks": ask_picket("/tracks"), "alerts": ask_picket("/alerts")}
    except (OSError, ValueError):  # not running, too slow, or not a JSON answer
        return {"connected": False, "replay": replayer.status}


@app.post("/api/replay", dependencies=[Depends(same_site_only)])
def start_replay(r: ReplayRequest) -> dict:
    if r.scenario not in replay.SCENARIOS:
        raise HTTPException(400, f"Unknown scenario. Choose from {', '.join(replay.SCENARIOS)}.")
    replayer.start(r.scenario, r.speed)
    return replayer.status


@app.post("/api/stop", dependencies=[Depends(same_site_only)])
def stop_replay() -> dict:
    replayer.stop()
    return replayer.status


# Must come last: it answers every path not handled above.
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent / "static", html=True), name="static")
