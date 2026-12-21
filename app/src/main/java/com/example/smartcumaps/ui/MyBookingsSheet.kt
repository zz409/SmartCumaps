package com.example.smartcumaps.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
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
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.EventAvailable
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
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
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.Booking
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.PlatformTime
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText
import android.widget.Toast
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MyBookingsSheet(
    api: CampusApi,
    baseUrl: String,
    onOpenBooking: () -> Unit,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val context = LocalContext.current

    var bookings by remember { mutableStateOf<List<Booking>>(emptyList()) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }
    var cancelTarget by remember { mutableStateOf<Booking?>(null) }
    var cancelling by remember { mutableStateOf(false) }
    var cancelError by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(api, refreshKey) {
        loading = true
        error = null
        try {
            bookings = api.bookings()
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
                title = "我的预约",
                subtitle = "仅显示进行中的教室预约，取消后时段会重新开放",
                onDismiss = onDismiss,
                onRefresh = { refreshKey++ },
            )
            Spacer(Modifier.height(12.dp))

            when {
                loading -> LoadingBlock("正在加载预约…")
                error != null -> ErrorBlock(error.orEmpty()) { refreshKey++ }
                bookings.isEmpty() -> EmptyBlock(
                    icon = Icons.Rounded.EventAvailable,
                    title = "还没有教室预约",
                    subtitle = "去「教室预定」找一间空闲教室吧",
                    actionLabel = "去预定教室",
                    onAction = {
                        onDismiss()
                        onOpenBooking()
                    },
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

    val target = cancelTarget
    if (target != null) {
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
                        text = "${target.classroomName} · ${target.building}",
                        fontSize = 13.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusText,
                    )
                    Text(
                        text = "${PlatformTime.monthDay(target.date)} ${target.weekday} ${target.startTime}–${target.endTime}",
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
                                    api.cancelBooking(target.id)
                                    bookings = bookings.filterNot { it.id == target.id }
                                    cancelTarget = null
                                    cancelError = null
                                    refreshKey++
                                    Toast.makeText(
                                        context,
                                        "已取消预约 #${target.id}",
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
internal fun BookingCard(booking: Booking, onCancel: () -> Unit) {
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = Color(0xFFF8FBF9),
        border = BorderStroke(1.dp, Color(0xFFE7F0EA)),
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(
                    modifier = Modifier
                        .size(46.dp)
                        .clip(RoundedCornerShape(14.dp))
                        .background(CampusGreenLight),
                    contentAlignment = Alignment.Center,
                ) {
                    Icon(
                        imageVector = Icons.Rounded.EventAvailable,
                        contentDescription = null,
                        tint = CampusGreenDark,
                        modifier = Modifier.size(23.dp),
                    )
                }
                Spacer(Modifier.width(12.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = booking.classroomName,
                        fontSize = 15.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusText,
                    )
                    Text(
                        text = "${booking.building} · ${booking.roomNo}",
                        fontSize = 11.sp,
                        color = CampusMuted,
                    )
                }
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = CampusGreenLight,
                ) {
                    Text(
                        text = "进行中",
                        fontSize = 10.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusGreenDark,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                    )
                }
            }
            Spacer(Modifier.height(12.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = Icons.Rounded.CalendarMonth,
                    contentDescription = null,
                    tint = CampusMuted,
                    modifier = Modifier.size(15.dp),
                )
                Spacer(Modifier.width(4.dp))
                Text(
                    text = "${PlatformTime.monthDay(booking.date)} ${booking.weekday}",
                    fontSize = 12.sp,
                    color = CampusText,
                )
                Spacer(Modifier.width(14.dp))
                Icon(
                    imageVector = Icons.Rounded.Schedule,
                    contentDescription = null,
                    tint = CampusMuted,
                    modifier = Modifier.size(15.dp),
                )
                Spacer(Modifier.width(4.dp))
                Text(
                    text = "${booking.startTime}–${booking.endTime}",
                    fontSize = 12.sp,
                    color = CampusText,
                )
            }
            Spacer(Modifier.height(6.dp))
            Text(
                text = "用途：${booking.purpose}",
                fontSize = 12.sp,
                color = CampusMuted,
            )
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 4.dp),
                horizontalArrangement = Arrangement.End,
            ) {
                TextButton(onClick = onCancel) {
                    Text("取消预约", color = CampusRed, fontSize = 12.sp)
                }
            }
        }
    }
}
