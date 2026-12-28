package com.example.smartcumaps.ui

import android.widget.Toast
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Mail
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.AccountUser
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.MailItem
import com.example.smartcumaps.data.MailboxOverview
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusBg
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText
import kotlinx.coroutines.launch

private const val CAMPUS_MAIL_DOMAIN = "campus.local"

@Composable
fun MailScreen(
    api: CampusApi,
    baseUrl: String,
    username: String,
    showNavBar: Boolean = true,
    navBar: @Composable () -> Unit = {},
) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var overview by remember { mutableStateOf<MailboxOverview?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var openedMail by remember { mutableStateOf<MailItem?>(null) }
    var composeOpen by remember { mutableStateOf(false) }
    var composeTo by remember { mutableStateOf("") }
    var composeSubject by remember { mutableStateOf("") }
    var deleteTarget by remember { mutableStateOf<MailItem?>(null) }
    var deleting by remember { mutableStateOf(false) }

    BackHandler(
        enabled = openedMail != null && !composeOpen && deleteTarget == null,
    ) {
        openedMail = null
    }

    LaunchedEffect(api, refreshKey) {
        loading = true
        error = null
        try {
            overview = api.mailbox()
        } catch (throwable: Throwable) {
            error = friendlyError(throwable, baseUrl)
        } finally {
            loading = false
        }
    }

    fun openMail(item: MailItem) {
        openedMail = item
        scope.launch {
            try {
                val fresh = api.getMail(item.id)
                if (openedMail?.id == fresh.id) {
                    openedMail = fresh
                }
                refreshKey++
            } catch (_: Throwable) {
                // Keep showing the cached content; a refresh will retry.
            }
        }
    }

    fun startCompose(to: String = "", subject: String = "") {
        composeTo = to
        composeSubject = subject
        composeOpen = true
    }

    fun deleteMail(item: MailItem) {
        if (deleting) return
        deleting = true
        scope.launch {
            try {
                api.deleteMail(item.id)
                Toast.makeText(context, "邮件已删除", Toast.LENGTH_SHORT).show()
                deleteTarget = null
                openedMail = null
                refreshKey++
            } catch (throwable: Throwable) {
                Toast.makeText(
                    context,
                    friendlyError(throwable, baseUrl),
                    Toast.LENGTH_LONG,
                ).show()
            } finally {
                deleting = false
            }
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(CampusBg),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding()
                .imePadding(),
        ) {
            val mail = openedMail
            if (mail == null) {
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxWidth()
                        .padding(horizontal = 20.dp)
                        .padding(top = 2.dp, bottom = 20.dp),
                ) {
                    SheetHeader(
                        title = "校园邮箱",
                        subtitle = "$username@$CAMPUS_MAIL_DOMAIN · 站内邮箱",
                        onRefresh = { refreshKey++ },
                    )
                Spacer(Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Row(
                        modifier = Modifier
                            .weight(1f)
                            .clip(RoundedCornerShape(16.dp))
                            .background(Color(0xFFF1F6F3))
                            .padding(4.dp),
                        horizontalArrangement = Arrangement.spacedBy(4.dp),
                    ) {
                        MailFolderTab(
                            label = if ((overview?.unread ?: 0) > 0) {
                                "收件箱 (${overview?.unread})"
                            } else {
                                "收件箱"
                            },
                            selected = tab == 0,
                            modifier = Modifier.weight(1f),
                            onClick = { tab = 0 },
                        )
                        MailFolderTab(
                            label = "已发送",
                            selected = tab == 1,
                            modifier = Modifier.weight(1f),
                            onClick = { tab = 1 },
                        )
                    }
                    Spacer(Modifier.width(8.dp))
                    Button(
                        onClick = { startCompose() },
                        shape = RoundedCornerShape(16.dp),
                        contentPadding = androidx.compose.foundation.layout.PaddingValues(
                            horizontal = 12.dp,
                            vertical = 6.dp,
                        ),
                        colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
                    ) {
                        Text("写邮件", fontSize = 12.sp, color = Color.White)
                    }
                }
                Spacer(Modifier.height(10.dp))
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .fillMaxWidth()
                        .verticalScroll(rememberScrollState()),
                ) {
                    when {
                        loading && overview == null -> LoadingBlock("正在加载邮箱…")
                        error != null -> ErrorBlock(error.orEmpty()) { refreshKey++ }
                        overview != null -> {
                            val data = overview!!
                            val list = if (tab == 0) data.inbox else data.sent
                            if (error != null) {
                                Text(error.orEmpty(), fontSize = 11.sp, color = CampusRed)
                            }
                            if (list.isEmpty()) {
                                EmptyBlock(
                                    icon = Icons.Rounded.Mail,
                                    title = if (tab == 0) "收件箱是空的" else "还没有发过邮件",
                                    subtitle = if (tab == 0) {
                                        "点击“写邮件”给同学写一封信吧"
                                    } else {
                                        "发出的邮件会保留在这里"
                                    },
                                    actionLabel = if (tab == 0) "写邮件" else null,
                                    onAction = if (tab == 0) {
                                        { startCompose() }
                                    } else {
                                        null
                                    },
                                )
                            } else {
                                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                    list.forEach { item ->
                                        MailCard(
                                            item = item,
                                            inbox = tab == 0,
                                            onClick = { openMail(item) },
                                        )
                                    }
                                }
                            }
                            Spacer(Modifier.height(12.dp))
                            Text(
                                text = "本邮箱为站内校园邮箱演示，只能与本站账号互相收发，不会发送到真实互联网邮箱。",
                                fontSize = 11.sp,
                                lineHeight = 17.sp,
                                color = CampusMuted,
                            )
                        }
                    }
                }
            }
            if (showNavBar) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 6.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    navBar()
                }
            }
        } else {
            MailDetailView(
                mail = mail,
                modifier = Modifier.weight(1f),
                onBack = { openedMail = null },
                onReply = {
                    if (mail.sender.username != "mailbot") {
                        val subject = (if (mail.subject.startsWith("Re:")) {
                            mail.subject
                        } else {
                            "Re: ${mail.subject}"
                        }).take(120)
                        startCompose(to = mail.sender.username, subject = subject)
                    }
                },
                onDelete = { deleteTarget = mail },
                onRefresh = { openMail(mail) },
            )
        }
    }
    }

    if (composeOpen) {
        ComposeMailDialog(
            api = api,
            baseUrl = baseUrl,
            initialTo = composeTo,
            initialSubject = composeSubject,
            onDismiss = { composeOpen = false },
            onSent = {
                composeOpen = false
                openedMail = null
                tab = 1
                refreshKey++
            },
        )
    }

    val target = deleteTarget
    if (target != null) {
        AlertDialog(
            onDismissRequest = { if (!deleting) deleteTarget = null },
            title = { Text("删除这封邮件？", fontWeight = FontWeight.Bold) },
            text = {
                Text(
                    text = "《${target.subject}》\n\n删除后将从当前账号的邮箱列表中移除。",
                    fontSize = 13.sp,
                    lineHeight = 20.sp,
                    color = CampusText,
                )
            },
            confirmButton = {
                Button(
                    onClick = { deleteMail(target) },
                    enabled = !deleting,
                    shape = RoundedCornerShape(18.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CampusRed),
                ) {
                    Text(if (deleting) "删除中…" else "确认删除", color = Color.White)
                }
            },
            dismissButton = {
                TextButton(
                    onClick = { deleteTarget = null },
                    enabled = !deleting,
                ) {
                    Text("取消", color = CampusMuted)
                }
            },
            containerColor = Color.White,
            shape = RoundedCornerShape(22.dp),
        )
    }
}

