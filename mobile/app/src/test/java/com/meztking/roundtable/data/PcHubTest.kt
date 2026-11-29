package com.meztking.roundtable.data

import com.meztking.roundtable.net.ApiException
import com.meztking.roundtable.net.Message
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant

/** 1.7.0, the PC as the main hub: straight to the PC when it answers, through GitHub when it doesn't (made-up machines). */
class PcHubTest {
    private val now = Instant.parse("2026-11-29T12:00:00Z")

    /** A connection that records what it was asked, and the tap's id each call carried. */
    private class Machine(val name: String, var answers: Boolean = true, var slowMs: Long = 0, var refuse: Boolean = false,
                          override val seatId: String? = null) : Backend {
        val calls = mutableListOf<String>()
        val ops = mutableListOf<String?>()
        override val mode = Mode.PC
        override val identity = "me"
        private suspend fun gate() {
            if (slowMs > 0) delay(slowMs)
            if (!answers) throw ApiException("can't reach your PC", 0)
            if (refuse) throw ApiException("That can only be done on the PC itself.", 403)
        }
        override suspend fun reach() = gate()
        override suspend fun hall(): HallState {
            gate()
            return HallState(listOf(SeatView("lantern", "waiting", holder = if (name == "pc") "pc" else "", hubAgent = "harness",
                path = if (name == "pc") "C:/lab/lantern" else null)))
        }
        override suspend fun projects() = listOf("lantern")
        override suspend fun status(project: String) = StatusDoc()
        override suspend fun plan(seat: SeatView) = PlanView()
        override suspend fun inbox(project: String) = emptyList<Message>()
        override suspend fun letters() = emptyList<Message>()
        override suspend fun send(to: String, subject: String, body: String) {}
        override suspend fun reply(original: Message, body: String) {}
        override suspend fun markRead(messages: List<Message>) {}
        override suspend fun act(need: NeedView, action: String): String { gate(); calls += "act $action"; ops += currentOp(); return "$name did it" }
        override suspend fun asks(seat: SeatView) = emptyList<Ask>()
        override suspend fun answer(ask: Ask, reply: AskReply): String { gate(); calls += "answer ${ask.id}"; ops += currentOp(); return "$name answered" }
        override suspend fun command(project: String, action: String, fields: Map<String, Any?>): String {
            gate(); calls += "command $action"; ops += currentOp(); return "$name: done"
        }
        override suspend fun autopilot(): AutopilotState? = null
        override suspend fun setAutopilot(on: Boolean, until: String, cap: Double?) = ""
        override suspend fun live(seat: SeatView) = LiveView()
    }

    private fun both(): Triple<MultiBackend, Machine, Machine> {
        val pc = Machine("pc", seatId = "desk-pc")
        val hub = Machine("hub")
        return Triple(MultiBackend(mapOf(Source.PC to pc, Source.HUB to hub), "me", now = { now }), pc, hub)
    }

    @Test fun aTapGoesStraightToThePcWhenItAnswers() = runBlocking {
        val (m, pc, hub) = both()
        m.hall()
        assertEquals("pc: done", m.command("lantern", "revise", mapOf("text" to "warmer")))
        assertEquals(listOf("command revise"), pc.calls)
        assertTrue(hub.calls.isEmpty())
        assertEquals(Way.PC, m.way())
        assertEquals("Connected to your PC", m.linkLine()?.text)
    }

