package com.rangecheck;

/**
 * Wire formats (one message per line, comma-separated, no JSON library needed).
 *
 *   ADS-B position claim:   icao,callsign,t,lat,lon,alt_m,ground_speed_mps,track_deg,on_ground
 *   DME range measurement:  icao,t,range_m
 *
 * t is the simulation time in epoch seconds (from the recording), not wall-clock time,
 * so a replay at 10x speed gives exactly the same results as one at 1x.
 */
public final class Messages {

    private Messages() { }

    /** What the aircraft SAYS about itself. Can be spoofed. */
    public record AdsbReport(String icao, String callsign, double t, double lat, double lon,
                             double altM, double groundSpeed, double track, boolean onGround) {

        public static AdsbReport parse(String line) {
            String[] p = line.split(",", -1);
            if (p.length < 9) throw new IllegalArgumentException("ADS-B line needs 9 fields");
            String icao = p[0].trim().toLowerCase();
            if (!icao.matches("[0-9a-f]{6}")) throw new IllegalArgumentException("bad ICAO address: " + p[0]);
            double lat = Double.parseDouble(p[3]);
            double lon = Double.parseDouble(p[4]);
            if (Math.abs(lat) > 90 || Math.abs(lon) > 180) throw new IllegalArgumentException("lat/lon out of range");
            return new AdsbReport(icao, p[1].trim(), Double.parseDouble(p[2]), lat, lon,
                    Double.parseDouble(p[5]), parseOr(p[6], 0), parseOr(p[7], 0), Boolean.parseBoolean(p[8].trim()));
        }
    }

    /** What the ground station MEASURED by timing a reply. Hard to fake. */
    public record RangeMeasurement(String icao, double t, double rangeM) {

        public static RangeMeasurement parse(String line) {
            String[] p = line.split(",", -1);
            if (p.length < 3) throw new IllegalArgumentException("range line needs 3 fields");
            double r = Double.parseDouble(p[2]);
            if (r < 0) throw new IllegalArgumentException("negative range");
            return new RangeMeasurement(p[0].trim().toLowerCase(), Double.parseDouble(p[1]), r);
        }
    }

    private static double parseOr(String s, double def) {
        return s == null || s.isBlank() ? def : Double.parseDouble(s);
    }
}
