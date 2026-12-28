package com.example.smartcumaps.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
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
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Mail
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Search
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
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.AccountUser
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.ConversationSummary
import com.example.smartcumaps.data.DirectMessage
import com.example.smartcumaps.data.MessageThread
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusBg
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

@Composable
fun MessagesScreen(
    api: CampusApi,
    baseUrl: String,
    initialPeerUsername: String? = null,
    onTargetConsumed: () -> Unit = {},
    showNavBar: Boolean = true,
    navBar: @Composable () -> Unit = {},
) {
    var selectedPeerUsername by rememberSaveable {
        mutableStateOf(initialPeerUsername)
    }

    LaunchedEffect(initialPeerUsername) {
        if (!initialPeerUsername.isNullOrBlank()) {
            selectedPeerUsername = initialPeerUsername
            onTargetConsumed()
        }
    }

    BackHandler(enabled = selectedPeerUsername != null) {
        selectedPeerUsername = null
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
            val peerUsername = selectedPeerUsername
            if (peerUsername == null) {
                ConversationListContent(
                    api = api,
                    baseUrl = baseUrl,
                    onOpenPeer = { selectedPeerUsername = it },
                    modifier = Modifier.weight(1f),
                )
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
                key(peerUsername) {
                    ChatContent(
                        api = api,
                        baseUrl = baseUrl,
                        peerUsername = peerUsername,
                        onBack = { selectedPeerUsername = null },
                        modifier = Modifier.weight(1f),
                    )
                }
            }
        }
    }
}

@Composable
private fun ConversationListContent(
    api: CampusApi,
    baseUrl: String,
    onOpenPeer: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val scope = rememberCoroutineScope()
    var conversations by remember { mutableStateOf<List<ConversationSummary>>(emptyList()) }
    var unreadTotal by remember { mutableIntStateOf(0) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }
    var query by rememberSaveable { mutableStateOf("") }
    var searchResults by remember { mutableStateOf<List<AccountUser>>(emptyList()) }
    var hasSearched by remember { mutableStateOf(false) }
    var searchLoading by remember { mutableStateOf(false) }
    var searchError by remember { mutableStateOf<String?>(null) }

    fun search() {
        val text = query.trim()
        if (text.isEmpty() || searchLoading) {
            if (text.isEmpty()) hasSearched = false
            return
        }
        searchLoading = true
        searchError = null
        scope.launch {
            try {
                searchResults = api.searchUsers(text)
                hasSearched = true
            } catch (throwable: Throwable) {
                searchError = friendlyError(throwable, baseUrl)
                searchResults = emptyList()
                hasSearched = true
            } finally {
                searchLoading = false
            }
        }
    }

    LaunchedEffect(api, refreshKey) {
        loading = true
        error = null
        try {
            val loaded = api.conversations()
            conversations = loaded.conversations
            unreadTotal = loaded.unreadTotal
        } catch (throwable: Throwable) {
            error = friendlyError(throwable, baseUrl)
        } finally {
            loading = false
        }
    }

    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 20.dp)
            .padding(bottom = 20.dp),
    ) {
        SheetHeader(
            title = "消息",
            subtitle = if (unreadTotal > 0) {
                "有 $unreadTotal 条未读私信 · 和同学一对一聊天"
            } else {
                "和同学一对一聊天"
            },
            onRefresh = { refreshKey++ },
        )
        Spacer(Modifier.height(10.dp))
        OutlinedTextField(
            value = query,
            onValueChange = {
                query = it
                if (it.isBlank()) {
                    hasSearched = false
                    searchResults = emptyList()
                    searchError = null
                }
            },
            modifier = Modifier.fillMaxWidth(),
            singleLine = true,
            placeholder = { Text("按账号或昵称找同学", fontSize = 13.sp) },
            shape = RoundedCornerShape(16.dp),
            trailingIcon = {
                IconButton(onClick = { search() }, enabled = !searchLoading) {
                    if (searchLoading) {
                        CircularProgressIndicator(
                            color = CampusGreen,
                            strokeWidth = 2.dp,
                            modifier = Modifier.size(18.dp),
                        )
                    } else {
                        Icon(
                            imageVector = Icons.Rounded.Search,
                            contentDescription = "搜索用户",
                            tint = CampusGreenDark,
                        )
                    }
                }
            },
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            keyboardActions = KeyboardActions(onSearch = { search() }),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = CampusGreen,
                unfocusedBorderColor = CampusOutline,
                cursorColor = CampusGreen,
            ),
        )
        if (searchError != null) {
            Spacer(Modifier.height(4.dp))
            Text(searchError.orEmpty(), fontSize = 12.sp, color = CampusRed)
        }
        Column(
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(top = 10.dp),
        ) {
            if (searchResults.isNotEmpty()) {
                Text(
                    text = "搜索结果",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusText,
                )
                Spacer(Modifier.height(6.dp))
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    searchResults.forEach { user ->
                        SearchUserCard(user = user, onOpen = { onOpenPeer(user.username) })
                    }
                }
                Spacer(Modifier.height(14.dp))
            } else if (hasSearched && !searchLoading) {
                Text(
                    text = "没有找到相关账号，试试更完整的账号或昵称",
                    fontSize = 12.sp,
                    color = CampusMuted,
                )
                Spacer(Modifier.height(10.dp))
            }

            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    text = "最近会话",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusText,
                )
                if (unreadTotal > 0) {
                    Spacer(Modifier.width(6.dp))
                    Text(
                        text = "$unreadTotal 条未读",
                        fontSize = 11.sp,
                        color = CampusGreenDark,
                    )
                }
            }
            Spacer(Modifier.height(6.dp))
            when {
                loading -> LoadingBlock("正在加载私信…")
                error != null -> ErrorBlock(error.orEmpty()) { refreshKey++ }
                conversations.isEmpty() -> EmptyBlock(
                    icon = Icons.Rounded.Mail,
                    title = "还没有私信",
                    subtitle = "在上方搜索同学的账号或昵称，开始第一段对话",
                )
                else -> {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        conversations.forEach { item ->
                            ConversationCard(
                                item = item,
                                onClick = { onOpenPeer(item.peer.username) },
                            )
                        }
                    }
                }
            }
            Spacer(Modifier.height(8.dp))
            Text(
                text = "私信只有你和对方可以看到；打开会话后会更新已读状态。",
                fontSize = 11.sp,
                lineHeight = 17.sp,
                color = CampusMuted,
            )
        }
    }
}

