package com.rangecheck;

import com.rangecheck.Messages.AdsbReport;
import com.rangecheck.Messages.RangeMeasurement;
import com.rangecheck.Track.Status;

import java.io.FileWriter;
import java.io.IOException;
import java.io.PrintWriter;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Deque;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Black Picket, the spoofing detector: keeps a track per aircraft and checks every ADS-B claim
 * against independent evidence.
 *
 * Three checks, from cheapest to strongest:
 *  1. Kinematics  - did the aircraft move faster than any airliner can?
 *  2. Range reply - does anything answer our range interrogation at all? (ghosts don't)
 *  3. Range match - does the measured slant range agree with the claimed position?
 *
 * Not thread-safe on purpose: the HTTP layer feeds it from a single thread,
 * which keeps message order (and therefore results) deterministic.
 */
public final class BlackPicket {

    // --- Tuning knobs (see README "How detection works") ---
    static final double RANGE_TOLERANCE_M = 1_000;   // range noise is ~150 m; spoof offsets are km
    static final double MAX_SPEED_MPS = 400;          // ~780 kt ground speed, above any airliner
    static final double UNVERIFIED_AFTER_S = 20;      // no range reply for this long...
    static final int UNVERIFIED_AFTER_CLAIMS = 5;     // ...AND for this many claims in a row
                                                      // (so a few missed replies in a row are tolerated)
    static final double PAIR_WINDOW_S = 1.0;          // claim and measurement must be this close in time
    static final double STALE_AFTER_S = 60;           // drop tracks not heard from for this long
    static final double MAX_AHEAD_S = 60;             // reject claims dated further ahead of the clock than this

    private final double rangeStationLat, rangeStationLon, rangeStationAltM, coverageM;
    private final Map<String, Track> tracks = new HashMap<>();
    private final Deque<Map<String, Object>> recentAlerts = new ArrayDeque<>();
    private final PrintWriter alertLog;
    private double clock = Double.NaN;  // current simulation time, see advanceClock
    private boolean rangeHeard;         // has the Range Station given us a time in this run?
    private long claimsIn, rangesIn, rejected;

    public BlackPicket(double lat, double lon, double altM, double coverageM, Path alertLogFile) throws IOException {
        this.rangeStationLat = lat;
        this.rangeStationLon = lon;
        this.rangeStationAltM = altM;
        this.coverageM = coverageM;
        if (alertLogFile.getParent() != null) Files.createDirectories(alertLogFile.getParent());
        this.alertLog = new PrintWriter(new FileWriter(alertLogFile.toFile(), true), true);
    }

    // ------------------------------------------------------------------ input

    public void onClaim(AdsbReport c) {
        claimsIn++;
        // A claim can carry any time the sender likes, so don't believe one from far in the future.
        // After a real gap in traffic, the next range measurement moves the clock on.
        if (c.t() - clock > MAX_AHEAD_S) { // false while clock is still NaN
            rejected++;
            return;
        }
        if (!rangeHeard) advanceClock(c.t()); // claims set the time only until a range arrives
        Track tr = tracks.computeIfAbsent(c.icao(), k -> new Track(k, c.t()));
        if (!Double.isNaN(tr.t) && c.t() < tr.t) return; // out-of-order duplicate; ignore

        // Check 1: kinematics - compare with the previous claim
        if (!Double.isNaN(tr.t) && c.t() > tr.t) {
            double dist = Geo.groundDistance(tr.lat, tr.lon, c.lat(), c.lon());
            double speed = dist / (c.t() - tr.t);
            if (speed > MAX_SPEED_MPS) {
                tr.residuals.clear(); // need fresh evidence before trusting it again
                setStatus(tr, Status.SUSPECT, "KINEMATIC_JUMP", c.t(),
                        String.format("moved %.1f km in %.0f s (%.0f m/s)", dist / 1000, c.t() - tr.t, speed));
            }
        }

        tr.t = c.t();
        tr.lat = c.lat();
        tr.lon = c.lon();
        tr.altM = c.altM();
        tr.groundSpeed = c.groundSpeed();
        tr.trackDeg = c.track();
        tr.onGround = c.onGround();
        if (!c.callsign().isEmpty()) tr.callsign = c.callsign();
        tr.claims++;
        tr.claimsSinceRange++;
        tr.addTrailPoint(c.lat(), c.lon());

        if (!tryPair(tr)) checkUnverified(tr);
    }

    public void onRange(RangeMeasurement m) {
        rangesIn++;
        if (!rangeHeard) clock = Double.NaN; // the first range replaces any time set by claims
        rangeHeard = true;
        advanceClock(m.t());
        Track tr = tracks.get(m.icao());
        if (tr == null) return; // measurement for an aircraft we haven't heard claim anything yet
        tr.rangeT = m.t();
        tr.rangeM = m.rangeM();
        tr.claimsSinceRange = 0;
        tryPair(tr);
    }

    public void countRejected() { rejected++; }

    // ----------------------------------------------------------------- checks

    /** Check 3: if we have a claim and a measurement at (nearly) the same time, compare them. */
    private boolean tryPair(Track tr) {
        if (Double.isNaN(tr.t) || Double.isNaN(tr.rangeT)) return false;
        if (Math.abs(tr.t - tr.rangeT) > PAIR_WINDOW_S) return false;
        if (tr.rangeT == tr.pairedAtRangeT) return true; // already used this measurement
        tr.pairedAtRangeT = tr.rangeT;

        double expected = Geo.slantRange(rangeStationLat, rangeStationLon, rangeStationAltM, tr.lat, tr.lon, tr.altM);
        double residual = Math.abs(tr.rangeM - expected);
        tr.addResidual(residual);
        if (!tr.residualWindowFull()) return true;

        double median = median(tr.residuals);
        if (median > RANGE_TOLERANCE_M) {
            setStatus(tr, Status.SUSPECT, "RANGE_MISMATCH", tr.t,
                    String.format("claimed position is %.1f km off the measured range (median of last %d)",
                            median / 1000, tr.residuals.size()));
        } else if (tr.residuals.stream().allMatch(r -> r <= RANGE_TOLERANCE_M)) {
            setStatus(tr, Status.VERIFIED, "RANGE_MATCH", tr.t,
                    String.format("claimed position agrees with measured range (residual %.0f m)", residual));
        }
        return true;
    }

    /** Check 2: a real transponder answers interrogations; a ghost injected over the air does not. */
    private void checkUnverified(Track tr) {
        double lastEvidence = Double.isNaN(tr.rangeT) ? tr.firstSeen : tr.rangeT;
        if (tr.claimsSinceRange < UNVERIFIED_AFTER_CLAIMS || tr.t - lastEvidence < UNVERIFIED_AFTER_S) return;
        double dist = Geo.slantRange(rangeStationLat, rangeStationLon, rangeStationAltM, tr.lat, tr.lon, tr.altM);
        if (dist > coverageM) {
            tr.reason = "outside Range Station coverage";
            return;
        }
        setStatus(tr, Status.UNVERIFIED, "NO_RANGE_REPLY", tr.t,
                String.format("broadcasting inside coverage (%.0f km) but no range reply for %.0f s (%d claims)",
                        dist / 1000, tr.t - lastEvidence, tr.claimsSinceRange));
    }

    // ---------------------------------------------------------------- helpers

    private void setStatus(Track tr, Status s, String reason, double t, String detail) {
        boolean changed = tr.status != s || !tr.reason.equals(reason);
        Status before = tr.status;
        tr.status = s;
        tr.reason = reason;
        // Kinematic jumps are discrete events: always report them. Others only on change.
        if (!changed && !"KINEMATIC_JUMP".equals(reason)) return;
        // Becoming VERIFIED from PENDING is the normal case: not worth an alert.
        if (s == Status.VERIFIED && before == Status.PENDING) return;

        Map<String, Object> a = new LinkedHashMap<>();
        a.put("event", "alert");
        a.put("t", t);
        a.put("icao", tr.icao);
        a.put("callsign", tr.callsign);
        a.put("type", s == Status.VERIFIED ? "RECOVERED" : reason);
        a.put("status", s.name());
        a.put("severity", s == Status.VERIFIED ? "info" : (s == Status.SUSPECT ? "high" : "medium"));
        a.put("detail", detail);
        a.put("lat", tr.lat);
        a.put("lon", tr.lon);
        recentAlerts.addFirst(a);
        while (recentAlerts.size() > 200) recentAlerts.removeLast();
        alertLog.println(Json.write(a));
    }

    /**
     * Move the clock forward and drop old tracks. Once the Range Station has been heard, only its
     * measurements do this: they are independent evidence, while a claim can be spoofed.
     */
    private void advanceClock(double t) {
        if (Double.isNaN(clock) || t > clock) clock = t;
        // Drop tracks we haven't heard from in a while (or that are dated far in the future)
        Iterator<Track> it = tracks.values().iterator();
        while (it.hasNext()) {
            Track tr = it.next();
            if (!Double.isNaN(tr.t) && Math.abs(clock - tr.t) > STALE_AFTER_S) it.remove();
        }
    }

    static double median(Iterable<Double> values) {
        List<Double> list = new ArrayList<>();
        values.forEach(list::add);
        double[] a = list.stream().mapToDouble(Double::doubleValue).toArray();
        Arrays.sort(a);
        int n = a.length;
        return n % 2 == 1 ? a[n / 2] : (a[n / 2 - 1] + a[n / 2]) / 2;
    }

    /** Clear all state at the start of a new run, and mark the boundary in the alert log. */
    public void reset(String runId) {
        tracks.clear();
        recentAlerts.clear();
        clock = Double.NaN;
        rangeHeard = false;
        claimsIn = rangesIn = rejected = 0;
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("event", "reset");
        m.put("run_id", runId);
        m.put("wall_time", java.time.Instant.now().toString());
        alertLog.println(Json.write(m));
    }

    // ----------------------------------------------------------------- output

    public List<Map<String, Object>> tracksView() {
        List<Map<String, Object>> out = new ArrayList<>();
        for (Track tr : tracks.values()) {
            if (Double.isNaN(tr.t)) continue;
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("icao", tr.icao);
            m.put("callsign", tr.callsign);
            m.put("lat", tr.lat);
            m.put("lon", tr.lon);
            m.put("alt_m", tr.altM);
            m.put("track_deg", tr.trackDeg);
            m.put("status", tr.status.name());
            m.put("reason", tr.reason);
            m.put("residual_m", tr.lastResidualM);
            m.put("t", tr.t);
            m.put("trail", new ArrayList<>(tr.trail));
            out.add(m);
        }
        out.sort((a, b) -> ((String) a.get("icao")).compareTo((String) b.get("icao")));
        return out;
    }

    public List<Map<String, Object>> alertsView() { return new ArrayList<>(recentAlerts); }

    public Map<String, Object> summary() {
        Map<String, Integer> counts = new LinkedHashMap<>();
        for (Status s : Status.values()) counts.put(s.name(), 0);
        for (Track tr : tracks.values()) counts.merge(tr.status.name(), 1, Integer::sum);
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("clock", clock);
        m.put("tracks", tracks.size());
        m.put("status_counts", counts);
        m.put("claims_in", claimsIn);
        m.put("ranges_in", rangesIn);
        m.put("rejected_lines", rejected);
        Map<String, Object> st = new LinkedHashMap<>();
        st.put("lat", rangeStationLat);
        st.put("lon", rangeStationLon);
        st.put("alt_m", rangeStationAltM);
        st.put("coverage_m", coverageM);
        m.put("range_station", st);
        return m;
    }
}