@Composable
private fun MailFolderTab(
    label: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(if (selected) Color.White else Color.Transparent)
            .clickable(onClick = onClick)
            .padding(vertical = 9.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = label,
            fontSize = 12.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            color = if (selected) CampusGreenDark else CampusMuted,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun MailCard(
    item: MailItem,
    inbox: Boolean,
    onClick: () -> Unit,
) {
    val unread = inbox && !item.isRead
    val person = if (inbox) item.sender else item.recipient
    val title = if (inbox) item.sender.displayName else "发给 ${item.recipient.displayName}"
    val preview = item.body.replace("\n", " ").trim()
    Surface(
        shape = RoundedCornerShape(17.dp),
        color = if (unread) Color(0xFFF2FAF5) else Color(0xFFF8FBF9),
        border = BorderStroke(
            1.dp,
            if (unread) Color(0xFFC8E6D4) else Color(0xFFE7F0EA),
        ),
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
    ) {
        Column(modifier = Modifier.padding(horizontal = 13.dp, vertical = 11.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (unread) {
                    Box(
                        modifier = Modifier
                            .size(7.dp)
                            .clip(CircleShape)
                            .background(CampusGreen),
                    )
                    Spacer(Modifier.width(6.dp))
                }
                Text(
                    text = title,
                    fontSize = 13.5.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusText,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.width(5.dp))
                Text(
                    text = "@${person.username}",
                    fontSize = 10.5.sp,
                    color = CampusMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                Text(
                    text = shortMailTime(item.createdAt),
                    fontSize = 10.sp,
                    color = CampusMuted,
                )
            }
            Spacer(Modifier.height(5.dp))
            Text(
                text = item.subject,
                fontSize = 14.sp,
                fontWeight = if (unread) FontWeight.Bold else FontWeight.SemiBold,
                color = CampusText,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(Modifier.height(3.dp))
            Text(
                text = preview,
                fontSize = 11.5.sp,
                color = CampusMuted,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            if (!inbox) {
                Spacer(Modifier.height(4.dp))
                Text(
                    text = if (item.isRead) "对方已读" else "对方未读",
                    fontSize = 10.5.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (item.isRead) CampusGreenDark else CampusMuted,
                )
            }
        }
    }
}

@Composable
private fun MailDetailView(
    mail: MailItem,
    modifier: Modifier = Modifier,
    onBack: () -> Unit,
    onReply: () -> Unit,
    onDelete: () -> Unit,
    onRefresh: () -> Unit,
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 20.dp)
            .padding(bottom = 18.dp),
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            IconButton(onClick = onBack) {
                Icon(
                    imageVector = Icons.Rounded.ArrowBack,
                    contentDescription = "返回邮件列表",
                    tint = CampusMuted,
                )
            }
            Text(
                text = "邮件详情",
                fontSize = 17.sp,
                fontWeight = FontWeight.Bold,
                color = CampusText,
                modifier = Modifier.weight(1f),
            )
            IconButton(onClick = onRefresh) {
                Icon(
                    imageVector = Icons.Rounded.Refresh,
                    contentDescription = "刷新邮件",
                    tint = CampusMuted,
                )
            }
        }
        Column(
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
                .verticalScroll(rememberScrollState()),
        ) {
            Text(
                text = mail.subject,
                fontSize = 22.sp,
                lineHeight = 29.sp,
                fontWeight = FontWeight.Bold,
                color = CampusText,
            )
            Spacer(Modifier.height(10.dp))
            Surface(
                shape = RoundedCornerShape(15.dp),
                color = Color(0xFFF8FBF9),
                border = BorderStroke(1.dp, Color(0xFFE7F0EA)),
            ) {
                Column(modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp)) {
                    MailContactLine("发件人", mail.sender)
                    Spacer(Modifier.height(5.dp))
                    MailContactLine("收件人", mail.recipient)
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = formatMailTime(mail.createdAt),
                        fontSize = 11.sp,
                        color = CampusMuted,
                    )
                }
            }
            Spacer(Modifier.height(14.dp))
            Text(
                text = mail.body,
                fontSize = 14.sp,
                lineHeight = 22.sp,
                color = CampusText,
            )
            Spacer(Modifier.height(18.dp))
            if (mail.sentByMe) {
                Text(
                    text = if (mail.isRead) {
                        "对方已读" + (mail.readAt?.let { " · ${formatMailTime(it)}" } ?: "")
                    } else {
                        "对方尚未阅读"
                    },
                    fontSize = 11.sp,
                    color = if (mail.isRead) CampusGreenDark else CampusMuted,
                )
            }
        }
        Spacer(Modifier.height(8.dp))
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.End,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (mail.sender.username != "mailbot" && !mail.sentByMe) {
                Button(
                    onClick = onReply,
                    shape = RoundedCornerShape(15.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CampusGreenLight),
                ) {
                    Text("回复", fontSize = 12.sp, color = CampusGreenDark)
                }
                Spacer(Modifier.width(8.dp))
            }
            TextButton(onClick = onDelete) {
                Text("删除邮件", fontSize = 12.sp, color = CampusRed)
            }
        }
    }
}

