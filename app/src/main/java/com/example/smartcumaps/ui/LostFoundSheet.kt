package com.example.smartcumaps.ui

import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Inventory2
import androidx.compose.material.icons.rounded.Place
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.LostFoundItem
import com.example.smartcumaps.data.PlatformTime
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun LostFoundSheet(
    api: CampusApi,
    baseUrl: String,
    onMessageUser: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var items by remember { mutableStateOf<List<LostFoundItem>>(emptyList()) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }
    var filter by rememberSaveable { mutableStateOf("all") }
    var showCreate by rememberSaveable { mutableStateOf(false) }
    var closingId by remember { mutableStateOf<Int?>(null) }

    LaunchedEffect(api, refreshKey) {
        loading = true
        error = null
        try {
            items = api.lostFoundItems()
        } catch (throwable: Throwable) {
            error = friendlyError(throwable, baseUrl)
        } finally {
            loading = false
        }
    }

    val filtered = when (filter) {
        "lost" -> items.filter { it.kind == "lost" }
        "found" -> items.filter { it.kind == "found" }
        "mine" -> items.filter { it.mine }
        else -> items
    }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = Color.White,
        shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp),
        dragHandle = { BottomSheetDefaults.DragHandle(color = CampusOutline) },
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .padding(bottom = 28.dp)
                .navigationBarsPadding(),
        ) {
            SheetHeader(
                title = "失物招领",
                subtitle = "看看有没有你丢失的物品，或发布一条寻物/招领信息",
                onDismiss = onDismiss,
                onRefresh = { refreshKey++ },
            )
            Spacer(Modifier.height(12.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    text = if (loading) "正在加载…" else "共 ${filtered.size} 条信息",
                    fontSize = 12.sp,
                    color = CampusMuted,
                    modifier = Modifier.weight(1f),
                )
                Button(
                    onClick = { showCreate = true },
                    shape = RoundedCornerShape(18.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Add,
                        contentDescription = null,
                        tint = Color.White,
                        modifier = Modifier.size(17.dp),
                    )
                    Spacer(Modifier.width(4.dp))
                    Text("发布信息", fontSize = 12.sp, color = Color.White)
                }
            }
            Spacer(Modifier.height(10.dp))
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                listOf(
                    "all" to "全部",
                    "lost" to "寻物启事",
                    "found" to "招领启事",
                    "mine" to "我的发布",
                ).forEach { (key, label) ->
                    val active = filter == key
                    Surface(
                        shape = RoundedCornerShape(12.dp),
                        color = if (active) CampusGreenLight else Color.White,
                        border = BorderStroke(1.dp, if (active) CampusGreen else CampusOutline),
                        modifier = Modifier.clickable { filter = key },
                    ) {
                        Text(
                            text = label,
                            fontSize = 12.sp,
                            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                            color = if (active) CampusGreenDark else CampusText,
                            modifier = Modifier.padding(horizontal = 11.dp, vertical = 7.dp),
                        )
                    }
                }
            }
            Spacer(Modifier.height(12.dp))
            when {
                loading -> LoadingBlock("正在加载失物招领…")
                error != null -> ErrorBlock(error.orEmpty()) { refreshKey++ }
                filtered.isEmpty() -> EmptyBlock(
                    icon = Icons.Rounded.Inventory2,
                    title = if (filter == "mine") "你还没有发布信息" else "暂时没有相关信息",
                    subtitle = if (filter == "mine") "点右上角“发布信息”发布一条寻物或招领启事吧" else "可以换个筛选条件，或发布一条新的信息",
                )
                else -> {
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        filtered.forEach { item ->
                            LostFoundCard(
                                item = item,
                                closing = closingId == item.id,
                                onMessage = { onMessageUser(item.poster) },
                                onClose = {
                                    if (closingId == null) {
                                        closingId = item.id
                                        scope.launch {
                                            try {
                                                api.closeLostFound(item.id)
                                                Toast.makeText(context, "已标记为完结", Toast.LENGTH_SHORT).show()
                                                refreshKey++
                                            } catch (throwable: Throwable) {
                                                Toast.makeText(
                                                    context,
                                                    friendlyError(throwable, baseUrl),
                                                    Toast.LENGTH_LONG,
                                                ).show()
                                            } finally {
                                                closingId = null
                                            }
                                        }
                                    }
                                },
                            )
                        }
                    }
                }
            }
        }
    }

    if (showCreate) {
        LostFoundCreateDialog(
            api = api,
            baseUrl = baseUrl,
            onDismiss = { showCreate = false },
            onCreated = {
                showCreate = false
                filter = "all"
                refreshKey++
            },
        )
    }
}

