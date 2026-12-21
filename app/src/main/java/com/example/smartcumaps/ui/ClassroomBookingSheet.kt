package com.example.smartcumaps.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.EventAvailable
import androidx.compose.material.icons.rounded.MeetingRoom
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
import androidx.compose.material3.SnackbarHostState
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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.Booking
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.ClassroomAvailability
import com.example.smartcumaps.data.ClassroomOption
import com.example.smartcumaps.data.PlatformTime
import com.example.smartcumaps.data.RoomSlot
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText
import android.widget.Toast
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch

private data class BookingTarget(
    val room: ClassroomOption,
    val slot: RoomSlot,
)

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun ClassroomBookingSheet(
    api: CampusApi,
    baseUrl: String,
    initialTab: Int = 0,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val days = remember { PlatformTime.upcomingDays(7) }

    var tab by rememberSaveable { mutableIntStateOf(initialTab) }
    var selectedDate by rememberSaveable { mutableStateOf(PlatformTime.defaultBookingDateIso()) }
    var selectedBuilding by rememberSaveable { mutableStateOf("全部") }
    var availabilityByDate by remember {
        mutableStateOf<Map<String, ClassroomAvailability>>(emptyMap())
    }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }
    var target by remember { mutableStateOf<BookingTarget?>(null) }
    var purpose by rememberSaveable { mutableStateOf("") }
    var bookingInProgress by remember { mutableStateOf(false) }
    var bookingError by remember { mutableStateOf<String?>(null) }

    var bookings by remember { mutableStateOf<List<Booking>>(emptyList()) }
    var bookingsLoading by remember { mutableStateOf(true) }
    var bookingsError by remember { mutableStateOf<String?>(null) }
    var bookingsRefreshKey by remember { mutableIntStateOf(0) }
    var cancelTarget by remember { mutableStateOf<Booking?>(null) }
    var cancelling by remember { mutableStateOf(false) }
    var cancelError by remember { mutableStateOf<String?>(null) }

    val availability = availabilityByDate[selectedDate]

    // Preload the whole week once so tapping a day never replaces the list with a
    // tiny loading block (which makes the bottom sheet collapse and pop back up).
    LaunchedEffect(api, refreshKey) {
        loading = true
        error = null
        try {
            val fetched = coroutineScope {
                days.map { day ->
                    async { day.iso to api.availability(day.iso) }
                }.awaitAll().toMap()
            }
            availabilityByDate = fetched
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (throwable: Throwable) {
            error = friendlyError(throwable, baseUrl)
        } finally {
            loading = false
        }
    }

    LaunchedEffect(selectedDate, availabilityByDate) {
        val current = availabilityByDate[selectedDate] ?: return@LaunchedEffect
        if (selectedBuilding != "全部" && selectedBuilding !in current.buildings) {
            selectedBuilding = "全部"
        }
    }

    LaunchedEffect(api, bookingsRefreshKey) {
        bookingsLoading = true
        bookingsError = null
        try {
            bookings = api.bookings()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (throwable: Throwable) {
            bookingsError = friendlyError(throwable, baseUrl)
        } finally {
            bookingsLoading = false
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
                .fillMaxHeight(0.94f)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .padding(bottom = 28.dp)
                .navigationBarsPadding(),
        ) {
            SheetHeader(
                title = "教室预定",
                subtitle = "选择日期和空闲时段；也可以在这里查看我的预约",
                onDismiss = onDismiss,
                onRefresh = {
                    refreshKey++
                    bookingsRefreshKey++
                },
            )
            Spacer(Modifier.height(6.dp))
            ClassroomTabSwitcher(selected = tab, onSelect = { tab = it })
            Spacer(Modifier.height(6.dp))
            if (tab == 0) {

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState())
                    .padding(vertical = 6.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                days.forEach { day ->
                    val selected = day.iso == selectedDate
                    Column(
                        horizontalAlignment = Alignment.CenterHorizontally,
                        modifier = Modifier
                            .width(64.dp)
                            .clip(RoundedCornerShape(16.dp))
                            .background(if (selected) CampusGreen else Color(0xFFF5F8F6))
                            .clickable { selectedDate = day.iso }
                            .padding(vertical = 9.dp),
                    ) {
                        Text(
                            text = day.title,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = if (selected) Color.White else CampusText,
                        )
                        Spacer(Modifier.height(2.dp))
                        Text(
                            text = day.dateLabel,
                            fontSize = 11.sp,
                            color = if (selected) Color.White.copy(alpha = 0.85f) else CampusMuted,
                        )
                    }
                }
            }

            val data = availability
            if (data != null) {
                Spacer(Modifier.height(8.dp))
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    val options = listOf("全部") + data.buildings
                    options.forEach { building ->
                        val selected = building == selectedBuilding
                        Box(
                            modifier = Modifier
                                .clip(RoundedCornerShape(20.dp))
                                .background(if (selected) CampusGreenLight else Color(0xFFF5F8F6))
                                .clickable { selectedBuilding = building }
                                .padding(horizontal = 14.dp, vertical = 8.dp),
                        ) {
                            Text(
                                text = building,
                                fontSize = 12.sp,
                                fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                                color = if (selected) CampusGreenDark else CampusMuted,
                            )
                        }
                    }
                }
            }

            Spacer(Modifier.height(12.dp))

            when {
                data == null && error != null -> ErrorBlock(error.orEmpty()) { refreshKey++ }
                data == null -> LoadingBlock("正在查询空闲教室…")

                else -> {
                    if (error != null) {
                        Text(
                            text = "刷新失败：${error.orEmpty()}",
                            fontSize = 12.sp,
                            color = CampusRed,
                        )
                        Spacer(Modifier.height(6.dp))
                    }
                    val rooms = if (selectedBuilding == "全部") {
                        data.classrooms
                    } else {
                        data.classrooms.filter { it.building == selectedBuilding }
                    }
                    val freeRooms = rooms.count { room -> room.slots.any { it.available } }

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(bottom = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "${PlatformTime.monthDay(selectedDate)} ${data.weekday} · ${rooms.size} 间教室",
                            fontSize = 12.sp,
                            color = CampusMuted,
                        )
                        Spacer(Modifier.weight(1f))
                        Text(
                            text = "有空闲 $freeRooms 间",
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = CampusGreenDark,
                        )
                    }

                    if (rooms.isEmpty()) {
                        EmptyBlock(
                            icon = Icons.Rounded.MeetingRoom,
                            title = "暂无符合条件的教室",
                            subtitle = "换个楼栋或日期试试",
                        )
                    } else {
                        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            rooms.forEach { room ->
                                RoomCard(
                                    room = room,
                                    onSlotClick = { slot ->
                                        purpose = ""
                                        bookingError = null
                                        target = BookingTarget(room, slot)
                                    },
                                )
                            }
                        }
                    }
                }
            }
            } else {
                when {
                    bookingsLoading -> LoadingBlock("正在加载预约…")
                    bookingsError != null -> ErrorBlock(bookingsError.orEmpty()) { bookingsRefreshKey++ }
                    bookings.isEmpty() -> EmptyBlock(
                        icon = Icons.Rounded.EventAvailable,
                        title = "还没有教室预约",
                        subtitle = "切换到“空闲教室”找一间空教室吧",
                        actionLabel = "去预约教室",
                        onAction = { tab = 0 },
                    )

                    else -> {
                        Text(
                            text = "共 ${bookings.size} 条进行中的预约",
                            fontSize = 12.sp,
                            color = CampusMuted,
                            modifier = Modifier.padding(bottom = 10.dp),
                        )
                        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            bookings.forEach { booking ->
                                BookingCard(
                                    booking = booking,
                                    onCancel = {
                                        cancelError = null
                                        cancelTarget = booking
                                    },
                                )
                            }
                        }
                    }
                }
            }
        }
    }

    val currentTarget = target
    if (currentTarget != null) {
        AlertDialog(
            onDismissRequest = {
                if (!bookingInProgress) {
                    target = null
                    bookingError = null
                }
            },
            title = { Text("确认预定", fontWeight = FontWeight.Bold) },
            text = {
                Column {
                    Text(
                        text = currentTarget.room.name,
                        fontSize = 16.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusText,
                    )
                    Spacer(Modifier.height(3.dp))
                    Text(
                        text = "${PlatformTime.monthDay(selectedDate)} ${availability?.weekday.orEmpty()} ${currentTarget.slot.start}–${currentTarget.slot.end}",
                        fontSize = 13.sp,
                        color = CampusMuted,
                    )
                    Spacer(Modifier.height(12.dp))
                    OutlinedTextField(
                        value = purpose,
                        onValueChange = { if (it.length <= 50) purpose = it },
                        label = { Text("用途（选填）") },
                        placeholder = { Text("例如：小组讨论") },
                        singleLine = true,
                        shape = RoundedCornerShape(14.dp),
                        modifier = Modifier.fillMaxWidth(),
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = CampusGreen,
                            focusedLabelColor = CampusGreen,
                            cursorColor = CampusGreen,
                        ),
                    )
                    if (bookingError != null) {
                        Spacer(Modifier.height(8.dp))
                        Text(bookingError.orEmpty(), fontSize = 12.sp, color = CampusRed)
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (!bookingInProgress) {
                            bookingInProgress = true
                            bookingError = null
                            scope.launch {
                                try {
                                    val booking = api.createBooking(
                                        classroomId = currentTarget.room.id,
                                        date = selectedDate,
                                        startTime = currentTarget.slot.start,
                                        endTime = currentTarget.slot.end,
                                        purpose = purpose.trim().ifBlank { "学习自习" },
                                    )
                                    target = null
                                    bookingError = null
                                    tab = 1
                                    refreshKey++
                                    bookingsRefreshKey++
                                    Toast.makeText(
                                        context,
                                        "预约成功：${booking.classroomName} ${booking.startTime}–${booking.endTime}",
                                        Toast.LENGTH_SHORT,
                                    ).show()
                                } catch (throwable: Throwable) {
                                    bookingError = friendlyError(throwable, baseUrl)
                                } finally {
                                    bookingInProgress = false
                                }
                            }
                        }
                    },
                    enabled = !bookingInProgress,
                    shape = RoundedCornerShape(20.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
                ) {
                    if (bookingInProgress) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            color = Color.White,
                            strokeWidth = 2.dp,
                        )
                    } else {
                        Text("确认预定")
                    }
                }
            },
            dismissButton = {
                TextButton(
                    onClick = {
                        target = null
                        bookingError = null
                    },
                    enabled = !bookingInProgress,
                ) {
                    Text("取消", color = CampusMuted)
                }
            },
            containerColor = Color.White,
            shape = RoundedCornerShape(22.dp),
        )
    }

    val cancelBookingTarget = cancelTarget
    if (cancelBookingTarget != null) {
        AlertDialog(
            onDismissRequest = {
                if (!cancelling) {
                    cancelTarget = null
                    cancelError = null
                }
            },
            title = { Text("取消预约", fontWeight = FontWeight.Bold) },
            text = {
                Column {
                    Text(
                        text = "确定取消这条预约吗？取消后该时段会重新开放。",
                        fontSize = 14.sp,
                        color = CampusText,
                    )
                    Spacer(Modifier.height(10.dp))
                    Text(
                        text = "${cancelBookingTarget.classroomName} · ${cancelBookingTarget.building}",
                        fontSize = 13.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusText,
                    )
                    Text(
                        text = "${PlatformTime.monthDay(cancelBookingTarget.date)} ${cancelBookingTarget.weekday} " +
                            "${cancelBookingTarget.startTime}–${cancelBookingTarget.endTime}",
                        fontSize = 12.sp,
                        color = CampusMuted,
                    )
                    if (cancelError != null) {
                        Spacer(Modifier.height(8.dp))
                        Text(cancelError.orEmpty(), fontSize = 12.sp, color = CampusRed)
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (!cancelling) {
                            cancelling = true
                            cancelError = null
                            scope.launch {
                                try {
                                    api.cancelBooking(cancelBookingTarget.id)
                                    bookings = bookings.filterNot { it.id == cancelBookingTarget.id }
                                    cancelTarget = null
                                    cancelError = null
                                    refreshKey++
                                    bookingsRefreshKey++
                                    Toast.makeText(
                                        context,
                                        "已取消预约 #${cancelBookingTarget.id}",
                                        Toast.LENGTH_SHORT,
                                    ).show()
                                } catch (throwable: Throwable) {
                                    cancelError = friendlyError(throwable, baseUrl)
                                } finally {
                                    cancelling = false
                                }
                            }
                        }
                    },
                    enabled = !cancelling,
                    shape = RoundedCornerShape(20.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CampusRed),
                ) {
                    if (cancelling) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            color = Color.White,
                            strokeWidth = 2.dp,
                        )
                    } else {
                        Text("确认取消")
                    }
                }
            },
            dismissButton = {
                TextButton(
                    onClick = {
                        cancelTarget = null
                        cancelError = null
                    },
                    enabled = !cancelling,
                ) {
                    Text("再想想", color = CampusMuted)
                }
            },
            containerColor = Color.White,
            shape = RoundedCornerShape(22.dp),
        )
    }
}

