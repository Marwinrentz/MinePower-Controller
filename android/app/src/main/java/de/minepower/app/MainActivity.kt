package de.minepower.app

import android.annotation.SuppressLint
import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Bitmap
import android.net.ConnectivityManager
import android.net.Network
import android.net.Uri
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.Message
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.SslErrorHandler
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.ActivityResultLauncher
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.webkit.JavaScriptReplyProxy
import androidx.webkit.ScriptHandler
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.net.URI
import java.security.cert.CertificateFactory
import java.util.concurrent.Executors

/** Zeigt die Oberfläche des eigenen Servers und ergänzt, was eine WebView nicht selbst kann. */
class MainActivity : ComponentActivity() {
    private val settings by lazy { Settings(this) }
    private lateinit var origin: String
    private lateinit var root: FrameLayout
    private lateinit var webHolder: FrameLayout
    private lateinit var notice: View
    private lateinit var popup: View
    private lateinit var popupHolder: FrameLayout
    private var web: WebView? = null
    private var popupWeb: WebView? = null
    private var fullscreen: View? = null
    private var fullscreenDone: WebChromeClient.CustomViewCallback? = null
    private var script: ScriptHandler? = null
    private var insetsJs = "0,0,0,0"
    private var failed = false
    /** Beim Laden der aktuellen Seite trat ein Fehler auf (onPageFinished kommt trotzdem). */
    private var loadError = false

    private val main = Handler(Looper.getMainLooper())
    private val io = Executors.newSingleThreadExecutor()
    private val retry = Runnable { reload() }

    private val files by lazy { FileReceiver(cacheDir) }
    private var pending: FileReceiver.Received? = null
    private lateinit var saveFile: ActivityResultLauncher<Intent>
    private lateinit var pickFile: ActivityResultLauncher<Intent>
    private var picked: ValueCallback<Array<Uri>>? = null

