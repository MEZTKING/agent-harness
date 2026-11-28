package com.meztking.roundtable.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Ready-made assets on the phone (data/Assets.kt, the asset card in Chat.kt): made-up answers from the PC. */
class AssetsTest {
    @Test
    fun theListReadsTheHeadlineFirstAndEachAssetsLine() {
        val v = Assets.parse("""{"headline": "2 ready-made assets", "line": "1 needs a credit in the game.",
            "assets": [{"id": "madeup/oak", "name": "Oak Tree", "from": "Made-up Shelf", "free": true, "credit": true,
            "folder": "assets/third_party/madeup/oak", "files": 3, "mb": 1.2, "licence": "Free to use; credit the author"}],
            "offers": [{"id": "A2", "title": "Big Forest Kit", "state": "waiting_pc", "price": "Paid: £15"}],
            "check": {"ok": false, "headline": "1 thing to fix", "problems": [{"code": "no_credit", "text": "Tap Fix."}]},
            "project": {"public_repo": null}}""")
        assertEquals("2 ready-made assets", v.headline)
        assertEquals("Made-up Shelf · Free · Credit needed", v.assets[0].line)
        assertEquals("waiting_pc", v.offers[0].state)
        assertFalse(v.check!!.ok)
        assertFalse(v.empty)
        assertTrue(Assets.parse("""{"assets": [], "offers": [], "check": null}""").empty)
    }

    @Test
    fun theSettingsAndTheirBodies() {
        val s = Assets.parseSettings("""{"settings": {"sources": {"polyhaven": false}, "resolution": "2k", "max_mb": 200,
            "add_cc0_without_asking": false, "lfs": false, "suggest": true},
            "sources": [{"id": "polyhaven", "name": "Poly Haven", "on": false, "terms_checked": "1 January 2026"},
                        {"id": "kenney", "name": "Kenney", "on": true, "terms_checked": "1 January 2026"}]}""")
        assertTrue(s.headline.contains("1 places") || s.headline.contains("in 1"))
        assertEquals("""{"sources":{"kenney":false}}""", Assets.sourceBody("kenney", false))
        assertEquals("""{"lfs":true}""", Assets.flagBody("lfs", true))
        assertTrue(runCatching { Assets.flagBody("token", true) }.isFailure)
    }

    @Test
    fun anAssetCardKeepsItsFaceAndOnlyOpensASourcesOwnSite() {
        val line = ChatLayout.parseLine("""{"id": "1", "at": "2026-11-28T10:00:00.000Z", "who": "app", "seat": "pc-desk",
            "text": "Forest Tiles", "card": {"id": "asset-1", "title": "Forest Tiles", "line": "Free", "command": "",
            "state": "open", "buttons": [{"id": "open", "words": "Open on Fab"}, {"id": "have_it", "words": "Already have it"}],
            "asset": {"offer": "A1", "price": "Paid: £15", "link": "https://www.fab.com/listings/x", "works_with": "Works with Unreal"}}}""")
        val face = line.card!!.asset!!
        assertEquals("A1", face.offer)
        assertEquals("Works with Unreal", face.worksWith)
        assertTrue(AssetFace.isAssetCard(line.card!!.id))
        assertEquals("https://www.fab.com/listings/x", AssetFace.safeLink(face.link))
        assertNull(AssetFace.safeLink("http://www.fab.com/x"))
        assertNull(AssetFace.safeLink("https://fab.com.evil.example/x"))
        assertTrue("use" in ChatLayout.BUTTONS && "have_it" in ChatLayout.BUTTONS)
        assertEquals("Use it", ChatWords.BUTTON_WORDS["use"])
    }
}

class AssetPicturesTest {
    @org.junit.Test fun onlyDataAddressesThePcMadeAreShown() {
        val png = "data:image/png;base64," + java.util.Base64.getEncoder().encodeToString(byteArrayOf(1, 2, 3))
        org.junit.Assert.assertArrayEquals(byteArrayOf(1, 2, 3), Assets.pictureBytes(png))
        org.junit.Assert.assertNull(Assets.pictureBytes("https://polyhaven.com/thumb.png"))  // never a web address
        org.junit.Assert.assertNull(Assets.pictureBytes("data:text/html;base64,PGI+"))
        org.junit.Assert.assertEquals("BF", Assets.initials("Big Forest Kit"))
        org.junit.Assert.assertEquals("XY", Assets.initials("Big Forest Kit", "XY"))
        val v = Assets.parse("""{"headline": "h", "offers": [{"id": "A1", "title": "Rock", "thumb": "$png", "initials": "R",
            "details": [{"label": "Size", "text": "4 MB"}], "see_on": ""}]}""")
        org.junit.Assert.assertEquals("4 MB", v.offers[0].details[0].text)
    }
}
