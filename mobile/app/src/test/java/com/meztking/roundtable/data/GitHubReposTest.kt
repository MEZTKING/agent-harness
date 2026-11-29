package com.meztking.roundtable.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone's "Work on something I already have → From GitHub" list (1.7.4). Made-up repositories. */
class GitHubReposTest {
    private val json = """[
      {"full_name": "maker-test/bakery-site", "name": "bakery-site", "private": true, "pushed_at": "2026-11-20T10:00:00Z",
       "language": "JavaScript", "description": "Opening hours and a menu"},
      {"full_name": "maker-test/pixel-quest", "name": "pixel-quest", "private": false, "pushed_at": "2026-11-28T10:00:00Z",
       "language": "GDScript", "description": null},
      {"full_name": "../evil", "name": "evil"},
      {"name": "no-owner"}
    ]"""

    @Test fun theListIsReadNewestFirstAndOddNamesAreLeftOut() {
        val repos = GitHubRepos.parse(json)
        assertEquals(listOf("maker-test/pixel-quest", "maker-test/bakery-site"), repos.map { it.fullName })
        assertTrue(repos[1].private)
        assertEquals("", repos[0].description)
        assertEquals("Private · JavaScript · changed 2026-11-20", GitHubRepos.line(repos[1]))
        assertEquals("Public · GDScript · changed 2026-11-28", GitHubRepos.line(repos[0]))
        assertTrue(GitHubRepos.parse("not json").isEmpty())
    }

    @Test fun searchKeepsWhatHasEveryWord() {
        val repos = GitHubRepos.parse(json)
        assertEquals(listOf("bakery-site"), GitHubRepos.search(repos, "menu").map { it.name })
        assertEquals(listOf("pixel-quest"), GitHubRepos.search(repos, "GDScript pixel").map { it.name })
        assertEquals(2, GitHubRepos.search(repos, "  ").size)
        assertTrue(GitHubRepos.search(repos, "nothing-like-it").isEmpty())
    }

    @Test fun thePcHasToBeOnAndTheKeySaved() {
        assertEquals("Your PC needs to be on to fetch it.", GitHubRepos.blocked(pcLinked = false, hasKey = true))
        assertEquals(GitHubRepos.NO_KEY, GitHubRepos.blocked(pcLinked = true, hasKey = false))
        assertNull(GitHubRepos.blocked(pcLinked = true, hasKey = true))
        assertFalse(GitHubRepos.valid("a/../b"))
    }

    @Test fun theWizardSendsTheRepositoryForThePcToFetch() {
        val idea = Ask(id = "idea", kind = "wizard", question = "What do you want done?")
        val f = WizardFlow.of(listOf(idea)).copy(existing = "maker-test/bakery-site")
        val body = f.body("fix the menu").toString()
        assertTrue(body, "\"existing\":{\"repo\":\"maker-test/bakery-site\"}" in body)
        assertTrue(body, "\"other\":\"fix the menu\"" in body)
        assertFalse(WizardFlow.of(listOf(idea)).body("x").toString().contains("existing"))
        assertEquals("/api/asks?wizard=1&existing=1", WizardFlow.URL_EXISTING)
    }
}
