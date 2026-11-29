package com.meztking.roundtable.net

import com.meztking.roundtable.data.GitHubRepo
import com.meztking.roundtable.data.GitHubRepos
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.IOException
import java.util.concurrent.TimeUnit

/** The owner's repositories through GitHub's API with the phone's own GitHub key (1.7.4); only api.github.com. */
class GitHubRepoList(private val token: String, private val base: String = "https://api.github.com") {
    suspend fun repos(): List<GitHubRepo> = withContext(Dispatchers.IO) {
        val r = Request.Builder().url(base + GitHubRepos.URL)
            .header("Authorization", "Bearer $token").header("Accept", "application/vnd.github+json")
            .header("X-GitHub-Api-Version", "2022-11-28").build()
        try {
            client.newCall(r).execute().use {
                val text = it.body?.string().orEmpty()
                if (it.code == 401) throw ApiException("GitHub didn't accept the phone's GitHub key. Add a new one in Settings → Connections.", 401)
                if (!it.isSuccessful) throw ApiException("GitHub said no (error ${it.code}). Try again in a few minutes.", it.code)
                GitHubRepos.parse(text)
            }
        } catch (e: ApiException) {
            throw e
        } catch (e: IOException) {
            throw ApiException(GitHubHub.networkText(e), 0)
        }
    }

    companion object {
        private val client: OkHttpClient by lazy {
            OkHttpClient.Builder().connectTimeout(15, TimeUnit.SECONDS).readTimeout(20, TimeUnit.SECONDS).build()
        }
    }
}
