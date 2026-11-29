package com.meztking.roundtable.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** A command waiting for "Ask me first", in the shape asks.py writes (made-up project). */
class CommandAskTest {
    private val json = """
        {"project": "lantern-app", "asks": [
          {"id": "command:20261127T100000-abc123", "kind": "command", "header": "Your OK",
           "question": "Add the timer", "detail": "", "why": "It sends your code to GitHub or another server.",
           "options": [
             {"id": "allow", "label": "Allow", "description": "Just this time."},
             {"id": "always", "label": "Always allow", "description": "Now, and the same step in this project without asking."},
             {"id": "deny", "label": "Don't", "description": "It carries on without it."},
             {"id": "everything", "label": "Allow everything", "description": "Most steps in this project run without asking.",
              "tip": "Only the app on your PC can turn this on.", "confirm": "Turn it on?"}],
           "recommended": null, "multi": false, "allow_other": true, "other_hint": "Don't allow, and tell it what to do instead",
           "stamp": "c0ffee1234", "answer": null, "source": {"command": "20261127T100000-abc123"},
           "command": "line 1\nline 2\nline 3", "preview": "line 1", "folded": true, "lines": 3, "size": 20,
           "reasons": ["it sends your code to GitHub or another server"], "task": {"id": "T3", "title": "Add the timer"},
           "remember": "“git push”", "asked_at": "2026-11-27T10:00:00Z", "expires_at": "2026-11-27T10:30:00Z",
           "project": "lantern-app", "path": "/home/x/lantern-app"}
        ]}
    """.trimIndent()

    @Test fun parsesACommandCard() {
        val a = Asks.parse(json).single()
        assertEquals("command", a.kind)
        assertEquals(listOf("allow", "always", "deny", "everything"), a.options.map { it.id })
        assertEquals("It sends your code to GitHub or another server.", a.why)
        assertEquals(AskTask("T3", "Add the timer"), a.task)
        assertTrue(a.folded)
        assertEquals("line 1", a.commandShown(all = false))
        assertEquals("line 1\nline 2\nline 3", a.commandShown(all = true))
        assertEquals("If nobody answers in time, it doesn't run.", a.commandFoot)
        assertEquals("", Asks.hint(a))  // short first: no extra line on the face (1.7.2)
        assertEquals(null, AskReply(listOf("allow")).needsConfirm(a))
    }

    @Test fun answersGoTheUsualWay() {
        val a = Asks.parse(json).single()
        val f = Asks.commandFields(a, AskReply(listOf("deny"), "use the test server"))
        assertEquals("command:20261127T100000-abc123", f["id"])
        assertEquals(listOf("deny"), f["chosen"])
        assertEquals("use the test server", f["other"])
        assertTrue(Asks.requestBody(a, AskReply(listOf("always"))).contains("\"always\""))
    }

    @Test fun throughGitHubAllowEverythingIsGreyedAndAlwaysAllowLeads() {
        val a = Asks.parse(json).single()
        val hub = Asks.forWay(a, straight = false)
        assertEquals("always", hub.recommended)
        assertEquals("always", hub.options.first().id)
        val all = hub.options.single { it.id == "everything" }
        assertTrue(all.disabled)
        assertEquals("Only your PC can turn this on", all.description)
        assertTrue(all.tip.contains("only be turned on in the app on your PC"))
        assertEquals(null, all.confirm)
        assertEquals(a, Asks.forWay(a, straight = true))  // straight to the PC: as it is, with its Are you sure?
    }

    @Test fun overTheDirectLinkTheSecondTapIsSent() {
        val a = Asks.parse(json).single()
        assertTrue(Asks.requestBody(a, AskReply(listOf("everything"), confirmed = true)).contains("\"second_confirm\":true"))
        assertFalse(Asks.requestBody(a, AskReply(listOf("everything"))).contains("second_confirm"))
        assertFalse(Asks.commandFields(a, AskReply(listOf("everything"), confirmed = true)).containsKey("second_confirm"))
    }

    @Test fun aCommandCardPastItsTimeIsAPlainLine() {
        val a = Asks.parse(json).single()
        val later = java.time.Instant.parse("2026-11-27T11:00:00Z")
        val shown = Asks.withdrawStale(listOf(a, Ask("money", "money")), later)
        assertEquals("gate_notice", shown[0].kind)
        assertEquals(Asks.STOPPED, shown[0].detail)
        assertTrue(shown[0].options.isEmpty())
        assertFalse(shown[0].allow_other)
        assertEquals("money", shown[1].kind)
        assertEquals("command", Asks.withdrawStale(listOf(a), java.time.Instant.parse("2026-11-27T10:10:00Z")).single().kind)
    }

    @Test fun oldCardsHaveNoCommand() {
        val a = Ask("money", "money")
        assertFalse(a.folded)
        assertEquals("", a.commandShown(true))
        assertEquals("", a.commandFoot)
    }
}
