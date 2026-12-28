package com.example.smartcumaps.ui

import android.content.Context
import android.content.SharedPreferences
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.ChatBubbleOutline
import androidx.compose.material.icons.rounded.GridView
import androidx.compose.material.icons.rounded.Mail
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material3.Icon
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.AgentLink
import com.example.smartcumaps.data.AccountUser
import com.example.smartcumaps.data.ApiException
import com.example.smartcumaps.data.AuthSession
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.ChatMessage
import com.example.smartcumaps.data.HealthInfo
import com.example.smartcumaps.data.ServiceItem
import com.example.smartcumaps.data.WELCOME_MESSAGE
import com.example.smartcumaps.data.defaultServices
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusBg
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.util.UUID
import java.util.concurrent.atomic.AtomicLong

private enum class ServiceSheet {
    Booking,
    Bookings,
    Timetable,
    Repair,
    RepairRecords,
    NetworkRepair,
    Library,
    LibraryLoans,
    LostFound,
    CampusCard,
    Shuttle,
    LibrarySeat,
}

private const val TAB_SERVICES = 0
private const val TAB_MESSAGES = 1
private const val TAB_MAIL = 2
private const val TAB_AGENT = 3
private const val TAB_PROFILE = 4

@Composable
fun CampusApp() {
    val context = LocalContext.current
    val prefs = remember {
        context.getSharedPreferences("smartcumaps_prefs", Context.MODE_PRIVATE)
    }
    var baseUrl by rememberSaveable {
        mutableStateOf(prefs.getString("base_url", null) ?: CampusApi.DEFAULT_BASE_URL)
    }
    val snackbarHostState = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()

    val storedToken = remember { prefs.getString(KEY_AUTH_TOKEN, null) }
    val storedUser = remember(storedToken) {
        if (storedToken.isNullOrBlank()) null else loadStoredUser(prefs)
    }
    var authToken by rememberSaveable { mutableStateOf(storedToken) }
    var currentUser by remember { mutableStateOf(storedUser) }
    var authNotice by remember { mutableStateOf<String?>(null) }
    var sessionExpiredSignal by remember { mutableIntStateOf(0) }

    val api = remember(baseUrl, authToken) {
        CampusApi(baseUrl, authToken) {
            scope.launch(Dispatchers.Main.immediate) { sessionExpiredSignal += 1 }
        }
    }

    var selectedTab by rememberSaveable { mutableIntStateOf(0) }
    var activeSheet by remember { mutableStateOf<ServiceSheet?>(null) }
    var messageTarget by rememberSaveable { mutableStateOf<String?>(null) }
    var showSettings by remember { mutableStateOf(false) }
    var refreshKey by remember { mutableIntStateOf(0) }

    var services by remember { mutableStateOf(defaultServices) }
    var servicesLoading by remember { mutableStateOf(true) }
    var servicesError by remember { mutableStateOf<String?>(null) }

    var health by remember { mutableStateOf<HealthInfo?>(null) }
    var healthLoading by remember { mutableStateOf(true) }
    var healthError by remember { mutableStateOf<String?>(null) }

    val messages = remember {
        mutableStateListOf(ChatMessage(id = 1L, role = "assistant", content = WELCOME_MESSAGE))
    }
    val nextMessageId = remember { AtomicLong(2L) }
    var sessionId by rememberSaveable { mutableStateOf(UUID.randomUUID().toString()) }
    var chatBusy by remember { mutableStateOf(false) }

    val density = LocalDensity.current
    val imeVisible = WindowInsets.ime.getBottom(density) > 0

    val signOut: (String?) -> Unit = { notice ->
        authToken = null
        currentUser = null
        authNotice = notice
        showSettings = false
        activeSheet = null
        selectedTab = 0
        chatBusy = false
        messages.clear()
        messages.add(ChatMessage(id = 1L, role = "assistant", content = WELCOME_MESSAGE))
        nextMessageId.set(2L)
        sessionId = UUID.randomUUID().toString()
        prefs.edit()
            .remove(KEY_AUTH_TOKEN)
            .remove(KEY_AUTH_USER_ID)
            .remove(KEY_AUTH_USERNAME)
            .remove(KEY_AUTH_DISPLAY_NAME)
            .remove(KEY_AUTH_CREATED_AT)
            .apply()
    }

    val onAuthenticated: (AuthSession) -> Unit = { session ->
        prefs.edit()
            .putString(KEY_AUTH_TOKEN, session.token)
            .putInt(KEY_AUTH_USER_ID, session.user.id)
            .putString(KEY_AUTH_USERNAME, session.user.username)
            .putString(KEY_AUTH_DISPLAY_NAME, session.user.displayName)
            .putString(KEY_AUTH_CREATED_AT, session.user.createdAt)
            .apply()
        authToken = session.token
        currentUser = session.user
        authNotice = null
        showSettings = false
        activeSheet = null
        selectedTab = 0
        chatBusy = false
        messages.clear()
        messages.add(ChatMessage(id = 1L, role = "assistant", content = WELCOME_MESSAGE))
        nextMessageId.set(2L)
        sessionId = UUID.randomUUID().toString()
        refreshKey++
    }

    val saveBaseUrl: (String) -> Unit = { newUrl ->
        val normalized = CampusApi.normalize(newUrl)
        prefs.edit().putString("base_url", normalized).apply()
        if (normalized != baseUrl) {
            val oldApi = api
            val hadAccount = authToken != null
            baseUrl = normalized
            if (hadAccount) {
                scope.launch { runCatching { oldApi.logout() } }
                signOut("服务器地址已更改，请重新登录")
            }
        }
        showSettings = false
        refreshKey++
    }

    val logout: () -> Unit = {
        val oldApi = api
        showSettings = false
        scope.launch { runCatching { oldApi.logout() } }
        signOut(null)
    }

    LaunchedEffect(api, authToken) {
        if (authToken.isNullOrBlank()) return@LaunchedEffect
        try {
            val fresh = api.me()
            if (currentUser != fresh) {
                currentUser = fresh
                saveStoredUser(prefs, fresh)
            }
        } catch (error: Throwable) {
            if (error is ApiException && error.code == 401) {
                signOut("登录已过期，请重新登录")
            }
        }
    }

    LaunchedEffect(sessionExpiredSignal) {
        if (sessionExpiredSignal > 0 && authToken != null) {
            signOut("登录已过期，请重新登录")
        }
    }

    LaunchedEffect(api, refreshKey) {
        healthLoading = true
        healthError = null
        try {
            health = api.health()
        } catch (error: Throwable) {
            health = null
            healthError = friendlyError(error, baseUrl)
        } finally {
            healthLoading = false
        }
    }

    LaunchedEffect(api, refreshKey) {
        servicesLoading = true
        servicesError = null
        try {
            val loaded = api.services()
            if (loaded.isEmpty()) {
                services = defaultServices
                servicesError = "服务列表为空，当前显示默认服务"
            } else {
                services = loaded
            }
        } catch (error: Throwable) {
            services = defaultServices
            servicesError = "服务列表加载失败，当前显示默认服务：" + friendlyError(error, baseUrl)
        } finally {
            servicesLoading = false
        }
    }

    val sendChat: (String) -> Unit = { raw ->
        val text = raw.trim()
        if (text.isNotEmpty() && !chatBusy) {
            chatBusy = true
            messages.add(
                ChatMessage(
                    id = nextMessageId.getAndIncrement(),
                    role = "user",
                    content = text,
                ),
            )
            scope.launch {
                try {
                    val response = api.chat(sessionId, text)
                    if (response.sessionId.isNotBlank()) {
                        sessionId = response.sessionId
                    }
                    messages.add(
                        ChatMessage(
                            id = nextMessageId.getAndIncrement(),
                            role = "assistant",
                            content = response.reply,
                            events = response.events,
                            pending = response.pendingAction,
                            pendingStatus = if (response.pendingAction != null) "pending" else "none",
                            warning = response.warning,
                            mode = response.mode,
                            link = response.link,
                        ),
                    )
                } catch (error: Throwable) {
                    messages.add(
                        ChatMessage(
                            id = nextMessageId.getAndIncrement(),
                            role = "error",
                            content = friendlyError(error, baseUrl),
                        ),
                    )
                } finally {
                    chatBusy = false
                }
            }
        }
    }

    val confirmPending: (Long, Boolean) -> Unit = { messageId, approved ->
        val index = messages.indexOfFirst { it.id == messageId }
        if (index >= 0 && !chatBusy) {
            val message = messages[index]
            val pending = message.pending
            if (pending != null && message.pendingStatus == "pending") {
                chatBusy = true
                messages[index] = message.copy(pendingStatus = "processing", pendingError = null)
                scope.launch {
                    try {
                        val result = api.confirm(sessionId, pending.id, approved)
                        val newStatus = when {
                            !result.approved || result.status == "cancelled" -> "cancelled"
                            result.status == "confirmed" -> "confirmed"
                            else -> "failed"
                        }
                        val currentIndex = messages.indexOfFirst { it.id == messageId }
                        if (currentIndex >= 0) {
                            messages[currentIndex] = messages[currentIndex].copy(
                                pendingStatus = newStatus,
                                pendingError = if (newStatus == "failed") result.reply else null,
                            )
                        }
                        messages.add(
                            ChatMessage(
                                id = nextMessageId.getAndIncrement(),
                                role = if (newStatus == "failed") "error" else "assistant",
                                content = result.reply,
                                link = result.link,
                            ),
                        )
                    } catch (error: Throwable) {
                        val currentIndex = messages.indexOfFirst { it.id == messageId }
                        if (currentIndex >= 0) {
                            val current = messages[currentIndex]
                            if (error is ApiException && (error.code == 404 || error.code == 409)) {
                                val text = friendlyError(error, baseUrl)
                                messages[currentIndex] = current.copy(
                                    pendingStatus = "failed",
                                    pendingError = text,
                                )
                                messages.add(
                                    ChatMessage(
                                        id = nextMessageId.getAndIncrement(),
                                        role = "error",
                                        content = text,
                                    ),
                                )
                            } else {
                                messages[currentIndex] = current.copy(
                                    pendingStatus = "pending",
                                    pendingError = friendlyError(error, baseUrl),
                                )
                            }
                        }
                    } finally {
                        chatBusy = false
                    }
                }
            }
        }
    }

    val openService: (String) -> Unit = { id ->
        when (id) {
            "classroom_booking" -> activeSheet = ServiceSheet.Booking
            "my_bookings" -> activeSheet = ServiceSheet.Bookings
            "timetable" -> activeSheet = ServiceSheet.Timetable
            "repair" -> activeSheet = ServiceSheet.Repair
            "repair_records" -> activeSheet = ServiceSheet.RepairRecords
            "library" -> activeSheet = ServiceSheet.Library
            "library_loans" -> activeSheet = ServiceSheet.LibraryLoans
            "network_repair" -> activeSheet = ServiceSheet.NetworkRepair
            "lost_found" -> activeSheet = ServiceSheet.LostFound
            "campus_card" -> activeSheet = ServiceSheet.CampusCard
            "shuttle" -> activeSheet = ServiceSheet.Shuttle
            "library_seat" -> activeSheet = ServiceSheet.LibrarySeat
            "messages" -> {
                messageTarget = null
                activeSheet = null
                selectedTab = TAB_MESSAGES
            }
            "campus_mail" -> {
                activeSheet = null
                selectedTab = TAB_MAIL
            }
            else -> {
                val service = services.firstOrNull { it.id == id }
                    ?: defaultServices.firstOrNull { it.id == id }
                val name = service?.name ?: "该服务"
                scope.launch {
                    snackbarHostState.showSnackbar("「$name」暂未接入，敬请期待")
                }
            }
        }
    }

    val openAgentLink: (AgentLink) -> Unit = { link ->
        selectedTab = 0
        openService(link.target)
    }

    val selectTab: (Int) -> Unit = { tab ->
        selectedTab = tab
        messageTarget = null
    }
    val tabNavBar: @Composable () -> Unit = {
        FloatingNavBar(selectedTab = selectedTab, onSelect = selectTab)
    }

    if (currentUser == null) {
        LoginScreen(
            api = api,
            baseUrl = baseUrl,
            health = health,
            healthLoading = healthLoading,
            healthError = healthError,
            initialNotice = authNotice,
            onAuthenticated = onAuthenticated,
            onOpenSettings = { showSettings = true },
        )
        if (showSettings) {
            ServerSettingsDialog(
                baseUrl = baseUrl,
                health = health,
                healthLoading = healthLoading,
                healthError = healthError,
                onDismiss = { showSettings = false },
                onSave = saveBaseUrl,
            )
        }
        return
    }
    val user = currentUser ?: return

    BackHandler(enabled = selectedTab != TAB_SERVICES) {
        selectedTab = TAB_SERVICES
        messageTarget = null
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(CampusBg),
    ) {
        when (selectedTab) {
            TAB_SERVICES -> ServiceScreen(
                services = services,
                servicesLoading = servicesLoading,
                servicesError = servicesError,
                health = health,
                healthError = healthError,
                user = user,
                onOpenService = openService,
                onOpenAgent = { selectedTab = TAB_AGENT },
                onOpenSettings = { showSettings = true },
                onRetry = { refreshKey++ },
            )

            TAB_MESSAGES -> MessagesScreen(
                api = api,
                baseUrl = baseUrl,
                initialPeerUsername = messageTarget,
                onTargetConsumed = { messageTarget = null },
                showNavBar = !imeVisible,
                navBar = tabNavBar,
            )

            TAB_MAIL -> MailScreen(
                api = api,
                baseUrl = baseUrl,
                username = user.username,
                showNavBar = !imeVisible,
                navBar = tabNavBar,
            )

            TAB_PROFILE -> ProfileScreen(
                user = user,
                baseUrl = baseUrl,
                showNavBar = !imeVisible,
                navBar = tabNavBar,
                onOpenSettings = { showSettings = true },
                onOpenMessages = { selectTab(TAB_MESSAGES) },
                onOpenMail = { selectTab(TAB_MAIL) },
                onLogout = logout,
            )

            else -> AgentScreen(
                health = health,
                healthLoading = healthLoading,
                healthError = healthError,
                messages = messages,
                busy = chatBusy,
                reserveForNavBar = !imeVisible,
                navBar = tabNavBar,
                onSend = sendChat,
                onConfirm = confirmPending,
                onOpenLink = openAgentLink,
                onOpenSettings = { showSettings = true },
                onRetry = { refreshKey++ },
            )
        }

        if (!imeVisible && selectedTab == TAB_SERVICES) {
            FloatingNavBar(
                selectedTab = selectedTab,
                onSelect = selectTab,
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .navigationBarsPadding()
                    .padding(vertical = 10.dp),
            )
        }

        SnackbarHost(
            hostState = snackbarHostState,
            modifier = Modifier
                .align(Alignment.BottomCenter)
                .navigationBarsPadding()
                .padding(bottom = 86.dp, start = 16.dp, end = 16.dp),
        )

        when (activeSheet) {
            ServiceSheet.Booking -> ClassroomBookingSheet(
                api = api,
                baseUrl = baseUrl,
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.Bookings -> MyBookingsSheet(
                api = api,
                baseUrl = baseUrl,
                onOpenBooking = { activeSheet = ServiceSheet.Booking },
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.Timetable -> TimetableSheet(
                api = api,
                baseUrl = baseUrl,
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.Repair -> RepairSheet(
                api = api,
                baseUrl = baseUrl,
                initialTab = 0,
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.RepairRecords -> RepairSheet(
                api = api,
                baseUrl = baseUrl,
                initialTab = 1,
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.Library -> LibrarySheet(
                api = api,
                baseUrl = baseUrl,
                initialTab = 0,
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.LibraryLoans -> LibrarySheet(
                api = api,
                baseUrl = baseUrl,
                initialTab = 1,
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.NetworkRepair -> RepairSheet(
                api = api,
                baseUrl = baseUrl,
                initialTab = 0,
                preferredOptionId = "network",
                sheetTitle = "网络故障报修",
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.LostFound -> LostFoundSheet(
                api = api,
                baseUrl = baseUrl,
                onMessageUser = { username ->
                    messageTarget = username
                    activeSheet = null
                    selectedTab = TAB_MESSAGES
                },
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.CampusCard -> CampusCardSheet(
                api = api,
                baseUrl = baseUrl,
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.Shuttle -> ShuttleSheet(
                api = api,
                baseUrl = baseUrl,
                onDismiss = { activeSheet = null },
            )

            ServiceSheet.LibrarySeat -> LibrarySeatSheet(
                api = api,
                baseUrl = baseUrl,
                onDismiss = { activeSheet = null },
            )

            null -> Unit
        }

        if (showSettings) {
            ServerSettingsDialog(
                baseUrl = baseUrl,
                health = health,
                healthLoading = healthLoading,
                healthError = healthError,
                onDismiss = { showSettings = false },
                onSave = saveBaseUrl,
                account = user,
                onLogout = logout,
            )
        }
    }
}

private const val KEY_AUTH_TOKEN = "auth_token"
private const val KEY_AUTH_USER_ID = "auth_user_id"
private const val KEY_AUTH_USERNAME = "auth_username"
private const val KEY_AUTH_DISPLAY_NAME = "auth_display_name"
private const val KEY_AUTH_CREATED_AT = "auth_created_at"

private fun loadStoredUser(prefs: SharedPreferences): AccountUser? {
    val id = prefs.getInt(KEY_AUTH_USER_ID, -1)
    val username = prefs.getString(KEY_AUTH_USERNAME, null)
    val displayName = prefs.getString(KEY_AUTH_DISPLAY_NAME, null)
    if (id <= 0 || username.isNullOrBlank() || displayName.isNullOrBlank()) return null
    val createdAt = prefs.getString(KEY_AUTH_CREATED_AT, "") ?: ""
    return AccountUser(
        id = id,
        username = username,
        displayName = displayName,
        createdAt = createdAt,
    )
}

private fun saveStoredUser(prefs: SharedPreferences, user: AccountUser) {
    prefs.edit()
        .putInt(KEY_AUTH_USER_ID, user.id)
        .putString(KEY_AUTH_USERNAME, user.username)
        .putString(KEY_AUTH_DISPLAY_NAME, user.displayName)
        .putString(KEY_AUTH_CREATED_AT, user.createdAt)
        .apply()
}

@Composable
private fun FloatingNavBar(
    selectedTab: Int,
    onSelect: (Int) -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier
            .padding(horizontal = 10.dp)
            .fillMaxWidth()
            .height(60.dp),
        shape = RoundedCornerShape(30.dp),
        color = Color.White,
        shadowElevation = 14.dp,
    ) {
        Row(
            modifier = Modifier
                .fillMaxSize()
                .padding(6.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            NavItem(
                label = "服务",
                icon = Icons.Rounded.GridView,
                selected = selectedTab == TAB_SERVICES,
                modifier = Modifier.weight(1f),
                onClick = { onSelect(TAB_SERVICES) },
            )
            NavItem(
                label = "消息",
                icon = Icons.Rounded.ChatBubbleOutline,
                selected = selectedTab == TAB_MESSAGES,
                modifier = Modifier.weight(1f),
                onClick = { onSelect(TAB_MESSAGES) },
            )
            NavItem(
                label = "邮箱",
                icon = Icons.Rounded.Mail,
                selected = selectedTab == TAB_MAIL,
                modifier = Modifier.weight(1f),
                onClick = { onSelect(TAB_MAIL) },
            )
            NavItem(
                label = "助手",
                icon = Icons.Rounded.AutoAwesome,
                selected = selectedTab == TAB_AGENT,
                modifier = Modifier.weight(1f),
                onClick = { onSelect(TAB_AGENT) },
            )
            NavItem(
                label = "我的",
                icon = Icons.Rounded.Person,
                selected = selectedTab == TAB_PROFILE,
                modifier = Modifier.weight(1f),
                onClick = { onSelect(TAB_PROFILE) },
            )
        }
    }
}

@Composable
private fun NavItem(
    label: String,
    icon: ImageVector,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    val tint = if (selected) CampusGreenDark else CampusMuted
    Row(
        modifier = modifier
            .fillMaxHeight()
            .clip(RoundedCornerShape(24.dp))
            .background(if (selected) CampusGreenLight else Color.Transparent)
            .clickable(onClick = onClick)
            .padding(horizontal = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Center,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = label,
            tint = tint,
            modifier = Modifier.size(20.dp),
        )
        Spacer(Modifier.width(3.dp))
        Text(
            text = label,
            color = tint,
            fontSize = 13.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
        )
    }
}
