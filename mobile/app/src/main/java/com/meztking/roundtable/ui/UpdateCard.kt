package com.meztking.roundtable.ui

import com.meztking.roundtable.Brand

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.PlainTooltip
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TooltipBox
import androidx.compose.material3.TooltipDefaults
import androidx.compose.material3.rememberTooltipState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalInspectionMode
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import com.meztking.roundtable.update.AppUpdater
import com.meztking.roundtable.update.UpdateUi
import com.meztking.roundtable.update.UpdateWorker
import com.meztking.roundtable.update.notesPreview
import com.meztking.roundtable.ui.theme.Hall
import com.meztking.roundtable.ui.theme.Panel
import com.meztking.roundtable.data.Words

/** The updater, unless the screen is drawn in a preview or a screenshot test. */
@Composable
private fun rememberUpdater(): AppUpdater? {
    val ctx = LocalContext.current
    if (LocalInspectionMode.current) return null
    return remember { runCatching { AppUpdater.get(ctx) }.getOrNull() }
}

/** Settings → About: the version, whether it's up to date, and Download and install when a newer one is out. */
@Composable
fun UpdateAbout() {
    val ctx = LocalContext.current
    val updater = rememberUpdater() ?: return
    val s by updater.state.collectAsState()
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { updater.onResumed() }
    val new = s.available
    Text(
        when {
            new != null -> "${Brand.NAME} ${s.current} · ${new.version} is out"
            s.latest != null -> "${Brand.NAME} ${s.current} · up to date"
            else -> "${Brand.NAME} ${s.current}"
        },
        style = MaterialTheme.typography.bodyLarge, color = if (new != null) Hall.goldBright else Hall.text,
    )
    if (new != null) {
        val notes = notesPreview(new.notes)
        if (notes.isNotBlank()) Text(Words.t("What's new: {notes}", "notes" to notes), style = MaterialTheme.typography.bodySmall, color = Hall.muted)
        Spacer(Modifier.height(8.dp))
        UpdateActions(updater, s)
    } else {
        Text(if (s.checking) Words.t("Checking…") else if (s.checkedAt > 0) Words.t("Checked {v}.", "v" to (checkedAgo(s.checkedAt))) else Words.t("Not checked yet."),
            style = MaterialTheme.typography.bodySmall, color = Hall.muted)
        s.error?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = Hall.bad) }
    }
    Spacer(Modifier.height(6.dp))
    Row(verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(Words.t("Check for updates"), style = MaterialTheme.typography.bodyMedium)
            Text(Words.t("When the app opens (at most every 4 hours) and once a day. It only asks GitHub."),
                style = MaterialTheme.typography.bodySmall, color = Hall.muted)
        }
        Switch(s.enabled, { on ->
            updater.enabled = on
            if (on) UpdateWorker.schedule(ctx) else UpdateWorker.cancel(ctx)
        })
    }
    if (new == null) TextButton(onClick = updater::checkNow, enabled = !s.checking) { Text(Words.t("Check now")) }
}

/** On the Table: a new version is out. Update works right here; the cross hides it until the next version. */
@Composable
fun UpdateBanner(modifier: Modifier = Modifier) {
    val updater = rememberUpdater() ?: return
    val s by updater.state.collectAsState()
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { updater.onResumed() }
    val new = s.available ?: return
    if (!s.showBanner && s.phase == UpdateUi.Phase.IDLE && s.error == null) return
    Panel(modifier.fillMaxWidth(), highlight = true) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(Words.t("{app} {version} is out", "app" to Brand.NAME, "version" to new.version), style = MaterialTheme.typography.titleSmall, color = Hall.goldBright)
                val notes = notesPreview(new.notes, lines = 1, maxChars = 90)
                if (notes.isNotBlank()) Text(notes, style = MaterialTheme.typography.bodySmall, color = Hall.muted, maxLines = 1,
                    overflow = TextOverflow.Ellipsis)
            }
            if (s.phase == UpdateUi.Phase.IDLE) {
                TooltipBox(TooltipDefaults.rememberPlainTooltipPositionProvider(),
                    tooltip = { PlainTooltip { Text(Words.t("Hide this until the next version. You can still update in Settings.")) } },
                    state = rememberTooltipState()) {
                    IconButton(onClick = updater::dismissBanner) { Icon(Icons.Filled.Close, "Hide until the next version", tint = Hall.muted) }
                }
            }
        }
        Spacer(Modifier.height(6.dp))
        UpdateActions(updater, s, short = true)
    }
}

