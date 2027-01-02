package com.rangecheck;

import com.rangecheck.Messages.AdsbReport;
import com.rangecheck.Messages.RangeMeasurement;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

/**
 * Behaviour tests for the three checks. Each test flies one aircraft past the
 * Range Station, 5 s between reports, and looks at its status and the alerts raised.
 */
class BlackPicketTest {

    private static final double S_LAT = 43.6777, S_LON = -79.6248, S_ALT = 173;
    private static final double STEP = 5, T0 = 1_766_150_400;
    private static final String ICAO = "c0ffee";

    private BlackPicket picket;

    @BeforeEach
    void setUp() throws Exception {
        Path log = Files.createTempFile("alerts", ".jsonl");
        log.toFile().deleteOnExit();
        picket = new BlackPicket(S_LAT, S_LON, S_ALT, 200_000, log);
    }

    /** True position at step i: flying east at 200 m/s, 9 km up, starting 60 km north of the Range Station. */
    private static double[] truePos(int i) {
        double[] start = Geo.destination(S_LAT, S_LON, 0, 60_000);
        return Geo.destination(start[0], start[1], 90, 200 * STEP * i);
    }

    private void claim(int i, double[] pos) {
        picket.onClaim(new AdsbReport(ICAO, "TST123", T0 + i * STEP, pos[0], pos[1], 9_000, 200, 90, false));
    }

    private void range(int i, double[] truePos) {
        double r = Geo.slantRange(S_LAT, S_LON, S_ALT, truePos[0], truePos[1], 9_000);
        picket.onRange(new RangeMeasurement(ICAO, T0 + i * STEP, r));
    }

    private String status() {
        return (String) picket.tracksView().stream()
                .filter(m -> ICAO.equals(m.get("icao"))).findFirst().orElseThrow().get("status");
    }

    private List<String> alertTypes() {
        return picket.alertsView().stream().map(a -> (String) a.get("type")).toList();
    }

    @Test
    void honestAircraftIsVerifiedWithoutAlerts() {
        for (int i = 0; i < 10; i++) {
            claim(i, truePos(i));
            range(i, truePos(i));
        }
        assertEquals("VERIFIED", status());
        assertTrue(picket.alertsView().isEmpty());
    }

    @Test
    void ghostWithNoRangeReplyBecomesUnverified() {
        for (int i = 0; i < 10; i++) claim(i, truePos(i));   // claims only, nothing answers
        assertEquals("UNVERIFIED", status());
        assertEquals(List.of("NO_RANGE_REPLY"), alertTypes());
    }

    @Test
    void aFewMissedRepliesAreTolerated() {
        for (int i = 0; i < 12; i++) {
            claim(i, truePos(i));
            boolean missed = i == 5 || i == 6 || i == 7;         // three replies lost in a row
            if (!missed) range(i, truePos(i));
        }
        assertEquals("VERIFIED", status());
        assertFalse(alertTypes().contains("NO_RANGE_REPLY"));
    }

    @Test
    void positionJumpIsCaughtByKinematicsAndRange() {
        for (int i = 0; i < 12; i++) {
            double[] real = truePos(i);
            double[] claimed = i >= 6
                    ? Geo.destination(real[0], real[1], 0, 15_000) // 15 km further from the Range Station
                    : real;
            claim(i, claimed);
            range(i, real);                                       // the measurement stays honest
        }
        assertEquals("SUSPECT", status());
        assertTrue(alertTypes().contains("KINEMATIC_JUMP"));
        assertTrue(alertTypes().contains("RANGE_MISMATCH"));
    }

    @Test
    void aircraftRecoversWhenTheSpoofStops() {
        for (int i = 0; i < 20; i++) {
            double[] real = truePos(i);
            double[] claimed = (i >= 6 && i < 10) ? Geo.destination(real[0], real[1], 0, 15_000) : real;
            claim(i, claimed);
            range(i, real);
        }
        assertEquals("VERIFIED", status());
        assertEquals("RECOVERED", alertTypes().get(0)); // newest alert first
    }

