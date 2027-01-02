"""Score the detector: compare Black Picket's alerts with what was actually injected.

For each attack:  CAUGHT (with time-to-detect) or MISSED.
Any other warning is a FALSE ALARM.
"""
from __future__ import annotations

import json
from pathlib import Path

GRACE_S = 30  # alerts this soon after an attack ends still count (e.g. the jump back)


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def score(run_dir: str = "run") -> dict:
    truth = _read(Path(run_dir) / "ground_truth.jsonl")
    if not truth or truth[0].get("event") != "run":
        raise SystemExit("No ground truth found. Run a scenario first.")
    run = truth[0]
    attacks = [t for t in truth if t.get("event") == "attack"]

    # Alerts that belong to this run: everything after its reset marker
    alerts, inside = [], False
    for e in _read(Path(run_dir) / "alerts.jsonl"):
        if e.get("event") == "reset":
            inside = e.get("run_id") == run["run_id"]
            continue
        if inside and e.get("event") == "alert" and e.get("severity") != "info":
            alerts.append(e)

    used = set()
    results = []
    for a in attacks:
        hits = [(i, x) for i, x in enumerate(alerts)
                if x["icao"] == a["icao"] and a["start_t"] <= x["t"] <= a["end_t"] + GRACE_S]
        used |= {i for i, _ in hits}
        if hits:
            first = hits[0][1]
            results.append(a | {"caught": True, "detect_s": round(first["t"] - a["start_t"], 1),
                                "first_alert": first["type"], "alert_types": sorted({x["type"] for _, x in hits})})
        else:
            results.append(a | {"caught": False})
    false_alarms = [x for i, x in enumerate(alerts) if i not in used]

    return {"run": run, "results": results, "false_alarms": false_alarms, "alerts_total": len(alerts)}


def markdown(s: dict) -> str:
    run = s["run"]
    out = [f"# RangeCheck report: {run['run_id']}", "",
           f"Scenario **{run['scenario']}**, recording `{run['recording']}`, "
           f"{(run['t1'] - run['t0']) / 60:.0f} minutes of traffic.", ""]
    caught = sum(r["caught"] for r in s["results"])
    out.append(f"**Attacks caught: {caught}/{len(s['results'])} · False alarms: {len(s['false_alarms'])}**")
    out.append("")
    if s["results"]:
        out += ["| Attack | Aircraft | Result | Time to detect | Alerts |", "|---|---|---|---|---|"]
        for r in s["results"]:
            if r["caught"]:
                out.append(f"| {r['kind']} | {r['callsign']} ({r['icao']}) | CAUGHT | {r['detect_s']:.0f} s | "
                           f"{', '.join(r['alert_types'])} |")
            else:
                out.append(f"| {r['kind']} | {r['callsign']} ({r['icao']}) | MISSED | - | - |")
        out.append("")
    if any(r["kind"] == "drift" and not r["caught"] for r in s["results"]):
        out += ["> The drift attack keeps the aircraft's distance from the Range Station unchanged and moves "
                "slowly enough to look physically possible, so a single Range Station cannot see it. "
                "This is the known limit of v1; v3 adds more evidence (multiple Range Stations, ML).", ""]
    if s["false_alarms"]:
        out += ["## False alarms", ""]
        for x in s["false_alarms"][:20]:
            out.append(f"- {x['callsign']} ({x['icao']}): {x['type']}, {x['detail']}")
    return "\n".join(out) + "\n"
