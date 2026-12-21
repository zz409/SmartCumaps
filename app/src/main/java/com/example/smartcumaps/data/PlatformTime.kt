package com.example.smartcumaps.data

import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale
import java.util.TimeZone

data class CalendarDay(
    val iso: String,
    val title: String,
    val dateLabel: String,
    val weekday: String,
)

/** Date helpers built on Calendar so they work on the project's minSdk 24 without desugaring. */
object PlatformTime {
    private val zone: TimeZone = TimeZone.getTimeZone("Asia/Shanghai")
    private val weekdayNames = listOf("周日", "周一", "周二", "周三", "周四", "周五", "周六")

    private fun formatter(pattern: String): SimpleDateFormat =
        SimpleDateFormat(pattern, Locale.CHINA).apply { timeZone = zone }

    fun todayCalendar(): Calendar {
        val calendar = Calendar.getInstance(zone)
        calendar.set(Calendar.HOUR_OF_DAY, 0)
        calendar.set(Calendar.MINUTE, 0)
        calendar.set(Calendar.SECOND, 0)
        calendar.set(Calendar.MILLISECOND, 0)
        return calendar
    }

    fun iso(calendar: Calendar): String = formatter("yyyy-MM-dd").format(calendar.time)

    fun todayIso(): String = iso(todayCalendar())

    /** After the last slot has started, open the booking page on tomorrow by default. */
    fun defaultBookingDateIso(): String {
        val now = Calendar.getInstance(zone)
        val hour = now.get(Calendar.HOUR_OF_DAY)
        val minute = now.get(Calendar.MINUTE)
        val afterLastSlot = hour > 18 || (hour == 18 && minute >= 30)
        val calendar = todayCalendar()
        if (afterLastSlot) {
            calendar.add(Calendar.DAY_OF_MONTH, 1)
        }
        return iso(calendar)
    }

    fun parseIso(isoDate: String): Calendar? {
        return try {
            val parsed = formatter("yyyy-MM-dd").parse(isoDate) ?: return null
            Calendar.getInstance(zone).apply { time = parsed }
        } catch (_: Exception) {
            null
        }
    }

    fun weekdayName(isoDate: String): String {
        val calendar = parseIso(isoDate) ?: return ""
        return weekdayNames[calendar.get(Calendar.DAY_OF_WEEK) - 1]
    }

    fun monthDay(isoDate: String): String {
        val calendar = parseIso(isoDate) ?: return isoDate
        return formatter("M月d日").format(calendar.time)
    }

    fun monthDaySlash(isoDate: String): String {
        val calendar = parseIso(isoDate) ?: return isoDate
        return formatter("MM/dd").format(calendar.time)
    }

    fun upcomingDays(count: Int = 7): List<CalendarDay> {
        val base = todayCalendar()
        return (0 until count).map { offset ->
            val calendar = base.clone() as Calendar
            calendar.add(Calendar.DAY_OF_MONTH, offset)
            val isoDate = iso(calendar)
            val weekday = weekdayNames[calendar.get(Calendar.DAY_OF_WEEK) - 1]
            val title = when (offset) {
                0 -> "今天"
                1 -> "明天"
                2 -> "后天"
                else -> weekday
            }
            CalendarDay(
                iso = isoDate,
                title = title,
                dateLabel = monthDaySlash(isoDate),
                weekday = weekday,
            )
        }
    }
}
