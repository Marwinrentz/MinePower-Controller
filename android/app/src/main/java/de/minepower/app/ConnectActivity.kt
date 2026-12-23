package de.minepower.app

import android.app.AlertDialog
import android.content.Intent
import android.os.Bundle
import android.view.View
import android.view.inputmethod.EditorInfo
import android.webkit.WebStorage
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.activity.enableEdgeToEdge
import java.net.URI
import java.util.concurrent.Executors

/** Server-Adresse eingeben und prüfen. */
class ConnectActivity : ComponentActivity() {
    private val worker = Executors.newSingleThreadExecutor()
    private val settings by lazy { Settings(this) }
    private lateinit var address: EditText
    private lateinit var error: TextView
    private lateinit var connect: Button

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        setContentView(R.layout.connect)
        padForBars(findViewById(R.id.root))
        address = findViewById(R.id.address)
        error = findViewById(R.id.error)
        connect = findViewById(R.id.connect)
        if (savedInstanceState == null) address.setText(settings.origin?.removePrefix("http://") ?: "")
        connect.setOnClickListener { start() }
        address.setOnEditorActionListener { _, action, _ -> (action == EditorInfo.IME_ACTION_GO).also { if (it) start() } }
    }

    override fun onDestroy() {
        worker.shutdownNow()
        super.onDestroy()
    }

    private fun start() {
        val candidates = ServerAddress.candidates(address.text.toString())
        if (candidates.isEmpty()) return show(R.string.err_invalid)
        check(candidates, null)
    }

    private fun check(candidates: List<String>, pin: String?) {
        if (!connect.isEnabled) return
        error.visibility = View.GONE
        connect.isEnabled = false
        connect.setText(R.string.checking)
        worker.execute {
            val result = ServerCheck.run(candidates, pin)
            runOnUiThread { if (!isDestroyed) done(result, pin) }
        }
    }

    private fun done(result: ServerCheck.Result, pin: String?) {
        connect.isEnabled = true
        connect.setText(R.string.connect)
        when (result) {
            is ServerCheck.Result.Ok -> open(result.origin, pin)
            is ServerCheck.Result.Untrusted -> askTrust(result)
            ServerCheck.Result.Insecure -> show(R.string.err_insecure)
            ServerCheck.Result.NotMinePower -> show(R.string.err_not_minepower)
            ServerCheck.Result.Unreachable -> show(R.string.err_unreachable)
        }
    }

    private fun askTrust(result: ServerCheck.Result.Untrusted) {
        AlertDialog.Builder(this)
            .setTitle(R.string.cert_title)
            .setMessage(getString(R.string.cert_text, URI(result.origin).host, result.fingerprint))
            .setPositiveButton(R.string.cert_trust) { _, _ -> check(listOf(result.origin), result.fingerprint) }
            .setNegativeButton(R.string.cancel, null)
            .show()
    }

    private fun open(origin: String, pin: String?) {
        // Anmeldung beim bisherigen Server nicht liegen lassen
        settings.origin?.takeIf { it != origin }?.let { WebStorage.getInstance().deleteOrigin(it) }
        settings.save(origin, pin)
        startActivity(Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TASK or Intent.FLAG_ACTIVITY_NEW_TASK))
        finish()
    }

    private fun show(text: Int) {
        error.setText(text)
        error.visibility = View.VISIBLE
    }
}
