package com.meztking.roundtable.data

import com.meztking.roundtable.net.ApiJson
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * A question for the owner to answer by tapping: the same shape as Roundtable Hold's asks.py, on the
 * desktop, the phone and through the hub. The recommended option comes first; "Other…" opens a text box.
 */
@Serializable
data class AskOption(
    val id: String,
    val label: String,
    val description: String = "",
    /** Set when choosing it spends beyond the estimate or can't be undone: ask "Are you sure?" first. */
    val confirm: String? = null,
    val picture: String? = null,
    /** A kind marked "Coming" on the PC: shown greyed there, left off here. */
    val disabled: Boolean = false,
    val group: String = "",
    /** Why it is greyed or what it does, in a sentence (shown under it on a tap). */
    val tip: String = "",
)

/** What happened when a question's time ran out (asktimer.py): it took the recommended answer, did nothing, or paused. */
@Serializable
data class AskTimedOut(val at: String = "", val did: String = "nothing", val label: String = "")

/** The task a waiting command comes from ("Ask me first"). */
@Serializable
data class AskTask(val id: String = "", val title: String = "")

@Serializable
data class AskAnswer(val chosen: List<String> = emptyList(), val other: String = "")

/** The ready-made asset an idea would use: its thumbnail (a data: address the PC made), letters and facts. */
@Serializable
data class AskAsset(val offer: String = "", val title: String = "", val thumb: String = "", val initials: String = "",
                    val details: List<AssetDetail> = emptyList(), @kotlinx.serialization.SerialName("see_on") val seeOn: String = "",
                    val price: String = "", val licence: String = "")

@Serializable
data class Ask(
    val id: String,
    val kind: String = "",
    val project: String = "",
    val path: String? = null,
    /** At most 12 characters, shown as a chip. */
    val header: String = "",
    val question: String = "",
    val detail: String = "",
    val options: List<AskOption> = emptyList(),
    val recommended: String? = null,
    val multi: Boolean = false,
    val allow_other: Boolean = true,
    val other_hint: String = "Type your own answer",
    val stamp: String = "",
    val answer: AskAnswer? = null,
    val required: Boolean = false,
    /** Built on the phone from the plan's markdown (the hub has no asks file): answered with the plan's own commands. */
    val local: Boolean = false,
    // a command waiting for "Ask me first" (kind "command", harness/gate.py): the whole command, its first
    // lines when it's long (folded: "Show all"), why it asks, the task, what "Always allow" keeps, when it gives up
    val command: String = "",
    val preview: String = "",
    val folded: Boolean = false,
    val lines: Int = 1,
    val reasons: List<String> = emptyList(),
    /** Why it asks, as one sentence: behind More on the card (1.7.2). */
    val why: String = "",
    val task: AskTask? = null,
    val remember: String = "",
    val expires_at: String = "",
    // a timer on the question (asktimer.py): what happens when it runs out, and whether the clock is stopped
    val on_expire: String = "",
    val held: Boolean = false,
    val timed_out: AskTimedOut? = null,
    /** An idea that is a ready-made asset (1.6): its thumbnail and facts, from the PC (asks.py _with_asset). */
    val asset: AskAsset? = null,
) {
    /** What the card shows of the command: all of it, or the first lines of a long one until Show all. */
    fun commandShown(all: Boolean): String = if (folded && !all) preview.ifBlank { command.take(1200) } else command

    /** The line under the command (the question already names the task). */
    val commandFoot: String get() = if (expires_at.isNotBlank()) "If nobody answers in time, it doesn't run." else ""
}

@Serializable
private data class AskList(val asks: List<Ask> = emptyList())

/** What the owner tapped (and typed) on a card. */
data class AskReply(val chosen: List<String>, val other: String = "", val confirmed: Boolean = false) {
    /** The option that needs an "Are you sure?" first, unless already confirmed. */
    fun needsConfirm(ask: Ask): AskOption? =
        if (confirmed) null else ask.options.firstOrNull { it.id in chosen && it.confirm != null }

    val empty: Boolean get() = chosen.isEmpty() && other.isBlank()
}

object Asks {
    /** `{"asks": [...]}` from /api/asks or plans/<project>.asks.json; nothing usable gives an empty list. */
    fun parse(json: String?): List<Ask> =
        if (json.isNullOrBlank()) emptyList()
        else runCatching { ApiJson.decodeFromString(AskList.serializer(), json).asks }.getOrDefault(emptyList())

