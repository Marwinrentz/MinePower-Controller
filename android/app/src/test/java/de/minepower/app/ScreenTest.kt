package de.minepower.app

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File

/** Startet die Bildschirme in Robolectric (ohne echte WebView) und legt Bilder in build/screens ab. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [36], qualifiers = "de-w390dp-h844dp-xhdpi")
class ScreenTest {
    private fun shot(view: View, name: String) {
        val bitmap = Bitmap.createBitmap(view.width, view.height, Bitmap.Config.ARGB_8888)
        view.draw(Canvas(bitmap))
        val file = File("build/screens/$name.png").apply { parentFile!!.mkdirs() }
        file.outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
    }

    private fun connect(name: String) {
        val a = Robolectric.buildActivity(ConnectActivity::class.java).setup().get()
        a.findViewById<EditText>(R.id.address).setText("http://energie.example.de:99999")
        a.findViewById<Button>(R.id.connect).performClick()
        val error = a.findViewById<TextView>(R.id.error)
        assertEquals(View.VISIBLE, error.visibility)
        assertEquals(a.getString(R.string.err_invalid), error.text.toString())
        shadowOf(android.os.Looper.getMainLooper()).idle()
        shot(a.window.decorView, name)
        // Bedienelemente mindestens 48 dp hoch
        assertTrue(a.findViewById<View>(R.id.connect).height >= 96)
        assertTrue(a.findViewById<View>(R.id.address).height >= 96)
    }

    @Test fun verbinden() = connect("verbinden-hell")
    @Test @Config(qualifiers = "+night") fun verbindenDunkel() = connect("verbinden-dunkel")
    @Test @Config(qualifiers = "en-w390dp-h844dp-xhdpi") fun verbindenEnglisch() = connect("verbinden-en")
    @Test @Config(sdk = [26]) fun verbindenAndroid8() = connect("verbinden-android8")

    @Test fun ohneServerZurVerbindung() {
        val a = Robolectric.buildActivity(MainActivity::class.java).setup().get()
        assertEquals(ConnectActivity::class.java.name, shadowOf(a).nextStartedActivity.component!!.className)
        assertTrue(a.isFinishing)
    }

    @Test fun alteWebViewMeldetUpdate() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        Settings(context).save("http://192.168.1.5:8080", null)
        val a = Robolectric.buildActivity(MainActivity::class.java).setup().get()
        assertEquals(View.VISIBLE, a.findViewById<View>(R.id.notice).visibility)
        assertEquals(a.getString(R.string.webview_title), a.findViewById<TextView>(R.id.notice_title).text.toString())
        shot(a.window.decorView, "hinweis")
    }
}
