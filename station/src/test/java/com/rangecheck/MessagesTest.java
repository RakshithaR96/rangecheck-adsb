package com.rangecheck;

import com.rangecheck.Messages.AdsbReport;
import com.rangecheck.Messages.RangeMeasurement;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class MessagesTest {

    @Test
    void parsesAValidAdsbLine() {
        AdsbReport r = AdsbReport.parse("C0FFEE,ACA123,1766150400,43.7,-79.6,3000.0,150.5,240.0,false");
        assertEquals("c0ffee", r.icao());           // normalised to lower case
        assertEquals("ACA123", r.callsign());
        assertEquals(1766150400.0, r.t(), 0);
        assertEquals(3000.0, r.altM(), 0);
        assertEquals(150.5, r.groundSpeed(), 0);
    }

    @Test
    void emptySpeedAndTrackDefaultToZero() {
        AdsbReport r = AdsbReport.parse("c0ffee,,1766150400,43.7,-79.6,0,,,true");
        assertEquals(0.0, r.groundSpeed(), 0);
        assertTrue(r.onGround());
    }

    @Test
    void rejectsABadIcaoAddress() {
        assertThrows(IllegalArgumentException.class,
                () -> AdsbReport.parse("XYZ123,ACA123,1766150400,43.7,-79.6,3000,150,240,false"));
    }

    @Test
    void rejectsLatitudeOutOfRange() {
        assertThrows(IllegalArgumentException.class,
                () -> AdsbReport.parse("c0ffee,ACA123,1766150400,95.0,-79.6,3000,150,240,false"));
    }

    @Test
    void rejectsShortLines() {
        assertThrows(IllegalArgumentException.class, () -> AdsbReport.parse("c0ffee,ACA123,1766150400"));
        assertThrows(IllegalArgumentException.class, () -> RangeMeasurement.parse("c0ffee,1766150400"));
    }

    @Test
    void parsesARangeAndRejectsNegativeOnes() {
        RangeMeasurement m = RangeMeasurement.parse("C0FFEE,1766150400,52345.6");
        assertEquals("c0ffee", m.icao());
        assertEquals(52345.6, m.rangeM(), 1e-9);
        assertThrows(IllegalArgumentException.class, () -> RangeMeasurement.parse("c0ffee,1766150400,-5"));
    }
}
