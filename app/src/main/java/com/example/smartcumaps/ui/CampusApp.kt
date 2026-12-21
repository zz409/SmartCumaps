package com.example.smartcumaps.ui

import android.content.Context
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.GridView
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
import com.example.smartcumaps.data.ApiException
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
import kotlinx.coroutines.launch
import java.util.UUID
import java.util.concurrent.atomic.AtomicLong

private enum class ServiceSheet { Booking, Bookings, Timetable, Repair, RepairRecords, Library, LibraryLoans }

@Composable
fun CampusApp() {
    val context = LocalContext.current
    val prefs = remember {
        context.getSharedPreferences("smartcumaps_prefs", Context.MODE_PRIVATE)
    }
    var baseUrl by rememberSaveable {
        mutableStateOf(prefs.getString("base_url", null) ?: CampusApi.DEFAULT_BASE_URL)
    }
    val api = remember(baseUrl) { CampusApi(baseUrl) }

    var selectedTab by rememberSaveable { mutableIntStateOf(0) }
    var activeSheet by remember { mutableStateOf<ServiceSheet?>(null) }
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

    val snackbarHostState = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()

    val density = LocalDensity.current
    val imeVisible = WindowInsets.ime.getBottom(density) > 0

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

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(CampusBg),
    ) {
        when (selectedTab) {
            0 -> ServiceScreen(
                services = services,
                servicesLoading = servicesLoading,
                servicesError = servicesError,
                health = health,
                healthError = healthError,
                onOpenService = openService,
                onOpenAgent = { selectedTab = 1 },
                onOpenSettings = { showSettings = true },
                onRetry = { refreshKey++ },
            )

            else -> AgentScreen(
                health = health,
                healthLoading = healthLoading,
                healthError = healthError,
                messages = messages,
                busy = chatBusy,
                reserveForNavBar = !imeVisible,
                navBar = {
                    FloatingNavBar(
                        selectedTab = selectedTab,
                        onSelect = { selectedTab = it },
                    )
                },
                onSend = sendChat,
                onConfirm = confirmPending,
                onOpenLink = openAgentLink,
                onOpenSettings = { showSettings = true },
                onRetry = { refreshKey++ },
            )
        }

        if (!imeVisible && selectedTab == 0) {
            FloatingNavBar(
                selectedTab = selectedTab,
                onSelect = { selectedTab = it },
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

            null -> Unit
        }

        if (showSettings) {
            ServerSettingsDialog(
                baseUrl = baseUrl,
                health = health,
                healthLoading = healthLoading,
                healthError = healthError,
                onDismiss = { showSettings = false },
                onSave = { newUrl ->
                    val normalized = CampusApi.normalize(newUrl)
                    prefs.edit().putString("base_url", normalized).apply()
                    if (normalized != baseUrl) {
                        baseUrl = normalized
                        messages.clear()
                        messages.add(
                            ChatMessage(
                                id = nextMessageId.getAndIncrement(),
                                role = "assistant",
                                content = WELCOME_MESSAGE,
                            ),
                        )
                        sessionId = UUID.randomUUID().toString()
                    }
                    showSettings = false
                    refreshKey++
                },
            )
        }
    }
}

@Composable
private fun FloatingNavBar(
    selectedTab: Int,
    onSelect: (Int) -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier
            .width(224.dp)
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
                selected = selectedTab == 0,
                modifier = Modifier.weight(1f),
                onClick = { onSelect(0) },
            )
            NavItem(
                label = "助手",
                icon = Icons.Rounded.AutoAwesome,
                selected = selectedTab == 1,
                modifier = Modifier.weight(1f),
                onClick = { onSelect(1) },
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
            .padding(horizontal = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.Center,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = label,
            tint = tint,
            modifier = Modifier.size(20.dp),
        )
        Spacer(Modifier.width(6.dp))
        Text(
            text = label,
            color = tint,
            fontSize = 14.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
        )
    }
}
