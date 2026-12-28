package com.example.smartcumaps.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AccountBalance
import androidx.compose.material.icons.rounded.Apartment
import androidx.compose.material.icons.rounded.Apps
import androidx.compose.material.icons.rounded.ArrowForward
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Bolt
import androidx.compose.material.icons.rounded.Build
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.Campaign
import androidx.compose.material.icons.rounded.Cancel
import androidx.compose.material.icons.rounded.CloudOff
import androidx.compose.material.icons.rounded.DirectionsBus
import androidx.compose.material.icons.rounded.EventAvailable
import androidx.compose.material.icons.rounded.EventSeat
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.Inventory2
import androidx.compose.material.icons.rounded.Mail
import androidx.compose.material.icons.rounded.MeetingRoom
import androidx.compose.material.icons.rounded.MenuBook
import androidx.compose.material.icons.rounded.School
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Wallet
import androidx.compose.material.icons.rounded.Wifi
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.HealthInfo
import com.example.smartcumaps.data.AccountUser
import com.example.smartcumaps.data.ServiceItem
import com.example.smartcumaps.ui.theme.CampusBlue
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOrange
import com.example.smartcumaps.ui.theme.CampusPurple
import com.example.smartcumaps.ui.theme.CampusText

@Composable
fun ServiceScreen(
    services: List<ServiceItem>,
    servicesLoading: Boolean,
    servicesError: String?,
    health: HealthInfo?,
    healthError: String?,
    user: AccountUser,
    onOpenService: (String) -> Unit,
    onOpenAgent: () -> Unit,
    onOpenSettings: () -> Unit,
    onRetry: () -> Unit,
) {
    var query by rememberSaveable { mutableStateOf("") }
    val trimmedQuery = query.trim()
    val filtered = remember(services, trimmedQuery) {
        if (trimmedQuery.isEmpty()) {
            services
        } else {
            services.filter {
                it.name.contains(trimmedQuery, ignoreCase = true) ||
                    it.subtitle.contains(trimmedQuery, ignoreCase = true)
            }
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(Color(0xFFF4F7F5)),
    ) {
        ServiceHeader(onOpenSettings = onOpenSettings)
        Column(
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(bottom = 112.dp),
        ) {
            HeroSection(
                query = query,
                onQueryChange = { query = it },
                onOpenService = onOpenService,
                onOpenAgent = onOpenAgent,
                displayName = user.displayName,
            )
            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .offset(y = (-18).dp),
                shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp),
                color = Color.White,
            ) {
                Column(
                    modifier = Modifier.padding(start = 18.dp, end = 18.dp, top = 22.dp, bottom = 12.dp),
                ) {
                    if (healthError != null) {
                        StatusStrip(
                            title = "服务端未连接",
                            message = healthError,
                            icon = Icons.Rounded.CloudOff,
                            onClick = onRetry,
                        )
                    } else if (health != null && health.mode == "fallback") {
                        StatusStrip(
                            title = "本地模型未就绪，助手将使用规则模式",
                            message = "请启动 Ollama 并拉取模型 ${health.model}，然后点击重试",
                            icon = Icons.Rounded.Info,
                            onClick = onRetry,
                        )
                    }

                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = if (trimmedQuery.isEmpty()) "我的常用" else "搜索结果",
                            fontSize = 17.sp,
                            fontWeight = FontWeight.Bold,
                            color = CampusText,
                        )
                        Spacer(Modifier.weight(1f))
                        Text(
                            text = if (trimmedQuery.isEmpty()) "${filtered.size} 项服务" else "${filtered.size} 个结果",
                            fontSize = 11.sp,
                            color = CampusMuted,
                        )
                    }
                    if (servicesError != null && healthError == null) {
                        Spacer(Modifier.height(6.dp))
                        Text(
                            text = servicesError,
                            fontSize = 11.sp,
                            color = CampusOrange,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                    }
                    Spacer(Modifier.height(10.dp))

                    when {
                        servicesLoading && services.isEmpty() -> {
                            Box(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(150.dp),
                                contentAlignment = Alignment.Center,
                            ) {
                                CircularProgressIndicator(color = CampusGreen, strokeWidth = 3.dp)
                            }
                        }

                        filtered.isEmpty() -> {
                            Column(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(vertical = 32.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                            ) {
                                Icon(
                                    imageVector = Icons.Rounded.Search,
                                    contentDescription = null,
                                    tint = CampusMuted.copy(alpha = 0.6f),
                                    modifier = Modifier.size(32.dp),
                                )
                                Spacer(Modifier.height(8.dp))
                                Text("没有找到相关服务", fontSize = 14.sp, color = CampusText)
                                Spacer(Modifier.height(4.dp))
                                Text(
                                    "换个关键词试试，比如“教室”或“课表”",
                                    fontSize = 12.sp,
                                    color = CampusMuted,
                                )
                            }
                        }

                        else -> {
                            val rows = filtered.chunked(4)
                            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                rows.forEach { row ->
                                    Row(modifier = Modifier.fillMaxWidth()) {
                                        row.forEach { service ->
                                            ServiceTile(
                                                service = service,
                                                modifier = Modifier.weight(1f),
                                                onClick = { onOpenService(service.id) },
                                            )
                                        }
                                        repeat(4 - row.size) {
                                            Spacer(Modifier.weight(1f))
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
            AiBanner(
                modifier = Modifier
                    .padding(horizontal = 16.dp)
                    .offset(y = (-6).dp),
                onOpenAgent = onOpenAgent,
            )
            Text(
                text = "Smart Cumaps · 校园服务与智能助手",
                fontSize = 11.sp,
                color = CampusMuted,
                textAlign = TextAlign.Center,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 14.dp),
            )
        }
    }
}

@Composable
private fun ServiceHeader(onOpenSettings: () -> Unit) {
    Surface(color = Color.White) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .statusBarsPadding()
                .padding(horizontal = 16.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier
                    .size(46.dp)
                    .clip(RoundedCornerShape(14.dp))
                    .background(CampusGreenLight),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = "师大",
                    color = CampusGreenDark,
                    fontWeight = FontWeight.Bold,
                    fontSize = 14.sp,
                )
            }
            Spacer(Modifier.width(10.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "工作台",
                    fontSize = 21.sp,
                    fontWeight = FontWeight.Bold,
                    color = CampusText,
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = Icons.Rounded.School,
                        contentDescription = null,
                        tint = CampusMuted,
                        modifier = Modifier.size(12.dp),
                    )
                    Spacer(Modifier.width(3.dp))
                    Text("杭州师范大学", fontSize = 11.sp, color = CampusMuted)
                }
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
                    contentDescription = "设置",
                    tint = CampusMuted,
                    modifier = Modifier.size(21.dp),
                )
            }
        }
    }
}

