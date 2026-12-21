package com.example.smartcumaps.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowForward
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Cancel
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.ErrorOutline
import androidx.compose.material.icons.rounded.EventAvailable
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Send
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withLink
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.AgentEvent
import com.example.smartcumaps.data.AgentLink
import com.example.smartcumaps.data.ChatMessage
import com.example.smartcumaps.data.HealthInfo
import com.example.smartcumaps.data.PendingAction
import com.example.smartcumaps.ui.theme.CampusBg
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOrange
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText
import kotlinx.coroutines.delay

@Composable
fun AgentScreen(
    health: HealthInfo?,
    healthLoading: Boolean,
    healthError: String?,
    messages: List<ChatMessage>,
    busy: Boolean,
    reserveForNavBar: Boolean,
    navBar: @Composable () -> Unit,
    onSend: (String) -> Unit,
    onConfirm: (Long, Boolean) -> Unit,
    onOpenLink: (AgentLink) -> Unit,
    onOpenSettings: () -> Unit,
    onRetry: () -> Unit,
) {
    var input by rememberSaveable { mutableStateOf("") }
    val scrollState = rememberScrollState()

    val submit: () -> Unit = {
        if (input.isNotBlank() && !busy) {
            val text = input.trim()
            input = ""
            onSend(text)
        }
    }

    LaunchedEffect(messages.size, busy) {
        withFrameNanos { }
        delay(40)
        scrollState.animateScrollTo(scrollState.maxValue)
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(CampusBg)
            .imePadding()
            .navigationBarsPadding(),
    ) {
        AgentHeader(
            health = health,
            healthLoading = healthLoading,
            healthError = healthError,
            onOpenSettings = onOpenSettings,
            onRetry = onRetry,
        )

        Column(
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
                .verticalScroll(scrollState)
                .padding(horizontal = 16.dp)
                .padding(top = 14.dp, bottom = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            messages.forEach { message ->
                when (message.role) {
                    "user" -> UserBubble(message)
                    "error" -> ErrorBubble(message)
                    else -> AssistantMessage(
                        message = message,
                        busy = busy,
                        onConfirm = onConfirm,
                        onOpenLink = onOpenLink,
                    )
                }
            }
            if (messages.none { it.role == "user" }) {
                SuggestionPanel(busy = busy, onSend = onSend)
            }
            if (busy) {
                TypingBubble()
            }
        }

        if (reserveForNavBar) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 4.dp, bottom = 4.dp),
                contentAlignment = Alignment.Center,
            ) {
                navBar()
            }
        }
        InputBar(
            value = input,
            onValueChange = { if (it.length <= 600) input = it },
            busy = busy,
            onSubmit = submit,
        )
    }
}

@Composable
private fun AgentHeader(
    health: HealthInfo?,
    healthLoading: Boolean,
    healthError: String?,
    onOpenSettings: () -> Unit,
    onRetry: () -> Unit,
) {
    Surface(color = Color.White, shadowElevation = 1.dp) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .statusBarsPadding()
                .padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier
                    .size(42.dp)
                    .clip(CircleShape)
                    .background(
                        Brush.linearGradient(
                            colors = listOf(CampusGreen, Color(0xFF7BD3A5)),
                        ),
                    ),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.AutoAwesome,
                    contentDescription = null,
                    tint = Color.White,
                    modifier = Modifier.size(22.dp),
                )
            }
            Spacer(Modifier.width(10.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "智能助手",
                    fontSize = 20.sp,
                    fontWeight = FontWeight.Bold,
                    color = CampusText,
                )
                Spacer(Modifier.height(3.dp))
                AgentStatusPill(
                    health = health,
                    healthLoading = healthLoading,
                    healthError = healthError,
                    onRetry = onRetry,
                )
            }
            Box(
                modifier = Modifier
                    .size(40.dp)
                    .clip(CircleShape)
                    .background(Color(0xFFF2F6F3))
                    .clickable(onClick = onOpenSettings),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.Settings,
                    contentDescription = "服务器设置",
                    tint = CampusMuted,
                    modifier = Modifier.size(21.dp),
                )
            }
        }
    }
}