@Composable
private fun SearchUserCard(
    user: AccountUser,
    onOpen: () -> Unit,
) {
    Surface(
        shape = RoundedCornerShape(16.dp),
        color = Color(0xFFF8FBF9),
        border = BorderStroke(1.dp, Color(0xFFE7F0EA)),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            PeerAvatar(user.displayName, 38.dp)
            Spacer(Modifier.width(9.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = user.displayName,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusText,
                )
                Text(text = "@${user.username}", fontSize = 11.sp, color = CampusMuted)
            }
            Button(
                onClick = onOpen,
                shape = RoundedCornerShape(16.dp),
                contentPadding = PaddingValues(horizontal = 13.dp, vertical = 6.dp),
                colors = ButtonDefaults.buttonColors(containerColor = CampusGreenLight),
            ) {
                Text("发私信", fontSize = 12.sp, color = CampusGreenDark)
            }
        }
    }
}

@Composable
private fun ConversationCard(
    item: ConversationSummary,
    onClick: () -> Unit,
) {
    Surface(
        shape = RoundedCornerShape(17.dp),
        color = if (item.unreadCount > 0) Color(0xFFF2FAF5) else Color(0xFFF8FBF9),
        border = BorderStroke(
            1.dp,
            if (item.unreadCount > 0) Color(0xFFC8E6D4) else Color(0xFFE7F0EA),
        ),
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 11.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            PeerAvatar(item.peer.displayName, 44.dp)
            Spacer(Modifier.width(10.dp))
            Column(modifier = Modifier.weight(1f)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        text = item.peer.displayName,
                        fontSize = 14.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusText,
                    )
                    Spacer(Modifier.width(5.dp))
                    Text(
                        text = "@${item.peer.username}",
                        fontSize = 10.5.sp,
                        color = CampusMuted,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
                Spacer(Modifier.height(3.dp))
                Text(
                    text = (if (item.lastMessage.mine) "我：" else "") + item.lastMessage.content,
                    fontSize = 12.sp,
                    color = if (item.unreadCount > 0) CampusText else CampusMuted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = shortMessageTime(item.lastMessage.createdAt),
                    fontSize = 10.sp,
                    color = CampusMuted,
                )
            }
            if (item.unreadCount > 0) {
                Spacer(Modifier.width(8.dp))
                Box(
                    modifier = Modifier
                        .clip(CircleShape)
                        .background(CampusGreen)
                        .padding(horizontal = 7.dp, vertical = 3.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(
                        text = if (item.unreadCount > 99) "99+" else item.unreadCount.toString(),
                        fontSize = 10.sp,
                        fontWeight = FontWeight.Bold,
                        color = Color.White,
                    )
                }
            }
        }
    }
}