@Composable
private fun HeroSection(
    query: String,
    onQueryChange: (String) -> Unit,
    onOpenService: (String) -> Unit,
    onOpenAgent: () -> Unit,
    displayName: String,
) {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .background(
                Brush.linearGradient(
                    colors = listOf(Color(0xFF278F59), Color(0xFF5CBC8E)),
                    start = Offset.Zero,
                    end = Offset(1200f, 900f),
                ),
            )
            .padding(start = 18.dp, end = 18.dp, top = 16.dp, bottom = 40.dp),
    ) {
        Column {
            Text(
                text = "${displayName.take(14)}，今天要用点什么服务？",
                color = Color.White,
                fontSize = 17.sp,
                fontWeight = FontWeight.SemiBold,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(Modifier.height(3.dp))
            Text(
                text = "查空闲教室、约教室、看课表、报修、借书，或者直接问智能助手",
                color = Color.White.copy(alpha = 0.86f),
                fontSize = 11.sp,
            )
            Spacer(Modifier.height(12.dp))
            SearchField(query = query, onQueryChange = onQueryChange)
            Spacer(Modifier.height(18.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceAround,
            ) {
                QuickTile(Icons.Rounded.MeetingRoom, "教室预定") { onOpenService("classroom_booking") }
                QuickTile(Icons.Rounded.EventAvailable, "我的预约") { onOpenService("my_bookings") }
                QuickTile(Icons.Rounded.CalendarMonth, "我的课表") { onOpenService("timetable") }
                QuickTile(Icons.Rounded.AutoAwesome, "智能助手", onOpenAgent)
            }
        }
    }
}

@Composable
private fun SearchField(query: String, onQueryChange: (String) -> Unit) {
    Surface(shape = RoundedCornerShape(24.dp), color = Color.White.copy(alpha = 0.96f)) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .height(44.dp)
                .padding(horizontal = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(
                imageVector = Icons.Rounded.Search,
                contentDescription = null,
                tint = CampusMuted,
                modifier = Modifier.size(19.dp),
            )
            Spacer(Modifier.width(8.dp))
            BasicTextField(
                value = query,
                onValueChange = onQueryChange,
                singleLine = true,
                textStyle = TextStyle(color = CampusText, fontSize = 14.sp),
                cursorBrush = SolidColor(CampusGreen),
                modifier = Modifier.weight(1f),
                decorationBox = { innerTextField ->
                    Box(contentAlignment = Alignment.CenterStart) {
                        if (query.isEmpty()) {
                            Text("搜索应用或服务", color = Color(0xFF8A9990), fontSize = 14.sp)
                        }
                        innerTextField()
                    }
                },
            )
            if (query.isNotEmpty()) {
                IconButton(
                    onClick = { onQueryChange("") },
                    modifier = Modifier.size(28.dp),
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Cancel,
                        contentDescription = "清空搜索",
                        tint = Color(0xFF8A9990),
                        modifier = Modifier.size(18.dp),
                    )
                }
            }
        }
    }
}

