package de.minepower.app

import org.junit.Assert.assertEquals
import org.junit.Test

class FileReceiverTest {
    @Test fun dateinamen() {
        assertEquals("minepower_verlauf_30d.csv", FileReceiver.safeName("minepower_verlauf_30d.csv"))
        assertEquals("passwd", FileReceiver.safeName("../../etc/passwd"))
        assertEquals("minepower", FileReceiver.safeName(".."))
        assertEquals("ab", FileReceiver.safeName("a\n:b"))
    }
}
