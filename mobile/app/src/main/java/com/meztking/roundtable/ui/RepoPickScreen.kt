package com.meztking.roundtable.ui

import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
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
import com.meztking.roundtable.data.GitHubRepo
import com.meztking.roundtable.data.GitHubRepos
import com.meztking.roundtable.net.GitHubRepoList
import com.meztking.roundtable.ui.theme.Hall
import com.meztking.roundtable.data.Words

/**
 * "Work on something I already have → From GitHub" (1.7.4): the owner's repositories, read with the phone's own
 * GitHub key; a tap picks one, and the PC fetches it once the owner says what to do with it.
 */
@Composable
fun RepoPickScreen(onBack: () -> Unit, onPicked: (GitHubRepo) -> Unit) {
    val app = LocalContext.current.applicationContext as RoundtableApp
    val token = app.store.githubToken
    var repos by remember { mutableStateOf<List<GitHubRepo>?>(null) }
    var problem by remember { mutableStateOf(GitHubRepos.blocked(app.store.link != null, token != null)) }
    LaunchedEffect(token) {
        if (token != null && problem == null) {
            runCatching { GitHubRepoList(token.trim()).repos() }.onSuccess { repos = it }.onFailure { problem = it.message }
        }
    }
    RepoPickContent(repos, problem, onBack, onPicked)
}

@Composable
fun RepoPickContent(repos: List<GitHubRepo>?, problem: String?, onBack: () -> Unit, onPicked: (GitHubRepo) -> Unit) {
    var text by remember { mutableStateOf("") }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        TextButton(onBack) { Text(Words.t("← Back"), color = Hall.muted) }
        Text(Words.t("Your GitHub repositories"), style = MaterialTheme.typography.titleLarge, color = Hall.goldBright)
        Text(Words.t("Tap one: your PC fetches it and works on a branch of its own. Nothing goes to GitHub until you say so."),
            color = Hall.muted, style = MaterialTheme.typography.bodySmall)
        when {
            problem != null -> Text(problem, color = Hall.warn)
            repos == null -> Text(Words.t("Looking at your GitHub…"), color = Hall.muted)
            else -> {
                OutlinedTextField(text, { text = it }, Modifier.fillMaxWidth(), singleLine = true,
                    placeholder = { Text(Words.t("Search your repositories")) })
                val shown = GitHubRepos.search(repos, text)
                if (shown.isEmpty()) Text(if (repos.isEmpty()) Words.t("No repositories yet, or your key can't see them.") else Words.t("None like that."), color = Hall.muted)
                for (r in shown) Column(
                    Modifier.fillMaxWidth().border(1.dp, Hall.muted.copy(alpha = 0.4f), RoundedCornerShape(10.dp))
                        .clickable { onPicked(r) }.padding(12.dp),
                ) {
                    Text(r.name, color = Hall.text, style = MaterialTheme.typography.titleMedium)
                    Text(GitHubRepos.line(r), color = Hall.muted, style = MaterialTheme.typography.bodySmall)
                    if (r.description.isNotBlank()) Text(r.description, color = Hall.text, style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}
