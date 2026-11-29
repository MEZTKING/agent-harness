package com.meztking.roundtable.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.meztking.roundtable.RoundtableApp
import com.meztking.roundtable.data.Ask
import com.meztking.roundtable.data.AskReply
import com.meztking.roundtable.data.GitHubRepos
import com.meztking.roundtable.data.WizardFlow
import com.meztking.roundtable.net.Api
import kotlinx.coroutines.launch
import com.meztking.roundtable.ui.theme.Hall
import com.meztking.roundtable.data.Words

/**
 * A new project, card by card as on the PC (asks.py wizard_asks): what to make, "Make it like this" (links or names,
 * one per line), the set of models and the look, then the idea itself in the message box with photos and files.
 * Nothing is built until the plan is approved. An older PC without the cards gets the idea box alone.
 */
@Composable
fun WizardScreen(onBack: () -> Unit, onStarted: (String) -> Unit) {
    val app = LocalContext.current.applicationContext as RoundtableApp
    val api = remember { composerApi(app) }
    val sender = remember(api) { api?.let { composerSender(it) } }
    var flow by remember { mutableStateOf<WizardFlow?>(null) }
    var tried by remember { mutableStateOf(false) }
    var notice by remember { mutableStateOf<String?>(null) }
    var picking by remember { mutableStateOf(false) }
    var mine by remember { mutableStateOf<Pair<WizardFlow, Api>?>(null) }  // one of the owner's GitHub projects (1.7.4)
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    if (picking) {
        RepoPickScreen(onBack = { picking = false }, onPicked = { r ->
            val link = app.store.link
            if (link == null) { notice = GitHubRepos.PC_OFF; picking = false; return@RepoPickScreen }
            scope.launch {
                val pc = Api(link)
                runCatching { WizardFlow.of(pc.wizardAsks(existing = true)).copy(existing = r.fullName) }
                    .onSuccess { mine = it to pc; notice = null }.onFailure { notice = GitHubRepos.PC_OFF }
                picking = false
            }
        })
        return
    }
    mine?.let { (mf, pc) ->
        val pcSender = remember(pc) { composerSender(pc) }
        WizardContent(mf, notice, onBack = { if (mf.at > 0) mine = mf.back() to pc else mine = null },
            onAnswer = { a, r -> mine = mf.answer(a.id, r) to pc }) {
            Composer(key = "new-idea", onSend = { d, read -> pcSender.startWizard(d, mf, read) }, onSent = onStarted,
                onProblem = { notice = it }, placeholder = Words.t("What should change? A fix, something new, something faster…"),
                sendLabel = "Make the plan")
        }
        return
    }
    LaunchedEffect(api) {
        flow = api?.let { a -> runCatching { WizardFlow.of(a.wizardAsks()) }.getOrNull()?.takeIf { it.asks.isNotEmpty() } }
            ?.let { ordered(it) }
        tried = true
    }
    val f = flow
    if (!tried) { Loading(Words.t("Getting the questions…")); return }
    if (f == null || sender == null) { NewIdeaScreen(onBack, onStarted); return }
    WizardContent(f, notice, onBack = { if (f.at > 0) flow = f.back() else onBack() }, onAnswer = { a, r -> flow = f.answer(a.id, r) },
        onExisting = { picking = true }) {
        Composer(
            key = "new-idea",
            onSend = { d, read -> sender.startWizard(d, f, read) },
            onSent = onStarted,
            onProblem = { notice = it },
            placeholder = Words.t("What should be built? Who is it for, what must it do? Add a sketch or a photo if you like."),
            sendLabel = "Make the plan",
        )
    }
}

/** The idea last: the box with its photos ends the cards. */
private fun ordered(f: WizardFlow) = f.copy(asks = f.asks.filter { !f.isIdea(it) } + f.asks.filter { f.isIdea(it) })

@Composable
fun WizardContent(f: WizardFlow, notice: String?, onBack: () -> Unit, onAnswer: (Ask, AskReply) -> Unit,
                  onExisting: (() -> Unit)? = null, box: @Composable () -> Unit) {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        TextButton(onBack) { Text(Words.t("← Back"), color = Hall.muted) }
        Text(Words.t("New project"), style = MaterialTheme.typography.titleLarge, color = Hall.goldBright)
        Text(Words.t("Step {step}. Nothing is built until you approve the plan; making the plan costs a little, usually a few cents.", "step" to f.step),
            color = Hall.muted, style = MaterialTheme.typography.bodySmall)
        if (f.existing != null) Text(Words.t("Yours: {existing}", "existing" to f.existing), color = Hall.text, style = MaterialTheme.typography.bodyMedium)
        else if (onExisting != null && f.at == 0) TextButton(onExisting) {
            Text(Words.t("Work on something I already have → From GitHub"), color = Hall.gold)
        }
        val said = f.asks.take(f.at).mapNotNull { a -> f.said(a.id).takeIf { it.isNotBlank() }?.let { "${a.header}: $it" } }
        if (said.isNotEmpty()) Text(said.joinToString(" · "), color = Hall.text, style = MaterialTheme.typography.bodySmall)
        val a = f.current
        when {
            a == null -> {}
            f.isIdea(a) -> {
                Text(a.question, style = MaterialTheme.typography.titleMedium, color = Hall.text)
                if (a.detail.isNotBlank()) Text(a.detail, color = Hall.muted, style = MaterialTheme.typography.bodySmall)
                box()
            }
            else -> AskCard(a.copy(options = a.options.filter { o -> o.id !in disabled(a) }), { r -> onAnswer(a, r) },
                showProject = false, pictures = com.meztking.roundtable.data.Looks.forCard(a, emptyMap()),
                hint = if (a.id == WizardFlow.LIKE) "Paste links or names, one per line. It makes something similar, never a copy." else "")
        }
        if (notice != null) Text(notice, color = Hall.bad)
    }
}

/** Kinds marked "Coming" on the PC can't be picked yet: they stay off the card. */
private fun disabled(a: Ask): Set<String> = a.options.filter { it.disabled }.map { it.id }.toSet()
