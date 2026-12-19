package com.rangecheck;

import java.util.ArrayDeque;
import java.util.Deque;

/** Everything the ground station knows about one aircraft (keyed by ICAO address). */
public final class Track {

    public enum Status {
        /** Not enough evidence yet. */
        PENDING,
        /** Claimed position agrees with the measured range. */
        VERIFIED,
        /** Broadcasting positions, but nothing answers our range interrogations: possible ghost. */
        UNVERIFIED,
        /** Claimed position disagrees with the measurement, or moved impossibly fast. */
        SUSPECT
    }

    private static final int TRAIL_LEN = 12;
    private static final int RESIDUAL_WINDOW = 3;

    final String icao;
    String callsign = "";
    final double firstSeen;
    int claims;
    int claimsSinceRange;   // claims received since the last range reply

    // Latest claim
    double t = Double.NaN, lat, lon, altM, groundSpeed, trackDeg;
    boolean onGround;

    // Latest measurement
    double rangeT = Double.NaN, rangeM = Double.NaN;
    double lastResidualM = Double.NaN;
    double pairedAtRangeT = Double.NaN; // measurement time already compared, to avoid double counting

    Status status = Status.PENDING;
    String reason = "";

    /** Sliding window of the last few range residuals (metres). */
    final Deque<Double> residuals = new ArrayDeque<>();
    /** Short position history for drawing a trail on the map: [lat, lon] pairs. */
    final Deque<double[]> trail = new ArrayDeque<>();

    Track(String icao, double firstSeen) {
        this.icao = icao;
        this.firstSeen = firstSeen;
    }

    void addResidual(double r) {
        lastResidualM = r;
        residuals.addLast(r);
        while (residuals.size() > RESIDUAL_WINDOW) residuals.removeFirst();
    }

    boolean residualWindowFull() { return residuals.size() == RESIDUAL_WINDOW; }

    void addTrailPoint(double lat, double lon) {
        trail.addLast(new double[] { lat, lon });
        while (trail.size() > TRAIL_LEN) trail.removeFirst();
    }
}