    private val network = object : ConnectivityManager.NetworkCallback() {
        override fun onAvailable(network: Network) { main.post { if (failed) reload() } }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        val server = settings.origin
        if (server == null) {
            startActivity(Intent(this, ConnectActivity::class.java))
            finish()
            return
        }
        origin = server
        setContentView(R.layout.main)
        root = findViewById(R.id.root)
        webHolder = findViewById(R.id.web)
        notice = findViewById(R.id.notice)
        popup = findViewById(R.id.popup)
        popupHolder = findViewById(R.id.popup_web)
        findViewById<View>(R.id.retry).setOnClickListener { reload() }
        findViewById<View>(R.id.change).setOnClickListener { changeServer() }
        findViewById<View>(R.id.popup_close).setOnClickListener { closePopup() }
        registerLaunchers()
        ViewCompat.setOnApplyWindowInsetsListener(root) { _, insets -> applyInsets(insets); WindowInsetsCompat.CONSUMED }
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() = goBack()
        })
        getSystemService(ConnectivityManager::class.java).registerDefaultNetworkCallback(network)
        cacheDir.listFiles { f -> f.name.startsWith("export") }?.forEach { it.delete() }

        if (!WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT) ||
            !WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) {
            showNotice(R.string.webview_title, getString(R.string.webview_text))
            return
        }
        createWeb(savedInstanceState?.getString("url")?.takeIf { ServerAddress.originOf(it) == origin } ?: "$origin/")
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putString("url", web?.url)
    }

    override fun onResume() {
        super.onResume()
        web?.onResume()
        if (failed) reload()
    }

    override fun onPause() {
        web?.onPause()
        main.removeCallbacks(retry)
        super.onPause()
    }

    override fun onDestroy() {
        main.removeCallbacksAndMessages(null)
        if (::root.isInitialized) getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(network)
        closePopup()
        web?.destroy()
        web = null
        io.shutdown()
        super.onDestroy()
    }

    // ---------------------------------------------------------------- Ansicht

    @SuppressLint("SetJavaScriptEnabled")
    private fun createWeb(url: String) {
        val view = WebView(this)
        web = view
        configure(view)
        view.settings.setSupportMultipleWindows(true)
        view.webViewClient = Client()
        view.webChromeClient = Chrome()
        // Nur Seiten des eigenen Servers dürfen mit der App sprechen
        WebViewCompat.addWebMessageListener(view, "MinePowerApp", setOf(origin)) { _, message, source, mainFrame, reply ->
            if (mainFrame && ServerAddress.originOf(source.toString()) == origin) onMessage(message.data ?: "", reply)
        }
        installScript(view)
        webHolder.addView(view, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        view.loadUrl(url)
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun configure(view: WebView) {
        view.setBackgroundColor(getColor(R.color.bg))
        view.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true // Anmeldung liegt im localStorage der Oberfläche
            allowFileAccess = false
            allowContentAccess = false
            setSupportZoom(false)
            mediaPlaybackRequiresUserGesture = true
        }
    }

    /** Skript vor jeder Seite, mit den aktuellen Rändern: So springt beim Laden nichts. */
    private fun installScript(view: WebView) {
        script?.remove()
        val bridge = assets.open("bridge.js").bufferedReader().use { it.readText() }
        script = WebViewCompat.addDocumentStartJavaScript(
            view, "$bridge\nwindow.__minepower && window.__minepower.insets($insetsJs);", setOf(origin))
    }

    private fun applyInsets(insets: WindowInsetsCompat) {
        val b = insets.bars()
        val ime = insets.keyboard()
        val d = resources.displayMetrics.density
        notice.setPadding(b.left, b.top, b.right, b.bottom)
        popup.setPadding(b.left, b.top, b.right, maxOf(b.bottom, ime))
        webHolder.setPadding(0, 0, 0, ime)
        // Bei offener Tastatur liegt die Gestenleiste schon darunter
        val js = listOf(b.top, b.right, if (ime > 0) 0 else b.bottom, b.left).joinToString(",") { "%.2f".format(java.util.Locale.ROOT, it / d) }
        if (js == insetsJs) return
        insetsJs = js
        web?.let {
            installScript(it)
            it.evaluateJavascript("window.__minepower && window.__minepower.insets($js)", null)
        }
    }

    private fun setDark(dark: Boolean) {
        val bg = getColorFor(dark)
        root.setBackgroundColor(bg)
        web?.setBackgroundColor(bg)
        WindowCompat.getInsetsController(window, root).apply {
            isAppearanceLightStatusBars = !dark
            isAppearanceLightNavigationBars = !dark
        }
    }

    /** Hintergrund passend zum Schema der Oberfläche, das vom System abweichen darf. */
    private fun getColorFor(dark: Boolean): Int {
        val config = Configuration(resources.configuration).apply {
            uiMode = (uiMode and Configuration.UI_MODE_NIGHT_MASK.inv()) or
                if (dark) Configuration.UI_MODE_NIGHT_YES else Configuration.UI_MODE_NIGHT_NO
        }
        return createConfigurationContext(config).getColor(R.color.bg)
    }

    private fun systemDark() =
        resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES

    // ---------------------------------------------------------------- Navigation

    private fun goBack() {
        when {
            fullscreen != null -> fullscreenDone?.onCustomViewHidden()
            popup.visibility == View.VISIBLE -> popupWeb?.takeIf { it.canGoBack() }?.goBack() ?: closePopup()
            failed || web == null -> moveTaskToBack(true)
            else -> web?.evaluateJavascript("!!(window.__minepower && window.__minepower.back())") { closed ->
                val view = web
                if (closed == "true" || view == null) return@evaluateJavascript
                if (view.canGoBack() && Uri.parse(view.url ?: "").path != "/") view.goBack() else moveTaskToBack(true)
            }
        }
    }

    private fun changeServer() = startActivity(Intent(this, ConnectActivity::class.java))

    private fun openOutside(uri: Uri) {
        if (uri.scheme !in setOf("http", "https", "mailto")) return
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (_: ActivityNotFoundException) {
            toast(R.string.no_app)
        }
    }

    // ---------------------------------------------------------------- Nicht erreichbar

    private fun showNotice(title: Int, text: String) {
        failed = true
        setDark(systemDark())
        findViewById<TextView>(R.id.notice_title).setText(title)
        findViewById<TextView>(R.id.notice_text).text = text
        notice.visibility = View.VISIBLE
    }

    private fun onFailure() {
        loadError = true
        showNotice(R.string.offline_title, getString(R.string.offline_text, origin.substringAfter("://")))
        main.removeCallbacks(retry)
        main.postDelayed(retry, 5000)
    }

    private fun reload() {
        main.removeCallbacks(retry)
        val view = web ?: return recreate()
        val url = view.url?.takeIf { ServerAddress.originOf(it) == origin } ?: "$origin/"
        view.loadUrl(url)
    }

    // ---------------------------------------------------------------- Nachrichten der Oberfläche

    private fun onMessage(data: String, reply: JavaScriptReplyProxy) {
        val msg = try { JSONObject(data) } catch (_: org.json.JSONException) { return }
        when (msg.optString("type")) {
            "theme" -> if (!failed) setDark(msg.optBoolean("dark"))
            "server" -> changeServer()
            "file" -> store(reply) { files.start(msg.optString("name"), msg.optString("mime")) }
            "file-data" -> store(reply) { files.data(msg.optString("data")) }
            "file-abort" -> io.execute { files.abort() }
            "file-end" -> io.execute {
                val file = try { files.finish() } catch (_: java.io.IOException) { null }
                main.post { if (file != null) askWhere(file) else toast(R.string.save_failed) }
            }
        }
    }

    private fun store(reply: JavaScriptReplyProxy, step: () -> Unit) = io.execute {
        val ok = try { step(); true } catch (_: Exception) { files.abort(); false }
        main.post {
            if (isDestroyed) return@post
            reply.postMessage(if (ok) "next" else "abort")
            if (!ok) toast(R.string.save_failed)
        }
    }

    private fun askWhere(file: FileReceiver.Received) {
        pending?.file?.delete()
        pending = file
        try {
            saveFile.launch(Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType(file.mime).putExtra(Intent.EXTRA_TITLE, file.name))
        } catch (_: ActivityNotFoundException) {
            toast(R.string.no_app)
        }
    }

    private fun registerLaunchers() {
        saveFile = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            val file = pending
            pending = null
            val uri = result.data?.data
            if (result.resultCode != Activity.RESULT_OK || uri == null) {
                file?.file?.delete()
                return@registerForActivityResult
            }
            if (file == null) return@registerForActivityResult toast(R.string.save_failed)
            io.execute {
                val ok = try {
                    contentResolver.openOutputStream(uri, "wt")!!.use { out -> file.file.inputStream().use { it.copyTo(out) } }
                    true
                } catch (_: Exception) { false }
                file.file.delete()
                main.post { toast(if (ok) R.string.saved else R.string.save_failed) }
            }
        }
        pickFile = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            picked?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result.resultCode, result.data))
            picked = null
        }
    }

    private fun toast(text: Int) = Toast.makeText(applicationContext, text, Toast.LENGTH_SHORT).show()

    // ---------------------------------------------------------------- Zweites Fenster (Anmeldung beim Hersteller)

    /** Bleibt in der App: Die Rückkehrseite gibt ihr Ergebnis über einen
     *  BroadcastChannel an das offene Geräteformular weiter. */
    private fun openPopup(message: Message) {
        closePopup()
        val view = WebView(this)
        popupWeb = view
        configure(view)
        view.webViewClient = PopupClient()
        view.webChromeClient = object : WebChromeClient() {
            override fun onCloseWindow(window: WebView) = closePopup()
        }
        popupHolder.addView(view, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
        popup.visibility = View.VISIBLE
        (message.obj as WebView.WebViewTransport).webView = view
        message.sendToTarget()
    }

    private fun closePopup() {
        val view = popupWeb ?: return
        popupWeb = null
        popup.visibility = View.GONE
        popupHolder.removeAllViews()
        view.destroy()
    }

    private fun acceptsPinned(error: SslError): Boolean {
        val pin = settings.pin ?: return false
        if (ServerAddress.originOf(error.url) != origin) return false
        val der = if (Build.VERSION.SDK_INT >= 29) error.certificate.x509Certificate?.encoded
        else android.net.http.SslCertificate.saveState(error.certificate)?.getByteArray("x509-certificate")?.let {
            CertificateFactory.getInstance("X.509").generateCertificate(ByteArrayInputStream(it)).encoded
        }
        return der != null && ServerCheck.fingerprint(der) == pin
    }

    private open inner class PopupClient : WebViewClient() {
        override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) {
            findViewById<TextView>(R.id.popup_host).text = ServerAddress.originOf(url)?.removePrefix("https://") ?: ""
        }

        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (request.url.scheme == "https" || request.url.scheme == "http") return false
            openOutside(request.url)
            return true
        }

        override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
            if (acceptsPinned(error)) handler.proceed() else handler.cancel()
        }

        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            closePopup()
            return true
        }
    }

    private inner class Client : WebViewClient() {
        override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
            if (ServerAddress.originOf(request.url.toString()) == origin) return false
            openOutside(request.url)
            return true
        }

        override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) { loadError = false }

        override fun onPageFinished(view: WebView, url: String?) {
            if (loadError) return
            failed = false
            main.removeCallbacks(retry)
            notice.visibility = View.GONE
            view.evaluateJavascript("document.documentElement.dataset.theme") { theme ->
                if (!failed && !isDestroyed) setDark(theme == "\"dark\"")
            }
        }

        override fun doUpdateVisitedHistory(view: WebView, url: String?, isReload: Boolean) {
            // Wand-Ansicht: Bildschirm anlassen, auch ohne HTTPS (Wake Lock im Browser braucht es)
            if (Uri.parse(url ?: "").path == "/wall") window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }

        override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
            if (request.isForMainFrame) onFailure()
        }

        override fun onReceivedHttpError(view: WebView, request: WebResourceRequest, response: WebResourceResponse) {
            if (request.isForMainFrame && response.statusCode in 502..504) onFailure()
        }

        override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
            if (acceptsPinned(error)) return handler.proceed()
            handler.cancel()
            if (ServerAddress.originOf(error.url) != origin) return
            loadError = true
            main.removeCallbacks(retry)
            showNotice(R.string.cert_changed_title, getString(R.string.cert_changed_text, URI(origin).host))
        }

        override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
            val url = view.url?.takeIf { ServerAddress.originOf(it) == origin } ?: "$origin/"
            webHolder.removeAllViews()
            script = null
            view.destroy()
            createWeb(url)
            return true
        }
    }

    private inner class Chrome : WebChromeClient() {
        override fun onCreateWindow(view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: Message): Boolean {
            if (!isUserGesture) return false
            // Einfache Links in den Browser, per Skript geöffnete Fenster in die App
            val hit = view.hitTestResult
            val link = hit.extra?.takeIf { hit.type == WebView.HitTestResult.SRC_ANCHOR_TYPE }
            if (link != null) {
                openOutside(Uri.parse(link))
                return false
            }
            openPopup(resultMsg)
            return true
        }

        override fun onShowFileChooser(view: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
            picked?.onReceiveValue(null)
            picked = callback
            // Dateiendungen wie ".json" kennt die Auswahl nicht: alle Dateien anbieten
            val intent = Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
            return try {
                pickFile.launch(intent)
                true
            } catch (_: ActivityNotFoundException) {
                picked = null
                toast(R.string.no_app)
                false
            }
        }

        override fun onShowCustomView(view: View, callback: CustomViewCallback) {
            if (fullscreen != null) return callback.onCustomViewHidden()
            fullscreen = view
            fullscreenDone = callback
            root.addView(view, ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)
            WindowCompat.getInsetsController(window, root).apply {
                systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                hide(WindowInsetsCompat.Type.systemBars())
            }
        }

        override fun onHideCustomView() {
            fullscreen?.let(root::removeView)
            fullscreen = null
            fullscreenDone = null
            WindowCompat.getInsetsController(window, root).show(WindowInsetsCompat.Type.systemBars())
        }
    }
}
