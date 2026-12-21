package com.example.smartcumaps.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.material.icons.rounded.MenuBook
import androidx.compose.material.icons.rounded.Person
import androidx.compose.material.icons.rounded.Place
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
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
import com.example.smartcumaps.data.Course
import com.example.smartcumaps.data.PlatformTime
import com.example.smartcumaps.data.TimetableDay
import com.example.smartcumaps.data.TimetableWeek
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusText

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TimetableSheet(
    api: CampusApi,
    baseUrl: String,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)

    var week by remember { mutableStateOf<TimetableWeek?>(null) }
    var selectedIndex by remember { mutableIntStateOf(0) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }

    LaunchedEffect(api, refreshKey) {
        loading = true
        error = null
        try {
            val loaded = api.timetableWeek()
            val previousDate = week?.days?.getOrNull(selectedIndex)?.date
            val today = PlatformTime.todayIso()
            val nextIndex = loaded.days.indexOfFirst { it.date == previousDate }
                .takeIf { it >= 0 }
                ?: loaded.days.indexOfFirst { it.date == today }.takeIf { it >= 0 }
                ?: 0
            week = loaded
            selectedIndex = nextIndex.coerceIn(0, (loaded.days.size - 1).coerceAtLeast(0))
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
            val currentWeek = week
            SheetHeader(
                title = "我的课表",
                subtitle = if (currentWeek == null) {
                    "本周课程安排"
                } else {
                    "${PlatformTime.monthDay(currentWeek.weekStart)} - ${PlatformTime.monthDay(currentWeek.weekEnd)}"
                },
                onDismiss = onDismiss,
                onRefresh = { refreshKey++ },
            )
            Spacer(Modifier.height(12.dp))

            when {
                loading && week == null -> LoadingBlock("正在加载课表…")
                error != null -> ErrorBlock(error.orEmpty()) { refreshKey++ }
                currentWeek == null || currentWeek.days.isEmpty() -> EmptyBlock(
                    icon = Icons.Rounded.CalendarMonth,
                    title = "暂无课表数据",
                    subtitle = "请检查后端服务后重试",
                )

                else -> {
                    val days = currentWeek.days
                    val safeIndex = selectedIndex.coerceIn(0, days.size - 1)
                    val selectedDay = days[safeIndex]

                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .horizontalScroll(rememberScrollState()),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        days.forEachIndexed { index, day ->
                            DayChip(
                                day = day,
                                selected = index == safeIndex,
                                onClick = { selectedIndex = index },
                            )
                        }
                    }
                    Spacer(Modifier.height(16.dp))

                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            text = "${PlatformTime.monthDay(selectedDay.date)} ${selectedDay.weekday}",
                            fontSize = 16.sp,
                            fontWeight = FontWeight.Bold,
                            color = CampusText,
                        )
                        Spacer(Modifier.width(8.dp))
                        Text(
                            text = if (selectedDay.courses.isEmpty()) "无课" else "${selectedDay.courses.size} 门课",
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = CampusGreenDark,
                        )
                    }
                    Spacer(Modifier.height(10.dp))

                    if (selectedDay.courses.isEmpty()) {
                        EmptyBlock(
                            icon = Icons.Rounded.MenuBook,
                            title = "这一天没有课",
                            subtitle = "好好休息，或者去预约一间教室自习吧",
                        )
                    } else {
                        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            selectedDay.courses.forEach { course ->
                                CourseCard(course)
                            }
                        }
                    }
                    Spacer(Modifier.height(8.dp))
                    Text(
                        text = "课表为演示数据，可在后端 data/campus.db 的 courses 表中修改",
                        fontSize = 10.sp,
                        color = CampusMuted,
                        textAlign = TextAlign.Center,
                        modifier = Modifier.fillMaxWidth(),
                    )
                }
            }
        }
    }
}

@Composable
private fun DayChip(day: TimetableDay, selected: Boolean, onClick: () -> Unit) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = Modifier
            .width(52.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(if (selected) CampusGreen else Color(0xFFF5F8F6))
            .clickable(onClick = onClick)
            .padding(vertical = 9.dp),
    ) {
        Text(
            text = day.weekday.removePrefix("周"),
            fontSize = 13.sp,
            fontWeight = FontWeight.SemiBold,
            color = if (selected) Color.White else CampusText,
        )
        Spacer(Modifier.height(2.dp))
        Text(
            text = PlatformTime.monthDaySlash(day.date),
            fontSize = 10.sp,
            color = if (selected) Color.White.copy(alpha = 0.85f) else CampusMuted,
        )
    }
}

@Composable
private fun CourseCard(course: Course) {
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
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                modifier = Modifier.width(52.dp),
            ) {
                Text(
                    text = course.startTime,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusGreenDark,
                )
                Text(
                    text = "—",
                    fontSize = 10.sp,
                    color = CampusMuted,
                )
                Text(
                    text = course.endTime,
                    fontSize = 11.sp,
                    color = CampusMuted,
                )
            }
            Box(
                modifier = Modifier
                    .width(3.dp)
                    .height(46.dp)
                    .clip(RoundedCornerShape(2.dp))
                    .background(CampusGreen.copy(alpha = 0.55f)),
            )
            Spacer(Modifier.width(12.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = course.name,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusText,
                )
                Spacer(Modifier.height(5.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Icon(
                        imageVector = Icons.Rounded.Place,
                        contentDescription = null,
                        tint = CampusMuted,
                        modifier = Modifier.size(14.dp),
                    )
                    Spacer(Modifier.width(3.dp))
                    Text(course.location, fontSize = 12.sp, color = CampusMuted)
                    Spacer(Modifier.width(12.dp))
                    Icon(
                        imageVector = Icons.Rounded.Person,
                        contentDescription = null,
                        tint = CampusMuted,
                        modifier = Modifier.size(14.dp),
                    )
                    Spacer(Modifier.width(3.dp))
                    Text(course.teacher, fontSize = 12.sp, color = CampusMuted)
                }
            }
        }
    }
}