@Composable
private fun AgentStatusPill(
    health: HealthInfo?,
    healthLoading: Boolean,
    healthError: String?,
    onRetry: () -> Unit,
) {
    val text: String
    val dotColor: Color
    val backgroundColor: Color
    val retryable: Boolean
    when {
        healthError != null -> {
            text = "服务未连接 · 点击重试"
            dotColor = CampusRed
            backgroundColor = Color(0xFFFFF1F1)
            retryable = true
        }

        healthLoading || health == null -> {
            text = "正在连接服务…"
            dotColor = CampusOrange
            backgroundColor = Color(0xFFFFF8EC)
            retryable = false
        }

        health.mode == "model" -> {
            text = "本地模型 · ${health.model}"
            dotColor = CampusGreen
            backgroundColor = CampusGreenLight
            retryable = false
        }

        else -> {
            text = "规则模式 · 模型未就绪 · 点击重试"
            dotColor = CampusOrange
            backgroundColor = Color(0xFFFFF8EC)
            retryable = true
        }
    }
    Row(
        modifier = Modifier
            .clip(RoundedCornerShape(12.dp))
            .background(backgroundColor)
            .clickable(enabled = retryable, onClick = onRetry)
            .padding(horizontal = 8.dp, vertical = 3.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            modifier = Modifier
                .size(6.dp)
                .clip(CircleShape)
                .background(dotColor),
        )
        Spacer(Modifier.width(5.dp))
        Text(
            text = text,
            fontSize = 10.sp,
            fontWeight = FontWeight.Medium,
            color = dotColor,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
        if (retryable) {
            Spacer(Modifier.width(3.dp))
            Icon(
                imageVector = Icons.Rounded.Refresh,
                contentDescription = "重试",
                tint = dotColor,
                modifier = Modifier.size(11.dp),
            )
        }
    }
}

@Composable
private fun AssistantAvatar() {
    Box(
        modifier = Modifier
            .size(30.dp)
            .clip(CircleShape)
            .background(
                Brush.linearGradient(
                    colors = listOf(CampusGreen, Color(0xFF7BD3A5)),
                ),
            ),
        contentAlignment = Alignment.Center,
    ) {
        Icon(
            imageVector = Icons.Rounded.AutoAwesome,
            contentDescription = null,
            tint = Color.White,
            modifier = Modifier.size(16.dp),
        )
    }
}

@Composable
private fun UserBubble(message: ChatMessage) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.End,
    ) {
        Surface(
            color = CampusGreen,
            shape = RoundedCornerShape(
                topStart = 18.dp,
                topEnd = 18.dp,
                bottomStart = 18.dp,
                bottomEnd = 6.dp,
            ),
            modifier = Modifier.widthIn(max = 300.dp),
        ) {
            Text(
                text = message.content,
                color = Color.White,
                fontSize = 14.sp,
                lineHeight = 21.sp,
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp),
            )
        }
    }
}

