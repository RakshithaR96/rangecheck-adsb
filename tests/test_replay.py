import pytest

import replay
import sample
from geo import slant_range

RANGE_STATION = (43.6777, -79.6248, 173.0)


@pytest.fixture(scope="module")
def steps(tmp_path_factory):
    path = tmp_path_factory.mktemp("data") / "sample.jsonl"
    sample.generate(str(path), minutes=30)
    return replay.load(str(path))


def test_normal_scenario_injects_nothing(steps):
    assert replay.plan("normal", steps, RANGE_STATION) == []


def test_ghosts_use_addresses_not_in_the_recording(steps):
    real = {r["icao"] for rows in steps.values() for r in rows}
    ghosts = replay.plan("ghost", steps, RANGE_STATION)
    assert len(ghosts) == 2
    assert all(g.kind == "ghost" and g.icao not in real for g in ghosts)


def test_jump_victim_is_present_for_the_whole_attack(steps):
    (a,) = replay.plan("jump", steps, RANGE_STATION)
    times = [t for t, rows in steps.items() if any(r["icao"] == a.icao for r in rows)]
    assert min(times) <= a.start and max(times) >= a.end


def test_same_seed_gives_same_plan(steps):
    a = replay.plan("mixed", steps, RANGE_STATION, seed=7)
    b = replay.plan("mixed", steps, RANGE_STATION, seed=7)
    assert [(x.kind, x.icao, x.start) for x in a] == [(x.kind, x.icao, x.start) for x in b]


def _range_change(kind, steps):
    (a,) = replay.plan(kind, steps, RANGE_STATION)
    t = a.start + (a.end - a.start) / 2  # middle of the attack: full offset
    t = min(steps, key=lambda x: abs(x - t))
    r = next(r for r in steps[t] if r["icao"] == a.icao)
    lat, lon = replay._spoofed_position(a, r, t, RANGE_STATION)
    true_range = slant_range(*RANGE_STATION, r["lat"], r["lon"], r["alt_m"])
    claimed_range = slant_range(*RANGE_STATION, lat, lon, r["alt_m"])
    return abs(claimed_range - true_range)


def test_jump_moves_the_claimed_range_by_about_15_km(steps):
    assert _range_change("jump", steps) == pytest.approx(15_000, rel=0.1)


def test_drift_keeps_the_claimed_range_almost_unchanged(steps):
    assert _range_change("drift", steps) < 100


def test_unknown_scenario_is_rejected(steps):
    with pytest.raises(ValueError):
        replay.plan("teleport", steps, RANGE_STATION)
