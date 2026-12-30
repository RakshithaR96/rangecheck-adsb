import json

import report


def _write(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def _setup(tmp_path, alerts):
    _write(tmp_path / "ground_truth.jsonl", [
        {"event": "run", "run_id": "run-B", "scenario": "mixed", "recording": "x", "t0": 0, "t1": 1800},
        {"event": "attack", "kind": "ghost", "icao": "c30001", "callsign": "G1", "start_t": 300, "end_t": 900,
         "detail": ""},
        {"event": "attack", "kind": "drift", "icao": "c0aaaa", "callsign": "D1", "start_t": 600, "end_t": 1080,
         "detail": ""},
    ])
    _write(tmp_path / "alerts.jsonl", alerts)


def _alert(t, icao, typ="NO_RANGE_REPLY", severity="medium"):
    return {"event": "alert", "t": t, "icao": icao, "callsign": "X", "type": typ, "severity": severity,
            "detail": "", "status": "UNVERIFIED"}


def test_caught_missed_and_false_alarm(tmp_path):
    _setup(tmp_path, [
        {"event": "reset", "run_id": "run-B"},
        _alert(320, "c30001"),                 # ghost caught after 20 s
        _alert(1000, "c0bbbb", "KINEMATIC_JUMP", "high"),  # an innocent aircraft: false alarm
        _alert(1001, "c0bbbb", "RECOVERED", "info"),       # info alerts never count
    ])
    s = report.score(str(tmp_path))
    by_kind = {r["kind"]: r for r in s["results"]}
    assert by_kind["ghost"]["caught"] and by_kind["ghost"]["detect_s"] == 20
    assert not by_kind["drift"]["caught"]
    assert [x["icao"] for x in s["false_alarms"]] == ["c0bbbb"]


def test_alerts_from_other_runs_are_ignored(tmp_path):
    # Regression test: alerts logged under a different run id must not leak into this report.
    _setup(tmp_path, [
        {"event": "reset", "run_id": "run-A"},
        _alert(500, "c0cccc", "RANGE_MISMATCH", "high"),
        {"event": "reset", "run_id": "run-B"},
        _alert(320, "c30001"),
    ])
    s = report.score(str(tmp_path))
    assert s["false_alarms"] == []


def test_markdown_explains_a_missed_drift(tmp_path):
    _setup(tmp_path, [{"event": "reset", "run_id": "run-B"}, _alert(320, "c30001")])
    md = report.markdown(report.score(str(tmp_path)))
    assert "Attacks caught: 1/2" in md and "single Range Station cannot see it" in md
