package com.meztking.roundtable.data

import org.junit.Assert.assertEquals
import org.junit.Test

/** The phone says which sound services the PC uses, and that VoiceStudio's free sounds are made on the PC only. */
class SoundServiceLineTest {
    @Test fun theServicesAndThePcOnlyNote() {
        val v = Sounds.parse("""{"sounds": [], "service": "voicestudio", "services": ["voicestudio", "elevenlabs_sound"],
            "service_words": "VoiceStudio (on your PC), then ElevenLabs", "pc_only": ["voicestudio"]}""")
        assertEquals("Sounds come from VoiceStudio (on your PC), then ElevenLabs. Free ones are made on your PC only.",
            Sounds.serviceLine(v))
        val paid = v.copy(services = listOf("elevenlabs_sound"), service_words = "ElevenLabs")
        assertEquals("Sounds come from ElevenLabs.", Sounds.serviceLine(paid))
        assertEquals("", Sounds.serviceLine(SoundsView()))
    }
}
