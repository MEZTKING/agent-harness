package com.meztking.roundtable.data

import com.meztking.roundtable.net.ApiJson
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonObject
import java.net.URLEncoder

/*
 * Ready-made assets (1.6; the PC's ui/assetsapi.py over harness/assetstage.py): a project's list and Settings → Assets.
 * The phone reads both and may change the settings; fetching, removing and the project's switches stay on the PC, and
 * a card's Use it / Already have it goes through the chat.
 */

/** One fact in an asset's bigger view ("Formats": "glTF, Blend"). */
@Serializable
data class AssetDetail(val label: String = "", val text: String = "")

/** GET /api/assets/preview: the bigger view of one option, its pictures as data: addresses the PC fetched once. */
@Serializable
data class AssetPreview(val offer: String = "", val title: String = "", val pictures: List<String> = emptyList(),
                        val details: List<AssetDetail> = emptyList(), val initials: String = "",
                        @kotlinx.serialization.SerialName("see_on") val seeOn: String = "", val link: String = "",
                        val more: String = "")

/** One asset a project uses: where from, free or paid, whether it needs a credit. */
@Serializable
data class AssetRow(val id: String = "", val name: String = "", val from: String = "", val free: Boolean = true,
                    val credit: Boolean = false, val folder: String = "", val files: Int = 0, val mb: Double = 0.0,
                    val licence: String = "", val link: String = "", val thumb: String = "", val initials: String = "") {
    /** "Poly Haven · Free · No credit needed". */
    val line: String get() = listOf(from, if (free) Words.t("Free") else Words.t("Paid by you"),
        if (credit) Words.t("Credit needed") else Words.t("No credit needed")).filter { it.isNotBlank() }.joinToString(" · ")
}

/** One option still waiting for the owner (its card is in the chat). */
@Serializable
data class AssetOffer(val id: String = "", val title: String = "", val state: String = "", val price: String = "",
                      val licence: String = "", val saving: String = "", val free: Boolean = true, val link: String = "",
                      val thumb: String = "", val initials: String = "", val details: List<AssetDetail> = emptyList(),
                      @kotlinx.serialization.SerialName("see_on") val seeOn: String = "")

@Serializable
data class AssetProblem(val code: String = "", val text: String = "", val asset: String = "", val card: Boolean = false)

@Serializable
data class AssetCheck(val ok: Boolean = true, val headline: String = "", val problems: List<AssetProblem> = emptyList(),
                      val warnings: List<String> = emptyList(), val at: String = "")

/** GET /api/assets: one headline and one line first, then the assets and what waits for a tap. */
@Serializable
data class AssetsView(val headline: String = "", val line: String = "", val assets: List<AssetRow> = emptyList(),
                      val offers: List<AssetOffer> = emptyList(), val check: AssetCheck? = null) {
    val empty: Boolean get() = assets.isEmpty() && offers.isEmpty() && check == null
}

/** One source in Settings → Assets. */
@Serializable
data class AssetSource(val id: String = "", val name: String = "", val on: Boolean = false, val ready: Boolean = false,
                       val access: String = "", val how: String = "", val terms_checked: String = "",
                       val needs_key: Boolean = false)

@Serializable
data class AssetSettingsValues(val sources: Map<String, Boolean> = emptyMap(), val resolution: String = "1k",
                               val max_mb: Int = 200, val add_cc0_without_asking: Boolean = false, val lfs: Boolean = false,
                               val suggest: Boolean = true)

/** GET /api/assets/settings. */
@Serializable
data class AssetSettings(val settings: AssetSettingsValues = AssetSettingsValues(), val sources: List<AssetSource> = emptyList()) {
    /** "The plan looks for ready-made assets in 5 places. Nothing is added until you tap." */
    val headline: String get() = if (settings.suggest)
        Words.t("The plan looks for ready-made assets in {n} places. Nothing is added until you tap.", "n" to sources.count { it.on })
    else Words.t("The plan doesn't look for ready-made assets.")
}

object Assets {
    const val SETTINGS = "/api/assets/settings"
    fun url(path: String) = "/api/assets?path=${URLEncoder.encode(path, "UTF-8")}"
    fun parse(json: String): AssetsView = ApiJson.decodeFromString(AssetsView.serializer(), json)
    fun parseSettings(json: String): AssetSettings = ApiJson.decodeFromString(AssetSettings.serializer(), json)
    fun previewUrl(path: String, offer: String) =
        "/api/assets/preview?path=${URLEncoder.encode(path, "UTF-8")}&offer=${URLEncoder.encode(offer, "UTF-8")}"
    fun parsePreview(json: String): AssetPreview = ApiJson.decodeFromString(AssetPreview.serializer(), json)

    private val DATA = Regex("^data:image/(webp|png|jpeg);base64,([A-Za-z0-9+/=]+)$")

    /** A picture's bytes from a data: address the PC made; null for anything else (a web address is never loaded). */
    fun pictureBytes(url: String?): ByteArray? {
        val m = DATA.matchEntire(url?.trim() ?: return null) ?: return null
        if (m.groupValues[2].length > 600_000) return null
        return runCatching { java.util.Base64.getDecoder().decode(m.groupValues[2]) }.getOrNull()
    }

    /** The placeholder's letters when there's no picture: "Big Forest Kit" -> "BF". */
    fun initials(title: String, given: String = ""): String = given.ifBlank {
        title.split(Regex("\\s+")).map { w -> w.filter { it.isLetterOrDigit() } }.filter { it.isNotBlank() }.take(2)
            .joinToString("") { it.take(1) }.uppercase().ifBlank { "?" }
    }

    /** The body that switches one source on or off. */
    fun sourceBody(id: String, on: Boolean): String = buildJsonObject { putJsonObject("sources") { put(id, on) } }.toString()

    /** The body that changes one yes-or-no setting (suggest, add_cc0_without_asking, lfs). */
    fun flagBody(key: String, on: Boolean): String {
        require(key in setOf("suggest", "add_cc0_without_asking", "lfs")) { "not an asset setting" }
        return buildJsonObject { put(key, on) }.toString()
    }
}
