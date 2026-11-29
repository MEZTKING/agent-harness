package com.meztking.roundtable.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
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
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.meztking.roundtable.data.Ask
import com.meztking.roundtable.data.Asks
import com.meztking.roundtable.data.AskReply
import com.meztking.roundtable.data.TimerHold
import com.meztking.roundtable.ui.theme.Hall
import com.meztking.roundtable.ui.theme.Parchment
import com.meztking.roundtable.ui.theme.ParchmentButtons
import com.meztking.roundtable.ui.theme.Serif
import com.meztking.roundtable.data.Words

/**
 * A question to answer by tapping (Roundtable Hold's asks.py): the header chip, the question, one big
 * button per answer (the recommended one first and marked), ticks and Done when several fit, and
 * "Other…" for a typed answer. One tap answers; an answer that spends beyond the estimate shows an
 * "Are you sure?" card first. [sent] replaces the buttons once answered (what Roundtable said).
 */
/** Whether a tap on a project's cards goes straight to the machine that has it ([com.meztking.roundtable.data.Backend.straight]). */
val LocalAskStraight = androidx.compose.runtime.staticCompositionLocalOf<(String) -> Boolean> { { true } }

@Composable
fun AskCard(askIn: Ask, onAnswer: (AskReply) -> Unit, modifier: Modifier = Modifier, busy: Boolean = false, sent: String? = null,
            hint: String = Asks.hint(askIn), showProject: Boolean = true,
            /** False when the tap goes through GitHub: "Allow everything" is greyed there (Asks.forWay). */
            straight: Boolean = LocalAskStraight.current(askIn.project),
            /** Called while the owner types an answer to a card with a timer: the caller sends a hold, throttled (TimerHold). */
            onTyping: (() -> Unit)? = null,
            /** The look's pictures for its options (label to data address), two a row; tap one to see it bigger. */
            pictures: List<Pair<String, String>> = emptyList()) {
    val ask = Asks.forWay(askIn, straight)
    var picked by rememberSaveable(ask.id, ask.stamp) { mutableStateOf(ask.answer?.chosen.orEmpty()) }
    var other by rememberSaveable(ask.id, ask.stamp) { mutableStateOf(ask.answer?.other.orEmpty()) }
    var otherOpen by rememberSaveable(ask.id, ask.stamp) { mutableStateOf(ask.options.isEmpty() || other.isNotBlank()) }
    var confirming by rememberSaveable(ask.id, ask.stamp) { mutableStateOf<String?>(null) }
    val send = { r: AskReply -> if (r.needsConfirm(ask) != null) confirming = r.chosen.joinToString(",") else onAnswer(r) }

    Parchment(modifier.fillMaxWidth(), seal = if (ask.kind == "money" || ask.kind == "failed") Hall.ember else Hall.amber) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Chip(ask.header.uppercase(), Hall.gold)
            if (showProject && ask.project.isNotBlank()) {
                Spacer(Modifier.width(8.dp))
                Text(ask.project, style = MaterialTheme.typography.bodySmall, color = Hall.inkSoft)
            }
        }
        Spacer(Modifier.height(4.dp))
        val confirm = confirming?.let { ids -> ask.options.firstOrNull { it.id in ids.split(",") && it.confirm != null } }
        if (confirm != null) {
            Text(Words.t("Are you sure?"), fontFamily = Serif, fontWeight = FontWeight.SemiBold, fontSize = 17.sp, color = Hall.ink)
            Text(confirm.confirm.orEmpty(), style = MaterialTheme.typography.bodySmall, color = Hall.inkSoft)
            Spacer(Modifier.height(8.dp))
            OptionButton(Words.t("Yes, go ahead"), confirm.label, recommended = true, enabled = !busy) {
                onAnswer(AskReply(confirming!!.split(","), other, confirmed = true)); confirming = null
            }
            OptionButton(Words.t("No, go back"), "Nothing is changed.", enabled = !busy) { confirming = null }
            return@Parchment
        }
        val asset = ask.asset
        if (asset != null) Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
            AssetThumb(AssetLook(asset.title.ifBlank { ask.question }, asset.thumb, asset.initials, asset.details, asset.seeOn))
            Text(ask.question, Modifier.weight(1f), fontFamily = Serif, fontWeight = FontWeight.Bold, fontSize = 21.sp, lineHeight = 26.sp, color = Hall.ink)
        } else Text(ask.question, fontFamily = Serif, fontWeight = FontWeight.Bold, fontSize = 21.sp, lineHeight = 26.sp, color = Hall.ink)
        if (ask.detail.isNotBlank()) Text(ask.detail, style = MaterialTheme.typography.bodySmall, color = Hall.inkSoft)
        if (ask.kind == "command" || ask.kind == "gate_notice") CommandMore(ask)
        Asks.timerLine(ask).takeIf { it.isNotBlank() && sent == null }?.let {
            Text(it, style = MaterialTheme.typography.bodySmall, color = Hall.inkSoft)
        }
        if (sent == null) Countdown(ask)
        if (pictures.isNotEmpty()) LookPictureGrid(pictures)
        if (sent == null && hint.isNotBlank()) Text(hint, style = MaterialTheme.typography.bodySmall, color = Hall.inkSoft, fontStyle = FontStyle.Italic)
        Spacer(Modifier.height(8.dp))
        if (sent != null) {
            Text(sent, color = Hall.ink, style = MaterialTheme.typography.bodyMedium)
            return@Parchment
        }
        ask.options.forEach { o ->
            val on = o.id in picked
            if (o.disabled) { GreyedOption(Words.t(o.label), o.description, o.tip); return@forEach }
            OptionButton(Words.t(o.label), o.description, recommended = o.id == ask.recommended, selected = on, enabled = !busy,
                tick = if (ask.multi) on else null) {
                if (ask.multi) picked = if (on) picked - o.id else picked + o.id
                else send(AskReply(listOf(o.id), other))
            }
        }
        if (ask.allow_other && ask.options.isNotEmpty() && !otherOpen) {
            OptionButton(Words.t("Other…"), ask.other_hint, enabled = !busy) { otherOpen = true }
        }
        if (ask.allow_other && otherOpen) {
            OutlinedTextField(other, { other = it; if (TimerHold.holdable(ask)) onTyping?.invoke() }, Modifier.fillMaxWidth().heightIn(min = 56.dp), placeholder = { Text(ask.other_hint) },
                colors = OutlinedTextFieldDefaults.colors(focusedTextColor = Hall.ink, unfocusedTextColor = Hall.ink, focusedBorderColor = Hall.ink,
                    unfocusedBorderColor = Hall.inkSoft, cursorColor = Hall.ink, focusedPlaceholderColor = Hall.inkSoft,
                    unfocusedPlaceholderColor = Hall.inkSoft))
        }
        Spacer(Modifier.height(6.dp))
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (ask.multi) Button({ send(AskReply(picked, other)) }, enabled = !busy && (picked.isNotEmpty() || other.isNotBlank()),
                colors = ParchmentButtons.main()) { Text(Words.t("Done")) }
            else if (otherOpen && ask.allow_other) Button({ send(AskReply(emptyList(), other)) }, enabled = !busy && other.isNotBlank(),
                colors = ParchmentButtons.main()) { Text(Words.t("Send")) }
            if (otherOpen && ask.options.isNotEmpty()) TextButton({ otherOpen = false; other = "" }) { Text(Words.t("Cancel"), color = Hall.inkSoft) }
        }
    }
}

