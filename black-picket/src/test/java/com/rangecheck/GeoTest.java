package com.rangecheck;

import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;

class GeoTest {

    private static final double LAT = 43.6777, LON = -79.6248;

    @Test
    void slantRangeToSelfIsZero() {
        assertEquals(0.0, Geo.slantRange(LAT, LON, 173, LAT, LON, 173), 1e-6);
    }

    @Test
    void slantRangeStraightUpEqualsAltitudeDifference() {
        assertEquals(10_000.0, Geo.slantRange(LAT, LON, 0, LAT, LON, 10_000), 0.01);
    }

    @Test
    void oneDegreeOfLatitudeIsAbout111Km() {
        assertEquals(111_195, Geo.groundDistance(43, -79, 44, -79), 50);
    }

    @Test
    void destinationThenDistanceRoundTrips() {
        for (double bearing = 0; bearing < 360; bearing += 45) {
            double[] p = Geo.destination(LAT, LON, bearing, 50_000);
            assertEquals(50_000, Geo.groundDistance(LAT, LON, p[0], p[1]), 1.0);
        }
    }

    @Test
    void slantRangeIsLongerThanGroundDistanceForAnAircraftAtAltitude() {
        double[] p = Geo.destination(LAT, LON, 90, 30_000);
        double ground = Geo.groundDistance(LAT, LON, p[0], p[1]);
        double slant = Geo.slantRange(LAT, LON, 0, p[0], p[1], 9_000);
        // Close to sqrt(30^2 + 9^2) km; the Earth's curvature makes it a little different
        assertEquals(Math.hypot(ground, 9_000), slant, 150);
    }
}