@Composable
private fun ChatContent(
    api: CampusApi,
    baseUrl: String,
    peerUsername: String,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val scope = rememberCoroutineScope()
    var thread by remember { mutableStateOf<MessageThread?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }
    var input by rememberSaveable { mutableStateOf("") }
    var sending by remember { mutableStateOf(false) }
    var sendError by remember { mutableStateOf<String?>(null) }
    val listState = rememberLazyListState()
    val messages = thread?.messages ?: emptyList()

    fun send() {
        val text = input.trim()
        if (text.isEmpty() || sending) return
        sending = true
        sendError = null
        scope.launch {
            try {
                val sent = api.sendMessage(peerUsername, text)
                input = ""
                val current = thread
                if (current != null) {
                    thread = current.copy(messages = current.messages + sent)
                } else {
                    refreshKey++
                }
            } catch (throwable: Throwable) {
                sendError = friendlyError(throwable, baseUrl)
            } finally {
                sending = false
            }
        }
    }

    LaunchedEffect(api, peerUsername, refreshKey) {
        loading = true
        error = null
        try {
            val loaded = api.messageThread(peerUsername)
            thread = loaded
            if (loaded.messages.any { !it.mine && it.readAt == null }) {
                try {
                    api.markConversationRead(peerUsername)
                } catch (_: Throwable) {
                    // The message thread is still readable if the read receipt fails.
                }
            }
        } catch (throwable: Throwable) {
            error = friendlyError(throwable, baseUrl)
        } finally {
            loading = false
        }
    }

    LaunchedEffect(api, peerUsername) {
        while (true) {
            delay(4000)
            try {
                val fresh = api.messageThread(peerUsername)
                val current = thread
                if (current == null ||
                    fresh.messages != current.messages ||
                    fresh.peer != current.peer
                ) {
                    thread = fresh
                }
                if (fresh.messages.any { !it.mine && it.readAt == null }) {
                    try {
                        api.markConversationRead(peerUsername)
                    } catch (_: Throwable) {
                        // The next poll will try again.
                    }
                }
            } catch (_: Throwable) {
                // Keep the last good thread; the next poll retries.
            }
        }
    }

    LaunchedEffect(thread?.messages?.lastOrNull()?.id) {
        if (messages.isNotEmpty()) {
            listState.animateScrollToItem(messages.lastIndex)
        }
    }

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
                    contentDescription = "返回会话列表",
                    tint = CampusMuted,
                )
            }
            PeerAvatar(thread?.peer?.displayName ?: peerUsername, 38.dp)
            Spacer(Modifier.width(8.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = thread?.peer?.displayName ?: peerUsername,
                    fontSize = 16.sp,
                    fontWeight = FontWeight.Bold,
                    color = CampusText,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Text(
                    text = "@${thread?.peer?.username ?: peerUsername}",
                    fontSize = 11.sp,
                    color = CampusMuted,
                )
            }
            IconButton(onClick = { refreshKey++ }) {
                Icon(
                    imageVector = Icons.Rounded.Refresh,
                    contentDescription = "刷新私信",
                    tint = CampusMuted,
                )
            }
        }
        when {
            loading && thread == null -> LoadingBlock("正在加载私信…")
            error != null && thread == null -> ErrorBlock(error.orEmpty()) { refreshKey++ }
            thread != null -> {
                if (error != null) {
                    Text(error.orEmpty(), fontSize = 11.sp, color = CampusRed)
                }
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .weight(1f),
                ) {
                    if (messages.isEmpty()) {
                        Column(
                            modifier = Modifier.fillMaxSize(),
                            verticalArrangement = Arrangement.Center,
                            horizontalAlignment = Alignment.CenterHorizontally,
                        ) {
                            PeerAvatar(thread?.peer?.displayName ?: peerUsername, 54.dp)
                            Spacer(Modifier.height(10.dp))
                            Text(
                                text = "还没有消息",
                                fontSize = 14.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = CampusText,
                            )
                            Spacer(Modifier.height(4.dp))
                            Text(
                                text = "发一句问候，开始你们的第一段私信吧",
                                fontSize = 12.sp,
                                color = CampusMuted,
                            )
                        }
                    } else {
                        LazyColumn(
                            state = listState,
                            modifier = Modifier.fillMaxSize(),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                            contentPadding = PaddingValues(vertical = 8.dp),
                        ) {
                            items(messages, key = { it.id }) { message ->
                                MessageBubble(message)
                            }
                        }
                    }
                }
                if (sendError != null) {
                    Text(sendError.orEmpty(), fontSize = 12.sp, color = CampusRed)
                    Spacer(Modifier.height(4.dp))
                }
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.Bottom,
                ) {
                    OutlinedTextField(
                        value = input,
                        onValueChange = { if (it.length <= 500) input = it },
                        modifier = Modifier.weight(1f),
                        enabled = !sending,
                        placeholder = { Text("输入私信…", fontSize = 13.sp) },
                        shape = RoundedCornerShape(18.dp),
                        maxLines = 4,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                        keyboardActions = KeyboardActions(onSend = { send() }),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = CampusGreen,
                            unfocusedBorderColor = CampusOutline,
                            cursorColor = CampusGreen,
                        ),
                    )
                    Spacer(Modifier.width(8.dp))
                    Button(
                        onClick = { send() },
                        enabled = !sending && input.isNotBlank(),
                        shape = RoundedCornerShape(18.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
                    ) {
                        if (sending) {
                            CircularProgressIndicator(
                                color = Color.White,
                                strokeWidth = 2.dp,
                                modifier = Modifier.size(15.dp),
                            )
                        } else {
                            Text("发送", color = Color.White, fontSize = 13.sp)
                        }
                    }
                }
                Text(
                    text = "${input.length}/500",
                    fontSize = 10.sp,
                    color = CampusMuted,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 2.dp),
                )
            }
        }
    }
}

