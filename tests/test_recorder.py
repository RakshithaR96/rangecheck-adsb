import json

import recorder

NOW = 1_766_150_400


def _state(icao, age_s):
    """One OpenSky state vector whose position is age_s seconds old (None = no position time)."""
    t = None if age_s is None else NOW - age_s
    return [icao, "TST123  ", "Canada", t, NOW, -79.6, 43.7, 3000.0, False, 150.0, 240.0, 0.0, None, 3050.0]


def _icaos(rows):
    return [r["icao"] for r in rows]


def test_positions_older_than_the_limit_are_skipped():
    snapshot = {"time": NOW, "states": [_state("c00001", 5), _state("c00002", 61), _state("c00003", 400)]}
    assert _icaos(recorder.to_rows(snapshot)) == ["c00001"]


def test_a_position_exactly_at_the_limit_is_kept():
    snapshot = {"time": NOW, "states": [_state("c00001", recorder.MAX_AGE_S)]}
    assert _icaos(recorder.to_rows(snapshot)) == ["c00001"]


def test_row_format_matches_the_sample_recording():
    (row,) = recorder.to_rows({"time": NOW, "states": [_state("C00001", 5)]})
    assert row == {"t": NOW - 5, "icao": "c00001", "callsign": "TST123", "lat": 43.7, "lon": -79.6,
                   "alt_m": 3050.0, "gs_mps": 150.0, "track_deg": 240.0, "on_ground": False}


def test_missing_position_time_or_empty_answer_is_handled():
    assert recorder.to_rows({"time": NOW, "states": [_state("c00001", None)]}) == []
    assert recorder.to_rows({"time": NOW, "states": None}) == []


def test_recording_starts_without_old_positions(tmp_path, monkeypatch):
    snapshot = {"time": NOW, "states": [_state("c00001", 5), _state("c00002", 350)]}
    monkeypatch.setattr(recorder, "fetch", lambda bbox, tokens: snapshot)
    clock = iter([0, 0, 100])  # start, first check, then past the end: exactly one poll
    monkeypatch.setattr(recorder.time, "time", lambda: next(clock))
    monkeypatch.setattr(recorder.time, "sleep", lambda s: None)
    monkeypatch.delenv("OPENSKY_CLIENT_ID", raising=False)
    out = tmp_path / "rec.jsonl"
    recorder.record(str(out), minutes=1, interval=10)
    assert _icaos(json.loads(line) for line in out.read_text().splitlines()) == ["c00001"]
