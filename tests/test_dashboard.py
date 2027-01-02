import time

import pytest

pytest.importorskip("fastapi", reason="dashboard packages not installed")
from fastapi.testclient import TestClient  # noqa: E402

from dashboard import server  # noqa: E402

STATION = {"lat": 43.6777, "lon": -79.6248, "alt_m": 173.0, "coverage_m": 200_000.0}
ANSWERS = {"/summary": {"range_station": STATION}, "/tracks": [{"icao": "c00001", "status": "SUSPECT"}],
           "/alerts": [{"type": "RANGE_MISMATCH"}]}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(server, "replayer", server.Replayer())
    monkeypatch.setattr(server, "ask_picket", ANSWERS.__getitem__)
    return TestClient(server.app, base_url="http://127.0.0.1:8000")


@pytest.fixture
def fake_run(monkeypatch):
    """Replace the real replay with one that waits until it is stopped, or ends at once."""
    calls = []

    def install(attacks=(), wait=False, error=None):
        def run(target, recording, scenario, range_station, stop=None, progress=None, **options):
            calls.append((scenario, range_station, options))
            progress({"step": 1, "steps": 4})
            if error:
                raise error
            stopped = stop.wait(5) if wait else False
            return {"attacks": [{"kind": k} for k in attacks], "stopped": stopped}
        monkeypatch.setattr(server.replay, "run", run)
        return calls
    return install


def _replay_state(client):
    return client.get("/api/state").json()["replay"]


def _wait_for(client, phase):
    for _ in range(100):
        if _replay_state(client)["phase"] == phase:
            return _replay_state(client)
        time.sleep(0.02)
    pytest.fail(f"replay never reached '{phase}': {_replay_state(client)}")


def test_state_passes_on_black_pickets_answers_unchanged(client):
    assert client.get("/api/state").json() == {
        "connected": True, "replay": {"phase": "idle"}, "summary": ANSWERS["/summary"],
        "tracks": ANSWERS["/tracks"], "alerts": ANSWERS["/alerts"]}


def test_nothing_works_without_black_picket_but_the_page_is_told(client, monkeypatch):
    def refused(path):
        raise ConnectionRefusedError
    monkeypatch.setattr(server, "ask_picket", refused)
    assert client.get("/api/state").json()["connected"] is False
    assert client.post("/api/replay", json={"scenario": "ghost"}).status_code == 503


def test_button_runs_the_same_replay_as_the_command_line(client, fake_run):
    calls = fake_run(attacks=["ghost", "ghost"])
    assert client.post("/api/replay", json={"scenario": "ghost", "speed": 60}).status_code == 200
    assert _wait_for(client, "finished")["missing_attacks"] == []
    (scenario, station, options), = calls
    assert scenario == "ghost" and station == (43.6777, -79.6248, 173.0)
    assert options["speed"] == 60 and options["coverage_m"] == 200_000


def test_only_one_replay_at_a_time_and_stop_ends_it(client, fake_run):
    fake_run(wait=True)
    client.post("/api/replay", json={"scenario": "normal"})
    assert client.post("/api/replay", json={"scenario": "ghost"}).status_code == 409
    client.post("/api/stop")
    _wait_for(client, "stopped")
    assert client.post("/api/replay", json={"scenario": "ghost"}).status_code == 200
    client.post("/api/stop")


def test_a_skipped_attack_is_reported(client, fake_run):
    fake_run(attacks=[])  # what replay.run returns when no aircraft is suitable
    client.post("/api/replay", json={"scenario": "drift"})
    assert _wait_for(client, "finished")["missing_attacks"] == ["drift"]


def test_a_failed_replay_is_reported(client, fake_run):
    fake_run(error=OSError("connection lost"))
    client.post("/api/replay", json={"scenario": "jump"})
    assert _wait_for(client, "failed")["error"] == "connection lost"


@pytest.mark.parametrize("body", [{"scenario": "teleport"}, {"scenario": "ghost", "speed": 0}])
def test_bad_requests_are_refused(client, body):
    assert client.post("/api/replay", json=body).status_code in (400, 422)


def test_other_websites_cannot_press_the_buttons(client, fake_run):
    fake_run()
    body = {"scenario": "ghost"}
    assert client.post("/api/replay", json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/stop", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/state", headers={"Host": "evil.example"}).status_code == 400
    assert client.post("/api/replay", json=body, headers={"Origin": "http://127.0.0.1:8000"}).status_code == 200


def test_page_says_whether_the_traffic_is_generated(client, tmp_path):
    assert client.get("/api/scenarios").json()["traffic"] == "generated sample, not real aircraft"
    server.replayer.recording = tmp_path / "real2.jsonl"
    assert client.get("/api/scenarios").json()["traffic"] == "recording real2.jsonl"


def test_every_scenario_has_its_expected_attacks_listed():
    assert set(server.WANTED) == set(server.replay.SCENARIOS)


@pytest.mark.parametrize("path", ["/", "/app.js", "/style.css", "/vendor/leaflet/leaflet.js",
                                  "/vendor/leaflet/leaflet.css"])
def test_page_files_are_served(client, path):
    assert client.get(path).status_code == 200
