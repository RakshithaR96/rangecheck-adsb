import pytest

pytest.importorskip("fastapi", reason="dashboard packages not installed")
from fastapi.testclient import TestClient  # noqa: E402

from dashboard import server  # noqa: E402

client = TestClient(server.app)


def test_state_passes_on_black_pickets_answers_unchanged(monkeypatch):
    answers = {"/summary": {"tracks": 1}, "/tracks": [{"icao": "c00001", "status": "SUSPECT"}]}
    monkeypatch.setattr(server, "ask_picket", answers.__getitem__)
    assert client.get("/api/state").json() == {
        "connected": True, "summary": answers["/summary"], "tracks": answers["/tracks"]}


def test_state_says_so_when_black_picket_is_not_running(monkeypatch):
    monkeypatch.setattr(server, "PICKET_URL", "http://127.0.0.1:1")  # nothing listens here
    response = client.get("/api/state")
    assert response.status_code == 200 and response.json() == {"connected": False}


@pytest.mark.parametrize("path", ["/", "/app.js", "/style.css", "/vendor/leaflet/leaflet.js",
                                  "/vendor/leaflet/leaflet.css"])
def test_page_files_are_served(path):
    assert client.get(path).status_code == 200
