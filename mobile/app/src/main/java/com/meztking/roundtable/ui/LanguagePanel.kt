package com.meztking.roundtable.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import com.meztking.roundtable.data.Words
import com.meztking.roundtable.ui.theme.Hall
import com.meztking.roundtable.ui.theme.Label
import com.meztking.roundtable.ui.theme.Panel

/** One choice in the language list: what is stored ("" the phone's, "pc" the PC's, or a code) and its words. */
data class LanguageOption(val choice: String, val words: String, val hint: String = "")

/** The choices, in the order shown: the phone's own language (the usual), the PC's, then every language with a
 *  table, each in its own name with the English name beside it. */
fun languageOptions(langs: List<Words.Lang>, phone: String, pc: String?): List<LanguageOption> {
    fun own(code: String) = langs.firstOrNull { it.code == code }?.ownName ?: Words.LANGS.firstOrNull { it.code == code }?.ownName ?: code
    return buildList {
        add(LanguageOption("", Words.t("The phone's language"), own(phone)))
        add(LanguageOption("pc", Words.t("The same as your PC"), pc?.let { own(it) } ?: Words.t("When your PC says which, through the shared settings")))
        langs.forEach { add(LanguageOption(it.code, it.ownName, if (it.ownName != it.name) it.name else "")) }
    }
}

/**
 * Settings → Language: the phone follows its own language unless the owner picks one. A pick shows straight away
 * (the screens redraw); a language made by a model says so in one line.
 */
@Composable
fun LanguagePanel(choice: String, options: List<LanguageOption>, byModel: Boolean, onPick: (String) -> Unit) {
    var open by rememberSaveable { mutableStateOf(false) }
    val now = options.firstOrNull { it.choice == choice } ?: options.first()
    Panel(Modifier.fillMaxWidth()) {
        Text(Words.t("Language").uppercase(), style = Label)
        Spacer(Modifier.height(8.dp))
        Text(listOf(now.words, now.hint).filter { it.isNotBlank() }.joinToString(" · "), color = Hall.text,
            style = MaterialTheme.typography.bodyMedium)
        if (byModel) Text(Words.t("Translated by a model; some words may be off. Tell me and I'll fix them."),
            color = Hall.muted, style = MaterialTheme.typography.bodySmall)
        Spacer(Modifier.height(6.dp))
        OutlinedButton(onClick = { open = true }) { Text(Words.t("Change")) }
    }
    if (open) AlertDialog(
        onDismissRequest = { open = false },
        title = { Text(Words.t("Language")) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                options.forEach { o ->
                    Row(Modifier.fillMaxWidth().clickable(role = Role.RadioButton) { onPick(o.choice); open = false }.padding(vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        RadioButton(selected = o.choice == choice, onClick = { onPick(o.choice); open = false })
                        Column {
                            Text(Words.t(o.words), color = Hall.text)
                            if (o.hint.isNotBlank()) Text(Words.t(o.hint), color = Hall.muted, style = MaterialTheme.typography.bodySmall)
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton({ open = false }) { Text(Words.t("Close")) } },
    )
}
