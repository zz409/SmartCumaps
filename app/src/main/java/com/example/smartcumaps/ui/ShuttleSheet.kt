package com.example.smartcumaps.ui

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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.DirectionsBus
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.PlatformTime
import com.example.smartcumaps.data.ShuttleOverview
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusText

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ShuttleSheet(
    api: CampusApi,
    baseUrl: String,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var overview by remember { mutableStateOf<ShuttleOverview?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }
    var selectedRouteId by rememberSaveable { mutableStateOf<String?>(null) }
    var direction by rememberSaveable { mutableStateOf("outbound") }

    LaunchedEffect(api, refreshKey) {
        loading = true
        error = null
        try {
            val loaded = api.shuttleRoutes()
            overview = loaded
            if (selectedRouteId == null || loaded.routes.none { it.id == selectedRouteId }) {
                selectedRouteId = loaded.routes.firstOrNull()?.id
            }
        } catch (throwable: Throwable) {
            error = friendlyError(throwable, baseUrl)
        } finally {
            loading = false
        }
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
                title = "校车查询",
                subtitle = "查看校区班车线路和发车时刻",
                onDismiss = onDismiss,
                onRefresh = { refreshKey++ },
            )
            Spacer(Modifier.height(14.dp))
            when {
                loading -> LoadingBlock("正在加载校车时刻…")
                error != null -> ErrorBlock(error.orEmpty()) { refreshKey++ }
                overview != null -> {
                    val data = overview!!
                    val route = data.routes.firstOrNull { it.id == selectedRouteId }
                        ?: data.routes.firstOrNull()
                    if (route == null) {
                        EmptyBlock(
                            icon = Icons.Rounded.DirectionsBus,
                            title = "暂无校车线路",
                            subtitle = "请稍后再试",
                        )
                    } else {
                        Text(
                            text = "${PlatformTime.monthDay(data.date)} ${data.weekday} · ${route.scheduleLabel}",
                            fontSize = 12.sp,
                            color = CampusMuted,
                        )
                        Spacer(Modifier.height(10.dp))
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            data.routes.forEach { item ->
                                val active = item.id == route.id
                                Surface(
                                    shape = RoundedCornerShape(13.dp),
                                    color = if (active) CampusGreenLight else Color.White,
                                    border = BorderStroke(
                                        1.dp,
                                        if (active) CampusGreen else CampusOutline,
                                    ),
                                    modifier = Modifier.clickable {
                                        selectedRouteId = item.id
                                        direction = "outbound"
                                    },
                                ) {
                                    Text(
                                        text = item.name,
                                        fontSize = 12.sp,
                                        fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                                        color = if (active) CampusGreenDark else CampusText,
                                        modifier = Modifier.padding(horizontal = 11.dp, vertical = 8.dp),
                                    )
                                }
                            }
                        }
                        Spacer(Modifier.height(14.dp))
                        Surface(
                            shape = RoundedCornerShape(18.dp),
                            color = Color(0xFFF8FBF9),
                            border = BorderStroke(1.dp, Color(0xFFE7F0EA)),
                        ) {
                            Column(modifier = Modifier.padding(14.dp)) {
                                Text(
                                    text = route.name,
                                    fontSize = 16.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = CampusText,
                                )
                                Spacer(Modifier.height(5.dp))
                                Text(
                                    text = "预计 ${route.durationMinutes} 分钟 · ${route.stops.size} 个停靠点",
                                    fontSize = 11.sp,
                                    color = CampusMuted,
                                )
                                Spacer(Modifier.height(10.dp))
                                Text(
                                    text = route.stops.joinToString("  →  "),
                                    fontSize = 12.sp,
                                    lineHeight = 18.sp,
                                    color = CampusText,
                                )
                            }
                        }
                        Spacer(Modifier.height(14.dp))
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(16.dp))
                                .padding(0.dp),
                            horizontalArrangement = Arrangement.spacedBy(4.dp),
                        ) {
                            DirectionTab(
                                label = "去程",
                                selected = direction == "outbound",
                                modifier = Modifier.weight(1f),
                                onClick = { direction = "outbound" },
                            )
                            DirectionTab(
                                label = "返程",
                                selected = direction == "inbound",
                                modifier = Modifier.weight(1f),
                                onClick = { direction = "inbound" },
                            )
                        }
                        Spacer(Modifier.height(12.dp))
                        val times = if (direction == "outbound") route.outboundTimes else route.inboundTimes
                        val nowTime = data.now.substringAfter("T").take(5)
                        val nextIndex = times.indexOfFirst { it >= nowTime }
                        if (nextIndex >= 0) {
                            Surface(
                                shape = RoundedCornerShape(14.dp),
                                color = CampusGreenLight,
                            ) {
                                Text(
                                    text = "下一班 ${times[nextIndex]}，约 ${route.durationMinutes} 分钟后到达终点",
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    color = CampusGreenDark,
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                                )
                            }
                        } else {
                            Surface(
                                shape = RoundedCornerShape(14.dp),
                                color = Color(0xFFFFF7E8),
                            ) {
                                Text(
                                    text = "今日班次已结束，请查看其他线路或明天再试",
                                    fontSize = 12.sp,
                                    color = Color(0xFF9A681F),
                                    modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                                )
                            }
                        }
                        Spacer(Modifier.height(12.dp))
                        Text(
                            text = "${if (direction == "outbound") "去程" else "返程"}发车时刻",
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = CampusText,
                        )
                        Spacer(Modifier.height(8.dp))
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            times.forEachIndexed { index, time ->
                                val isNext = index == nextIndex
                                val isPast = index < nextIndex
                                Surface(
                                    shape = RoundedCornerShape(11.dp),
                                    color = when {
                                        isNext -> CampusGreen
                                        isPast -> Color(0xFFF1F3F1)
                                        else -> Color.White
                                    },
                                    border = BorderStroke(
                                        1.dp,
                                        if (isNext) CampusGreen else CampusOutline,
                                    ),
                                ) {
                                    Text(
                                        text = time,
                                        fontSize = 13.sp,
                                        fontWeight = if (isNext) FontWeight.Bold else FontWeight.Medium,
                                        color = if (isNext) Color.White else if (isPast) CampusMuted.copy(alpha = 0.6f) else CampusText,
                                        modifier = Modifier.padding(horizontal = 13.dp, vertical = 8.dp),
                                    )
                                }
                            }
                        }
                        Spacer(Modifier.height(14.dp))
                        Text(
                            text = "时刻表仅供参考，节假日或天气等情况可能临时调整，请以现场公告为准。",
                            fontSize = 11.sp,
                            lineHeight = 17.sp,
                            color = CampusMuted,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun DirectionTab(
    label: String,
    selected: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    Surface(
        modifier = modifier.clickable(onClick = onClick),
        shape = RoundedCornerShape(14.dp),
        color = if (selected) CampusGreenLight else Color(0xFFF1F6F3),
    ) {
        Text(
            text = label,
            fontSize = 13.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            color = if (selected) CampusGreenDark else CampusMuted,
            textAlign = TextAlign.Center,
            modifier = Modifier
                .fillMaxWidth()
                .padding(vertical = 10.dp),
        )
    }
}
