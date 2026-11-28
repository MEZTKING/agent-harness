package com.meztking.roundtable.data

import com.meztking.roundtable.net.ApiJson
import kotlinx.serialization.Serializable
import java.net.URLEncoder

/** One of the owner's documents (GET /api/documents): what it is, who may use it, and a note when its words can't be read. */
@Serializable
data class DocumentItem(val id: String = "", val title: String = "", val name: String = "", val kind: String = "",
                        val kind_words: String = "", val who: String = "", val note: String = "", val private_words: String = "") {
    val heading: String get() = title.ifBlank { name.ifBlank { id } }

    /** "Folder · All projects · Never leaves this computer". */
    val line: String get() = listOf(kind_words, who, private_words).filter { it.isNotBlank() }.joinToString(" · ")
}

@Serializable
data class DocumentsList(val documents: List<DocumentItem> = emptyList(), val words: String = "", val removed: Int = 0)

/** Your documents on the phone, read only: adding or removing a folder stays on the PC. */
object Documents {
    const val URL = "/api/documents"
    const val ADD_ON_PC = "Add a folder on your PC: Settings, Your documents."

    fun parse(json: String): DocumentsList = ApiJson.decodeFromString(DocumentsList.serializer(), json)
}

/** What a sound service's licence said, read on the day it was bought. */
@Serializable
data class SoundLicence(val commercial: Boolean? = null, val words: String = "", val link: String = "", val read_on: String = "")

/** One sound a project bought or made (GET /api/sounds; the PC's ui/soundapi.py and harness/soundstage.py). */
@Serializable
data class SoundItem(val task: String = "", val title: String = "", val file: String = "", val kind: String = "",
                     val service: String = "", val made: String = "", val usd: Double? = null, val prompt: String = "",
                     val seconds: Double? = null, val why: String = "", val licence: SoundLicence? = null) {
    val madeInCode: Boolean get() = made == "code"
    val heading: String get() = title.ifBlank { file.substringAfterLast('/').substringBeforeLast('.').ifBlank { task } }

    /** "Made by ElevenLabs · $0.08", "Made in code". */
    val line: String get() = when {
        madeInCode -> Words.t("Made in code")
        service.isNotBlank() -> Words.t("Made by {who}", "who" to service) + (usd?.let { " · " + Money.usd(it) } ?: "")
        else -> usd?.let { Money.usd(it) }.orEmpty()
    }
}

/** A project's sounds, what they cost and the cap ("$0.42 of $2"). Read only on the phone: Make it again stays on the PC. */
@Serializable
data class SoundsView(val sounds: List<SoundItem> = emptyList(), val spent: Double = 0.0, val cap: Double? = null,
                      val owner_cap: Double? = null, val service: String = "", val words: String = "",
                      val just_for_me: Boolean = false, val services: List<String> = emptyList(),
                      val service_words: String = "", val pc_only: List<String> = emptyList())

object Sounds {
    fun url(path: String) = "/api/sounds?path=${URLEncoder.encode(path, "UTF-8")}"

    fun parse(json: String): SoundsView = ApiJson.decodeFromString(SoundsView.serializer(), json)

    /** "$0.42 of $2 used"; just what was spent when there's no cap. */
    fun spendLine(v: SoundsView): String {
        val cap = v.cap
        return if (cap != null) Words.t("{spent} of {cap} used", "spent" to Money.usd(v.spent), "cap" to whole(cap))
        else Words.t("{spent} used", "spent" to Money.usd(v.spent))
    }

    /** "Sounds come from VoiceStudio (on your PC), then ElevenLabs." and, when one of them runs only on the PC,
     *  that it isn't used from this phone (1.6: VoiceStudio). Empty when the PC is too old to say. */
    fun serviceLine(v: SoundsView): String {
        if (v.service_words.isBlank()) return ""
        val line = Words.t("Sounds come from {who}.", "who" to v.service_words)
        return if (v.services.any { it in v.pc_only }) line + " " + Words.t("Free ones are made on your PC only.") else line
    }

    /** "$2" for a whole number of dollars, else as Money writes it. */
    private fun whole(v: Double): String = if (v > 0 && v % 1.0 == 0.0) "$" + v.toLong() else Money.usd(v)

    /** The files the phone's player can open (the project's own sound files only). */
    fun playable(s: SoundItem): Boolean {
        val f = s.file.lowercase()
        return f.isNotBlank() && !f.startsWith("/") && ".." !in f && "://" !in f &&
            listOf(".mp3", ".wav", ".ogg", ".oga", ".m4a", ".flac", ".aac", ".opus").any { f.endsWith(it) }
    }
}
