import pytest

from geo import destination, ground_distance, slant_range

LAT, LON = 43.6777, -79.6248


def test_slant_range_straight_up_equals_altitude():
    assert slant_range(LAT, LON, 0, LAT, LON, 10_000) == pytest.approx(10_000, abs=0.01)


def test_one_degree_of_latitude_is_about_111_km():
    assert ground_distance(43, -79, 44, -79) == pytest.approx(111_195, abs=50)


@pytest.mark.parametrize("bearing", range(0, 360, 45))
def test_destination_round_trip(bearing):
    lat, lon = destination(LAT, LON, bearing, 50_000)
    assert ground_distance(LAT, LON, lat, lon) == pytest.approx(50_000, abs=1)


def test_matches_java_reference_value():
    # Same inputs as GeoTest.slantRangeIsLongerThanGroundDistanceForAnAircraftAtAltitude:
    # the Python and Java maths must agree, or replay and Black Picket would disagree on ranges.
    lat, lon = destination(LAT, LON, 90, 30_000)
    assert slant_range(LAT, LON, 0, lat, lon, 9_000) == pytest.approx((30_000**2 + 9_000**2) ** 0.5, abs=150)