    /**
     * Cards from the plan's own markdown, for a hub that has no asks file (a plan published by an older
     * Roundtable Hold): the choices not made yet, the questions not answered (with their ready answers, if
     * any) and the ideas still open. They are always tappable, whatever the plan's state: the answers are the
     * plan's own commands (see [planCommands]) and wait for Update plan.
     */
    fun fromPlan(doc: PlanDoc, project: String): List<Ask> {
        val out = mutableListOf<Ask>()
        doc.decisions.filter { d -> d.id != null && d.options.none { it.chosen } && d.options.count { it.id != null } >= 2 }.forEach { d ->
            val opts = d.options.filter { it.id != null }.sortedBy { !it.recommended }
                .map { AskOption(it.id!!, Markdown.plain(it.label), Markdown.plain(listOf(it.detail, it.cost).filter(String::isNotBlank).joinToString(" · "))) }
            out += Ask("choose:${d.id}", "decision", project, header = "Choice", question = Markdown.plain(d.question),
                detail = if (d.why.isNotBlank()) "Recommended because: ${Markdown.plain(d.why)}" else "", options = opts,
                recommended = d.options.firstOrNull { it.recommended }?.id, other_hint = "Something else? Say what you want", local = true)
        }
        doc.questions.filter { it.id != null && it.answer.isBlank() }.forEach { q ->
            val opts = q.options.filter { it.id != null }.sortedBy { !it.recommended }.map { AskOption(it.id!!, Markdown.plain(it.label)) }
            out += Ask("answer:${q.id}", "question", project, header = "Question", question = Markdown.plain(q.text), options = opts,
                recommended = q.options.firstOrNull { it.recommended }?.id, multi = q.multi && opts.size > 1,
                other_hint = if (opts.isEmpty()) "Type your answer" else "Type your own answer", local = true)
        }
        doc.ideas.filter { it.id != null && it.state == "open" }.forEach { i ->
            out += Ask("idea:${i.id}", "idea", project, header = "Idea", question = "Add this? ${Markdown.plain(i.text)}", detail = Markdown.plain(i.why),
                options = listOf(AskOption("yes", "Yes, add it", "The planner adds it to the plan."),
                    AskOption("no", "No thanks", "It won't be suggested again.")), recommended = "yes",
                other_hint = "Yes, but… (say what to change)", local = true)
        }
        return out
    }

    /**
     * The hub commands that answer a card built from the plan ([Ask.local]): exactly the plan actions
     * remote.py does (choose, answer by question, idea, note). Something typed beside a choice or an idea
     * goes in as a note for the planner.
     */
    fun planCommands(ask: Ask, r: AskReply): List<Pair<String, Map<String, Any?>>> {
        val item = ask.id.substringAfter(':')
        val other = r.other.trim()
        val out = mutableListOf<Pair<String, Map<String, Any?>>>()
        when (ask.kind) {
            "decision" -> {
                r.chosen.firstOrNull()?.let { out += "choose" to mapOf("decision" to item, "option" to it) }
                if (other.isNotBlank()) out += "note" to mapOf("text" to "For '${ask.question}' the owner says: $other")
            }
            "question" -> {
                val labels = r.chosen.mapNotNull { id -> ask.options.firstOrNull { it.id == id }?.label }
                val text = (labels + listOfNotNull(other.ifBlank { null })).joinToString("; ")
                out += "answer" to mapOf("question" to item, "text" to text, "chosen" to r.chosen.ifEmpty { null })
            }
            "idea" -> {
                out += "idea" to mapOf("id" to item, "accept" to (r.chosen != listOf("no")))
                if (other.isNotBlank()) out += "note" to mapOf("text" to "About the idea '${ask.question.removePrefix("Add this? ")}', the owner says: $other")
            }
        }
        return out
    }

    /** One line under every card: what tapping it does, in plain words. */
    fun hint(ask: Ask, planAgreed: Boolean = false): String {
        val later = if (planAgreed) " The plan is already agreed: pressing Update plan changes what's still to build."
            else ""
        return when (ask.kind) {
            "decision" -> "Tap the choice you want. It waits until you press Update plan.$later"
            "question" -> (if (ask.options.isEmpty()) "Type your answer and tap Send." else "Tap an answer, or Other… to type your own.") +
                " It waits until you press Update plan.$later"
            "idea" -> "Yes adds it to the plan, No thanks leaves it out. It waits until you press Update plan.$later"
            "look" -> "Tap the look you like: every screen then follows it."
            "profile" -> "Tap the setting to use: it changes which models do the work and what it costs."
            "approve" -> "Tap to start building, or Not now to keep the plan as it is."
            "money" -> "Tap to carry on (it spends more of your credit) or to stop here."
            "failed" -> "Tap what to do with this task: try again, accept it or skip it."
            "command", "gate_notice" -> ""
            else -> "Tap an answer, or Other… to type your own."
        }
    }

