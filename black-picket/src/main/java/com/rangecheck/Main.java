package com.rangecheck;

import java.nio.file.Path;

/**
 * Black Picket - entry point of the RangeCheck detector.
 *
 * Environment variables (all optional):
 *   RC_PORT               default 8090
 *   RC_BIND               default 127.0.0.1
 *   RC_RANGE_STATION_LAT  default 43.6777   (simulated Range Station near Toronto Pearson)
 *   RC_RANGE_STATION_LON  default -79.6248
 *   RC_RANGE_STATION_ALT  default 173       (metres)
 *   RC_COVERAGE_KM        default 200
 *   RC_ALERT_LOG          default run/alerts.jsonl
 */
public final class Main {

    public static void main(String[] args) throws Exception {
        int port = Integer.parseInt(env("RC_PORT", "8090"));
        String bind = env("RC_BIND", "127.0.0.1");
        double lat = Double.parseDouble(env("RC_RANGE_STATION_LAT", "43.6777"));
        double lon = Double.parseDouble(env("RC_RANGE_STATION_LON", "-79.6248"));
        double alt = Double.parseDouble(env("RC_RANGE_STATION_ALT", "173"));
        double coverageKm = Double.parseDouble(env("RC_COVERAGE_KM", "200"));
        Path log = Path.of(env("RC_ALERT_LOG", "run/alerts.jsonl"));

        BlackPicket picket = new BlackPicket(lat, lon, alt, coverageKm * 1000, log);
        HttpApi api = new HttpApi(picket);
        api.start(bind, port);
        System.out.printf("RangeCheck Black Picket on http://%s:%d  (Range Station at %.4f, %.4f, coverage %.0f km)%n",
                bind, port, lat, lon, coverageKm);
        System.out.println("Alerts are logged to " + log);
        Runtime.getRuntime().addShutdownHook(new Thread(api::stop));
    }

    private static String env(String key, String def) {
        String v = System.getenv(key);
        return v == null || v.isBlank() ? def : v.trim();
    }
}
