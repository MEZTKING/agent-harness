package com.meztking.roundtable.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The phone's own command table stays in step with the PC's (chat-opening.json, made from chat.opening_data()). */
class PhoneCommandsTableTest {
    private val opening = ChatOpening.parse(File("src/main/assets/chat-opening.json").readText())

    @Test fun everyPhoneCommandIsOneThePcKnows() {
        val missing = PhoneCommands.TABLE.map { it.name }.filter { it !in opening.commands }
        assertEquals(emptyList<String>(), missing)
        assertTrue("models" in opening.commands)
    }

    @Test fun modelsKeepsTheProjectToOneModelOrLetsAnyWork() {
        val only = PhoneCommands.parse("/models only deepseek/deepseek-v4-flash")
        assertNotNull(only)
        assertEquals(mapOf<String, Any?>("text" to "only deepseek/deepseek-v4-flash"), only!!.fields())
        assertEquals("models", only.command.action)
        val any = PhoneCommands.parse("/models any")
        assertEquals("Let any model work on this project", PhoneCommands.card(any!!, "c-1", null).title)
        assertNull(PhoneCommands.parse("/models only nonsense"))
        assertNull(PhoneCommands.parse("/models"))
    }
}