    private val RUNS_OUT = mapOf("recommended" to "it takes the recommended answer", "nothing" to "it keeps waiting and nothing is done",
        "pause" to "the project waits for your answer")

    /** The timer's line on a card (asktimer.py), as the PC says it; "" for none. A command card has its own line. */
    fun timerLine(ask: Ask, zone: java.time.ZoneId = java.time.ZoneId.systemDefault()): String {
        if (ask.kind == "command") return ""
        ask.timed_out?.let { t ->
            val at = clock(t.at, zone)
            val did = when (t.did) {
                "recommended" -> "it took the recommended answer" + (if (t.label.isNotBlank()) " (${t.label})" else "") + ". You can still change it"
                "pause" -> "the project is paused until you answer"
                else -> "nothing was done. It still waits for you"
            }
            return "The time ran out" + (if (at.isNotBlank()) " at $at" else "") + ": $did."
        }
        val words = RUNS_OUT[ask.on_expire] ?: return ""
        if (ask.expires_at.isBlank()) return ""
        if (ask.held) return "The clock is stopped while you write."
        val at = clock(ask.expires_at, zone).ifBlank { return "" }
        return "If nobody answers by $at, $words."
    }

    private fun clock(iso: String, zone: java.time.ZoneId): String = runCatching {
        java.time.format.DateTimeFormatter.ofPattern("HH:mm").withZone(zone).format(java.time.Instant.parse(iso))
    }.getOrDefault("")

    /** The hub command's fields for the `answer` action (remote.py). */
    fun commandFields(ask: Ask, r: AskReply): Map<String, Any?> = mapOf(
        "id" to ask.id, "chosen" to r.chosen, "other" to r.other.trim().ifBlank { null },
        "confirmed" to if (r.confirmed) true else null, "stamp" to ask.stamp.ifBlank { null },
    )

    /** The body for POST /api/asks on the paired PC. */
    fun requestBody(ask: Ask, r: AskReply): String = buildJsonObject {
        put("path", ask.path.orEmpty())
        put("id", ask.id)
        put("chosen", JsonArray(r.chosen.map { JsonPrimitive(it) }))
        put("other", r.other.trim())
        put("confirmed", r.confirmed)
        // "Allow everything" over the direct link: picking it is the first tap, "Yes, go ahead" the second (fullperm.py)
        if (r.confirmed && EVERYTHING in r.chosen) put("second_confirm", true)
        if (ask.stamp.isNotBlank()) put("stamp", ask.stamp)
    }.toString()

    const val EVERYTHING = "everything"
    const val ONLY_PC = "Only your PC can turn this on"
    const val ONLY_PC_WHY = "Full permission can only be turned on in the app on your PC, so a tap that goes through " +
        "GitHub can never switch your questions off. Always allow lets this step run from now on."
    const val STOPPED = "The run that asked this has stopped. It will ask again when it carries on."

    /**
     * A command card as this phone may answer it. Through GitHub (not straight to the PC) "Allow everything" can't
     * work, so it is greyed with why, and "Always allow" is the obvious choice (1.7.2). Straight to the PC: as it is.
     */
    fun forWay(ask: Ask, straight: Boolean): Ask {
        if (straight || ask.kind != "command" || ask.options.none { it.id == EVERYTHING }) return ask
        val opts = ask.options.map { if (it.id == EVERYTHING) it.copy(disabled = true, confirm = null, description = ONLY_PC, tip = ONLY_PC_WHY) else it }
        return ask.copy(options = opts.sortedBy { it.id != "always" }, recommended = "always")
    }

    /**
     * Cards read from the hub: a command card past its time limit can't be waiting any more (its run gave up or
     * stopped, maybe without taking the card down), so it is a plain line with no buttons (1.7.2, as asks.withdraw_stale).
     */
    fun withdrawStale(asks: List<Ask>, now: java.time.Instant = java.time.Instant.now()): List<Ask> = asks.map { a ->
        val until = if (a.kind == "command") runCatching { java.time.Instant.parse(a.expires_at) }.getOrNull() else null
        if (until != null && until.plusSeconds(5).isBefore(now))
            a.copy(kind = "gate_notice", header = "Stopped", detail = STOPPED, options = emptyList(), recommended = null, allow_other = false)
        else a
    }
}