@Composable
private fun LostFoundCard(
    item: LostFoundItem,
    closing: Boolean,
    onMessage: () -> Unit,
    onClose: () -> Unit,
) {
    val isLost = item.kind == "lost"
    val accent = if (isLost) Color(0xFFE9932F) else CampusGreenDark
    val badgeBg = if (isLost) Color(0xFFFFF0DD) else CampusGreenLight
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = Color(0xFFF8FBF9),
        border = BorderStroke(1.dp, Color(0xFFE7F0EA)),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Surface(shape = RoundedCornerShape(8.dp), color = badgeBg) {
                    Text(
                        text = if (isLost) "寻物" else "招领",
                        fontSize = 11.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = accent,
                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp),
                    )
                }
                Spacer(Modifier.width(7.dp))
                Text(item.category, fontSize = 11.sp, color = CampusMuted)
                Spacer(Modifier.weight(1f))
                Text(
                    text = item.statusLabel,
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (item.status == "closed") CampusMuted else accent,
                )
            }
            Spacer(Modifier.height(8.dp))
            Text(item.title, fontSize = 16.sp, fontWeight = FontWeight.Bold, color = CampusText)
            Spacer(Modifier.height(6.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = Icons.Rounded.Place,
                    contentDescription = null,
                    tint = CampusGreen,
                    modifier = Modifier.size(14.dp),
                )
                Spacer(Modifier.width(4.dp))
                Text(item.location, fontSize = 12.sp, color = CampusText)
            }
            Spacer(Modifier.height(4.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = Icons.Rounded.Schedule,
                    contentDescription = null,
                    tint = CampusMuted,
                    modifier = Modifier.size(14.dp),
                )
                Spacer(Modifier.width(4.dp))
                Text(
                    text = "${PlatformTime.monthDay(item.eventDate)} ${PlatformTime.weekdayName(item.eventDate)} · 发布者 ${item.posterName}",
                    fontSize = 11.sp,
                    color = CampusMuted,
                )
            }
            if (item.description.isNotBlank()) {
                Spacer(Modifier.height(7.dp))
                Text(
                    text = item.description,
                    fontSize = 12.sp,
                    lineHeight = 18.sp,
                    color = CampusText,
                )
            }
            if (item.contact.isNotBlank()) {
                Spacer(Modifier.height(5.dp))
                Text(
                    text = "联系方式：${item.contact}",
                    fontSize = 11.sp,
                    lineHeight = 17.sp,
                    color = CampusGreenDark,
                )
            }
            val canMessage = !item.mine && item.poster != "campus_notice"
            if ((item.mine && item.status == "open") || canMessage) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.End,
                ) {
                    if (canMessage) {
                        TextButton(onClick = onMessage) {
                            Text(
                                text = "私信发布者",
                                fontSize = 12.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = CampusGreenDark,
                            )
                        }
                    }
                    if (item.mine && item.status == "open") {
                        TextButton(onClick = onClose, enabled = !closing) {
                            Text(
                                text = if (closing) "处理中…" else "标记为已完结",
                                fontSize = 12.sp,
                                color = CampusGreenDark,
                            )
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun LostFoundCreateDialog(
    api: CampusApi,
    baseUrl: String,
    onDismiss: () -> Unit,
    onCreated: (LostFoundItem) -> Unit,
) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var kind by remember { mutableStateOf("lost") }
    var title by remember { mutableStateOf("") }
    var category by remember { mutableStateOf("其他") }
    var location by remember { mutableStateOf("") }
    var eventDate by remember { mutableStateOf(PlatformTime.todayIso()) }
    var description by remember { mutableStateOf("") }
    var contact by remember { mutableStateOf("") }
    var submitting by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    val categories = listOf("证件", "电子产品", "生活用品", "书籍", "钥匙", "其他")
    val colors = OutlinedTextFieldDefaults.colors(
        focusedBorderColor = CampusGreen,
        unfocusedBorderColor = CampusOutline,
        focusedLabelColor = CampusGreen,
        unfocusedLabelColor = CampusMuted,
        cursorColor = CampusGreen,
    )

    fun submit() {
        if (submitting) return
        val problem = when {
            title.trim().isEmpty() -> "请填写物品名称"
            location.trim().isEmpty() -> "请填写丢失或拾取地点"
            !Regex("^\\d{4}-\\d{2}-\\d{2}$").matches(eventDate.trim()) -> "日期格式应为 YYYY-MM-DD"
            else -> null
        }
        if (problem != null) {
            error = problem
            return
        }
        submitting = true
        error = null
        scope.launch {
            try {
                val item = api.createLostFound(
                    kind = kind,
                    title = title.trim(),
                    category = category,
                    location = location.trim(),
                    eventDate = eventDate.trim(),
                    description = description.trim(),
                    contact = contact.trim(),
                )
                Toast.makeText(context, "信息已发布", Toast.LENGTH_SHORT).show()
                onCreated(item)
            } catch (throwable: Throwable) {
                error = friendlyError(throwable, baseUrl)
            } finally {
                submitting = false
            }
        }
    }

    AlertDialog(
        onDismissRequest = { if (!submitting) onDismiss() },
        title = { Text("发布失物招领", fontWeight = FontWeight.Bold) },
        text = {
            Column(
                modifier = Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf("lost" to "我丢了（寻物）", "found" to "我捡到（招领）").forEach { (key, label) ->
                        val active = kind == key
                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = if (active) CampusGreenLight else Color.White,
                            border = BorderStroke(1.dp, if (active) CampusGreen else CampusOutline),
                            modifier = Modifier
                                .weight(1f)
                                .clickable(enabled = !submitting) { kind = key },
                        ) {
                            Text(
                                text = label,
                                fontSize = 12.sp,
                                fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                                color = if (active) CampusGreenDark else CampusMuted,
                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 9.dp),
                            )
                        }
                    }
                }
                OutlinedTextField(
                    value = title,
                    onValueChange = { if (it.length <= 80) title = it },
                    label = { Text("物品名称", fontSize = 12.sp) },
                    placeholder = { Text("例如：黑色折叠伞", fontSize = 13.sp) },
                    singleLine = true,
                    enabled = !submitting,
                    shape = RoundedCornerShape(14.dp),
                    colors = colors,
                    modifier = Modifier.fillMaxWidth(),
                )
                Text("物品分类", fontSize = 12.sp, color = CampusMuted)
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(7.dp),
                    verticalArrangement = Arrangement.spacedBy(7.dp),
                ) {
                    categories.forEach { option ->
                        val active = category == option
                        Surface(
                            shape = RoundedCornerShape(10.dp),
                            color = if (active) CampusGreenLight else Color.White,
                            border = BorderStroke(1.dp, if (active) CampusGreen else CampusOutline),
                            modifier = Modifier.clickable(enabled = !submitting) { category = option },
                        ) {
                            Text(
                                text = option,
                                fontSize = 11.sp,
                                color = if (active) CampusGreenDark else CampusText,
                                modifier = Modifier.padding(horizontal = 9.dp, vertical = 6.dp),
                            )
                        }
                    }
                }
                OutlinedTextField(
                    value = location,
                    onValueChange = { if (it.length <= 60) location = it },
                    label = { Text("丢失 / 拾取地点", fontSize = 12.sp) },
                    placeholder = { Text("例如：图书馆一楼大厅", fontSize = 13.sp) },
                    singleLine = true,
                    enabled = !submitting,
                    shape = RoundedCornerShape(14.dp),
                    colors = colors,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = eventDate,
                    onValueChange = { if (it.length <= 10) eventDate = it },
                    label = { Text("事发日期", fontSize = 12.sp) },
                    placeholder = { Text("YYYY-MM-DD", fontSize = 13.sp) },
                    singleLine = true,
                    enabled = !submitting,
                    shape = RoundedCornerShape(14.dp),
                    colors = colors,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Ascii),
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = description,
                    onValueChange = { if (it.length <= 300) description = it },
                    label = { Text("补充描述（选填）", fontSize = 12.sp) },
                    enabled = !submitting,
                    minLines = 2,
                    maxLines = 4,
                    shape = RoundedCornerShape(14.dp),
                    colors = colors,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = contact,
                    onValueChange = { if (it.length <= 60) contact = it },
                    label = { Text("联系方式（选填）", fontSize = 12.sp) },
                    placeholder = { Text("例如：请到服务台领取", fontSize = 13.sp) },
                    singleLine = true,
                    enabled = !submitting,
                    shape = RoundedCornerShape(14.dp),
                    colors = colors,
                    modifier = Modifier.fillMaxWidth(),
                )
                if (error != null) {
                    Text(error.orEmpty(), fontSize = 12.sp, color = CampusRed)
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { submit() },
                enabled = !submitting,
                shape = RoundedCornerShape(18.dp),
                colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
            ) {
                if (submitting) {
                    CircularProgressIndicator(
                        color = Color.White,
                        strokeWidth = 2.dp,
                        modifier = Modifier.size(15.dp),
                    )
                    Spacer(Modifier.width(6.dp))
                }
                Text(if (submitting) "发布中…" else "发布", color = Color.White)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss, enabled = !submitting) {
                Text("取消", color = CampusMuted)
            }
        },
        containerColor = Color.White,
        shape = RoundedCornerShape(22.dp),
    )
}
