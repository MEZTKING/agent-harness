package com.meztking.roundtable.data

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

/** One of the owner's GitHub repositories, as the list shows it (1.7.4). */
data class GitHubRepo(
    val fullName: String,
    val name: String,
    val private: Boolean,
    val pushedAt: String = "",
    val language: String = "",
    val description: String = "",
)

/**
 * "+ New idea → Work on something I already have → From GitHub" on the phone: the owner's repositories, read with the
 * phone's own GitHub key (Hub mode), newest first, with a search. The fetch itself happens on the PC (the wizard's
 * answers carry `existing: {repo}`; asks.py fetch_existing), so the PC has to be on.
 */
object GitHubRepos {
    const val PC_OFF = "Your PC needs to be on to fetch it."
    const val NO_KEY = "Add your GitHub key in Settings → Connections first: the phone lists your repositories with it."
    const val URL = "/user/repos?per_page=100&sort=pushed&affiliation=owner,collaborator,organization_member"
    private val NAME = Regex("^[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}$")

    fun valid(full: String): Boolean = NAME.matches(full) && ".." !in full

    private fun JsonObject.s(k: String) = (this[k] as? kotlinx.serialization.json.JsonPrimitive)?.contentOrNull.orEmpty()

    /** GitHub's /user/repos answer, newest push first; anything not shaped like owner/name is left out. */
    fun parse(json: String): List<GitHubRepo> {
        val arr = runCatching { Json.parseToJsonElement(json) as? JsonArray }.getOrNull() ?: return emptyList()
        return arr.mapNotNull { e ->
            val o = e as? JsonObject ?: return@mapNotNull null
            val full = o.s("full_name")
            if (!valid(full)) return@mapNotNull null
            GitHubRepo(full, o.s("name").ifBlank { full.substringAfter('/') },
                (o["private"] as? kotlinx.serialization.json.JsonPrimitive)?.booleanOrNull ?: false,
                o.s("pushed_at"), o.s("language"), o.s("description").take(300))
        }.sortedByDescending { it.pushedAt }
    }

    /** The repositories whose name, description or language has every word typed. */
    fun search(repos: List<GitHubRepo>, text: String): List<GitHubRepo> {
        val words = text.lowercase().split(Regex("\\W+")).filter { it.isNotBlank() }
        if (words.isEmpty()) return repos
        return repos.filter { r -> val hay = "${r.fullName} ${r.description} ${r.language}".lowercase(); words.all { it in hay } }
    }

    /** The line under a repository: "Private · Kotlin · changed 2026-11-28". */
    fun line(r: GitHubRepo): String = listOfNotNull(if (r.private) "Private" else "Public", r.language.ifBlank { null },
        r.pushedAt.take(10).ifBlank { null }?.let { "changed $it" }).joinToString(" · ")

    /** Why it can't be fetched now, or null: the fetch needs the PC (not This phone, not the hub alone). */
    fun blocked(pcLinked: Boolean, hasKey: Boolean): String? = when {
        !hasKey -> NO_KEY
        !pcLinked -> PC_OFF
        else -> null
    }
}
