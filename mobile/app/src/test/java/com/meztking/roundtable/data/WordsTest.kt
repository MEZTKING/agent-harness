package com.meztking.roundtable.data

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.util.Locale

/** The phone's words: lookup, English when a sentence is missing, holes, plural forms, right to left, the choice. */
class WordsTest {
    @After fun english() = Words.reset()

    @Test fun britishEnglishIsTheKeyItself() {
        assertEquals("Approve the plan", Words.t("Approve the plan"))
        assertEquals("3 for you", Words.t("{n} for you", "n" to 3))
        assertEquals("1 of {total}", Words.t("{n} of {total}", "n" to 1))
        assertEquals("a then b", Words.t("{x} then {y}", "a", "b"))
        assertEquals("en-GB", Words.language)
        assertFalse(Words.rtl)
    }

    @Test fun aTableTranslatesAndAMissingSentenceStaysEnglish() {
        Words.use("fr", mapOf("Open" to "Ouvrir", "{n} for you" to "{n} pour vous"))
        assertEquals("Ouvrir", Words.t("Open"))
        assertEquals("4 pour vous", Words.t("{n} for you", "n" to 4))
        assertEquals("Not in the table", Words.t("Not in the table"))
        assertEquals("fr", Words.language)
    }

    @Test fun cldrCategoriesForTheElevenLanguages() {
        assertEquals(listOf("zero", "one", "two", "few", "few", "many", "many", "other", "few"),
            listOf(0, 1, 2, 3, 10, 11, 99, 100, 103).map { Words.category("ar", it) })
        assertEquals(listOf("one", "few", "many", "many", "one", "few", "many"),
            listOf(1, 2, 5, 11, 21, 22, 12).map { Words.category("ru", it) })
        assertEquals(listOf("one", "one", "other"), listOf(0, 1, 2).map { Words.category("fr", it) })
        assertEquals(listOf("one", "one", "other"), listOf(0, 1, 2).map { Words.category("pt", it) })
        assertEquals(listOf("one", "one", "other"), listOf(0, 1, 2).map { Words.category("hi", it) })
        for (l in listOf("ja", "zh-Hans", "ko")) assertEquals("other", Words.category(l, 1))
        for (l in listOf("en-GB", "es", "de", "tr")) {
            assertEquals("one", Words.category(l, 1)); assertEquals("other", Words.category(l, 0)); assertEquals("other", Words.category(l, 2))
        }
        assertEquals("other", Words.category("ar", 1.5))
    }

    @Test fun pluralFormsComeFromTheTable() {
        assertEquals("1 question", Words.plural(1, "{n} question", "{n} questions"))
        assertEquals("3 questions", Words.plural(3, "{n} question", "{n} questions"))
        val forms = mapOf("{n} questions" to mapOf("zero" to "لا أسئلة", "one" to "سؤال واحد", "two" to "سؤالان",
            "few" to "{n} أسئلة", "many" to "{n} سؤالًا", "other" to "{n} سؤال"))
        Words.use("ar", emptyMap(), forms)
        assertEquals("لا أسئلة", Words.plural(0, "{n} question", "{n} questions"))
        assertEquals("سؤال واحد", Words.plural(1, "{n} question", "{n} questions"))
        assertEquals("سؤالان", Words.plural(2, "{n} question", "{n} questions"))
        assertEquals("5 أسئلة", Words.plural(5, "{n} question", "{n} questions"))
        assertEquals("12 سؤالًا", Words.plural(12, "{n} question", "{n} questions"))
        assertEquals("100 سؤال", Words.plural(100, "{n} question", "{n} questions"))
        // a plain sentence for the other form: the same words for every number
        Words.use("ja", mapOf("{n} questions" to "{n} 件の質問"))
        assertEquals("1 件の質問", Words.plural(1, "{n} question", "{n} questions"))
        // a language without the sentence: English, singular and plural
        Words.use("de", emptyMap())
        assertEquals("1 question", Words.plural(1, "{n} question", "{n} questions"))
        assertEquals("2 questions", Words.plural(2, "{n} question", "{n} questions"))
    }

    @Test fun pluralCarriesOtherValues() {
        assertEquals("2 tasks in Kite shop", Words.plural(2, "{n} task in {p}", "{n} tasks in {p}", "p" to "Kite shop"))
    }

    @Test fun rightToLeftAndTheArrows() {
        Words.use("ar", mapOf("Settings → Language" to "الإعدادات → اللغة"))
        assertTrue(Words.rtl)
        assertEquals("الإعدادات ← اللغة", Words.t("Settings → Language"))
        assertEquals("← Back".replace('←', '→'), Words.t("← Back"))
        assertEquals("◂", Words.folded(false))
        assertEquals("▾", Words.folded(true))
        assertEquals("←", Words.arrow)
        Words.use("ja", emptyMap())
        assertFalse(Words.rtl)
        assertEquals("← Back", Words.t("← Back"))
        assertEquals("▸", Words.folded(false))
        for (l in listOf("ar", "he", "fa", "ur")) assertTrue(Words.Lang(l, l, l).rtl)
    }

    @Test fun thePhonesOwnLanguageAndTheChoice() {
        assertEquals("ja", Words.forLocale(Locale.JAPAN))
        assertEquals("zh-Hans", Words.forLocale(Locale.SIMPLIFIED_CHINESE))
        assertEquals("en-GB", Words.forLocale(Locale.TRADITIONAL_CHINESE))
        assertEquals("pt", Words.forLocale(Locale("pt", "BR")))
        assertEquals("en-GB", Words.forLocale(Locale.US))
        assertEquals("en-GB", Words.forLocale(Locale("sv", "SE")))
        assertEquals("ar", Words.forLocale(Locale("ar", "EG")))
        assertEquals("ja", Words.pick("", Locale.JAPAN))
        assertEquals("fr", Words.pick("fr", Locale.JAPAN))
        assertEquals("ko", Words.pick("pc", Locale.JAPAN, "ko"))
        assertEquals("ja", Words.pick("pc", Locale.JAPAN, null))
        assertEquals("ja", Words.pick("pc", Locale.JAPAN, "xx"))
        assertEquals("ja", Words.pick("nonsense", Locale.JAPAN))
        assertEquals(12, Words.LANGS.size)
    }

    @Test fun aTableFileIsReadWithItsFormsAndMeta() {
        val (table, forms) = Words.parse("""{"@meta": {"by": "model", "rtl": true}, "Open": "افتح", "Empty": "",
            "{n} files": {"one": "ملف واحد", "other": "{n} ملفات"}, "bad": 3}""")
        assertEquals(mapOf("Open" to "افتح"), table)
        assertEquals(setOf("{n} files"), forms.keys)
        assertTrue(Words.byModel("""{"@meta": {"by": "model"}}"""))
        assertFalse(Words.byModel("""{"@meta": {"by": "person"}}"""))
        assertEquals(true, Words.rtlOf("""{"@meta": {"rtl": true}}"""))
        assertEquals(emptyMap<String, String>(), Words.parse("not json").first)
    }

    /** The real Arabic and Japanese tables (the desktop's, shipped in the APK) give the phone's words. */
    @Test fun theDesktopTablesWork() {
        val dir = File("../../src/roundtable/ui/static/lang")
        for (code in listOf("ar", "ja")) {
            val (table, forms) = Words.parse(File(dir, "$code.json").readText())
            Words.use(code, table, forms)
            val close = Words.t("Close")
            assertTrue("$code: Close", close.isNotBlank() && close != "Close")
        }
    }
}
