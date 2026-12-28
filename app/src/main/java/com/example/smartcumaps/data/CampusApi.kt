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
import java.net.URLEncoder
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
class CampusApi(
    rawBaseUrl: String,
    private val authToken: String? = null,
    private val onUnauthorized: (() -> Unit)? = null,
) {
    val baseUrl: String = normalize(rawBaseUrl)

    private val client = OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(180, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .build()

    private val jsonMediaType = "application/json; charset=utf-8".toMediaType()

    suspend fun register(username: String, displayName: String, password: String): AuthSession =
        withContext(Dispatchers.IO) {
            val body = JSONObject()
                .put("username", username)
                .put("displayName", displayName)
                .put("password", password)
            parseAuthSession(postObject("/api/auth/register", body))
        }

    suspend fun login(username: String, password: String): AuthSession =
        withContext(Dispatchers.IO) {
            val body = JSONObject().put("username", username).put("password", password)
            parseAuthSession(postObject("/api/auth/login", body))
        }

    suspend fun me(): AccountUser = withContext(Dispatchers.IO) {
        parseAccountUser(getObject("/api/auth/me").getJSONObject("user"))
    }

    suspend fun logout(): Unit = withContext(Dispatchers.IO) {
        postObject("/api/auth/logout", JSONObject())
        Unit
    }

    suspend fun searchUsers(query: String): List<AccountUser> = withContext(Dispatchers.IO) {
        val encoded = URLEncoder.encode(query, "UTF-8")
        parseUsers(getObject("/api/users/search?q=$encoded"))
    }

    suspend fun conversations(): ConversationList = withContext(Dispatchers.IO) {
        parseConversationList(getObject("/api/messages/conversations"))
    }

    suspend fun messageThread(username: String): MessageThread = withContext(Dispatchers.IO) {
        parseMessageThread(getObject("/api/messages/with/$username"))
    }

    suspend fun sendMessage(username: String, content: String): DirectMessage =
        withContext(Dispatchers.IO) {
            val body = JSONObject().put("content", content)
            parseDirectMessage(
                postObject("/api/messages/with/$username", body).getJSONObject("message"),
            )
        }

    suspend fun markConversationRead(username: String): Int = withContext(Dispatchers.IO) {
        postObject("/api/messages/with/$username/read", JSONObject()).optInt("marked")
    }

    suspend fun unreadMessageCount(): Int = withContext(Dispatchers.IO) {
        getObject("/api/messages/unread-count").optInt("unread")
    }

    suspend fun mailbox(): MailboxOverview = withContext(Dispatchers.IO) {
        parseMailbox(getObject("/api/mail"))
    }

    suspend fun getMail(id: Int): MailItem = withContext(Dispatchers.IO) {
        parseMailItem(getObject("/api/mail/$id").getJSONObject("email"))
    }

    suspend fun sendMail(to: String, subject: String, body: String): MailItem =
        withContext(Dispatchers.IO) {
            val payload = JSONObject()
                .put("to", to)
                .put("subject", subject)
                .put("body", body)
            parseMailItem(postObject("/api/mail", payload).getJSONObject("email"))
        }

    suspend fun deleteMail(id: Int): Unit = withContext(Dispatchers.IO) {
        postObject("/api/mail/$id/delete", JSONObject())
        Unit
    }

    suspend fun lostFoundItems(): List<LostFoundItem> = withContext(Dispatchers.IO) {
        parseLostFoundItems(getObject("/api/lost-found"))
    }

    suspend fun createLostFound(
        kind: String,
        title: String,
        category: String,
        location: String,
        eventDate: String,
        description: String,
        contact: String,
    ): LostFoundItem = withContext(Dispatchers.IO) {
        val body = JSONObject()
            .put("kind", kind)
            .put("title", title)
            .put("category", category)
            .put("location", location)
            .put("eventDate", eventDate)
            .put("description", description)
            .put("contact", contact)
        parseLostFoundItem(postObject("/api/lost-found", body).getJSONObject("item"))
    }

    suspend fun closeLostFound(id: Int): LostFoundItem = withContext(Dispatchers.IO) {
        parseLostFoundItem(
            postObject("/api/lost-found/$id/close", JSONObject()).getJSONObject("item"),
        )
    }

    suspend fun campusCard(): CampusCardOverview = withContext(Dispatchers.IO) {
        parseCampusCardOverview(getObject("/api/campus-card"))
    }

    suspend fun topUpCampusCard(amount: Int): CampusCardOverview = withContext(Dispatchers.IO) {
        parseCampusCardOverview(
            postObject("/api/campus-card/topup", JSONObject().put("amount", amount)),
        )
    }

    suspend fun shuttleRoutes(): ShuttleOverview = withContext(Dispatchers.IO) {
        parseShuttleOverview(getObject("/api/shuttle/routes"))
    }

    suspend fun seatAvailability(date: String): SeatAvailability = withContext(Dispatchers.IO) {
        parseSeatAvailability(getObject("/api/library/seats/availability?date=$date"))
    }

    suspend fun seatReservations(): List<SeatReservation> = withContext(Dispatchers.IO) {
        parseSeatReservations(getObject("/api/library/seats/reservations"))
    }

    suspend fun reserveSeat(
        seatId: Int,
        date: String,
        startTime: String,
        endTime: String,
    ): SeatReservation = withContext(Dispatchers.IO) {
        val body = JSONObject()
            .put("seatId", seatId)
            .put("date", date)
            .put("startTime", startTime)
            .put("endTime", endTime)
        parseSeatReservation(
            postObject("/api/library/seats/reservations", body).getJSONObject("reservation"),
        )
    }

    suspend fun cancelSeatReservation(id: Int): SeatReservation = withContext(Dispatchers.IO) {
        parseSeatReservation(
            deleteObject("/api/library/seats/reservations/$id").getJSONObject("reservation"),
        )
    }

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

    private fun requestBuilder(path: String): Request.Builder {
        val builder = Request.Builder().url(baseUrl + path).header("Accept", "application/json")
        if (!authToken.isNullOrBlank()) {
            builder.header("Authorization", "Bearer $authToken")
        }
        return builder
    }

    private fun getObject(path: String): JSONObject {
        val request = requestBuilder(path).get().build()
        return execute(request)
    }

    private fun postObject(path: String, body: JSONObject): JSONObject {
        val request = requestBuilder(path)
            .post(body.toString().toRequestBody(jsonMediaType))
            .build()
        return execute(request)
    }

    private fun deleteObject(path: String): JSONObject {
        val request = requestBuilder(path).delete().build()
        return execute(request)
    }

    private fun execute(request: Request): JSONObject {
        client.newCall(request).execute().use { response ->
            val text = response.body?.string().orEmpty()
            if (!response.isSuccessful) {
                if (response.code == 401 &&
                    !request.url.encodedPath.startsWith("/api/auth/")
                ) {
                    onUnauthorized?.invoke()
                }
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
