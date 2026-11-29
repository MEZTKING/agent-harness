package com.meztking.roundtable.ui

import android.content.Context
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import com.github.takahirom.roborazzi.captureRoboImage
import com.meztking.roundtable.data.Comfort
import com.meztking.roundtable.data.HallState
import com.meztking.roundtable.data.Language
import com.meztking.roundtable.data.Mode
import com.meztking.roundtable.data.NeedView
import com.meztking.roundtable.data.SeatView
import com.meztking.roundtable.data.Words
import com.meztking.roundtable.net.Progress
import com.meztking.roundtable.ui.theme.RoundtableTheme
import com.meztking.roundtable.ui.theme.hallBackground
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import java.io.File
import java.time.Instant
import java.time.temporal.ChronoUnit
import java.util.Locale

/**
 * The phone in other languages: the APK carries the desktop's own tables (copied when it is built), the choice in
 * Settings → Language puts one in use, and the screens turn right to left for Arabic. With -Pscreenshots the Table
 * and Settings → Language are saved in Arabic and Japanese as language-*.png.
 */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w390dp-h844dp-xhdpi", application = android.app.Application::class)
class LanguageScreensTest {
    @get:Rule val rule = createComposeRule()
    private val ctx: Context get() = RuntimeEnvironment.getApplication()
    private fun ago(h: Long) = Instant.now().minus(h, ChronoUnit.HOURS).toString()

    @Before fun steady() {
        android.provider.Settings.Global.putFloat(ctx.contentResolver, android.provider.Settings.Global.ANIMATOR_DURATION_SCALE, 0f)
        clean()
    }

    @After fun clean() {
        ctx.getSharedPreferences(Comfort.FILE, Context.MODE_PRIVATE).edit().clear().commit()
        Comfort.reset()
        Words.reset()
    }

    /** The APK's assets/lang/ are the desktop's tables, byte for byte, every one of them. */
    @Test fun theApkCarriesTheDesktopsTables() {
        val desktop = File("../../src/roundtable/ui/static/lang").takeIf { it.isDirectory } ?: File("../src/roundtable/ui/static/lang")
        val files = desktop.listFiles { f -> f.name.endsWith(".json") }!!.map { it.name }.sorted()
        assertTrue("the twelve tables", files.size >= 12)
        assertEquals(files, ctx.assets.list("lang")!!.filter { it.endsWith(".json") }.sorted())
        for (name in files) assertArrayEquals(name, File(desktop, name).readBytes(), ctx.assets.open("lang/$name").use { it.readBytes() })
        assertEquals(Words.LANGS.map { it.code }, Language.available(ctx).map { it.code })
    }

    @Test fun theChoiceFollowsThePhoneAndCanBePicked() {
        assertEquals("ja", Language.apply(ctx, "", system = Locale.JAPAN))
        assertEquals("閉じる", Words.t("Close"))
        assertTrue(Language.byModel(ctx))
        assertEquals("ar", Language.apply(ctx, "ar", system = Locale.JAPAN))
        assertTrue(Words.rtl)
        assertEquals("en-GB", Language.apply(ctx, "", system = Locale.UK))
        assertEquals("Close", Words.t("Close"))
        assertEquals("ko", Language.apply(ctx, "pc", pc = "ko", system = Locale.UK))
        val comfort = Comfort.get(ctx)
        assertEquals("", comfort.language)
        comfort.pickLanguage("fr")
        Comfort.reset()
        assertEquals("fr", Comfort.get(ctx).language)
    }

    @Test fun theLanguagePanelListsEveryLanguageInItsOwnName() {
        val options = languageOptions(Language.available(ctx), "ja", null)
        assertEquals(listOf("", "pc") + Words.LANGS.map { it.code }, options.map { it.choice })
        assertEquals("日本語", options.first().hint)
        rule.setContent { RoundtableTheme { LanguagePanel("", options, false) {} } }
        rule.onNodeWithText("The phone's language · 日本語").assertExists()
    }

    @Test fun aPickRedrawsTheScreen() {
        rule.setContent { RoundtableTheme { androidx.compose.material3.Text(Words.t("Close")) } }
        rule.onNodeWithText("Close").assertExists()
        Language.apply(ctx, "ja", system = Locale.UK)
        rule.waitForIdle()
        rule.onNodeWithText("閉じる").assertExists()
    }

    // -- the pictures ------------------------------------------------------------------------------------------

    private val seats = listOf(
        SeatView("lantern-app", "running", "running · T5 of 9", "A made-up lantern app", lastActivity = ago(0), progress = Progress(5, 9), openTodos = 3),
        SeatView("quill-notes", "waiting", "1 high-priority to-do", "Notes with a quill", lastActivity = ago(3), openTodos = 4, high = 1, hasPlan = true),
        SeatView("stone-bridge", "idle", "idle · 2 days ago", lastActivity = ago(50), openTodos = 1),
        SeatView("ember-forge", "done", "done · 6 of 6", progress = Progress(6, 6), lastActivity = ago(20)),
    )
    private val needs = listOf(
        NeedView("run:x", "run", "quill-notes", "Plan waits for your seal", "plan ready: 7 tasks, about \$0.85", listOf("approve")),
        NeedView("todo:a", "todo", "quill-notes", "To do: Check the Windows build", "quill-notes · high priority · from the journal"),
    )

    private fun shot(name: String, lang: String, content: @Composable () -> Unit) {
        Language.apply(ctx, lang, system = Locale.UK)
        captureRoboImage("${System.getProperty("screenshots.dir") ?: "build/screenshots"}/language-$name-$lang.png") {
            RoundtableTheme {
                CompositionLocalProvider(LocalLayoutDirection provides if (Words.rtl) LayoutDirection.Rtl else LayoutDirection.Ltr) {
                    Box(Modifier.fillMaxSize().hallBackground()) { content() }
                }
            }
        }
    }

    @Composable
    private fun table() {
        TableScreen(Load(HallState(seats, needs)), Mode.HUB, "Hub on GitHub · example/hub", emptySet(), {}, {}, { _, _ -> }, {}, false, {},
            onNotes = {}, onSearch = {}, onNewIdea = {}, onGallery = {})
    }

    @Composable
    private fun settings() {
        Column(Modifier.padding(16.dp)) {
            LanguagePanel(Words.language, languageOptions(Language.available(ctx), "en-GB", null), Language.byModel(ctx)) {}
            NeedsList(needs, Mode.HUB, emptySet(), { _, _ -> }, {}, Modifier.padding(top = 16.dp))
        }
    }

    @Test fun tableArabic() = shot("table-390", "ar") { table() }
    @Test fun tableJapanese() = shot("table-390", "ja") { table() }
    @Test fun settingsArabic() = shot("settings-390", "ar") { settings() }
    @Test fun settingsJapanese() = shot("settings-390", "ja") { settings() }
}
