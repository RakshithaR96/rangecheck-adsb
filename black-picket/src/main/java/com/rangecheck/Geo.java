package com.rangecheck;

/**
 * WGS-84 geometry helpers.
 *
 * The Range Station measures SLANT range: the straight-line distance from its
 * antenna to the aircraft, through the air. To compare that with an ADS-B
 * position we convert both points to Earth-centred (ECEF) x/y/z metres and
 * take the 3D distance between them.
 */
public final class Geo {

    private static final double A = 6_378_137.0;            // WGS-84 semi-major axis (m)
    private static final double F = 1 / 298.257223563;      // flattening
    private static final double E2 = F * (2 - F);            // eccentricity squared
    private static final double EARTH_RADIUS_M = 6_371_000.0;

    private Geo() { }

    /** Geodetic (degrees, metres above ellipsoid) to ECEF metres. */
    public static double[] toEcef(double latDeg, double lonDeg, double altM) {
        double lat = Math.toRadians(latDeg);
        double lon = Math.toRadians(lonDeg);
        double sinLat = Math.sin(lat);
        double n = A / Math.sqrt(1 - E2 * sinLat * sinLat);
        double x = (n + altM) * Math.cos(lat) * Math.cos(lon);
        double y = (n + altM) * Math.cos(lat) * Math.sin(lon);
        double z = (n * (1 - E2) + altM) * sinLat;
        return new double[] { x, y, z };
    }

    /** 3D straight-line distance between two geodetic points, in metres. */
    public static double slantRange(double lat1, double lon1, double alt1,
                                    double lat2, double lon2, double alt2) {
        double[] a = toEcef(lat1, lon1, alt1);
        double[] b = toEcef(lat2, lon2, alt2);
        double dx = a[0] - b[0], dy = a[1] - b[1], dz = a[2] - b[2];
        return Math.sqrt(dx * dx + dy * dy + dz * dz);
    }

    /** Great-circle (surface) distance in metres, haversine formula. */
    public static double groundDistance(double lat1, double lon1, double lat2, double lon2) {
        double p1 = Math.toRadians(lat1), p2 = Math.toRadians(lat2);
        double dp = p2 - p1, dl = Math.toRadians(lon2 - lon1);
        double h = Math.sin(dp / 2) * Math.sin(dp / 2)
                 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
        return 2 * EARTH_RADIUS_M * Math.asin(Math.sqrt(h));
    }

    /** Point reached by travelling distM metres along bearingDeg from (lat, lon). Returns {lat, lon}. */
    public static double[] destination(double latDeg, double lonDeg, double bearingDeg, double distM) {
        double d = distM / EARTH_RADIUS_M;
        double b = Math.toRadians(bearingDeg);
        double p1 = Math.toRadians(latDeg), l1 = Math.toRadians(lonDeg);
        double p2 = Math.asin(Math.sin(p1) * Math.cos(d) + Math.cos(p1) * Math.sin(d) * Math.cos(b));
        double l2 = l1 + Math.atan2(Math.sin(b) * Math.sin(d) * Math.cos(p1), Math.cos(d) - Math.sin(p1) * Math.sin(p2));
        return new double[] { Math.toDegrees(p2), (Math.toDegrees(l2) + 540) % 360 - 180 };
    }
}