    @Test fun aPcThatDoesNotAnswerWithinTwoSecondsSendsTheTapThroughGitHubWithTheSameId() = runBlocking {
        val (m, pc, hub) = both()
        m.hall()
        pc.slowMs = 10_000  // switched off mid-way: the connection just hangs
        val t0 = System.currentTimeMillis()
        val need = NeedView("pc:run:lantern", "run", "lantern", "A task failed", actions = listOf("retry"), task = "T2", source = "pc")
        // answered lately, so no "are you there?": make it stale first
        val stale = MultiBackend(mapOf(Source.PC to pc, Source.HUB to hub), "me", now = { now.plusSeconds(120) })
        val said = stale.act(need, "retry")
        val took = System.currentTimeMillis() - t0
        assertTrue("fell back in $took ms", took in 1_900..4_000)
        assertEquals("Sent: your PC picks it up when it's on.", said)
        assertEquals(listOf("command retry"), hub.calls)
        assertTrue(pc.calls.isEmpty())
        assertNotNull(hub.ops.single())
        assertEquals(Way.HUB, stale.way())
        assertEquals("Through GitHub (your PC is off)", stale.linkLine()?.text)
        Unit
    }

    @Test fun aPcThatCantBeReachedPartWayFallsBackAndOneThatSaysNoIsShown() = runBlocking {
        val (m, pc, hub) = both()
        m.hall()
        pc.answers = false
        assertEquals("Sent: your PC picks it up when it's on.", m.command("lantern", "retry", mapOf("task" to "T1")))
        assertEquals(listOf("command retry"), hub.calls)
        // the PC answers but refuses: that's shown, never sent round through GitHub
        pc.answers = true
        m.hall()  // it's back
        pc.refuse = true
        val e = runCatching { m.command("lantern", "retry", mapOf("task" to "T1")) }.exceptionOrNull()
        assertEquals("That can only be done on the PC itself.", e?.message)
        assertEquals(1, hub.calls.size)
    }

    @Test fun oneTapCarriesOneIdWhicheverWayItGoes() = runBlocking {
        val op = PcHub.newOp()
        assertEquals(22, op.length)
        assertTrue(Regex("^[A-Za-z0-9_-]{8,64}$").matches(op))
        assertFalse(op == PcHub.newOp())
        val (m, pc, _) = both()
        m.hall()
        kotlinx.coroutines.withContext(OpTag(op)) { m.command("lantern", "revise", emptyMap()) }
        assertEquals(op, pc.ops.single())  // kept, not replaced by a new one
        assertEquals(mapOf("x" to 1, "op" to op), OpTag(op).into(mapOf("x" to 1)))
    }

    @Test fun theStatusLine() {
        assertNull(PcHub.line(Way.HUB, pcPaired = false))  // Hub mode only: nothing to explain
        val pc = PcHub.line(Way.PC, true)!!
        assertTrue(pc.good && pc.tip.contains("straight to your PC"))
        val hub = PcHub.line(Way.HUB, true)!!
        assertEquals("Through GitHub (your PC is off)", hub.text)
        assertTrue(!hub.good && hub.tip.contains("Nothing is lost"))
        assertEquals(Way.PC, PcHub.way(setOf(Source.PC, Source.HUB), null))  // not checked yet: try the PC first
        assertEquals(Way.HUB, PcHub.way(setOf(Source.PC, Source.HUB), false))
        assertEquals(Way.NONE, PcHub.way(setOf(Source.PC), false))
    }

    @Test fun aPcThatAnsweredLatelyIsNotAskedAgain() {
        assertFalse(PcHub.needsCheck(ConnHealth(true, now.minusSeconds(10).toString()), now))
        assertTrue(PcHub.needsCheck(ConnHealth(true, now.minusSeconds(60).toString()), now))
        assertTrue(PcHub.needsCheck(ConnHealth(false, now.toString()), now))
        assertTrue(PcHub.needsCheck(ConnHealth(), now))
    }

    @Test fun answeringStopsWaitingAfterTwoSeconds() = runBlocking {
        val t0 = System.currentTimeMillis()
        assertFalse(PcHub.answersWithin(300) { delay(5_000) })
        assertTrue(System.currentTimeMillis() - t0 < 1_500)
        assertTrue(PcHub.answersWithin(300) { })
        assertFalse(PcHub.answersWithin(300) { throw java.io.IOException("off") })
    }
}