    @Test
    void slowDriftAlongTheRangeCircleIsNotCaughtByOneRangeStation() {
        // Known limitation: keep the distance to the Range Station exact, move sideways slowly.
        for (int i = 0; i < 40; i++) {
            double[] real = truePos(i);
            double dist = Geo.groundDistance(S_LAT, S_LON, real[0], real[1]);
            double bearing = Math.toDegrees(Math.atan2(real[1] - S_LON, real[0] - S_LAT)); // rough is fine
            double offset = Math.min(i, 30) * 300.0;                // +300 m sideways every 5 s
            double[] claimed = Geo.destination(S_LAT, S_LON, bearing + Math.toDegrees(offset / dist), dist);
            claim(i, claimed);
            range(i, real);
        }
        assertEquals("VERIFIED", status());
        assertTrue(picket.alertsView().isEmpty());
    }

    @Test
    void aircraftOutsideCoverageIsNotFlagged() throws Exception {
        Path log = Files.createTempFile("alerts", ".jsonl");
        log.toFile().deleteOnExit();
        picket = new BlackPicket(S_LAT, S_LON, S_ALT, 10_000, log); // 10 km coverage only
        for (int i = 0; i < 10; i++) claim(i, truePos(i));            // aircraft is ~60 km away
        assertEquals("PENDING", status());
        assertTrue(picket.alertsView().isEmpty());
    }

    @Test
    void resetClearsTracksAndAlerts() {
        for (int i = 0; i < 10; i++) claim(i, truePos(i));
        picket.reset("test-run");
        assertTrue(picket.tracksView().isEmpty());
        assertTrue(picket.alertsView().isEmpty());
        assertEquals(0, ((Number) ((Map<?, ?>) picket.summary()).get("tracks")).intValue());
    }

    @Test
    void medianOfOddAndEvenWindows() {
        assertEquals(2.0, BlackPicket.median(List.of(3.0, 1.0, 2.0)), 0);
        assertEquals(2.5, BlackPicket.median(List.of(4.0, 1.0, 2.0, 3.0)), 0);
    }

    // ------------------------------------------- claims with a time far in the future

    /** A claim from another aircraft, aheadS seconds later than step i. */
    private void claimFromTheFuture(String icao, int i, double aheadS) {
        picket.onClaim(new AdsbReport(icao, "BAD1", T0 + i * STEP + aheadS, 44.0, -79.0, 9_000, 200, 90, false));
    }

    private int trackCount() { return picket.tracksView().size(); }

    private long rejected() { return ((Number) picket.summary().get("rejected_lines")).longValue(); }

    @Test
    void oneFarFutureClaimDoesNotHideAGhost() {
        claim(0, truePos(0));
        claimFromTheFuture("bad001", 0, 1_000_000);
        for (int i = 1; i < 8; i++) claim(i, truePos(i)); // never a range reply: a ghost
        assertEquals("UNVERIFIED", status());
        assertEquals(1, rejected());
    }

    @Test
    void claimsCannotWalkTheClockForwardInSmallSteps() {
        for (int i = 0; i < 4; i++) { claim(i, truePos(i)); range(i, truePos(i)); }
        for (int k = 1; k <= 5; k++) claimFromTheFuture("bad001", 3, 59 * k);
        assertEquals("VERIFIED", status()); // the real aircraft was not dropped
        assertEquals(4, rejected());        // only the first one is within the limit
    }

    @Test
    void aBadFirstClaimIsCorrectedByTheFirstRange() {
        claimFromTheFuture("bad001", 0, 1_000_000);
        for (int i = 0; i < 5; i++) { claim(i, truePos(i)); range(i, truePos(i)); }
        assertEquals("VERIFIED", status());
        assertEquals(1, trackCount()); // the bad track is gone
    }

    @Test
    void detectionRecoversAfterARealGapInTraffic() {
        for (int i = 0; i < 4; i++) { claim(i, truePos(i)); range(i, truePos(i)); }
        for (int i = 100; i < 105; i++) { claim(i, truePos(i)); range(i, truePos(i)); } // about 8 minutes later
        assertEquals("VERIFIED", status());
        assertEquals(1, rejected()); // one claim is lost; the next range confirms the new time
    }
}
