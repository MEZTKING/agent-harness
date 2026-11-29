package com.meztking.roundtable.data

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import java.util.Locale

/**
 * The words the owner reads, in their language. The tables are the desktop's own (`ui/static/lang/<code>.json`,
 * copied into the APK's `assets/lang/` when it is built), keyed by the British English sentence itself with
 * `{name}` holes for values, so a missing translation shows English and nothing ever shows a code.
 *
 * A table's value is either the sentence or its plural forms (`{"one": "…", "few": "…", "other": "…"}`, the
 * language's own CLDR categories), chosen by the value `n` (or `count`). The language in use is Compose state:
 * a screen that read a sentence redraws by itself when the owner picks another language.
 */
object Words {
    const val DEFAULT = "en-GB"
    private val HOLE = Regex("""\{(\w+)\}""")
    private val RTL = setOf("ar", "he", "fa", "ur")

    /** One language the phone can show: its code, its name in English and in itself. */
    data class Lang(val code: String, val name: String, val ownName: String) {
        val rtl: Boolean get() = code.substringBefore('-') in RTL
    }

    /** British English, then the eleven the app ships (the same as the desktop's `words.LANGS`). */
    val LANGS = listOf(
        Lang("en-GB", "English (UK)", "English (UK)"),
        Lang("ar", "Arabic", "العربية"),
        Lang("zh-Hans", "Chinese (Simplified)", "简体中文"),
        Lang("es", "Spanish", "Español"),
        Lang("fr", "French", "Français"),
        Lang("de", "German", "Deutsch"),
        Lang("pt", "Portuguese", "Português"),
        Lang("ja", "Japanese", "日本語"),
        Lang("ko", "Korean", "한국어"),
        Lang("hi", "Hindi", "हिन्दी"),
        Lang("ru", "Russian", "Русский"),
        Lang("tr", "Turkish", "Türkçe"),
    )

    /** What the language is now: kept together so a screen never sees one language's table with another's rules. */
    private class Now(val lang: String, val table: Map<String, String>, val forms: Map<String, Map<String, String>>)

    private var now by mutableStateOf(Now(DEFAULT, emptyMap(), emptyMap()))

    /** The language in use (`en-GB` until a table is used). */
    val language: String get() = now.lang

    /** Whether the language in use is written right to left (Arabic, Hebrew, Persian, Urdu). */
    val rtl: Boolean get() = now.lang.substringBefore('-') in RTL

    /** Use [table] (`{"English sentence": "translated"}`) for [lang]. */
    fun use(lang: String, table: Map<String, String>) = use(lang, table, emptyMap())

    /** Use [table] and the plural [forms] (`{"{n} questions": {"one": …, "other": …}}`) for [lang]. */
    fun use(lang: String, table: Map<String, String>, forms: Map<String, Map<String, String>>) {
        now = Now(lang, table, forms)
    }

    /** Back to British English (the tests' language). */
    fun reset() = use(DEFAULT, emptyMap())

    /** A table file's sentences and plural forms (keys starting with `@` are about the file; a broken file is empty). */
    fun parse(json: String?): Pair<Map<String, String>, Map<String, Map<String, String>>> {
        val o = runCatching { Json.parseToJsonElement(json.orEmpty()) as? JsonObject }.getOrNull()
            ?: return emptyMap<String, String>() to emptyMap()
        val table = HashMap<String, String>()
        val forms = HashMap<String, Map<String, String>>()
        for ((k, v) in o) {
            if (k.startsWith("@")) continue
            when (v) {
                is JsonPrimitive -> v.contentOrNull?.takeIf { v.isString && it.isNotBlank() }?.let { table[k] = it }
                is JsonObject -> v.mapNotNull { (c, f) -> (f as? JsonPrimitive)?.contentOrNull?.takeIf { it.isNotBlank() }?.let { c to it } }
                    .toMap().takeIf { it.isNotEmpty() }?.let { forms[k] = it }
                else -> {}
            }
        }
        return table to forms
    }

    private fun meta(json: String?): JsonObject? =
        runCatching { (Json.parseToJsonElement(json.orEmpty()) as? JsonObject)?.get("@meta") as? JsonObject }.getOrNull()

    /** Whether a table file says it was made by a model (`@meta.by`), so the phone can say some words may be off. */
    fun byModel(json: String?): Boolean = (meta(json)?.get("by") as? JsonPrimitive)?.contentOrNull == "model"

    /** Whether a table file says its language is written right to left (`@meta.rtl`). */
    fun rtlOf(json: String?): Boolean? = (meta(json)?.get("rtl") as? JsonPrimitive)?.booleanOrNull

    /** [english] in the language in use, its `{holes}` filled: a `name to value` pair fills that hole, anything
     *  else fills the next hole in order. A hole with no value is left as it is. */
    fun t(english: String, vararg args: Any): String {
        val n = now
        val named = args.filterIsInstance<Pair<*, *>>().associate { (k, v) -> k.toString() to v }
        val text = n.forms[english]?.let { f ->
            val count = named["n"] ?: named["count"] ?: args.firstOrNull { it !is Pair<*, *> }
            f[category(n.lang, count)] ?: f["other"]
        } ?: n.table[english]?.takeIf { it.isNotBlank() } ?: english
        return mirror(fill(text, named, args), n.lang)
    }