@Composable
private fun AssistantMessage(
    message: ChatMessage,
    busy: Boolean,
    onConfirm: (Long, Boolean) -> Unit,
    onOpenLink: (AgentLink) -> Unit,
) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.Top,
    ) {
        AssistantAvatar()
        Spacer(Modifier.width(8.dp))
        Column(modifier = Modifier.weight(1f)) {
            Surface(
                color = Color.White,
                shape = RoundedCornerShape(
                    topStart = 4.dp,
                    topEnd = 18.dp,
                    bottomEnd = 18.dp,
                    bottomStart = 18.dp,
                ),
                border = BorderStroke(1.dp, Color(0xFFE8F0EB)),
            ) {
                Column(modifier = Modifier.padding(12.dp)) {
                    if (message.events.isNotEmpty()) {
                        EventsRow(message.events)
                        Spacer(Modifier.height(8.dp))
                    }
                    Text(
                        text = linkifiedContent(message.content),
                        color = CampusText,
                        fontSize = 14.sp,
                        lineHeight = 21.sp,
                    )
                }
            }
            message.link?.let { link ->
                Spacer(Modifier.height(5.dp))
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(10.dp))
                        .clickable { onOpenLink(link) }
                        .padding(horizontal = 4.dp, vertical = 2.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        imageVector = Icons.Rounded.ArrowForward,
                        contentDescription = null,
                        tint = CampusGreenDark,
                        modifier = Modifier.size(14.dp),
                    )
                    Spacer(Modifier.width(4.dp))
                    Text(
                        text = link.label,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusGreenDark,
                        textDecoration = TextDecoration.Underline,
                    )
                }
            }
            if (message.pending != null) {
                Spacer(Modifier.height(8.dp))
                PendingCard(
                    pending = message.pending,
                    messageId = message.id,
                    status = message.pendingStatus,
                    error = message.pendingError,
                    busy = busy,
                    onConfirm = onConfirm,
                )
            }
            if (message.warning != null) {
                Spacer(Modifier.height(5.dp))
                Row(verticalAlignment = Alignment.Top) {
                    Icon(
                        imageVector = Icons.Rounded.Info,
                        contentDescription = null,
                        tint = CampusOrange,
                        modifier = Modifier.size(12.dp),
                    )
                    Spacer(Modifier.width(4.dp))
                    Text(
                        text = message.warning,
                        fontSize = 10.sp,
                        lineHeight = 14.sp,
                        color = CampusMuted,
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
private val markdownOrBareUrl = Regex(
    """\[([^\]]+)\]\((https?://[^)\s]+)\)|(https?://[^\s，。；、）)]+)""",
)

/** Render Markdown links and bare URLs in agent answers as clickable links. */
private fun linkifiedContent(content: String): AnnotatedString = buildAnnotatedString {
    var cursor = 0
    for (match in markdownOrBareUrl.findAll(content)) {
        append(content.substring(cursor, match.range.first))
        val label = match.groups[1]?.value ?: match.groupValues[3]
        val url = match.groups[2]?.value ?: match.groupValues[3]
        if (label.isNotEmpty() && url.isNotEmpty()) {
            withLink(
                LinkAnnotation.Url(
                    url,
                    TextLinkStyles(
                        style = SpanStyle(
                            color = CampusGreenDark,
                            textDecoration = TextDecoration.Underline,
                        ),
                    ),
                ),
            ) {
                append(label)
            }
        } else {
            append(match.value)
        }
        cursor = match.range.last + 1
    }
    append(content.substring(cursor))
}

@Composable
private fun EventsRow(events: List<AgentEvent>) {
    FlowRow(
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        events.forEach { event ->
            val color = if (event.ok) CampusGreenDark else CampusRed
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(8.dp))
                    .background(if (event.ok) CampusGreenLight else Color(0xFFFFF1F1))
                    .padding(horizontal = 6.dp, vertical = 3.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    imageVector = if (event.ok) Icons.Rounded.CheckCircle else Icons.Rounded.ErrorOutline,
                    contentDescription = null,
                    tint = color,
                    modifier = Modifier.size(11.dp),
                )
                Spacer(Modifier.width(3.dp))
                Text(event.label, fontSize = 10.sp, color = color)
            }
        }
    }
}

@Composable
private fun PendingCard(
    pending: PendingAction,
    messageId: Long,
    status: String,
    error: String?,
    busy: Boolean,
    onConfirm: (Long, Boolean) -> Unit,
) {
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = Color(0xFFF3FBF6),
        border = BorderStroke(1.dp, Color(0xFFCBE8D8)),
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(14.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = Icons.Rounded.EventAvailable,
                    contentDescription = null,
                    tint = CampusGreenDark,
                    modifier = Modifier.size(18.dp),
                )
                Spacer(Modifier.width(6.dp))
                Text(
                    text = pending.title,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusGreenDark,
                )
            }
            Spacer(Modifier.height(6.dp))
            Text(
                text = pending.summary,
                fontSize = 12.sp,
                lineHeight = 18.sp,
                color = CampusText,
            )
            if (pending.details.isNotEmpty()) {
                Spacer(Modifier.height(8.dp))
                Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    pending.details.forEach { (key, value) ->
                        Row {
                            Text(
                                text = key,
                                fontSize = 11.sp,
                                color = CampusMuted,
                                modifier = Modifier.width(58.dp),
                            )
                            Text(
                                text = value,
                                fontSize = 11.sp,
                                lineHeight = 16.sp,
                                color = CampusText,
                                modifier = Modifier.weight(1f),
                            )
                        }
                    }
                }
            }
            if (error != null && status == "pending") {
                Spacer(Modifier.height(6.dp))
                Text(error, fontSize = 11.sp, color = CampusRed)
            }
            Spacer(Modifier.height(10.dp))
            when (status) {
                "pending" -> Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(
                        onClick = { onConfirm(messageId, true) },
                        enabled = !busy,
                        shape = RoundedCornerShape(18.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
                        contentPadding = androidx.compose.foundation.layout.PaddingValues(
                            horizontal = 16.dp,
                            vertical = 8.dp,
                        ),
                    ) {
                        Text(pending.confirmLabel, fontSize = 12.sp, color = Color.White)
                    }
                    OutlinedButton(
                        onClick = { onConfirm(messageId, false) },
                        enabled = !busy,
                        shape = RoundedCornerShape(18.dp),
                        border = BorderStroke(1.dp, CampusOutline),
                        contentPadding = androidx.compose.foundation.layout.PaddingValues(
                            horizontal = 16.dp,
                            vertical = 8.dp,
                        ),
                    ) {
                        Text(pending.cancelLabel, fontSize = 12.sp, color = CampusMuted)
                    }
                }

                "processing" -> Row(verticalAlignment = Alignment.CenterVertically) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(16.dp),
                        color = CampusGreen,
                        strokeWidth = 2.dp,
                    )
                    Spacer(Modifier.width(8.dp))
                    Text("正在提交…", fontSize = 12.sp, color = CampusMuted)
                }

                "confirmed" -> ResultLine("已确认", Icons.Rounded.CheckCircle, CampusGreen)
                "cancelled" -> ResultLine("已取消", Icons.Rounded.Cancel, CampusMuted)
                else -> ResultLine("操作未成功", Icons.Rounded.ErrorOutline, CampusRed)
            }
        }
    }
}