/**
 * A command card's details, folded behind one "More" (1.7.2, the owner: "just tell me the bare bones of what needs to
 * be done … make the code that's needed expandable"): why it asks, the exact command, the task, the time limit.
 */
@Composable
private fun CommandMore(ask: Ask) {
    val task = ask.task
    if (ask.why.isBlank() && ask.command.isBlank() && task?.id.isNullOrBlank()) return
    var open by rememberSaveable(ask.id, "more") { mutableStateOf(false) }
    TextButton({ open = !open }) { Text(if (open) Words.t("Less") else Words.t("More"), color = Hall.ink, fontWeight = FontWeight.SemiBold) }
    if (!open) return
    if (ask.why.isNotBlank()) Text(Words.t("Why it asks: {why}", "why" to ask.why), style = MaterialTheme.typography.bodySmall, color = Hall.inkSoft)
    if (ask.command.isNotBlank()) CommandBlock(ask)
    if (task != null && task.id.isNotBlank()) Text(Words.t("Task {id}: {title}", "id" to task.id, "title" to task.title), style = MaterialTheme.typography.bodySmall, color = Hall.inkSoft)
    if (ask.kind == "command" && ask.remember.isNotBlank()) Text(Words.t("Always allow keeps: {remember}", "remember" to ask.remember), style = MaterialTheme.typography.bodySmall, color = Hall.inkSoft)
}

