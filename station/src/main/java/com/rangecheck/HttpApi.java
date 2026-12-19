package com.rangecheck;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.concurrent.Executors;

/**
 * HTTP endpoints on the JDK's built-in server (no frameworks).
 *
 *   POST /adsb      ADS-B claims, one per line
 *   POST /range     DME range measurements, one per line
 *   POST /reset     start a new run (?run=ID)
 *   GET  /tracks    current tracks as JSON
 *   GET  /alerts    recent alerts as JSON (newest first)
 *   GET  /summary   counters + station position
 *   GET  /health    "ok"
 *
 * A single-thread executor means messages are processed strictly in arrival order.
 */
public final class HttpApi {

    private final GroundStation station;
    private HttpServer server;

    public HttpApi(GroundStation station) {
        this.station = station;
    }

    public void start(String host, int port) throws IOException {
        server = HttpServer.create(new InetSocketAddress(host, port), 128);
        server.createContext("/adsb", ex -> ingest(ex, true));
        server.createContext("/range", ex -> ingest(ex, false));
        server.createContext("/reset", this::reset);
        server.createContext("/tracks", ex -> json(ex, station.tracksView()));
        server.createContext("/alerts", ex -> json(ex, station.alertsView()));
        server.createContext("/summary", ex -> json(ex, station.summary()));
        server.createContext("/health", ex -> send(ex, 200, "text/plain", "ok\n"));
        server.setExecutor(Executors.newSingleThreadExecutor());
        server.start();
    }

    public void stop() {
        if (server != null) server.stop(0);
    }

    private void ingest(HttpExchange ex, boolean isClaim) throws IOException {
        if (!"POST".equals(ex.getRequestMethod())) {
            send(ex, 405, "text/plain", "use POST\n");
            return;
        }
        String body;
        try (InputStream in = ex.getRequestBody()) {
            body = new String(in.readAllBytes(), StandardCharsets.UTF_8);
        }
        int ok = 0, bad = 0;
        for (String line : body.split("\n")) {
            if (line.isBlank()) continue;
            try {
                if (isClaim) station.onClaim(Messages.AdsbReport.parse(line));
                else station.onRange(Messages.RangeMeasurement.parse(line));
                ok++;
            } catch (RuntimeException e) {
                bad++;
                station.countRejected();
            }
        }
        Map<String, Object> r = new LinkedHashMap<>();
        r.put("accepted", ok);
        r.put("rejected", bad);
        send(ex, bad > 0 && ok == 0 ? 400 : 200, "application/json", Json.write(r) + "\n");
    }

    private void reset(HttpExchange ex) throws IOException {
        if (!"POST".equals(ex.getRequestMethod())) {
            send(ex, 405, "text/plain", "use POST\n");
            return;
        }
        String q = ex.getRequestURI().getQuery();
        String run = (q != null && q.startsWith("run=")) ? q.substring(4) : "unnamed";
        station.reset(run.replaceAll("[^A-Za-z0-9_.-]", ""));
        send(ex, 200, "text/plain", "reset\n");
    }

    private static void json(HttpExchange ex, Object body) throws IOException {
        send(ex, 200, "application/json", Json.write(body));
    }

    private static void send(HttpExchange ex, int status, String type, String body) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        ex.getResponseHeaders().set("Content-Type", type);
        ex.sendResponseHeaders(status, bytes.length);
        try (OutputStream os = ex.getResponseBody()) {
            os.write(bytes);
        }
    }
}