@Composable
private fun QuickTile(icon: ImageVector, label: String, onClick: () -> Unit) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = Modifier
            .width(74.dp)
            .clip(RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
            .padding(vertical = 4.dp),
    ) {
        Box(
            modifier = Modifier
                .size(54.dp)
                .clip(RoundedCornerShape(16.dp))
                .background(Color.White),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = CampusGreenDark,
                modifier = Modifier.size(28.dp),
            )
        }
        Spacer(Modifier.height(6.dp))
        Text(
            text = label,
            color = Color.White,
            fontSize = 12.sp,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun StatusStrip(
    title: String,
    message: String,
    icon: ImageVector,
    onClick: () -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(bottom = 12.dp)
            .clip(RoundedCornerShape(14.dp))
            .background(Color(0xFFFFF5E8))
            .clickable(onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            tint = CampusOrange,
            modifier = Modifier.size(18.dp),
        )
        Spacer(Modifier.width(8.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = title,
                fontSize = 12.sp,
                fontWeight = FontWeight.SemiBold,
                color = Color(0xFF8A5310),
            )
            Text(
                text = message,
                fontSize = 10.sp,
                color = Color(0xFF8A5310),
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
        }
        Spacer(Modifier.width(8.dp))
        Text("重试", fontSize = 12.sp, fontWeight = FontWeight.SemiBold, color = CampusOrange)
    }
}

@Composable
private fun ServiceTile(
    service: ServiceItem,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    val tint = serviceTint(service.id)
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
            .padding(vertical = 9.dp, horizontal = 2.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            modifier = Modifier
                .size(50.dp)
                .clip(RoundedCornerShape(16.dp))
                .background(tint.copy(alpha = 0.14f)),
            contentAlignment = Alignment.Center,
        ) {
            Icon(
                imageVector = serviceIcon(service.icon),
                contentDescription = service.name,
                tint = tint,
                modifier = Modifier.size(26.dp),
            )
        }
        Spacer(Modifier.height(7.dp))
        Text(
            text = service.name,
            fontSize = 12.sp,
            color = if (service.enabled) CampusText else CampusText.copy(alpha = 0.78f),
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun AiBanner(modifier: Modifier = Modifier, onOpenAgent: () -> Unit) {
    Box(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(22.dp))
            .background(
                Brush.linearGradient(
                    colors = listOf(Color(0xFFDFF6EA), Color(0xFFE5EEFF)),
                ),
            )
            .clickable(onClick = onOpenAgent)
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "师大智问 2.0",
                    fontSize = 18.sp,
                    fontWeight = FontWeight.Bold,
                    color = CampusGreenDark,
                )
                Spacer(Modifier.height(3.dp))
                Text(
                    text = "本地模型驱动的校园服务 Agent",
                    fontSize = 12.sp,
                    color = CampusMuted,
                )
                Spacer(Modifier.height(10.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        text = "去问问",
                        fontSize = 13.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusGreenDark,
                    )
                    Icon(
                        imageVector = Icons.Rounded.ArrowForward,
                        contentDescription = null,
                        tint = CampusGreenDark,
                        modifier = Modifier.size(16.dp),
                    )
                }
            }
            Box(
                modifier = Modifier
                    .size(64.dp)
                    .clip(CircleShape)
                    .background(Color.White.copy(alpha = 0.7f)),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = Icons.Rounded.AutoAwesome,
                    contentDescription = null,
                    tint = CampusGreen,
                    modifier = Modifier.size(34.dp),
                )
            }
        }
    }
}

private fun serviceTint(id: String): Color {
    val palette = listOf(
        CampusGreen,
        CampusBlue,
        CampusOrange,
        CampusPurple,
        Color(0xFF2C9C9C),
        Color(0xFFD36A8C),
    )
    return palette[(id.hashCode() and Int.MAX_VALUE) % palette.size]
}

private fun serviceIcon(key: String): ImageVector = when (key) {
    "meeting_room" -> Icons.Rounded.MeetingRoom
    "event_available" -> Icons.Rounded.EventAvailable
    "calendar_month" -> Icons.Rounded.CalendarMonth
    "school" -> Icons.Rounded.School
    "account_balance" -> Icons.Rounded.AccountBalance
    "mail" -> Icons.Rounded.Mail
    "bolt" -> Icons.Rounded.Bolt
    "wifi" -> Icons.Rounded.Wifi
    "campaign" -> Icons.Rounded.Campaign
    "apartment" -> Icons.Rounded.Apartment
    "menu_book" -> Icons.Rounded.MenuBook
    "inventory_2" -> Icons.Rounded.Inventory2
    "wallet" -> Icons.Rounded.Wallet
    "directions_bus" -> Icons.Rounded.DirectionsBus
    "event_seat" -> Icons.Rounded.EventSeat
    "build" -> Icons.Rounded.Build
    else -> Icons.Rounded.Apps
}