/** An answer that can't work from here: greyed, with why on a tap (the phone's tooltip). */
@Composable
private fun GreyedOption(label: String, description: String, tip: String) {
    var why by rememberSaveable(label, "why") { mutableStateOf(false) }
    val shape = RoundedCornerShape(14.dp)
    Column(Modifier.fillMaxWidth().padding(vertical = 4.dp).background(Hall.line.copy(alpha = 0.18f), shape)
        .border(1.dp, Hall.line.copy(alpha = 0.5f), shape)
        .clickable(enabled = tip.isNotBlank(), role = Role.Button, onClickLabel = Words.t("Why")) { why = !why }
        .heightIn(min = 56.dp).padding(horizontal = 14.dp, vertical = 10.dp)) {
        Text(label, fontWeight = FontWeight.Bold, fontSize = 16.sp, color = Hall.inkSoft.copy(alpha = 0.7f))
        if (description.isNotBlank()) Text(description, style = MaterialTheme.typography.bodySmall, color = Hall.inkSoft)
        if (why && tip.isNotBlank()) Text(tip, style = MaterialTheme.typography.bodySmall, color = Hall.ink, fontStyle = FontStyle.Italic)
    }
}

/** The command a builder wants to run, in full, or folded with Show all when it's long ("Ask me first"). */
@Composable
private fun CommandBlock(ask: Ask) {
    var all by rememberSaveable(ask.id) { mutableStateOf(false) }
    Spacer(Modifier.height(6.dp))
    Text(ask.commandShown(all), Modifier.fillMaxWidth().background(Hall.line.copy(alpha = 0.25f), RoundedCornerShape(10.dp))
        .border(1.dp, Hall.line, RoundedCornerShape(10.dp)).padding(10.dp),
        fontFamily = com.meztking.roundtable.ui.theme.Mono, fontSize = 13.sp, lineHeight = 17.sp, color = Hall.ink)
    if (ask.folded) TextButton({ all = !all }) { Text(if (all) Words.t("Show less") else Words.t("Show all ({lines} lines)", "lines" to ask.lines), color = Hall.ink) }
    if (ask.commandFoot.isNotBlank()) Text(ask.commandFoot, style = MaterialTheme.typography.bodySmall, color = Hall.inkSoft)
}

/** One big answer: its label (marked when recommended) and a line saying what it does. */
@Composable
private fun OptionButton(label: String, description: String, recommended: Boolean = false, selected: Boolean = false,
                         enabled: Boolean = true, tick: Boolean? = null, onClick: () -> Unit) {
    // the recommended answer is always first and filled in amber; the others are plain oak buttons
    val shape = RoundedCornerShape(14.dp)
    val fg = if (recommended) Hall.onAccent else Hall.ink
    Row(
        Modifier.fillMaxWidth().padding(vertical = 4.dp)
            .background(if (recommended) Hall.gold else Hall.parchment, shape)
            .border(if (selected) 2.dp else 1.dp, if (selected) Hall.ink else if (recommended) Hall.gold else Hall.line, shape)
            .clickable(enabled = enabled, role = if (tick != null) Role.Checkbox else Role.Button, onClick = onClick)
            .heightIn(min = 56.dp).padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (tick != null) {
            Checkbox(tick, null, colors = CheckboxDefaults.colors(checkedColor = fg, uncheckedColor = fg, checkmarkColor = if (recommended) Hall.gold else Hall.parchment))
            Spacer(Modifier.width(6.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(label, fontWeight = FontWeight.Bold, fontSize = 16.sp, color = fg)
            if (description.isNotBlank()) Text(description, style = MaterialTheme.typography.bodySmall, color = if (recommended) fg else Hall.inkSoft)
        }
        if (recommended) {
            Spacer(Modifier.width(8.dp))
            Text(Words.t("Recommended").uppercase(), Modifier.border(1.dp, fg, RoundedCornerShape(50)).padding(horizontal = 8.dp, vertical = 1.dp),
                color = fg, fontSize = 10.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.8.sp)
        }
    }
}

/** The time left on a card with a timer, ticking each second while it shows; nothing for a card without one. */
@Composable
private fun Countdown(ask: Ask) {
    if (TimerHold.countdown(ask).isEmpty()) return
    var now by androidx.compose.runtime.remember { mutableStateOf(System.currentTimeMillis()) }
    androidx.compose.runtime.LaunchedEffect(ask.id, ask.expires_at) {
        while (true) { kotlinx.coroutines.delay(1_000); now = System.currentTimeMillis() }
    }
    val words = TimerHold.countdown(ask, now)
    if (words.isNotBlank()) Text(words, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.bodySmall, color = Hall.ink)
}
