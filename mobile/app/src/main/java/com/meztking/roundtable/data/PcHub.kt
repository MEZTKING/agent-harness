package com.meztking.roundtable.data

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.security.SecureRandom
import java.time.Duration
import java.time.Instant
import kotlin.coroutines.AbstractCoroutineContextElement
import kotlin.coroutines.CoroutineContext

/**
 * The id one tap carries everywhere (the PC's `pchub.py`): the `X-Roundtable-Op` header straight to the PC, an `op`
 * field in a hub command. The PC keeps the ids it has done, so the same tap arriving twice – straight and through
 * GitHub – is done once.
 */
class OpTag(val op: String) : AbstractCoroutineContextElement(OpTag) {
    /** Puts the op in a hub command's fields (the hub copy). */
    fun into(fields: Map<String, Any?>): Map<String, Any?> = if (fields.containsKey(FIELD)) fields else fields + (FIELD to op)

    companion object Key : CoroutineContext.Key<OpTag> {
        const val HEADER = "X-Roundtable-Op"
        const val FIELD = "op"
    }
}

/** The op of the tap being done now, if any. */
suspend fun currentOp(): String? = currentCoroutineContext()[OpTag]?.op

/** Which way the phone is talking to the harness just now. */
enum class Way { PC, HUB, PHONE, NONE }

/** The one small line at the top of the Table, and its tooltip. */
data class LinkLine(val text: String, val tip: String, val good: Boolean)

/**
 * The PC as the main hub (owner, 28 Nov 2026: "Yes, PC main"). When the PC answers, every tap goes straight to it;
 * when it doesn't answer within [ANSWER_MS], the phone goes through GitHub as before, with the same id, and the PC
 * picks it up when it's back. Nothing is lost and nothing is done twice.
 */
object PcHub {
    /** How long the phone waits for the PC to say it's there before going through GitHub. */
    const val ANSWER_MS = 2000L
    /** A PC that answered this recently isn't asked again before a tap. */
    val FRESH: Duration = Duration.ofSeconds(30)

    private val random = SecureRandom()
    private const val LETTERS = "abcdefghijkmnpqrstuvwxyz23456789"

    /** A new tap's id: 22 letters, as the PC expects (8 to 64 of A-Z, a-z, 0-9, - and _). */
    fun newOp(): String = "t" + (1..21).map { LETTERS[random.nextInt(LETTERS.length)] }.joinToString("")

    /** Whether to ask the PC "are you there?" before a tap: only when it hasn't answered in the last [FRESH]. */
    fun needsCheck(health: ConnHealth, now: Instant = Instant.now()): Boolean {
        if (health.ok != true) return true
        val t = parseInstant(health.lastOk) ?: return true
        return Duration.between(t, now) > FRESH
    }

    /**
     * Where a tap goes: the PC when it's configured and answers (or answered lately), else the hub, else the phone's
     * own harness. [pcOk] is the PC's last state (null: not checked yet).
     */
    fun way(configured: Set<Source>, pcOk: Boolean?, phoneOk: Boolean? = null): Way = when {
        Source.PC in configured && pcOk != false -> Way.PC
        Source.HUB in configured -> Way.HUB
        Source.PHONE in configured && phoneOk != false -> Way.PHONE
        else -> Way.NONE
    }

    /** The line for [way]; null when there's no PC paired (Hub mode as before: nothing to explain). */
    fun line(way: Way, pcPaired: Boolean): LinkLine? {
        if (!pcPaired) return null
        return when (way) {
            Way.PC -> LinkLine(Words.t("Connected to your PC"),
                Words.t("Every tap goes straight to your PC and is done at once. GitHub keeps a copy in the background."), true)
            Way.HUB -> LinkLine(Words.t("Through GitHub (your PC is off)"),
                Words.t("Your taps wait on GitHub and your PC does them when it's on again. Nothing is lost."), false)
            Way.PHONE -> LinkLine(Words.t("On this phone (your PC is off)"),
                Words.t("This phone's own harness answers until your PC is on again."), false)
            Way.NONE -> LinkLine(Words.t("Not connected"),
                Words.t("Neither your PC nor GitHub answers. Check the Wi-Fi or mobile data, then pull down to refresh."), false)
        }
    }

    /** A call that may run on past the wait (the PC finishes it); its answer is dropped. */
    private val stray = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    /**
     * Runs [check] for at most [ms]: true when it finished in time without an error. The call itself goes on in the
     * background if it's slow (a blocking network call can't be stopped half-way), but the tap doesn't wait for it.
     */
    suspend fun answersWithin(ms: Long = ANSWER_MS, check: suspend () -> Unit): Boolean {
        val d = stray.async(currentCoroutineContext()[OpTag] ?: kotlin.coroutines.EmptyCoroutineContext) {
            runCatching { check() }.isSuccess
        }
        return withTimeoutOrNull(ms) { d.await() } ?: false
    }

    /** Whether an error means the PC couldn't be reached (go through GitHub), not that it said no (show it). */
    fun unreachable(e: Throwable): Boolean = when (e) {
        is com.meztking.roundtable.net.ApiException -> e.status == 0
        is java.io.IOException -> true
        else -> false
    }

    /** Does [block] with a fresh op in the coroutine context (kept when one is already there). */
    suspend fun <T> tap(block: suspend () -> T): T =
        if (currentCoroutineContext()[OpTag] != null) block() else withContext(OpTag(newOp())) { block() }
}
