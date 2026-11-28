package com.meztking.roundtable.ui

import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.meztking.roundtable.data.AssetDetail
import com.meztking.roundtable.data.AssetPreview
import com.meztking.roundtable.data.Assets
import com.meztking.roundtable.data.Words
import com.meztking.roundtable.ui.theme.Hall

/*
 * An asset's thumbnail and its bigger view (1.6; the owner: "Show a thumbnail too so we can see more details").
 * Pictures come only as data: addresses the PC fetched once from the source's own site; the phone never loads a
 * picture from the web. No picture: a plain placeholder with the asset's initials (chrome, not art).
 */

/** What the bigger view shows before (or without) the PC's full answer: the card's own thumbnail and facts. */
data class AssetLook(val title: String, val thumb: String = "", val initials: String = "",
                     val details: List<AssetDetail> = emptyList(), val seeOn: String = "")

private fun bitmapOf(url: String?): ImageBitmap? = Assets.pictureBytes(url)?.let { b ->
    runCatching { BitmapFactory.decodeByteArray(b, 0, b.size)?.asImageBitmap() }.getOrNull()
}

/** The thumbnail (or its placeholder); a tap opens [AssetBigView]. [load] fetches the PC's full view (PC mode). */
@Composable
fun AssetThumb(look: AssetLook, size: Dp = 64.dp, load: (suspend () -> AssetPreview?)? = null) {
    var open by remember { mutableStateOf(false) }
    val bmp = remember(look.thumb) { bitmapOf(look.thumb) }
    Box(Modifier.size(size).clip(RoundedCornerShape(6.dp)).background(Hall.panel).border(1.dp, Hall.line, RoundedCornerShape(6.dp))
        .clickable { open = true }.semantics { contentDescription = Words.t("More about {name}", "name" to look.title) },
        contentAlignment = Alignment.Center) {
        if (bmp != null) Image(bmp, null, Modifier.size(size), contentScale = ContentScale.Crop)
        else Text(Assets.initials(look.title, look.initials), color = Hall.muted, fontWeight = FontWeight.Bold,
            fontSize = if (size < 50.dp) 14.sp else 20.sp)
    }
    if (open) AssetBigView(look, load) { open = false }
}

/** The bigger view: the source's pictures, then size, formats, polygons, licence, price, rating, why it fits. */
@Composable
fun AssetBigView(look: AssetLook, load: (suspend () -> AssetPreview?)? = null, onClose: () -> Unit) {
    var full by remember { mutableStateOf<AssetPreview?>(null) }
    if (load != null) LaunchedEffect(look.title) { full = runCatching { load() }.getOrNull() }
    val pictures = full?.pictures?.takeIf { it.isNotEmpty() } ?: listOf(look.thumb).filter { it.isNotBlank() }
    val details = full?.details?.takeIf { it.isNotEmpty() } ?: look.details
    val seeOn = full?.seeOn?.ifBlank { null } ?: look.seeOn
    AlertDialog(onDismissRequest = onClose, confirmButton = { TextButton(onClose) { Text(Words.t("Close")) } },
        title = { Text(look.title) },
        text = { AssetBigBody(pictures, details, seeOn, full?.more.orEmpty()) })
}

@Composable
fun AssetBigBody(pictures: List<String>, details: List<AssetDetail>, seeOn: String, more: String = "") {
    var showMore by remember { mutableStateOf(false) }
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        val bmps = pictures.mapNotNull { bitmapOf(it) }
        if (bmps.isNotEmpty()) Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for (b in bmps) Image(b, null, Modifier.height(160.dp).aspectRatio(b.width.toFloat() / b.height.coerceAtLeast(1))
                .clip(RoundedCornerShape(6.dp)), contentScale = ContentScale.Fit)
        }
        when {
            seeOn.isNotBlank() -> Text(Words.t(seeOn), color = Hall.muted, style = MaterialTheme.typography.bodySmall)
            bmps.isEmpty() -> Text(Words.t("No pictures for this one."), color = Hall.muted, style = MaterialTheme.typography.bodySmall)
        }
        for (d in details) Row(Modifier.fillMaxWidth()) {
            Text(Words.t(d.label), Modifier.width(96.dp), color = Hall.muted, style = MaterialTheme.typography.bodySmall)
            Text(d.text, Modifier.weight(1f), color = Hall.text, style = MaterialTheme.typography.bodySmall)
        }
        if (more.isNotBlank()) {
            TextButton({ showMore = !showMore }) { Text(if (showMore) Words.t("Less") else Words.t("More")) }
            if (showMore) Text(more, Modifier.padding(bottom = 4.dp), color = Hall.muted, style = MaterialTheme.typography.bodySmall)
        }
    }
}
