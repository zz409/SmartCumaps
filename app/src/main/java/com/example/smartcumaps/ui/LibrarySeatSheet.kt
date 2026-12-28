package com.example.smartcumaps.ui

import android.widget.Toast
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
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.EventSeat
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ModalBottomSheet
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
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.PlatformTime
import com.example.smartcumaps.data.RoomSlot
import com.example.smartcumaps.data.SeatAvailability
import com.example.smartcumaps.data.SeatOption
import com.example.smartcumaps.data.SeatReservation
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText
import kotlinx.coroutines.launch

private data class SeatChoice(
    val areaName: String,
    val floor: Int,
    val seat: SeatOption,
    val slot: RoomSlot,
)

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun LibrarySeatSheet(
    api: CampusApi,
    baseUrl: String,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val days = remember { PlatformTime.upcomingDays(7) }

    var tab by rememberSaveable { mutableIntStateOf(0) }
    var selectedDate by rememberSaveable {
        mutableStateOf(PlatformTime.defaultBookingDateIso())
    }
    var selectedSlotIndex by rememberSaveable { mutableIntStateOf(0) }
    var autoPickedSlotDate by rememberSaveable { mutableStateOf<String?>(null) }
    var availability by remember { mutableStateOf<SeatAvailability?>(null) }
    var availabilityLoading by remember { mutableStateOf(true) }
    var availabilityError by remember { mutableStateOf<String?>(null) }
    var reservations by remember { mutableStateOf<List<SeatReservation>>(emptyList()) }
    var reservationsLoading by remember { mutableStateOf(true) }
    var reservationsError by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }
    var pendingChoice by remember { mutableStateOf<SeatChoice?>(null) }
    var pendingCancel by remember { mutableStateOf<SeatReservation?>(null) }
    var actionBusy by remember { mutableStateOf(false) }

    LaunchedEffect(api, selectedDate, refreshKey) {
        availabilityLoading = true
        availabilityError = null
        try {
            val loaded = api.seatAvailability(selectedDate)
            availability = loaded
            val currentIndex = selectedSlotIndex.coerceIn(
                0,
                (loaded.slots.size - 1).coerceAtLeast(0),
            )
            val currentSlotHasSeat = loaded.areas.any { area ->
                area.seats.any { seat -> seat.slots.getOrNull(currentIndex)?.available == true }
            }
            if (autoPickedSlotDate != selectedDate && !currentSlotHasSeat) {
                val firstAvailableSlot = loaded.slots.indices.firstOrNull { index ->
                    loaded.areas.any { area ->
                        area.seats.any { seat -> seat.slots.getOrNull(index)?.available == true }
                    }
                }
                if (firstAvailableSlot != null) {
                    selectedSlotIndex = firstAvailableSlot
                }
                autoPickedSlotDate = selectedDate
            }
        } catch (throwable: Throwable) {
            availabilityError = friendlyError(throwable, baseUrl)
        } finally {
            availabilityLoading = false
        }
    }

    LaunchedEffect(api, refreshKey) {
        reservationsLoading = true
        reservationsError = null
        try {
            reservations = api.seatReservations()
        } catch (throwable: Throwable) {
            reservationsError = friendlyError(throwable, baseUrl)
        } finally {
            reservationsLoading = false
        }
    }

    val reserve: (SeatChoice) -> Unit = { choice ->
        if (!actionBusy) {
            actionBusy = true
            scope.launch {
                try {
                    api.reserveSeat(
                        seatId = choice.seat.id,
                        date = selectedDate,
                        startTime = choice.slot.start,
                        endTime = choice.slot.end,
                    )
                    Toast.makeText(context, "预约成功：${choice.seat.seatNo}", Toast.LENGTH_SHORT).show()
                    pendingChoice = null
                    tab = 1
                    refreshKey++
                } catch (throwable: Throwable) {
                    pendingChoice = null
                    Toast.makeText(
                        context,
                        friendlyError(throwable, baseUrl),
                        Toast.LENGTH_LONG,
                    ).show()
                    refreshKey++
                } finally {
                    actionBusy = false
                }
            }
        }
    }

    val cancelReservation: (SeatReservation) -> Unit = { reservation ->
        if (!actionBusy) {
            actionBusy = true
            scope.launch {
                try {
                    api.cancelSeatReservation(reservation.id)
                    Toast.makeText(context, "已取消 ${reservation.seatNo} 的预约", Toast.LENGTH_SHORT).show()
                    pendingCancel = null
                    refreshKey++
                } catch (throwable: Throwable) {
                    pendingCancel = null
                    Toast.makeText(
                        context,
                        friendlyError(throwable, baseUrl),
                        Toast.LENGTH_LONG,
                    ).show()
                    refreshKey++
                } finally {
                    actionBusy = false
                }
            }
        }
    }

    ModalBottomSheet(
        onDismissRequest = { if (!actionBusy) onDismiss() },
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
                title = "图书馆座位",
                subtitle = "选择日期和时段，预约图书馆自习座位",
                onDismiss = onDismiss,
                onRefresh = { refreshKey++ },
            )
            SeatSegmentedTabs(
                labels = listOf("预约座位", "我的预约 (${reservations.size})"),
                selected = tab,
                onSelect = { tab = it },
            )
            Spacer(Modifier.height(14.dp))
            if (tab == 0) {
                Text(
                    text = "选择日期",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusText,
                )
                Spacer(Modifier.height(7.dp))
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    days.forEach { day ->
                        val active = selectedDate == day.iso
                        Surface(
                            shape = RoundedCornerShape(13.dp),
                            color = if (active) CampusGreenLight else Color.White,
                            border = BorderStroke(1.dp, if (active) CampusGreen else CampusOutline),
                            modifier = Modifier.clickable(enabled = !actionBusy) {
                                selectedDate = day.iso
                                selectedSlotIndex = 0
                                autoPickedSlotDate = null
                            },
                        ) {
                            Column(
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp),
                                horizontalAlignment = Alignment.CenterHorizontally,
                            ) {
                                Text(
                                    text = day.title,
                                    fontSize = 12.sp,
                                    fontWeight = if (active) FontWeight.SemiBold else FontWeight.Medium,
                                    color = if (active) CampusGreenDark else CampusText,
                                )
                                Text(
                                    text = day.dateLabel,
                                    fontSize = 10.sp,
                                    color = CampusMuted,
                                )
                            }
                        }
                    }
                }
                Spacer(Modifier.height(14.dp))
                when {
                    availabilityLoading && availability == null ->
                        LoadingBlock("正在查询空座位…")
                    availabilityError != null -> ErrorBlock(availabilityError.orEmpty()) { refreshKey++ }
                    availability != null -> {
                        val data = availability!!
                        val safeSlotIndex = selectedSlotIndex.coerceIn(
                            0,
                            (data.slots.size - 1).coerceAtLeast(0),
                        )
                        Text(
                            text = "选择时段",
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = CampusText,
                        )
                        Spacer(Modifier.height(7.dp))
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            data.slots.forEachIndexed { index, slot ->
                                val active = safeSlotIndex == index
                                Surface(
                                    shape = RoundedCornerShape(12.dp),
                                    color = if (active) CampusGreen else Color.White,
                                    border = BorderStroke(1.dp, if (active) CampusGreen else CampusOutline),
                                    modifier = Modifier.clickable(enabled = !actionBusy) {
                                        selectedSlotIndex = index
                                    },
                                ) {
                                    Text(
                                        text = "${slot.start}–${slot.end}",
                                        fontSize = 12.sp,
                                        fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                                        color = if (active) Color.White else CampusText,
                                        modifier = Modifier.padding(horizontal = 11.dp, vertical = 8.dp),
                                    )
                                }
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                        val availableSeats = data.areas.sumOf { area ->
                            area.seats.count { it.slots.getOrNull(safeSlotIndex)?.available == true }
                        }
                        Text(
                            text = "${PlatformTime.monthDay(data.date)} ${data.weekday} · 这个时段还有 $availableSeats 个空座位",
                            fontSize = 11.sp,
                            color = CampusMuted,
                        )
                        Spacer(Modifier.height(12.dp))
                        if (availabilityLoading) {
                            Text("正在刷新…", fontSize = 11.sp, color = CampusMuted)
                            Spacer(Modifier.height(6.dp))
                        }
                        data.areas.forEach { area ->
                            Text(
                                text = "${area.floor}F · ${area.name}",
                                fontSize = 14.sp,
                                fontWeight = FontWeight.Bold,
                                color = CampusText,
                            )
                            Text(
                                text = area.description,
                                fontSize = 11.sp,
                                color = CampusMuted,
                            )
                            Spacer(Modifier.height(8.dp))
                            FlowRow(
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp),
                            ) {
                                area.seats.forEach { seat ->
                                    val slotState = seat.slots.getOrNull(safeSlotIndex)
                                    val available = slotState?.available == true
                                    Surface(
                                        shape = RoundedCornerShape(12.dp),
                                        color = if (available) CampusGreenLight else Color(0xFFF1F3F1),
                                        border = BorderStroke(
                                            1.dp,
                                            if (available) Color(0xFFB6DFC9) else Color(0xFFE6EBE8),
                                        ),
                                        modifier = Modifier
                                            .width(101.dp)
                                            .clickable(enabled = available && !actionBusy) {
                                                val chosenSlot = slotState
                                                if (chosenSlot != null) {
                                                    pendingChoice = SeatChoice(
                                                        areaName = area.name,
                                                        floor = area.floor,
                                                        seat = seat,
                                                        slot = chosenSlot,
                                                    )
                                                }
                                            },
                                    ) {
                                        Column(modifier = Modifier.padding(horizontal = 8.dp, vertical = 8.dp)) {
                                            Text(
                                                text = seat.seatNo,
                                                fontSize = 13.sp,
                                                fontWeight = FontWeight.SemiBold,
                                                color = if (available) CampusGreenDark else CampusMuted,
                                            )
                                            Text(
                                                text = if (available) {
                                                    seat.features.joinToString(" · ").ifBlank { "可预约" }
                                                } else {
                                                    "不可预约"
                                                },
                                                fontSize = 9.5.sp,
                                                maxLines = 1,
                                                overflow = TextOverflow.Ellipsis,
                                                color = if (available) CampusGreenDark else CampusMuted.copy(alpha = 0.65f),
                                            )
                                        }
                                    }
                                }
                            }
                            Spacer(Modifier.height(14.dp))
                        }
                        Text(
                            text = "点击绿色座位后确认即可预约。同一时段只能预约一个座位，开始前可在“我的预约”中取消。",
                            fontSize = 11.sp,
                            lineHeight = 17.sp,
                            color = CampusMuted,
                        )
                    }
                }
            } else {
                when {
                    reservationsLoading && reservations.isEmpty() ->
                        LoadingBlock("正在加载你的座位预约…")
                    reservationsError != null -> ErrorBlock(reservationsError.orEmpty()) { refreshKey++ }
                    reservations.isEmpty() -> EmptyBlock(
                        icon = Icons.Rounded.EventSeat,
                        title = "还没有座位预约",
                        subtitle = "切换到“预约座位”，选择一个日期和时段开始预约",
                        actionLabel = "去预约座位",
                        onAction = { tab = 0 },
                    )
                    else -> {
                        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                            reservations.forEach { reservation ->
                                SeatReservationCard(
                                    reservation = reservation,
                                    enabled = !actionBusy,
                                    onCancel = { pendingCancel = reservation },
                                )
                            }
                        }
                        Spacer(Modifier.height(12.dp))
                        Text(
                            text = "座位预约按账号保存；如需更换座位，请先取消当前预约后再重新选择。",
                            fontSize = 11.sp,
                            lineHeight = 17.sp,
                            color = CampusMuted,
                        )
                    }
                }
            }
        }
    }

    val choice = pendingChoice
    if (choice != null) {
        AlertDialog(
            onDismissRequest = { if (!actionBusy) pendingChoice = null },
            title = { Text("确认预约 ${choice.seat.seatNo}", fontWeight = FontWeight.Bold) },
            text = {
                Column {
                    Text("${choice.floor}F · ${choice.areaName}", fontSize = 14.sp, fontWeight = FontWeight.SemiBold, color = CampusText)
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = "${PlatformTime.monthDay(selectedDate)} ${PlatformTime.weekdayName(selectedDate)} · ${choice.slot.start}–${choice.slot.end}",
                        fontSize = 13.sp,
                        color = CampusText,
                    )
                    if (choice.seat.features.isNotEmpty()) {
                        Spacer(Modifier.height(4.dp))
                        Text(
                            text = "座位设施：${choice.seat.features.joinToString(" · ")}",
                            fontSize = 12.sp,
                            color = CampusMuted,
                        )
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = { reserve(choice) },
                    enabled = !actionBusy,
                    shape = RoundedCornerShape(18.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
                ) {
                    if (actionBusy) {
                        CircularProgressIndicator(
                            color = Color.White,
                            strokeWidth = 2.dp,
                            modifier = Modifier.size(15.dp),
                        )
                        Spacer(Modifier.width(6.dp))
                    }
                    Text(if (actionBusy) "预约中…" else "确认预约", color = Color.White)
                }
            },
            dismissButton = {
                TextButton(onClick = { pendingChoice = null }, enabled = !actionBusy) {
                    Text("取消", color = CampusMuted)
                }
            },
            containerColor = Color.White,
            shape = RoundedCornerShape(22.dp),
        )
    }

    val target = pendingCancel
    if (target != null) {
        AlertDialog(
            onDismissRequest = { if (!actionBusy) pendingCancel = null },
            title = { Text("取消这个座位预约？", fontWeight = FontWeight.Bold) },
            text = {
                Text(
                    text = "${target.areaName} ${target.seatNo}\n${PlatformTime.monthDay(target.date)} ${target.weekday} ${target.startTime}–${target.endTime}",
                    fontSize = 13.sp,
                    lineHeight = 20.sp,
                    color = CampusText,
                )
            },
            confirmButton = {
                Button(
                    onClick = { cancelReservation(target) },
                    enabled = !actionBusy,
                    shape = RoundedCornerShape(18.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CampusRed),
                ) {
                    Text(if (actionBusy) "取消中…" else "确认取消", color = Color.White)
                }
            },
            dismissButton = {
                TextButton(onClick = { pendingCancel = null }, enabled = !actionBusy) {
                    Text("保留预约", color = CampusMuted)
                }
            },
            containerColor = Color.White,
            shape = RoundedCornerShape(22.dp),
        )
    }
}

