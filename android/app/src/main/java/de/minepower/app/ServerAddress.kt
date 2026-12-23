package de.minepower.app

import java.net.URI

/** Eingaben wie "192.168.1.5" oder "https://energie.example.de" in Adressen verwandeln.
 *  Gleiche Regeln wie `ServerAddress.swift`. Ein Unterpfad entfällt: Die
 *  Oberfläche ruft ihre API immer unter "/api" auf. */
object ServerAddress {
    private val LOCAL_SUFFIXES = listOf(".local", ".lan", ".home", ".home.arpa", ".fritz.box")
    private val IPV4 = Regex("""\d{1,3}(\.\d{1,3}){3}""")

    /** Mögliche Adressen in der Reihenfolge, in der sie geprüft werden. Leer: ungültig. */
    fun candidates(raw: String): List<String> {
        val text = raw.trim()
        if (text.isEmpty() || text.any { it.isWhitespace() }) return emptyList()
        val hasScheme = text.contains("://")
        val uri = parse(if (hasScheme) text else "http://$text") ?: return emptyList()
        val host = uri.host ?: return emptyList()
        val scheme = uri.scheme.lowercase()
        if (scheme != "http" && scheme != "https" || uri.userInfo != null) return emptyList()
        if (uri.port == 0 || uri.port > 65535) return emptyList()

        val local = isLocalHost(host)
        val schemes = when {
            hasScheme -> listOf(scheme)
            local -> listOf("http", "https")
            else -> listOf("https")
        }
        return schemes.flatMap { s ->
            when {
                uri.port > 0 -> listOf(origin(s, host, uri.port))
                s == "http" && local -> listOf(8080, 80, 8000).map { origin(s, host, it) }
                else -> listOf(origin(s, host, -1))
            }
        }.distinct()
    }

    /** "schema://host[:port]" ohne Standard-Port, oder null. */
    fun originOf(url: String?): String? {
        val uri = parse(url ?: return null) ?: return null
        val scheme = uri.scheme?.lowercase() ?: return null
        if (scheme != "http" && scheme != "https") return null
        return origin(scheme, uri.host ?: return null, uri.port)
    }

    /** Private Adressen, Heimnetz-Endungen und Namen ohne Punkt. */
    fun isLocalHost(host: String): Boolean {
        val h = host.lowercase().trim('[', ']')
        if (h == "localhost" || LOCAL_SUFFIXES.any(h::endsWith)) return true
        if (h.contains(':')) {
            return h == "::1" || h.startsWith("fc") || h.startsWith("fd") || h.startsWith("fe80:")
        }
        if (IPV4.matches(h)) {
            val p = h.split('.').map(String::toInt)
            if (p.any { it > 255 }) return false
            return p[0] == 10 || p[0] == 127 || p[0] == 192 && p[1] == 168 || p[0] == 169 && p[1] == 254 ||
                p[0] == 172 && p[1] in 16..31 || p[0] == 100 && p[1] in 64..127 // CGNAT, z. B. Tailscale
        }
        return !h.contains('.')
    }

    fun isInsecureRemote(origin: String): Boolean =
        origin.startsWith("http://") && !isLocalHost(parse(origin)?.host ?: "")

    private fun parse(text: String): URI? = try { URI(text) } catch (_: Exception) { null }

    private fun origin(scheme: String, host: String, port: Int): String {
        val standard = if (scheme == "https") 443 else 80
        return "$scheme://${host.lowercase()}" + if (port == -1 || port == standard) "" else ":$port"
    }
}
