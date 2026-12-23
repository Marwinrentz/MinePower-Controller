package de.minepower.app

import com.sun.net.httpserver.HttpServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.InetSocketAddress

class ServerCheckTest {
    private val servers = mutableListOf<HttpServer>()
    @After fun stop() = servers.forEach { it.stop(0) }

    private fun serve(code: Int, body: String, location: String? = null): String {
        val s = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        s.createContext("/api/system/health") { ex ->
            location?.let { ex.responseHeaders.add("Location", it) }
            ex.sendResponseHeaders(code, body.length.toLong())
            ex.responseBody.use { it.write(body.toByteArray()) }
        }
        s.start()
        servers += s
        return "http://127.0.0.1:${s.address.port}"
    }

    private val health = """{"status":"degraded","control_loop":"stopped","last_step_age_s":null,"version":"3.7.8"}"""

    @Test fun findetServerNachToterAdresse() {
        val url = serve(200, health)
        assertEquals(ServerCheck.Result.Ok(url), ServerCheck.run(listOf("http://127.0.0.1:1", url)))
    }

    @Test fun andererDienst() {
        assertEquals(ServerCheck.Result.NotMinePower, ServerCheck.run(listOf(serve(200, "<html>"))))
        assertEquals(ServerCheck.Result.NotMinePower, ServerCheck.run(listOf(serve(404, "x"))))
        assertEquals(ServerCheck.Result.Unreachable, ServerCheck.run(listOf(serve(502, "x"))))
    }

    @Test fun nichtErreichbar() =
        assertEquals(ServerCheck.Result.Unreachable, ServerCheck.run(listOf("http://127.0.0.1:1")))

    @Test fun klartextInsInternetAbgelehnt() =
        assertEquals(ServerCheck.Result.Insecure, ServerCheck.run(listOf("http://example.com")))

    @Test fun weiterleitung() {
        val target = serve(200, health)
        assertEquals(ServerCheck.Result.Ok(target), ServerCheck.run(listOf(serve(301, "x", "$target/api/system/health"))))
        assertEquals(ServerCheck.Result.Insecure, ServerCheck.run(listOf(serve(301, "x", "http://example.com/"))))
    }

    @Test fun antwortErkennen() {
        assertTrue(ServerCheck.isHealth(health))
        assertFalse(ServerCheck.isHealth("""{"status":"ok"}"""))
    }
}
