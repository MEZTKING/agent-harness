package com.meztking.roundtable.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.github.takahirom.roborazzi.captureRoboImage
import com.meztking.roundtable.data.HallState
import com.meztking.roundtable.data.Mode
import com.meztking.roundtable.data.PcHub
import com.meztking.roundtable.data.SeatView
import com.meztking.roundtable.data.Way
import com.meztking.roundtable.ui.theme.RoundtableTheme
import com.meztking.roundtable.ui.theme.hallBackground
import org.junit.Assert.assertNotNull
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

/** 1.7.0: the one line at the top of the Table that says which way the phone talks to the harness (made-up data). */
@RunWith(RobolectricTestRunner::class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = [34], qualifiers = "w400dp-h860dp-xhdpi", application = android.app.Application::class)
class PcHubScreensTest {
    @org.junit.Before fun steadyCandles() {
        android.provider.Settings.Global.putFloat(org.robolectric.RuntimeEnvironment.getApplication().contentResolver,
            android.provider.Settings.Global.ANIMATOR_DURATION_SCALE, 0f)
    }

    private fun shot(name: String, content: @Composable () -> Unit) {
        captureRoboImage("${System.getProperty("screenshots.dir") ?: "build/screenshots"}/$name.png") {
            RoundtableTheme { Box(Modifier.fillMaxSize().hallBackground()) { content() } }
        }
    }

    private val seats = listOf(
        SeatView("lantern-app", "running", "running · T3 of 7", "A made-up lantern app", holder = "pc"),
        SeatView("tide-clock", "waiting", "waiting · plan ready", "A tide clock", holder = "pc"),
    )

    @Test fun connectedToYourPc() = shot("v170-table-connected-to-pc") {
        TableScreen(Load(HallState(seats)), Mode.PC, "Your PC · Hub", emptySet(), {}, {}, { _, _ -> }, {}, false, {},
            link = PcHub.line(Way.PC, true))
    }

    @Test fun throughGitHub() = shot("v170-table-through-github") {
        TableScreen(Load(HallState(seats)), Mode.HUB, "Hub · your PC is off", emptySet(), {}, {}, { _, _ -> }, {}, false, {},
            link = PcHub.line(Way.HUB, true))
    }

    @Test fun bothLines() = shot("v170-status-lines") {
        Column(Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            for (w in listOf(Way.PC, Way.HUB, Way.PHONE, Way.NONE)) {
                val line = PcHub.line(w, true)
                assertNotNull(line)
                LinkStatus(line!!)
            }
        }
    }
}
