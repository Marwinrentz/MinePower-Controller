package de.minepower.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ServerAddressTest {
    @Test fun heimnetzOhnePort() = assertEquals(
        listOf("http://192.168.1.5:8080", "http://192.168.1.5", "http://192.168.1.5:8000", "https://192.168.1.5"),
        ServerAddress.candidates(" 192.168.1.5 "))

    @Test fun heimnetzMitPort() = assertEquals(
        listOf("http://minepower.local:8080", "https://minepower.local:8080"),
        ServerAddress.candidates("minepower.local:8080/auto"))

    @Test fun oeffentlichNurHttps() {
        assertEquals(listOf("https://energie.example.de"), ServerAddress.candidates("Energie.example.de"))
        assertEquals(listOf("https://energie.example.de:8443"), ServerAddress.candidates("energie.example.de:8443"))
        assertTrue(ServerAddress.isInsecureRemote(ServerAddress.candidates("http://energie.example.de").single()))
        assertFalse(ServerAddress.isInsecureRemote("http://192.168.1.5:8080"))
    }

    @Test fun ungueltig() {
        for (s in listOf("", "  ", "a b", "ftp://x", "javascript://x", "http://", "u:p@192.168.1.5", "http://x:99999"))
            assertEquals(s, emptyList<String>(), ServerAddress.candidates(s))
    }

    @Test fun herkunft() {
        assertEquals("https://a.de", ServerAddress.originOf("https://A.de:443/x?y#z"))
        assertEquals("http://a:8080", ServerAddress.originOf("http://a:8080/"))
        assertNull(ServerAddress.originOf("blob:http://a/1"))
        assertNull(ServerAddress.originOf("about:blank"))
        assertNull(ServerAddress.originOf(null))
    }

    @Test fun lokaleNamen() {
        for (h in listOf("localhost", "nas", "x.fritz.box", "10.0.0.1", "172.16.0.1", "172.31.0.1", "100.100.0.1", "[fd00::1]", "fe80::1"))
            assertTrue(h, ServerAddress.isLocalHost(h))
        for (h in listOf("example.de", "172.32.0.1", "8.8.8.8", "10.evil.com", "192.168.1.5.evil.com", "2001:db8::1", "10.0.0.999"))
            assertFalse(h, ServerAddress.isLocalHost(h))
    }
}
