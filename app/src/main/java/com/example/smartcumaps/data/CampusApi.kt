package com.example.smartcumaps.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit

class ApiException(message: String, val code: Int = 0) : IOException(message)

fun friendlyError(error: Throwable, baseUrl: String? = null): String {
    return when (error) {
        is ApiException -> error.message?.takeIf { it.isNotBlank() }
            ?: "服务返回了错误（HTTP ${error.code}）"
        else -> buildString {
            append("无法连接后端服务")
            if (!baseUrl.isNullOrBlank()) append("（$baseUrl）")
            append("，请确认电脑上的 FastAPI 已启动，并在设置里填写正确地址。")
        }
    }
}

/** Small OkHttp + org.json client for the FastAPI backend. */
class CampusApi(rawBaseUrl: String) {
    val baseUrl: String = normalize(rawBaseUrl)

    private val client = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(180, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .build()

    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()

    suspend fun health(): HealthInfo = withContext(Dispatchers.IO) {
        parseHealth(getObject("/api/health"))
    }

    suspend fun services(): List<ServiceItem> = withContext(Dispatchers.IO) {
        parseServices(getObject("/api/services"))
    }

    suspend fun availability(date: String): ClassroomAvailability = withContext(Dispatchers.IO) {
        parseAvailability(getObject("/api/classrooms/availability?date=$date"))
    }

    suspend fun createBooking(
        classroomId: Int,
        date: String,
        startTime: String,
        endTime: String,
        purpose: String,
    ): Booking = withContext(Dispatchers.IO) {
        val body = JSONObject()
            .put("classroomId", classroomId)
            .put("date", date)
            .put("startTime", startTime)
            .put("endTime", endTime)
            .put("purpose", purpose)
        val root = postObject("/api/bookings", body)
        parseBooking(root.getJSONObject("booking"))
    }

    suspend fun bookings(): List<Booking> = withContext(Dispatchers.IO) {
        parseBookings(getObject("/api/bookings"))
    }

    suspend fun cancelBooking(id: Int): Booking = withContext(Dispatchers.IO) {
        val root = deleteObject("/api/bookings/$id")
        parseBooking(root.getJSONObject("booking"))
    }

    suspend fun timetableWeek(): TimetableWeek = withContext(Dispatchers.IO) {
        parseTimetableWeek(getObject("/api/timetable/week"))
    }

    suspend fun repairOptions(): List<RepairOption> = withContext(Dispatchers.IO) {
        parseRepairOptions(getObject("/api/repair-options"))
    }

    suspend fun repairs(): List<RepairRecord> = withContext(Dispatchers.IO) {
        parseRepairs(getObject("/api/repairs"))
    }

    suspend fun createRepair(
        optionId: String,
        location: String,
        description: String,
    ): RepairRecord = withContext(Dispatchers.IO) {
        val body = JSONObject()
            .put("optionId", optionId)
            .put("location", location)
            .put("description", description)
        val root = postObject("/api/repairs", body)
        parseRepairRecord(root.getJSONObject("repair"))
    }

    suspend fun libraryBooks(): List<LibraryBook> = withContext(Dispatchers.IO) {
        parseLibraryBooks(getObject("/api/library/books"))
    }

    suspend fun libraryLoans(): List<LibraryLoan> = withContext(Dispatchers.IO) {
        parseLibraryLoans(getObject("/api/library/loans"))
    }

    suspend fun borrowBook(bookId: Int): LibraryLoan = withContext(Dispatchers.IO) {
        val body = JSONObject().put("bookId", bookId)
        val root = postObject("/api/library/loans", body)
        parseLibraryLoan(root.getJSONObject("loan"))
    }

    suspend fun returnLoan(loanId: Int): LibraryLoan = withContext(Dispatchers.IO) {
        val root = postObject("/api/library/loans/$loanId/return", JSONObject())
        parseLibraryLoan(root.getJSONObject("loan"))
    }

    suspend fun renewLoan(loanId: Int): LibraryLoan = withContext(Dispatchers.IO) {
        val root = postObject("/api/library/loans/$loanId/renew", JSONObject())
        parseLibraryLoan(root.getJSONObject("loan"))
    }

    suspend fun chat(sessionId: String, message: String): ChatResponse = withContext(Dispatchers.IO) {
        val body = JSONObject().put("sessionId", sessionId).put("message", message)
        parseChatResponse(postObject("/api/agent/chat", body))
    }

    suspend fun confirm(sessionId: String, actionId: String, approved: Boolean): ConfirmResponse =
        withContext(Dispatchers.IO) {
            val body = JSONObject()
                .put("sessionId", sessionId)
                .put("actionId", actionId)
                .put("approved", approved)
            parseConfirmResponse(postObject("/api/agent/confirm", body))
        }

    private fun getObject(path: String): JSONObject {
        val request = Request.Builder().url(baseUrl + path).get().build()
        return execute(request)
    }

    private fun postObject(path: String, body: JSONObject): JSONObject {
        val request = Request.Builder()
            .url(baseUrl + path)
            .post(body.toString().toRequestBody(jsonMediaType))
            .build()
        return execute(request)
    }

    private fun deleteObject(path: String): JSONObject {
        val request = Request.Builder().url(baseUrl + path).delete().build()
        return execute(request)
    }

    private fun execute(request: Request): JSONObject {
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                throw ApiException(parseError(text, response.code), response.code)
            }
            return try {
                JSONObject(text)
            } catch (_: Exception) {
                throw ApiException("服务返回的数据格式不正确", response.code)
            }
        }
    }

    private fun parseError(text: String, code: Int): String {
        if (text.isBlank()) return "服务返回了错误（HTTP $code）"
        return try {
            val root = JSONObject(text)
            when (val detail = root.opt("detail")) {
                is String -> detail
                is JSONArray -> detail.optJSONObject(0)?.optString("msg")
                    ?.takeIf { it.isNotBlank() } ?: "请求参数有误"
                else -> "服务返回了错误（HTTP $code）"
            }
        } catch (_: Exception) {
            "服务返回了错误（HTTP $code）"
        }
    }

    companion object {
        const val DEFAULT_BASE_URL = "http://10.0.2.2:8000"

        fun normalize(raw: String): String {
            var value = raw.trim()
            if (value.isEmpty()) value = DEFAULT_BASE_URL
            if (!value.startsWith("http://", ignoreCase = true) &&
                !value.startsWith("https://", ignoreCase = true)
            ) {
                value = "http://$value"
            }
            return value.trimEnd('/')
        }
    }
}
