package de.minepower.app

import android.view.View
import androidx.core.graphics.Insets
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat

fun WindowInsetsCompat.bars(): Insets =
    getInsets(WindowInsetsCompat.Type.systemBars() or WindowInsetsCompat.Type.displayCutout())

fun WindowInsetsCompat.keyboard(): Int = getInsets(WindowInsetsCompat.Type.ime()).bottom

/** Inhalt von Systemleisten und Tastatur freihalten. */
fun padForBars(view: View) {
    ViewCompat.setOnApplyWindowInsetsListener(view) { v, insets ->
        val b = insets.bars()
        v.setPadding(b.left, b.top, b.right, maxOf(b.bottom, insets.keyboard()))
        WindowInsetsCompat.CONSUMED
    }
}
