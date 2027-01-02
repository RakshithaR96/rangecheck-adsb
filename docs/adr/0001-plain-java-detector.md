# 1. Use plain Java with no framework for the detector

Date: 2027-01-02 (records a decision made during Phase 1)

## Status

Accepted

## Context

Black Picket, the detector, needs to receive messages over HTTP, keep a track per aircraft, run three checks and write alerts. It has seven small endpoints and no database.

A framework such as Spring Boot would provide routing, JSON and configuration, but would also add many dependencies and hide how those parts work. This project is also a way to learn core Java.

## Decision

Write Black Picket in plain Java 17, using only the JDK. HTTP uses the JDK's built-in `HttpServer`. Messages are comma-separated lines, and a small `Json` class writes the output.

JUnit is the only library, and it is used only for tests.

## Consequences

- It builds with `javac` alone, and there are no runtime libraries to update or patch.
- Every line of the detector can be read and explained.
- We maintain our own JSON writer and message parsing, which a library would otherwise handle.
- There is no built-in authentication, metrics or health reporting beyond a simple `/health` endpoint. Phase 3 should revisit this decision if those needs grow.