@Composable
private fun MailContactLine(label: String, person: AccountUser) {
    Row(verticalAlignment = Alignment.Top) {
        Text(
            text = label,
            fontSize = 10.5.sp,
            color = CampusMuted,
            modifier = Modifier.width(44.dp),
        )
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = person.displayName,
                fontSize = 12.sp,
                fontWeight = FontWeight.SemiBold,
                color = CampusText,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = "${person.username}@$CAMPUS_MAIL_DOMAIN",
                fontSize = 10.5.sp,
                color = CampusMuted,
            )
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ComposeMailDialog(
    api: CampusApi,
    baseUrl: String,
    initialTo: String,
    initialSubject: String,
    onDismiss: () -> Unit,
    onSent: (MailItem) -> Unit,
) {
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var to by remember { mutableStateOf(initialTo) }
    var subject by remember { mutableStateOf(initialSubject) }
    var body by remember { mutableStateOf("") }
    var sending by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<String?>(null) }
    var contactResults by remember { mutableStateOf<List<AccountUser>>(emptyList()) }
    var contactLoading by remember { mutableStateOf(false) }
    var contactError by remember { mutableStateOf<String?>(null) }
    val fieldColors = OutlinedTextFieldDefaults.colors(
        focusedBorderColor = CampusGreen,
        unfocusedBorderColor = CampusOutline,
        focusedLabelColor = CampusGreen,
        unfocusedLabelColor = CampusMuted,
        cursorColor = CampusGreen,
    )

    fun lookupContacts() {
        val query = to.trim()
        if (query.isEmpty() || query.contains("@") || contactLoading) return
        contactLoading = true
        contactError = null
        scope.launch {
            try {
                contactResults = api.searchUsers(query)
            } catch (throwable: Throwable) {
                contactError = friendlyError(throwable, baseUrl)
                contactResults = emptyList()
            } finally {
                contactLoading = false
            }
        }
    }

    fun submit() {
        if (sending) return
        val address = to.trim()
        val problem = when {
            address.isEmpty() -> "请填写收件人"
            subject.trim().isEmpty() -> "请填写邮件主题"
            subject.trim().length > 120 -> "邮件主题最多 120 个字符"
            body.trim().isEmpty() -> "请填写邮件正文"
            body.trim().length > 3000 -> "邮件正文最多 3000 个字符"
            else -> null
        }
        if (problem != null) {
            error = problem
            return
        }
        sending = true
        error = null
        scope.launch {
            try {
                val sent = api.sendMail(address, subject.trim(), body.trim())
                Toast.makeText(context, "邮件已发送", Toast.LENGTH_SHORT).show()
                onSent(sent)
            } catch (throwable: Throwable) {
                error = friendlyError(throwable, baseUrl)
            } finally {
                sending = false
            }
        }
    }

    AlertDialog(
        onDismissRequest = { if (!sending) onDismiss() },
        title = { Text("写邮件", fontWeight = FontWeight.Bold) },
        text = {
            Column(
                modifier = Modifier.verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                OutlinedTextField(
                    value = to,
                    onValueChange = {
                        if (it.length <= 120) {
                            to = it
                            contactResults = emptyList()
                            contactError = null
                        }
                    },
                    label = { Text("收件人", fontSize = 12.sp) },
                    placeholder = { Text("账号或 账号@campus.local", fontSize = 13.sp) },
                    singleLine = true,
                    enabled = !sending,
                    shape = RoundedCornerShape(14.dp),
                    colors = fieldColors,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email),
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        text = "输入账号或昵称后可查找同学",
                        fontSize = 10.5.sp,
                        color = CampusMuted,
                        modifier = Modifier.weight(1f),
                    )
                    TextButton(
                        onClick = { lookupContacts() },
                        enabled = !sending && !contactLoading && to.isNotBlank() && !to.contains("@"),
                    ) {
                        Text(
                            text = if (contactLoading) "查找中…" else "查找同学",
                            fontSize = 11.sp,
                            color = CampusGreenDark,
                        )
                    }
                }
                if (contactError != null) {
                    Text(contactError.orEmpty(), fontSize = 11.sp, color = CampusRed)
                }
                if (contactResults.isNotEmpty()) {
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(7.dp),
                        verticalArrangement = Arrangement.spacedBy(7.dp),
                    ) {
                        contactResults.take(6).forEach { user ->
                            Surface(
                                shape = RoundedCornerShape(11.dp),
                                color = CampusGreenLight,
                                border = BorderStroke(1.dp, Color(0xFFC8E6D4)),
                                modifier = Modifier.clickable(enabled = !sending) {
                                    to = user.username
                                    contactResults = emptyList()
                                    contactError = null
                                },
                            ) {
                                Text(
                                    text = "${user.displayName} · @${user.username}",
                                    fontSize = 11.sp,
                                    color = CampusGreenDark,
                                    modifier = Modifier.padding(horizontal = 9.dp, vertical = 6.dp),
                                )
                            }
                        }
                    }
                }
                OutlinedTextField(
                    value = subject,
                    onValueChange = { if (it.length <= 120) subject = it },
                    label = { Text("主题", fontSize = 12.sp) },
                    placeholder = { Text("这封邮件是关于什么的？", fontSize = 13.sp) },
                    singleLine = true,
                    enabled = !sending,
                    shape = RoundedCornerShape(14.dp),
                    colors = fieldColors,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = body,
                    onValueChange = { if (it.length <= 3000) body = it },
                    label = { Text("正文", fontSize = 12.sp) },
                    placeholder = { Text("写点什么吧…", fontSize = 13.sp) },
                    enabled = !sending,
                    minLines = 5,
                    maxLines = 10,
                    shape = RoundedCornerShape(14.dp),
                    colors = fieldColors,
                    modifier = Modifier.fillMaxWidth(),
                )
                Text(
                    text = "${body.length}/3000",
                    fontSize = 10.sp,
                    color = CampusMuted,
                )
                if (error != null) {
                    Text(error.orEmpty(), fontSize = 12.sp, color = CampusRed)
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { submit() },
                enabled = !sending,
                shape = RoundedCornerShape(18.dp),
                colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
            ) {
                if (sending) {
                    CircularProgressIndicator(
                        color = Color.White,
                        strokeWidth = 2.dp,
                        modifier = Modifier.size(15.dp),
                    )
                    Spacer(Modifier.width(6.dp))
                }
                Text(if (sending) "发送中…" else "发送", color = Color.White)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss, enabled = !sending) {
                Text("取消", color = CampusMuted)
            }
        },
        containerColor = Color.White,
        shape = RoundedCornerShape(22.dp),
    )
}

private fun shortMailTime(value: String): String {
    val normalized = value.replace("T", " ")
    return if (normalized.length >= 16) normalized.substring(0, 16) else normalized
}

private fun formatMailTime(value: String): String {
    val normalized = value.replace("T", " ")
    return if (normalized.length >= 16) normalized.substring(0, 16) else normalized
}
