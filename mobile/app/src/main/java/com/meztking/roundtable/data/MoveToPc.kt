package com.meztking.roundtable.data

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/** "Move to my PC" (1.7.6): a project built on another computer is brought to the owner's PC. The PC does the
 *  work (ui/moveapi.py): the phone only asks it and says what came back. */
object MoveToPc {
    const val URL = "/api/move"

    /** The card the PC describes: whether it can move now and one plain sentence. */
    data class Card(val canMove: Boolean, val words: String, val here: Boolean)

    /** Shown on a project the hub knows (a hub name) that isn't on a connected machine, when a PC is connected. */
    fun shown(hubName: String, onConnectedMachine: Boolean, pcConnected: Boolean): Boolean =
        hubName.isNotBlank() && !onConnectedMachine && pcConnected

    fun cardUrl(hubName: String): String = "$URL?name=" + java.net.URLEncoder.encode(hubName, "UTF-8")

    fun body(hubName: String): String = buildJsonObject { put("name", hubName) }.toString()

    fun card(json: String): Card? {
        val o = runCatching { Json.parseToJsonElement(json) as JsonObject }.getOrNull() ?: return null
        fun s(k: String) = (o[k] as? JsonPrimitive)?.contentOrNull.orEmpty()
        fun b(k: String) = (o[k] as? JsonPrimitive)?.booleanOrNull == true
        return Card(b("can_move"), s("words"), b("here"))
    }

    /** What the phone says once the PC took the request (a job started), or its refusal. */
    fun reply(json: String): String {
        val o = runCatching { Json.parseToJsonElement(json) as JsonObject }.getOrNull()
            ?: return Words.t("Your PC didn't answer. Try again.")
        (o["error"] as? JsonPrimitive)?.contentOrNull?.let { return it }
        return if (o["job"] is JsonObject) Words.t("Moving it: your PC is bringing it over now. It shows as on your PC when it's done.")
        else Words.t("Your PC didn't start it. Try again.")
    }
}
