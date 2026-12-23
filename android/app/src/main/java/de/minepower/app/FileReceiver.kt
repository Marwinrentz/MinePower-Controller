package de.minepower.app

import android.util.Base64
import java.io.File
import java.io.OutputStream

/** Nimmt eine Datei der Oberfläche in Stücken an und legt sie im Cache ab. */
class FileReceiver(private val dir: File) {
    class Received(val file: File, val name: String, val mime: String)

    private var out: OutputStream? = null
    private var current: Received? = null

    fun start(name: String, mime: String) {
        abort()
        val file = File.createTempFile("export", null, dir)
        current = Received(file, safeName(name), mime.substringBefore(';').ifBlank { "application/octet-stream" })
        out = file.outputStream().buffered()
    }

    fun data(base64: String) {
        out?.write(Base64.decode(base64, Base64.DEFAULT)) ?: error("keine Datei offen")
    }

    fun finish(): Received? {
        out?.close()
        out = null
        return current.also { current = null }
    }

    fun abort() {
        runCatching { out?.close() }
        out = null
        current?.file?.delete()
        current = null
    }

    companion object {
        /** Nur der reine Dateiname, ohne Pfade und Steuerzeichen. */
        fun safeName(raw: String): String =
            raw.substringAfterLast('/').substringAfterLast('\\')
                .filterNot { it.isISOControl() || it in "<>:\"|?*" }
                .trim().trimStart('.').take(120).ifEmpty { "minepower" }
    }
}