@Composable
private fun ResultLine(label: String, icon: ImageVector, color: Color) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, contentDescription = null, tint = color, modifier = Modifier.size(16.dp))
        Spacer(Modifier.width(6.dp))
        Text(label, fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = color)
    }
}

@Composable
private fun ErrorBubble(message: ChatMessage) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.Top,
    ) {
        AssistantAvatar()
        Spacer(Modifier.width(8.dp))
        Surface(
            color = Color(0xFFFFF1F1),
            shape = RoundedCornerShape(
                topStart = 4.dp,
                topEnd = 18.dp,
                bottomEnd = 18.dp,
                bottomStart = 18.dp,
            ),
            border = BorderStroke(1.dp, Color(0xFFF5D7D7)),
            modifier = Modifier.weight(1f),
        ) {
            Row(modifier = Modifier.padding(12.dp)) {
                Icon(
                    imageVector = Icons.Rounded.ErrorOutline,
                    contentDescription = null,
                    tint = CampusRed,
                    modifier = Modifier.size(16.dp),
                )
                Spacer(Modifier.width(6.dp))
                Text(
                    text = message.content,
                    fontSize = 13.sp,
                    lineHeight = 20.sp,
                    color = Color(0xFF8E2F2F),
                )
            }
        }
    }
}

@Composable
private fun TypingBubble() {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.Top,
    ) {
        AssistantAvatar()
        Spacer(Modifier.width(8.dp))
        Surface(
            color = Color.White,
            shape = RoundedCornerShape(
                topStart = 4.dp,
                topEnd = 18.dp,
                bottomEnd = 18.dp,
                bottomStart = 18.dp,
            ),
            border = BorderStroke(1.dp, Color(0xFFE8F0EB)),
        ) {
            Row(
                modifier = Modifier.padding(horizontal = 14.dp, vertical = 11.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                CircularProgressIndicator(
                    modifier = Modifier.size(13.dp),
                    color = CampusGreen,
                    strokeWidth = 2.dp,
                )
                Spacer(Modifier.width(8.dp))
                Text("正在思考…", fontSize = 12.sp, color = CampusMuted)
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun SuggestionPanel(busy: Boolean, onSend: (String) -> Unit) {
    val prompts = listOf(
        "我明天有什么课？",
        "查明天下午2点的空闲教室",
        "帮我预约明天14:00到16:00的301教室",
        "看看我的预约",
        "报修有哪些项目",
        "我的报修记录",
        "图书馆有哪些书",
        "我想借《三体》",
        "我借了哪些书",
        "现在几点了？",
        "搜索杭州师范大学最近的新闻",
    )
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text("试试这样问我", fontSize = 12.sp, color = CampusMuted)
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            prompts.forEach { prompt ->
                Row(
                    modifier = Modifier
                        .clip(RoundedCornerShape(18.dp))
                        .background(Color.White)
                        .border(1.dp, Color(0xFFE2ECE6), RoundedCornerShape(18.dp))
                        .clickable(enabled = !busy) { onSend(prompt) }
                        .padding(horizontal = 12.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(prompt, fontSize = 12.sp, color = CampusGreenDark)
                    Spacer(Modifier.width(4.dp))
                    Icon(
                        imageVector = Icons.Rounded.ArrowForward,
                        contentDescription = null,
                        tint = CampusGreen,
                        modifier = Modifier.size(12.dp),
                    )
                }
            }
        }
    }
}

@Composable
private fun InputBar(
    value: String,
    onValueChange: (String) -> Unit,
    busy: Boolean,
    onSubmit: () -> Unit,
) {
    Surface(
        color = Color.White,
        shadowElevation = 8.dp,
        shape = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.Bottom,
        ) {
            OutlinedTextField(
                value = value,
                onValueChange = onValueChange,
                modifier = Modifier.weight(1f),
                placeholder = {
                    Text(
                        "问点什么，比如：课表、预约、报修、借书",
                        fontSize = 13.sp,
                        color = CampusMuted,
                    )
                },
                textStyle = TextStyle(fontSize = 14.sp, color = CampusText),
                shape = RoundedCornerShape(24.dp),
                maxLines = 4,
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = { onSubmit() }),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = CampusGreen,
                    unfocusedBorderColor = CampusOutline,
                    focusedContainerColor = CampusBg,
                    unfocusedContainerColor = CampusBg,
                    cursorColor = CampusGreen,
                ),
            )
            Spacer(Modifier.width(8.dp))
            FilledIconButton(
                onClick = onSubmit,
                enabled = value.isNotBlank() && !busy,
                modifier = Modifier.size(48.dp),
                shape = CircleShape,
                colors = IconButtonDefaults.filledIconButtonColors(
                    containerColor = CampusGreen,
                    contentColor = Color.White,
                    disabledContainerColor = CampusGreen.copy(alpha = 0.35f),
                    disabledContentColor = Color.White,
                ),
            ) {
                if (busy) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(20.dp),
                        color = Color.White,
                        strokeWidth = 2.dp,
                    )
                } else {
                    Icon(Icons.Rounded.Send, contentDescription = "发送")
                }
            }
        }
    }
}