/** The button, the progress, Android's question and any error: the same in Settings and on the Table. */
@Composable
private fun UpdateActions(updater: AppUpdater, s: UpdateUi, short: Boolean = false) {
    val new = s.available ?: return
    val size = if (new.size > 0) AppUpdater.mb(new.size) else null
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        when (s.phase) {
            UpdateUi.Phase.DOWNLOADING -> {
                val total = if (s.total > 0) s.total else new.size
                if (total > 0) LinearProgressIndicator({ (s.done.toFloat() / total).coerceIn(0f, 1f) }, Modifier.fillMaxWidth(), color = Hall.gold)
                else LinearProgressIndicator(Modifier.fillMaxWidth(), color = Hall.gold)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(if (total > 0) Words.t("Downloading… {v} of {v2}", "v" to (AppUpdater.mb(s.done)), "v2" to (AppUpdater.mb(total))) else Words.t("Downloading… {v}", "v" to (AppUpdater.mb(s.done))),
                        Modifier.weight(1f), style = MaterialTheme.typography.bodySmall, color = Hall.muted)
                    TextButton(onClick = updater::cancelDownload) { Text(Words.t("Stop")) }
                }
            }
            UpdateUi.Phase.INSTALLING ->
                Text(Words.t("Handing it to Android… tap Update (or Install) when it asks."), style = MaterialTheme.typography.bodySmall, color = Hall.muted)
            UpdateUi.Phase.NEED_PERMISSION -> {
                Text(Words.t("Android needs your OK once: turn on “Allow from this source” for {app}, then come back here.", "app" to Brand.NAME),
                    style = MaterialTheme.typography.bodySmall)
                Button(onClick = updater::openPermission, colors = ButtonDefaults.buttonColors(containerColor = Hall.gold, contentColor = Hall.onAccent)) {
                    Text(Words.t("Open the setting"))
                }
            }
            else -> {
                Button(onClick = { updater.downloadAndInstall() }, colors = ButtonDefaults.buttonColors(containerColor = Hall.gold, contentColor = Hall.onAccent)) {
                    Text(if (short) Words.t("Update") else size?.let { Words.t("Download and install ({size})", "size" to it) } ?: Words.t("Download and install"))
                }
                if (!s.explained && !short) {
                    Text(Words.t("Android will ask once to allow installs from {app}: say yes, and updates install from here.", "app" to Brand.NAME),
                        style = MaterialTheme.typography.bodySmall, color = Hall.muted)
                }
            }
        }
        s.error?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = Hall.bad) }
    }
    if (s.phase == UpdateUi.Phase.ASK_DATA) {
        AlertDialog(
            onDismissRequest = updater::cancelAsk,
            title = { Text(Words.t("Use mobile data?")) },
            text = { Text(Words.t("You're not on Wi-Fi. The update is {size}. Download it now over mobile data?", "size" to (size ?: Words.t("a few MB")))) },
            confirmButton = { TextButton(onClick = { updater.downloadAndInstall(overMobileData = true) }) { Text(Words.t("Download")) } },
            dismissButton = { TextButton(onClick = updater::cancelAsk) { Text(Words.t("Wait for Wi-Fi")) } },
            containerColor = Hall.panelHi,
        )
    }
}

private fun checkedAgo(at: Long): String {
    val mins = ((System.currentTimeMillis() - at) / 60000).coerceAtLeast(0)
    return when {
        mins < 1 -> "just now"
        mins < 60 -> "$mins min ago"
        mins < 48 * 60 -> "${mins / 60} h ago"
        else -> "${mins / 1440} days ago"
    }
}
