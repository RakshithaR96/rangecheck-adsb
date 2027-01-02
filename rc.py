#!/usr/bin/env python3
"""rc - the RangeCheck command-line console.

  python rc.py build                        compile Black Picket (the Java detector)
  python rc.py picket                       run Black Picket (keep this terminal open)
  python rc.py dashboard                    show the live map at http://127.0.0.1:8000
  python rc.py sample                       create data/sample_yyz.jsonl (synthetic, for development)
  python rc.py record --minutes 60          record real ADS-B around Toronto Pearson from OpenSky
  python rc.py replay jump --speed 10       replay a recording with an attack scenario
  python rc.py report                       score the last run (caught / missed / false alarms)
  python rc.py demo                         run every scenario quickly and print the scores
  python rc.py demo --seeds 10              same, repeated over 10 random seeds

Scenarios: normal, ghost, jump, drift, mixed
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))

import recorder  # noqa: E402
import replay    # noqa: E402
import report    # noqa: E402
import sample    # noqa: E402

JAR = ROOT / "build" / "rangecheck.jar"
RUN = ROOT / "run"
DEFAULT_RECORDING = ROOT / "data" / "sample_yyz.jsonl"
PICKET_URL = os.environ.get("RC_PICKET_URL", "http://127.0.0.1:8090")


def range_station_position() -> tuple[float, float, float]:
    """Ask Black Picket where the Range Station is, so replay and detector always agree."""
    with urllib.request.urlopen(f"{PICKET_URL}/summary", timeout=3) as r:
        st = json.loads(r.read())["range_station"]
    return st["lat"], st["lon"], st["alt_m"], st["coverage_m"]


def cmd_build(_=None) -> None:
    if shutil.which("javac") is None:
        sys.exit("javac not found: install JDK 17 or newer.")
    classes = ROOT / "build" / "classes"
    shutil.rmtree(classes, ignore_errors=True)
    classes.mkdir(parents=True)
    src = [str(p) for p in (ROOT / "black-picket" / "src" / "main" / "java").rglob("*.java")]
    subprocess.run(["javac", "--release", "17", "-d", str(classes), *src], check=True)
    subprocess.run(["jar", "--create", "--file", str(JAR), "--main-class", "com.rangecheck.Main",
                    "-C", str(classes), "."], check=True)
    print(f"built {JAR.relative_to(ROOT)}")


def cmd_picket(_=None) -> None:
    cmd_build()
    RUN.mkdir(exist_ok=True)
    env = dict(os.environ, RC_ALERT_LOG=str(RUN / "alerts.jsonl"))
    try:
        subprocess.run(["java", "-jar", str(JAR)], env=env, check=False)
    except KeyboardInterrupt:
        pass


def cmd_dashboard(args) -> None:
    try:
        import uvicorn
        from dashboard.server import app, replayer
    except ImportError as e:
        sys.exit(f"The dashboard needs extra packages ({e}). Run: {Path(sys.executable).name} -m pip install -r requirements.txt")
    replayer.recording = Path(args.recording).resolve()
    if args.recording != str(DEFAULT_RECORDING) and not replayer.recording.exists():
        sys.exit(f"{args.recording} not found.")
    print(f"RangeCheck dashboard on http://127.0.0.1:{args.port}  (Ctrl+C to stop)", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")


def cmd_sample(args) -> None:
    DEFAULT_RECORDING.parent.mkdir(exist_ok=True)
    n = sample.generate(str(DEFAULT_RECORDING), minutes=args.minutes)
    print(f"wrote {n} positions to {DEFAULT_RECORDING.relative_to(ROOT)}")


def cmd_record(args) -> None:
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    recorder.record(str(out), args.minutes, args.interval)


def _replay(scenario: str, recording: Path, speed: float, quiet: bool = False, seed: int = 42) -> dict:
    if not recording.exists():
        sys.exit(f"{recording} not found. Run 'python rc.py sample' or 'python rc.py record' first.")
    try:
        lat, lon, alt, cov = range_station_position()
    except Exception:
        sys.exit(f"Black Picket not reachable at {PICKET_URL}. Start it with 'python rc.py picket'.")

    def progress(p):
        if not quiet and not p.get("done"):
            print(f"  step {p['step']}/{p['steps']}  claims sent {p['claims_sent']}", flush=True)

    if not quiet:
        print(f"Scenario '{scenario}': {replay.SCENARIOS[scenario]}")
    return replay.run(PICKET_URL, str(recording), scenario, (lat, lon, alt), speed=speed,
                      coverage_m=cov, run_dir=str(RUN), progress=progress, seed=seed)


def cmd_replay(args) -> None:
    _replay(args.scenario, Path(args.recording), args.speed)
    print()
    cmd_report(args)


def cmd_report(args) -> None:
    s = report.score(str(RUN))
    text = json.dumps(s, indent=2) if getattr(args, "json", False) else report.markdown(s)
    print(text)
    out = RUN / f"report-{s['run']['run_id']}.{'json' if getattr(args, 'json', False) else 'md'}"
    out.write_text(text, encoding="utf-8")
    print(f"(saved to {out.relative_to(ROOT)})")


def cmd_demo(args) -> None:
    """Every scenario, over N seeds (different attack victims, positions and range noise)."""
    seeds = range(42, 42 + args.seeds)
    print(f"{args.seeds} seed(s) per scenario\n")
    print(f"{'scenario':10s} {'caught':>9s} {'false alarms':>13s} {'median detect':>14s}")
    for sc in replay.SCENARIOS:
        caught = total = false_alarms = 0
        detect = []
        for seed in seeds:
            _replay(sc, Path(args.recording), speed=0, quiet=True, seed=seed)
            s = report.score(str(RUN))
            caught += sum(r["caught"] for r in s["results"])
            total += len(s["results"])
            false_alarms += len(s["false_alarms"])
            detect += [r["detect_s"] for r in s["results"] if r["caught"]]
        med = f"{sorted(detect)[len(detect) // 2]:.0f} s" if detect else "-"
        print(f"{sc:10s} {caught:>4d}/{total:<4d} {false_alarms:>13d} {med:>14s}")


def main() -> None:
    p = argparse.ArgumentParser(prog="rc", description="RangeCheck console",
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build").set_defaults(fn=cmd_build)
    sub.add_parser("picket").set_defaults(fn=cmd_picket)

    db = sub.add_parser("dashboard")
    db.add_argument("--port", type=int, default=8000)
    db.add_argument("--recording", default=str(DEFAULT_RECORDING), help="traffic for the scenario buttons")
    db.set_defaults(fn=cmd_dashboard)

    s = sub.add_parser("sample")
    s.add_argument("--minutes", type=float, default=30)
    s.set_defaults(fn=cmd_sample)

    r = sub.add_parser("record")
    r.add_argument("--minutes", type=float, default=60)
    r.add_argument("--interval", type=float, default=10, help="seconds between polls")
    r.add_argument("--out", default=str(ROOT / "data" / "recording_yyz.jsonl"))
    r.set_defaults(fn=cmd_record)

    rp = sub.add_parser("replay")
    rp.add_argument("scenario", choices=list(replay.SCENARIOS))
    rp.add_argument("--speed", type=float, default=10, help="10 = ten times real time; 0 = as fast as possible")
    rp.add_argument("--recording", default=str(DEFAULT_RECORDING))
    rp.add_argument("--json", action="store_true")
    rp.set_defaults(fn=cmd_replay)

    rep = sub.add_parser("report")
    rep.add_argument("--json", action="store_true")
    rep.set_defaults(fn=cmd_report)

    d = sub.add_parser("demo")
    d.add_argument("--recording", default=str(DEFAULT_RECORDING))
    d.add_argument("--seeds", type=int, default=1)
    d.set_defaults(fn=cmd_demo)

    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
