package com.meztking.roundtable.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.meztking.roundtable.data.AssetDetail
import com.meztking.roundtable.data.AssetSettings
import com.meztking.roundtable.data.Assets
import com.meztking.roundtable.data.AssetsView
import com.meztking.roundtable.data.Words
import com.meztking.roundtable.net.Api
import com.meztking.roundtable.ui.theme.Hall
import com.meztking.roundtable.ui.theme.Label
import com.meztking.roundtable.ui.theme.Panel
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch

/**
 * A project's ready-made assets (GET /api/assets), read only: one line first (how many, credits, or what the release
 * check found), then each asset with where it came from; what waits for a tap is answered on its card in the chat.
 * Licences and folders behind More. Nothing shows for a project without any, or a PC too old to say.
 */
@Composable
fun AssetsCard(api: Api, path: String) {
    var v by remember(path) { mutableStateOf<AssetsView?>(null) }
    LaunchedEffect(path) { v = runCatching { Assets.parse(api.feature("GET", Assets.url(path))) }.getOrNull() }
    v?.let { AssetsCardView(it) { offer -> Assets.parsePreview(api.feature("GET", Assets.previewUrl(path, offer))) } }
}

@Composable
fun AssetsCardView(v: AssetsView, preview: (suspend (String) -> com.meztking.roundtable.data.AssetPreview?)? = null) {
    if (v.empty) return
    var more by remember { mutableStateOf(false) }
    val bad = v.check?.ok == false
    Panel(Modifier.fillMaxWidth()) {
        Text(Words.t("READY-MADE ASSETS"), style = Label, color = Hall.muted)
        Text(v.headline, color = Hall.text, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.bodyMedium)
        Text(v.line, color = if (bad) Hall.bad else Hall.muted, style = MaterialTheme.typography.bodySmall)
        if (bad) v.check?.problems?.firstOrNull()?.let { Text(it.text, Modifier.padding(top = 4.dp), color = Hall.bad, style = MaterialTheme.typography.bodySmall) }
        for (o in v.offers) Row(Modifier.fillMaxWidth().padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalAlignment = Alignment.CenterVertically) {
            AssetThumb(AssetLook(o.title, o.thumb, o.initials, o.details, o.seeOn), 44.dp, preview?.let { p -> { p(o.id) } })
            Column(Modifier.weight(1f)) {
                Text(o.title, color = Hall.text, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text(if (o.state == "waiting_pc") Words.t("Waiting for your PC to add it") else Words.t("Waiting for you: its card is in the chat"),
                    color = Hall.gold, style = MaterialTheme.typography.bodySmall)
            }
        }
        for (a in v.assets) Row(Modifier.fillMaxWidth().padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
          AssetThumb(AssetLook(a.name, a.thumb, a.initials, listOf(com.meztking.roundtable.data.AssetDetail("Licence", a.licence),
              com.meztking.roundtable.data.AssetDetail("From", a.from)).filter { it.text.isNotBlank() }), 44.dp)
          Column(Modifier.weight(1f)) {
            Text(a.name, color = Hall.text, style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(a.line, color = Hall.muted, style = MaterialTheme.typography.bodySmall)
            if (more) {
                if (a.licence.isNotBlank()) Text(a.licence, color = Hall.muted, style = MaterialTheme.typography.bodySmall)
                Text(Words.t("{n} files, {mb} MB, in {where}", "n" to a.files, "mb" to a.mb, "where" to a.folder), color = Hall.muted,
                    style = MaterialTheme.typography.bodySmall)
            }
          }
        }
        if (v.assets.isNotEmpty()) TextButton({ more = !more }) { Text(if (more) Words.t("Less") else Words.t("More")) }
    }
}

/**
 * Settings → Assets (GET and POST /api/assets/settings): look before each plan, add free CC0 assets without asking
 * (off), and each source on or off behind More. Keys for Sketchfab and Freesound are added on the PC (Settings → Assets).
 */
@Composable
fun AssetSettingsPanel(api: Api?) {
    if (api == null) return
    val scope = rememberCoroutineScope()
    var v by remember { mutableStateOf<AssetSettings?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var more by remember { mutableStateOf(false) }
    LaunchedEffect(api) { v = runCatching { Assets.parseSettings(api.feature("GET", Assets.SETTINGS)) }.getOrNull() }
    val view = v ?: return
    fun save(body: String) {
        scope.launch {
            try {
                v = Assets.parseSettings(api.feature("POST", Assets.SETTINGS, body)); said = Words.t("Saved.")
            } catch (e: CancellationException) { throw e } catch (e: Exception) { said = friendly(e) }
        }
    }
    Panel(Modifier.fillMaxWidth()) {
        Text(Words.t("READY-MADE ASSETS"), style = Label)
        Spacer(Modifier.height(6.dp))
        Text(view.headline, color = Hall.text, style = MaterialTheme.typography.bodyMedium)
        Flag(Words.t("Look for ready-made assets before each plan"), view.settings.suggest) { save(Assets.flagBody("suggest", it)) }
        Flag(Words.t("Add free CC0 assets without asking"), view.settings.add_cc0_without_asking) { save(Assets.flagBody("add_cc0_without_asking", it)) }
        TextButton({ more = !more }) { Text(if (more) Words.t("Less") else Words.t("More")) }
        if (more) Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            for (s in view.sources) Flag(s.name, s.on, enabled = s.terms_checked.isNotBlank(),
                sub = when {
                    s.terms_checked.isBlank() -> Words.t("Off until its terms are read")
                    s.needs_key -> Words.t("Needs your account: add its key on your PC, in Settings → Assets")
                    else -> s.how
                }) { save(Assets.sourceBody(s.id, it)) }
            Flag(Words.t("Big files may go in Git LFS (private repositories only)"), view.settings.lfs) { save(Assets.flagBody("lfs", it)) }
        }
        said?.let { Text(it, color = Hall.muted, style = MaterialTheme.typography.bodySmall) }
    }
}

@Composable
private fun Flag(words: String, on: Boolean, enabled: Boolean = true, sub: String = "", onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(words, color = Hall.text, style = MaterialTheme.typography.bodyMedium)
            if (sub.isNotBlank()) Text(sub, color = Hall.muted, style = MaterialTheme.typography.bodySmall)
        }
        Switch(on, onChange, enabled = enabled)
    }
}