@Composable
private fun ClassroomTabSwitcher(selected: Int, onSelect: (Int) -> Unit) {
    val labels = listOf("空闲教室", "我的预约")
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 2.dp)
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
                )
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun RoomCard(room: ClassroomOption, onSlotClick: (RoomSlot) -> Unit) {
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = Color(0xFFF8FBF9),
        border = BorderStroke(1.dp, Color(0xFFE7F0EA)),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    modifier = Modifier
                        .size(42.dp)
                        .clip(RoundedCornerShape(13.dp))
                        .background(CampusGreenLight),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        imageVector = Icons.Rounded.MeetingRoom,
                        contentDescription = null,
                        tint = CampusGreenDark,
                        modifier = Modifier.size(22.dp),
                    )
                }
                Spacer(Modifier.width(12.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = room.name,
                        fontSize = 15.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusText,
                    )
                    val equipment = if (room.equipment.isEmpty()) "" else " · " + room.equipment.joinToString("、")
                    Text(
                        text = "${room.building} · ${room.capacity}人 · ${room.floor}楼$equipment",
                        fontSize = 11.sp,
                        color = CampusMuted,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
            Spacer(Modifier.height(10.dp))
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                room.slots.forEach { slot ->
                    val available = slot.available
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier
                            .clip(RoundedCornerShape(12.dp))
                            .background(if (available) Color.White else Color(0xFFF1F4F2))
                            .border(
                                width = 1.dp,
                                color = if (available) CampusGreen.copy(alpha = 0.28f) else Color(0xFFE6ECE8),
                                shape = RoundedCornerShape(12.dp),
                            )
                            .clickable(enabled = available) { onSlotClick(slot) }
                            .padding(horizontal = 10.dp, vertical = 7.dp),
                    ) {
                        Box(
                            modifier = Modifier
                                .size(6.dp)
                                .clip(CircleShape)
                                .background(if (available) CampusGreen else Color(0xFFC4CEC8)),
                        )
                        Spacer(Modifier.width(6.dp))
                        Text(
                            text = "${slot.start}–${slot.end}",
                            fontSize = 11.sp,
                            fontWeight = if (available) FontWeight.Medium else FontWeight.Normal,
                            color = if (available) CampusText else CampusMuted.copy(alpha = 0.75f),
                        )
                    }
                }
            }
        }
    }
}