@Composable
private fun MessageBubble(message: DirectMessage) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (message.mine) Arrangement.End else Arrangement.Start,
    ) {
        Surface(
            shape = RoundedCornerShape(
                topStart = 16.dp,
                topEnd = 16.dp,
                bottomStart = if (message.mine) 16.dp else 4.dp,
                bottomEnd = if (message.mine) 4.dp else 16.dp,
            ),
            color = if (message.mine) CampusGreen else Color(0xFFF1F5F2),
            modifier = Modifier.widthIn(max = 286.dp),
        ) {
            Column(modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp)) {
                Text(
                    text = message.content,
                    fontSize = 14.sp,
                    lineHeight = 20.sp,
                    color = if (message.mine) Color.White else CampusText,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    text = shortMessageTime(message.createdAt) +
                        if (message.mine) (if (message.readAt != null) " · 已读" else " · 已送达") else "",
                    fontSize = 9.sp,
                    color = if (message.mine) Color.White.copy(alpha = 0.72f) else CampusMuted,
                )
            }
        }
    }
}

@Composable
private fun PeerAvatar(name: String, size: Dp) {
    Box(
        modifier = Modifier
            .size(size)
            .clip(CircleShape)
            .background(Color(0xFFDDF2E5)),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = name.trim().take(1).ifBlank { "?" },
            fontSize = (size.value * 0.4f).sp,
            fontWeight = FontWeight.Bold,
            color = CampusGreenDark,
        )
    }
}

private fun shortMessageTime(value: String): String {
    val normalized = value.replace("T", " ")
    return if (normalized.length >= 16) normalized.substring(0, 16) else normalized
}
