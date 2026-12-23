package de.minepower.app

import android.content.Context
import androidx.core.content.edit

/** Eingestellter Server und das dafür bestätigte Zertifikat. */
class Settings(context: Context) {
    private val prefs = context.getSharedPreferences("server", Context.MODE_PRIVATE)
    val origin: String? get() = prefs.getString("origin", null)
    val pin: String? get() = prefs.getString("pin", null)

    fun save(origin: String, pin: String?) = prefs.edit { putString("origin", origin).putString("pin", pin) }
}
