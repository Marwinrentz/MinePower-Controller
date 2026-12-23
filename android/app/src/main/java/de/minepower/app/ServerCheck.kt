package de.minepower.app

import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.security.SecureRandom
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import javax.net.ssl.HostnameVerifier
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

/** Prüft ohne Anmeldung, ob unter einer Adresse ein MinePower antwortet. */
object ServerCheck {
    sealed interface Result {
        data class Ok(val origin: String) : Result
        data class Untrusted(val origin: String, val fingerprint: String) : Result
        data object NotMinePower : Result
        data object Unreachable : Result
        data object Insecure : Result
    }

    /** Erste Adresse, unter der MinePower antwortet, sonst der aussagekräftigste Fehler. */
    fun run(candidates: List<String>, pin: String? = null): Result {
        var worst: Result = Result.Unreachable
        for (origin in candidates) {
            when (val r = check(origin, pin, redirects = 1)) {
                is Result.Ok, is Result.Untrusted -> return r
                Result.Unreachable -> Unit
                else -> worst = r
            }
        }
        return worst
    }

    private fun check(origin: String, pin: String?, redirects: Int): Result {
        if (ServerAddress.isInsecureRemote(origin)) return Result.Insecure
        var seen: X509Certificate? = null
        val conn = URL("$origin/api/system/health").openConnection() as HttpURLConnection
        try {
            conn.connectTimeout = 4000
            conn.readTimeout = 6000
            conn.instanceFollowRedirects = false
            conn.setRequestProperty("Accept", "application/json")
            if (conn is HttpsURLConnection) {
                val probe = CapturingTrust { seen = it }
                if (pin != null) {
                    // Bestätigtes Zertifikat: genau dieses, unabhängig von Name und Aussteller
                    conn.sslSocketFactory = context(PinnedTrust(pin)).socketFactory
                    conn.hostnameVerifier = HostnameVerifier { _, session ->
                        fingerprint(session.peerCertificates.first().encoded) == pin
                    }
                } else {
                    val system = HttpsURLConnection.getDefaultHostnameVerifier()
                    conn.sslSocketFactory = context(probe).socketFactory
                    conn.hostnameVerifier = HostnameVerifier { host, session ->
                        seen = session.peerCertificates.firstOrNull() as? X509Certificate
                        system.verify(host, session)
                    }
                }
            }
            val code = conn.responseCode
            if (code in 300..399 && redirects > 0) {
                val target = ServerAddress.originOf(conn.getHeaderField("Location"))
                if (target != null && target != origin) return check(target, null, redirects - 1)
            }
            if (code != 200) return if (code in 502..504) Result.Unreachable else Result.NotMinePower
            val body = conn.inputStream.use { it.readNBytesCompat(64 * 1024) }
            return if (isHealth(String(body))) Result.Ok(origin) else Result.NotMinePower
        } catch (_: javax.net.ssl.SSLException) {
            val cert = seen ?: return Result.Unreachable
            return Result.Untrusted(origin, fingerprint(cert.encoded))
        } catch (_: java.io.IOException) {
            return Result.Unreachable
        } finally {
            conn.disconnect()
        }
    }

    fun isHealth(body: String): Boolean = try {
        JSONObject(body).let { it.has("version") && it.has("control_loop") }
    } catch (_: org.json.JSONException) { false }

    fun fingerprint(der: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(der).joinToString(":") { "%02X".format(it) }

    private fun java.io.InputStream.readNBytesCompat(max: Int): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        val buf = ByteArray(8192)
        while (out.size() < max) {
            val n = read(buf, 0, minOf(buf.size, max - out.size()))
            if (n < 0) break
            out.write(buf, 0, n)
        }
        return out.toByteArray()
    }

    private fun context(trust: X509TrustManager): SSLContext =
        SSLContext.getInstance("TLS").apply { init(null, arrayOf<TrustManager>(trust), SecureRandom()) }

    /** Prüft wie Android und merkt sich dabei das Zertifikat für die Rückfrage. */
    @android.annotation.SuppressLint("CustomX509TrustManager")
    private class CapturingTrust(val onCert: (X509Certificate) -> Unit) : X509TrustManager {
        private val system = javax.net.ssl.TrustManagerFactory
            .getInstance(javax.net.ssl.TrustManagerFactory.getDefaultAlgorithm())
            .apply { init(null as java.security.KeyStore?) }
            .trustManagers.filterIsInstance<X509TrustManager>().first()

        override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) =
            system.checkClientTrusted(chain, authType)

        override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {
            chain.firstOrNull()?.let(onCert)
            system.checkServerTrusted(chain, authType)
        }

        override fun getAcceptedIssuers(): Array<X509Certificate> = system.acceptedIssuers
    }

    @android.annotation.SuppressLint("CustomX509TrustManager")
    private class PinnedTrust(val pin: String) : X509TrustManager {
        override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) = throw CertificateException()
        override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {
            if (chain.isEmpty() || fingerprint(chain[0].encoded) != pin) throw CertificateException("pin")
        }
        override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
    }
}
