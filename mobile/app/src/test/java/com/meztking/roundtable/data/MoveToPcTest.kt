package com.meztking.roundtable.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** "Move to my PC" on the phone (1.7.6). Made-up projects. */
class MoveToPcTest {
    @Test fun shownOnlyForAProjectElsewhereWithAPcConnected() {
        assertTrue(MoveToPc.shown("harness--shop", onConnectedMachine = false, pcConnected = true))
        assertFalse(MoveToPc.shown("harness--shop", onConnectedMachine = true, pcConnected = true))
        assertFalse(MoveToPc.shown("harness--shop", onConnectedMachine = false, pcConnected = false))
        assertFalse(MoveToPc.shown("", onConnectedMachine = false, pcConnected = true))
    }

    @Test fun theCardAndTheReplyAreRead() {
        val c = MoveToPc.card("""{"can_move": true, "words": "Brings it here.", "here": false}""")!!
        assertTrue(c.canMove)
        assertEquals("Brings it here.", c.words)
        assertNull(MoveToPc.card("not json"))
        assertTrue(MoveToPc.reply("""{"job": {"id": "ab12"}, "folder": "shop"}""").startsWith("Moving it"))
        assertEquals("It's on this PC already.", MoveToPc.reply("""{"error": "It's on this PC already."}"""))
        assertEquals("/api/move?name=harness--shop", MoveToPc.cardUrl("harness--shop"))
        assertEquals("""{"name":"harness--shop"}""", MoveToPc.body("harness--shop"))
    }
}
