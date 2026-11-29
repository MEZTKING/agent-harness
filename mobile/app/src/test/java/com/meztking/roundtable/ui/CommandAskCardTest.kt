package com.meztking.roundtable.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.github.takahirom.roborazzi.captureRoboImage
import com.meztking.roundtable.data.Ask
import com.meztking.roundtable.data.AskOption
import com.meztking.roundtable.data.AskTask
import com.meztking.roundtable.ui.theme.RoundtableTheme
import com.meztking.roundtable.ui.theme.hallBackground
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** Draws a command card ("Ask me first"), short and folded. With -Pscreenshots they're saved as PNGs. */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w400dp-h860dp-xhdpi", application = android.app.Application::class)
class CommandAskCardTest {
    private fun card(command: String, folded: Boolean) = Ask(
        "command:1", "command", "lantern-app", header = "Your OK", question = "Build the Windows app: the Electron wrapper and the zip",
        why = "It downloads and installs electron, electron-builder from the internet.",
        options = listOf(AskOption("allow", "Allow", "Just this time."),
            AskOption("always", "Always allow", "Now, and the same step in this project without asking."),
            AskOption("deny", "Don't", "It carries on without it."),
            AskOption("everything", "Allow everything", "Most steps in this project run without asking.", confirm = "Turn it on?",
                tip = "Only the app on your PC can turn this on.")),
        other_hint = "Don't allow, and tell it what to do instead", stamp = "s",
        command = command, preview = command.lines().take(12).joinToString("\n"), folded = folded, lines = command.lines().size,
        task = AskTask("T20", "Build the Windows app: the Electron wrapper and the zip"), remember = "“npm install”",
        expires_at = "2026-11-27T10:30:00Z")

    private fun shot(name: String, ask: Ask, straight: Boolean = true) =
        captureRoboImage("${System.getProperty("screenshots.dir") ?: "build/screenshots"}/$name.png") {
            RoundtableTheme { Box(Modifier.fillMaxSize().hallBackground()) { AskCard(ask, {}, Modifier.padding(16.dp), straight = straight) } }
        }

    @Test fun shortCommand() = shot("command-card", card("npm install electron electron-builder && npm run make && zip -r out.zip out", folded = false))

    /** Through GitHub (the PC is off): "Allow everything" greyed with why, "Always allow" first (1.7.2). */
    @Test fun throughGitHub() = shot("command-card-github", card("npm install electron electron-builder && npm run make", folded = false), straight = false)

    @Test fun longCommandFolded() = shot("command-card-folded", card((1..40).joinToString("\n") { "echo step $it" }, folded = true))
}
