package com.meztking.roundtable.data

import android.content.Context
import java.util.Locale

/**
 * The phone's language: reads a table from the APK's `assets/lang/<code>.json` (the desktop's own tables, copied
 * when the app is built) and puts it in use through [Words]. British English needs no table.
 */
object Language {
    private val cache = HashMap<String, String?>()

    /** The table file for [code] as text, or null when the app has none (read once). */
    fun file(ctx: Context, code: String): String? = synchronized(cache) {
        cache.getOrPut(code) { runCatching { ctx.assets.open("lang/$code.json").bufferedReader().use { it.readText() } }.getOrNull() }
    }

    /** The languages the app has a table for: British English first, then [Words.LANGS] in order. */
    fun available(ctx: Context): List<Words.Lang> {
        val have = runCatching { ctx.assets.list("lang")?.toSet() }.getOrNull().orEmpty()
        return Words.LANGS.filter { it.code == Words.DEFAULT || "${it.code}.json" in have }
    }

    /** Put the language for the owner's [choice] in use ("" the phone's, "pc" the PC's [pc], or a code). */
    fun apply(ctx: Context, choice: String, pc: String? = null, system: Locale = Locale.getDefault()): String {
        val code = Words.pick(choice, system, pc)
        if (code == Words.language) return code
        val text = if (code == Words.DEFAULT) null else file(ctx, code)
        if (text == null) {
            Words.reset()
            return Words.DEFAULT
        }
        val (table, forms) = Words.parse(text)
        Words.use(code, table, forms)
        return code
    }

    /** Whether the language in use was translated by a model (so the screen says some words may be off). */
    fun byModel(ctx: Context): Boolean = Words.language != Words.DEFAULT && Words.byModel(file(ctx, Words.language))

    /** The note under a model's translation (the desktop's `words.LABEL`). */
    const val LABEL = "Translated by a model; some words may be off. Tell me and I'll fix them."
}