    /** In a right-to-left language the arrows in the words point the other way ("Settings → Language" reads
     *  from the right, and "← Back" points back to the right). Left to right, [text] is unchanged. */
    fun mirror(text: String, lang: String = now.lang): String {
        if (lang.substringBefore('-') !in RTL || text.none { it in MIRRORED }) return text
        return text.map { MIRRORED[it] ?: it }.joinToString("")
    }

    private val MIRRORED = mapOf('←' to '→', '→' to '←', '▸' to '◂', '◂' to '▸', '‹' to '›', '›' to '‹')

    /** The marker of a part that opens and closes: ▾ open, ▸ closed (◂ right to left). */
    fun folded(open: Boolean): String = if (open) "▾" else mirror("▸")

    /** "→" between two things ("from → to"), pointing the way the language reads. */
    val arrow: String get() = mirror("→")

    /** [one] or [other] (English forms with `{n}` for the number) in the language in use. The table's key is the
     *  [other] form; its value may carry the language's own forms ("1 question", "3 questions"). */
    fun plural(n: Number, one: String, other: String, vararg args: Any): String {
        val now = now
        val all = arrayOf<Any>("n" to n, *args)
        if (now.lang != DEFAULT && (other in now.forms || other in now.table)) return t(other, *all)
        val named = mapOf<String, Any?>("n" to n) + args.filterIsInstance<Pair<*, *>>().associate { (k, v) -> k.toString() to v }
        return fill(if (category(DEFAULT, n) == "one") one else other, named, all)
    }

    private fun fill(text: String, named: Map<String, Any?>, args: Array<out Any?>): String {
        if (args.isEmpty() && named.isEmpty()) return text
        val inOrder = args.filter { it !is Pair<*, *> }.map { it.toString() }.iterator()
        return HOLE.replace(text) { m ->
            val name = m.groupValues[1]
            if (name in named) named[name].toString() else if (inOrder.hasNext()) inOrder.next() else m.value
        }
    }

    /** CLDR's plural category of [n] in [lang] (`zero`, `one`, `two`, `few`, `many`, `other`), for the eleven
     *  languages shipped and British English; the same rules as the desktop's `words.plural_category`. */
    fun category(lang: String, n: Any?): String {
        val x = when (n) {
            is Number -> n.toDouble()
            null -> return "other"
            else -> n.toString().toDoubleOrNull() ?: return "other"
        }
        val whole = x == Math.floor(x) && !x.isInfinite()
        val i = if (whole) Math.abs(x).toLong() else -1L
        return when (lang.substringBefore('-')) {
            "ja", "zh", "ko" -> "other"
            "ar" -> when {
                !whole -> "other"
                i == 0L -> "zero"
                i == 1L -> "one"
                i == 2L -> "two"
                i % 100 in 3..10 -> "few"
                i % 100 in 11..99 -> "many"
                else -> "other"
            }
            "ru" -> when {
                !whole -> "other"
                i % 10 == 1L && i % 100 != 11L -> "one"
                i % 10 in 2..4 && i % 100 !in 12..14 -> "few"
                else -> "many"
            }
            "he" -> if (x == 1.0) "one" else if (x == 2.0) "two" else "other"
            "fr" -> if (Math.abs(x) < 2) "one" else "other"
            "pt" -> if (Math.abs(x) == 0.0 || Math.abs(x) == 1.0) "one" else "other"
            "hi", "fa" -> if (Math.abs(x) <= 1.0) "one" else "other"
            else -> if (x == 1.0) "one" else "other"
        }
    }

    /** The language the phone itself is set to, as one of [LANGS] (British English when the app has no table
     *  for it): `zh-CN` and `zh-Hans-*` are Simplified Chinese, `pt-BR` Portuguese, any English British English. */
    fun forLocale(locale: Locale): String {
        val base = locale.language.lowercase()
        if (base == "zh") {
            val traditional = locale.script.equals("Hant", true) ||
                (locale.script.isBlank() && locale.country.uppercase() in setOf("TW", "HK", "MO"))
            return if (traditional) DEFAULT else "zh-Hans"
        }
        return LANGS.firstOrNull { it.code == base }?.code ?: DEFAULT
    }

    /** The language to show for the owner's [choice]: "" follows the phone's own language ([system]), "pc" follows
     *  the PC's choice in the shared settings ([pc]; the phone's when the PC has none), anything else is a code. */
    fun pick(choice: String, system: Locale, pc: String? = null): String = when (choice) {
        "", "phone" -> forLocale(system)
        "pc" -> pc?.takeIf { p -> LANGS.any { it.code == p } } ?: forLocale(system)
        else -> LANGS.firstOrNull { it.code == choice }?.code ?: forLocale(system)
    }
}