@Composable
private fun SeatSegmentedTabs(
    labels: List<String>,
    selected: Int,
    onSelect: (Int) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 12.dp)
            .clip(RoundedCornerShape(18.dp))
            .background(Color(0xFFF1F6F3))
            .padding(4.dp),
        horizontalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        labels.forEachIndexed { index, label ->
            val active = selected == index
            Box(
                modifier = Modifier
                    .weight(1f)
                    .clip(RoundedCornerShape(14.dp))
                    .background(if (active) Color.White else Color.Transparent)
                    .clickable { onSelect(index) }
                    .padding(vertical = 10.dp),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = label,
                    fontSize = 13.sp,
                    fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                    color = if (active) CampusGreenDark else CampusMuted,
                    textAlign = TextAlign.Center,
                )
            }
        }
    }
}

@Composable
private fun SeatReservationCard(
    reservation: SeatReservation,
    enabled: Boolean,
    onCancel: () -> Unit,
) {
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = Color(0xFFF8FBF9),
        border = BorderStroke(1.dp, Color(0xFFE7F0EA)),
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = reservation.seatNo,
                    fontSize = 20.sp,
                    fontWeight = FontWeight.Bold,
                    color = CampusGreenDark,
                )
                Text(
                    text = "${reservation.floor}F · ${reservation.areaName}",
                    fontSize = 12.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusText,
                )
                Spacer(Modifier.height(3.dp))
                Text(
                    text = "${PlatformTime.monthDay(reservation.date)} ${reservation.weekday} · ${reservation.startTime}–${reservation.endTime}",
                    fontSize = 12.sp,
                    color = CampusText,
                )
                Text(
                    text = reservation.statusLabel,
                    fontSize = 10.5.sp,
                    color = CampusGreenDark,
                )
            }
            TextButton(onClick = onCancel, enabled = enabled) {
                Text("取消预约", fontSize = 12.sp, color = CampusRed)
            }
        }
    }
}
