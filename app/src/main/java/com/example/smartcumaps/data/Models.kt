package com.example.smartcumaps.data

import org.json.JSONArray
import org.json.JSONObject

data class ServiceItem(
    val id: String,
    val name: String,
    val subtitle: String,
    val icon: String,
    val enabled: Boolean,
)

data class TimeSlot(val start: String, val end: String)

data class RoomSlot(val start: String, val end: String, val available: Boolean)

data class ClassroomOption(
    val id: Int,
    val name: String,
    val building: String,
    val roomNo: String,
    val capacity: Int,
    val floor: Int,
    val equipment: List<String>,
    val slots: List<RoomSlot> = emptyList(),
)

data class ClassroomAvailability(
    val date: String,
    val weekday: String,
    val slots: List<TimeSlot>,
    val buildings: List<String>,
    val classrooms: List<ClassroomOption>,
)

data class Booking(
    val id: Int,
    val classroomId: Int,
    val classroomName: String,
    val building: String,
    val roomNo: String,
    val date: String,
    val weekday: String,
    val startTime: String,
    val endTime: String,
    val purpose: String,
    val status: String,
)

data class RepairOption(
    val id: String,
    val label: String,
    val hint: String,
    val requiresDescription: Boolean,
)

data class RepairRecord(
    val id: Int,
    val optionId: String,
    val optionLabel: String,
    val location: String,
    val description: String,
    val reporter: String,
    val status: String,
    val statusLabel: String,
    val createdAt: String,
)

data class LibraryBook(
    val id: Int,
    val title: String,
    val author: String,
    val category: String,
    val callNumber: String,
    val totalCopies: Int,
    val availableCopies: Int,
    val description: String,
)

data class LibraryLoan(
    val id: Int,
    val bookId: Int,
    val bookTitle: String,
    val author: String,
    val category: String,
    val borrowedAt: String,
    val dueDate: String,
    val returnedAt: String?,
    val status: String,
    val statusLabel: String,
    val renewCount: Int,
    val maxRenewals: Int,
    val canRenew: Boolean,
    val overdue: Boolean,
)

data class Course(
    val id: Int,
    val name: String,
    val teacher: String,
    val location: String,
    val startTime: String,
    val endTime: String,
)

data class TimetableDay(
    val date: String,
    val weekday: String,
    val label: String,
    val courses: List<Course>,
)

data class TimetableWeek(
    val weekStart: String,
    val weekEnd: String,
    val days: List<TimetableDay>,
)

data class PendingAction(
    val id: String,
    val type: String,
    val title: String,
    val summary: String,
    val details: List<Pair<String, String>>,
    val confirmLabel: String,
    val cancelLabel: String,
)

data class AgentEvent(
    val name: String,
    val label: String,
    val ok: Boolean,
)

/** Optional call-to-action shown after an agent message, e.g. "前往我的预约". */
data class AgentLink(
    val label: String,
    val target: String,
)

data class ChatResponse(
    val sessionId: String,
    val reply: String,
    val pendingAction: PendingAction?,
    val events: List<AgentEvent>,
    val mode: String,
    val model: String?,
    val warning: String?,
    val link: AgentLink? = null,
)

data class ConfirmResponse(
    val sessionId: String,
    val actionId: String,
    val approved: Boolean,
    val status: String,
    val reply: String,
    val booking: Booking?,
    val link: AgentLink? = null,
    val actionType: String? = null,
    val repair: RepairRecord? = null,
    val loan: LibraryLoan? = null,
)

data class HealthInfo(
    val backendReachable: Boolean,
    val ollamaReachable: Boolean,
    val modelAvailable: Boolean,
    val mode: String,
    val model: String,
    val warning: String?,
)

data class AccountUser(
    val id: Int,
    val username: String,
    val displayName: String,
    val createdAt: String = "",
)

data class AuthSession(
    val token: String,
    val expiresAt: String,
    val user: AccountUser,
)

data class DirectMessage(
    val id: Int,
    val sender: String,
    val recipient: String,
    val content: String,
    val createdAt: String,
    val readAt: String?,
    val mine: Boolean,
)

data class ConversationSummary(
    val peer: AccountUser,
    val lastMessage: DirectMessage,
    val unreadCount: Int,
)

data class ConversationList(
    val conversations: List<ConversationSummary>,
    val unreadTotal: Int,
)

data class MessageThread(
    val peer: AccountUser,
    val messages: List<DirectMessage>,
)

data class MailItem(
    val id: Int,
    val sender: AccountUser,
    val recipient: AccountUser,
    val subject: String,
    val body: String,
    val createdAt: String,
    val readAt: String?,
    val isRead: Boolean,
    val sentByMe: Boolean,
)

data class MailboxOverview(
    val inbox: List<MailItem>,
    val sent: List<MailItem>,
    val unread: Int,
)

data class LostFoundItem(
    val id: Int,
    val kind: String,
    val kindLabel: String,
    val title: String,
    val category: String,
    val location: String,
    val eventDate: String,
    val description: String,
    val contact: String,
    val poster: String,
    val posterName: String,
    val status: String,
    val statusLabel: String,
    val mine: Boolean,
)

data class CampusCard(
    val cardNo: String,
    val balance: Double,
    val balanceCents: Int,
    val holder: String,
    val username: String,
    val status: String,
    val createdAt: String,
)

data class CampusCardTransaction(
    val id: Int,
    val title: String,
    val amount: Double,
    val amountCents: Int,
    val createdAt: String,
)

data class CampusCardOverview(
    val card: CampusCard,
    val transactions: List<CampusCardTransaction>,
)

data class ShuttleRoute(
    val id: String,
    val name: String,
    val stops: List<String>,
    val durationMinutes: Int,
    val outboundTimes: List<String>,
    val inboundTimes: List<String>,
    val scheduleLabel: String,
)

data class ShuttleOverview(
    val now: String,
    val date: String,
    val weekday: String,
    val isWeekend: Boolean,
    val routes: List<ShuttleRoute>,
)

data class SeatOption(
    val id: Int,
    val seatNo: String,
    val features: List<String>,
    val slots: List<RoomSlot>,
)

data class SeatArea(
    val id: Int,
    val name: String,
    val floor: Int,
    val description: String,
    val seats: List<SeatOption>,
)

data class SeatAvailability(
    val date: String,
    val weekday: String,
    val slots: List<TimeSlot>,
    val areas: List<SeatArea>,
)

data class SeatReservation(
    val id: Int,
    val seatId: Int,
    val seatNo: String,
    val areaId: Int,
    val areaName: String,
    val floor: Int,
    val date: String,
    val weekday: String,
    val startTime: String,
    val endTime: String,
    val status: String,
    val statusLabel: String,
    val createdAt: String,
)

data class ChatMessage(
    val id: Long,
    val role: String,
    val content: String,
    val events: List<AgentEvent> = emptyList(),
    val pending: PendingAction? = null,
    val pendingStatus: String = "none",
    val pendingError: String? = null,
    val warning: String? = null,
    val mode: String? = null,
    val link: AgentLink? = null,
)

const val WELCOME_MESSAGE =
    "你好，我是师大智服助手 👋\n我可以帮你查课表、找空闲教室、预约或取消教室、提交后勤报修、借书还书和续借，也可以查当前时间、联网搜索。\n直接说你想做什么，或者点下面的建议试试。"

val defaultServices: List<ServiceItem> = listOf(
    ServiceItem("classroom_booking", "教室预定", "查空闲教室，在线预约", "meeting_room", true),
    ServiceItem("my_bookings", "我的预约", "查看或取消教室预约", "event_available", true),
    ServiceItem("timetable", "我的课表", "本周课程安排", "calendar_month", true),
    ServiceItem("student_affairs", "学工系统", "奖助评优", "school", false),
    ServiceItem("academic_affairs", "教务系统", "教务服务", "account_balance", false),
    ServiceItem("campus_mail", "校园邮箱", "站内邮箱，给同学写信", "mail", true),
    ServiceItem("utilities", "水电费充值", "宿舍水电", "bolt", false),
    ServiceItem("network_repair", "网络故障报修", "校园网报修", "wifi", true),
    ServiceItem("activities", "活动管理", "第二课堂", "campaign", false),
    ServiceItem("dormitory", "公寓管理", "住宿服务", "apartment", false),
    ServiceItem("library", "图书借阅", "借书、还书、续借", "menu_book", true),
    ServiceItem("lost_found", "失物招领", "寻物启事与招领信息", "inventory_2", true),
    ServiceItem("campus_card", "一卡通", "余额查询与模拟充值", "wallet", true),
    ServiceItem("shuttle", "校车查询", "两校区班车时刻", "directions_bus", true),
    ServiceItem("library_seat", "图书馆座位", "自习座位预约", "event_seat", true),
    ServiceItem("messages", "私信", "和同学一对一聊天", "mail", true),
    ServiceItem("repair", "后勤报修", "设施报修，提交后生成记录", "build", true),
)

private fun JSONObject.nullableString(key: String): String? {
    if (!has(key) || isNull(key)) return null
    return optString(key).ifBlank { null }
}

private fun JSONObject.stringList(key: String): List<String> {
    val array = optJSONArray(key) ?: return emptyList()
    return (0 until array.length()).mapNotNull { index ->
        if (array.isNull(index)) null else array.optString(index)
    }
}

private fun JSONArray.objects(): List<JSONObject> =
    (0 until length()).mapNotNull { index -> optJSONObject(index) }

private fun parseEvent(obj: JSONObject): AgentEvent = AgentEvent(
    name = obj.optString("name"),
    label = obj.optString("label"),
    ok = obj.optBoolean("ok", true),
)

private fun parseLink(obj: JSONObject?): AgentLink? {
    if (obj == null || obj == JSONObject.NULL) return null
    val label = obj.optString("label").ifBlank { return null }
    val target = obj.optString("target").ifBlank { return null }
    return AgentLink(label = label, target = target)
}

private fun parsePendingAction(obj: JSONObject?): PendingAction? {
    if (obj == null || obj == JSONObject.NULL) return null
    val details = mutableListOf<Pair<String, String>>()
    val detailsObject = obj.optJSONObject("details")
    if (detailsObject != null) {
        val keys = detailsObject.keys()
        while (keys.hasNext()) {
            val key = keys.next()
            details.add(key to detailsObject.optString(key))
        }
    }
    return PendingAction(
        id = obj.optString("id"),
        type = obj.optString("type", "unknown"),
        title = obj.optString("title", "确认操作"),
        summary = obj.optString("summary"),
        details = details,
        confirmLabel = obj.optString("confirmLabel", "确认"),
        cancelLabel = obj.optString("cancelLabel", "取消"),
    )
}

fun parseBooking(obj: JSONObject): Booking = Booking(
    id = obj.optInt("id"),
    classroomId = obj.optInt("classroomId"),
    classroomName = obj.optString("classroomName"),
    building = obj.optString("building"),
    roomNo = obj.optString("roomNo"),
    date = obj.optString("date"),
    weekday = obj.optString("weekday"),
    startTime = obj.optString("startTime"),
    endTime = obj.optString("endTime"),
    purpose = obj.optString("purpose"),
    status = obj.optString("status", "active"),
)

fun parseHealth(root: JSONObject): HealthInfo {
    val ollama = root.optJSONObject("ollama")
    return HealthInfo(
        backendReachable = true,
        ollamaReachable = ollama?.optBoolean("reachable", false) ?: false,
        modelAvailable = ollama?.optBoolean("modelAvailable", false) ?: false,
        mode = ollama?.optString("mode", "fallback") ?: "fallback",
        model = ollama?.optString("model", "") ?: "",
        warning = root.nullableString("warning"),
    )
}

fun parseAccountUser(obj: JSONObject): AccountUser = AccountUser(
    id = obj.optInt("id"),
    username = obj.optString("username"),
    displayName = obj.optString("displayName").ifBlank { obj.optString("username") },
    createdAt = obj.optString("createdAt"),
)

fun parseAuthSession(root: JSONObject): AuthSession = AuthSession(
    token = root.optString("token"),
    expiresAt = root.optString("expiresAt"),
    user = parseAccountUser(root.getJSONObject("user")),
)

fun parseDirectMessage(obj: JSONObject): DirectMessage = DirectMessage(
    id = obj.optInt("id"),
    sender = obj.optString("sender"),
    recipient = obj.optString("recipient"),
    content = obj.optString("content"),
    createdAt = obj.optString("createdAt"),
    readAt = obj.nullableString("readAt"),
    mine = obj.optBoolean("mine", false),
)

fun parseConversationList(root: JSONObject): ConversationList = ConversationList(
    conversations = (root.optJSONArray("conversations")?.objects() ?: emptyList()).map { item ->
        val peer = item.optJSONObject("peer") ?: JSONObject()
        val last = item.optJSONObject("lastMessage") ?: JSONObject()
        ConversationSummary(
            peer = parseAccountUser(peer),
            lastMessage = parseDirectMessage(last),
            unreadCount = item.optInt("unreadCount"),
        )
    },
    unreadTotal = root.optInt("unreadTotal"),
)

fun parseMessageThread(root: JSONObject): MessageThread = MessageThread(
    peer = parseAccountUser(root.optJSONObject("peer") ?: JSONObject()),
    messages = (root.optJSONArray("messages")?.objects() ?: emptyList()).map(::parseDirectMessage),
)

fun parseUsers(root: JSONObject): List<AccountUser> =
    (root.optJSONArray("users")?.objects() ?: emptyList()).map(::parseAccountUser)

fun parseMailItem(obj: JSONObject): MailItem = MailItem(
    id = obj.optInt("id"),
    sender = parseAccountUser(obj.optJSONObject("sender") ?: JSONObject()),
    recipient = parseAccountUser(obj.optJSONObject("recipient") ?: JSONObject()),
    subject = obj.optString("subject"),
    body = obj.optString("body"),
    createdAt = obj.optString("createdAt"),
    readAt = obj.nullableString("readAt"),
    isRead = obj.optBoolean("isRead", false),
    sentByMe = obj.optBoolean("sentByMe", false),
)

fun parseMailbox(root: JSONObject): MailboxOverview = MailboxOverview(
    inbox = (root.optJSONArray("inbox")?.objects() ?: emptyList()).map(::parseMailItem),
    sent = (root.optJSONArray("sent")?.objects() ?: emptyList()).map(::parseMailItem),
    unread = root.optInt("unread"),
)

fun parseLostFoundItem(obj: JSONObject): LostFoundItem = LostFoundItem(
    id = obj.optInt("id"),
    kind = obj.optString("kind"),
    kindLabel = obj.optString("kindLabel"),
    title = obj.optString("title"),
    category = obj.optString("category"),
    location = obj.optString("location"),
    eventDate = obj.optString("eventDate"),
    description = obj.optString("description"),
    contact = obj.optString("contact"),
    poster = obj.optString("poster"),
    posterName = obj.optString("posterName"),
    status = obj.optString("status", "open"),
    statusLabel = obj.optString("statusLabel"),
    mine = obj.optBoolean("mine", false),
)

fun parseLostFoundItems(root: JSONObject): List<LostFoundItem> =
    (root.optJSONArray("items")?.objects() ?: emptyList()).map(::parseLostFoundItem)

fun parseCampusCardTransaction(obj: JSONObject): CampusCardTransaction =
    CampusCardTransaction(
        id = obj.optInt("id"),
        title = obj.optString("title"),
        amount = obj.optDouble("amount", 0.0),
        amountCents = obj.optInt("amountCents"),
        createdAt = obj.optString("createdAt"),
    )

fun parseCampusCardOverview(root: JSONObject): CampusCardOverview {
    val card = root.getJSONObject("card")
    return CampusCardOverview(
        card = CampusCard(
            cardNo = card.optString("cardNo"),
            balance = card.optDouble("balance", 0.0),
            balanceCents = card.optInt("balanceCents"),
            holder = card.optString("holder"),
            username = card.optString("username"),
            status = card.optString("status", "active"),
            createdAt = card.optString("createdAt"),
        ),
        transactions = (root.optJSONArray("transactions")?.objects() ?: emptyList())
            .map(::parseCampusCardTransaction),
    )
}

fun parseShuttleOverview(root: JSONObject): ShuttleOverview = ShuttleOverview(
    now = root.optString("now"),
    date = root.optString("date"),
    weekday = root.optString("weekday"),
    isWeekend = root.optBoolean("isWeekend", false),
    routes = (root.optJSONArray("routes")?.objects() ?: emptyList()).map { route ->
        ShuttleRoute(
            id = route.optString("id"),
            name = route.optString("name"),
            stops = route.stringList("stops"),
            durationMinutes = route.optInt("durationMinutes"),
            outboundTimes = route.stringList("outboundTimes"),
            inboundTimes = route.stringList("inboundTimes"),
            scheduleLabel = route.optString("scheduleLabel"),
        )
    },
)

fun parseSeatAvailability(root: JSONObject): SeatAvailability = SeatAvailability(
    date = root.optString("date"),
    weekday = root.optString("weekday"),
    slots = (root.optJSONArray("slots")?.objects() ?: emptyList()).map {
        TimeSlot(start = it.optString("start"), end = it.optString("end"))
    },
    areas = (root.optJSONArray("areas")?.objects() ?: emptyList()).map { area ->
        SeatArea(
            id = area.optInt("id"),
            name = area.optString("name"),
            floor = area.optInt("floor"),
            description = area.optString("description"),
            seats = (area.optJSONArray("seats")?.objects() ?: emptyList()).map { seat ->
                SeatOption(
                    id = seat.optInt("id"),
                    seatNo = seat.optString("seatNo"),
                    features = seat.stringList("features"),
                    slots = (seat.optJSONArray("slots")?.objects() ?: emptyList()).map { slot ->
                        RoomSlot(
                            start = slot.optString("start"),
                            end = slot.optString("end"),
                            available = slot.optBoolean("available", false),
                        )
                    },
                )
            },
        )
    },
)

fun parseSeatReservation(obj: JSONObject): SeatReservation = SeatReservation(
    id = obj.optInt("id"),
    seatId = obj.optInt("seatId"),
    seatNo = obj.optString("seatNo"),
    areaId = obj.optInt("areaId"),
    areaName = obj.optString("areaName"),
    floor = obj.optInt("floor"),
    date = obj.optString("date"),
    weekday = obj.optString("weekday"),
    startTime = obj.optString("startTime"),
    endTime = obj.optString("endTime"),
    status = obj.optString("status"),
    statusLabel = obj.optString("statusLabel"),
    createdAt = obj.optString("createdAt"),
)

fun parseSeatReservations(root: JSONObject): List<SeatReservation> =
    (root.optJSONArray("reservations")?.objects() ?: emptyList()).map(::parseSeatReservation)

fun parseServices(root: JSONObject): List<ServiceItem> {
    val services = root.optJSONArray("services") ?: return emptyList()
    return services.objects().map { service ->
        ServiceItem(
            id = service.optString("id"),
            name = service.optString("name"),
            subtitle = service.optString("subtitle"),
            icon = service.optString("icon"),
            enabled = service.optBoolean("enabled", false),
        )
    }
}

fun parseAvailability(root: JSONObject): ClassroomAvailability {
    val slots = (root.optJSONArray("slots")?.objects() ?: emptyList()).map {
        TimeSlot(start = it.optString("start"), end = it.optString("end"))
    }
    val classrooms = (root.optJSONArray("classrooms")?.objects() ?: emptyList()).map { room ->
        ClassroomOption(
            id = room.optInt("id"),
            name = room.optString("name"),
            building = room.optString("building"),
            roomNo = room.optString("roomNo"),
            capacity = room.optInt("capacity"),
            floor = room.optInt("floor"),
            equipment = room.stringList("equipment"),
            slots = (room.optJSONArray("slots")?.objects() ?: emptyList()).map { slot ->
                RoomSlot(
                    start = slot.optString("start"),
                    end = slot.optString("end"),
                    available = slot.optBoolean("available", false),
                )
            },
        )
    }
    return ClassroomAvailability(
        date = root.optString("date"),
        weekday = root.optString("weekday"),
        slots = slots,
        buildings = root.stringList("buildings"),
        classrooms = classrooms,
    )
}

fun parseBookings(root: JSONObject): List<Booking> {
    val array = root.optJSONArray("bookings") ?: return emptyList()
    return array.objects().map(::parseBooking)
}

private fun parseRepairOption(obj: JSONObject): RepairOption = RepairOption(
    id = obj.optString("id"),
    label = obj.optString("label"),
    hint = obj.optString("hint"),
    requiresDescription = obj.optBoolean("requiresDescription", false),
)

fun parseRepairRecord(obj: JSONObject): RepairRecord = RepairRecord(
    id = obj.optInt("id"),
    optionId = obj.optString("optionId"),
    optionLabel = obj.optString("optionLabel"),
    location = obj.optString("location"),
    description = obj.optString("description"),
    reporter = obj.optString("reporter"),
    status = obj.optString("status", "submitted"),
    statusLabel = obj.optString("statusLabel", "已提交"),
    createdAt = obj.optString("createdAt"),
)

fun parseRepairOptions(root: JSONObject): List<RepairOption> {
    val array = root.optJSONArray("options") ?: return emptyList()
    return array.objects().map(::parseRepairOption)
}

fun parseRepairs(root: JSONObject): List<RepairRecord> {
    val array = root.optJSONArray("repairs") ?: return emptyList()
    return array.objects().map(::parseRepairRecord)
}

fun parseLibraryBook(obj: JSONObject): LibraryBook = LibraryBook(
    id = obj.optInt("id"),
    title = obj.optString("title"),
    author = obj.optString("author"),
    category = obj.optString("category"),
    callNumber = obj.optString("callNumber"),
    totalCopies = obj.optInt("totalCopies"),
    availableCopies = obj.optInt("availableCopies"),
    description = obj.optString("description"),
)

fun parseLibraryLoan(obj: JSONObject): LibraryLoan = LibraryLoan(
    id = obj.optInt("id"),
    bookId = obj.optInt("bookId"),
    bookTitle = obj.optString("bookTitle"),
    author = obj.optString("author"),
    category = obj.optString("category"),
    borrowedAt = obj.optString("borrowedAt"),
    dueDate = obj.optString("dueDate"),
    returnedAt = obj.nullableString("returnedAt"),
    status = obj.optString("status", "borrowed"),
    statusLabel = obj.optString("statusLabel", "借阅中"),
    renewCount = obj.optInt("renewCount"),
    maxRenewals = obj.optInt("maxRenewals", 1),
    canRenew = obj.optBoolean("canRenew", false),
    overdue = obj.optBoolean("overdue", false),
)

fun parseLibraryBooks(root: JSONObject): List<LibraryBook> {
    val array = root.optJSONArray("books") ?: return emptyList()
    return array.objects().map(::parseLibraryBook)
}

fun parseLibraryLoans(root: JSONObject): List<LibraryLoan> {
    val array = root.optJSONArray("loans") ?: return emptyList()
    return array.objects().map(::parseLibraryLoan)
}

fun parseTimetableWeek(root: JSONObject): TimetableWeek {
    val days = (root.optJSONArray("days")?.objects() ?: emptyList()).map { day ->
        TimetableDay(
            date = day.optString("date"),
            weekday = day.optString("weekday"),
            label = day.optString("label"),
            courses = (day.optJSONArray("courses")?.objects() ?: emptyList()).map { course ->
                Course(
                    id = course.optInt("id"),
                    name = course.optString("name"),
                    teacher = course.optString("teacher"),
                    location = course.optString("location"),
                    startTime = course.optString("startTime"),
                    endTime = course.optString("endTime"),
                )
            },
        )
    }
    return TimetableWeek(
        weekStart = root.optString("weekStart"),
        weekEnd = root.optString("weekEnd"),
        days = days,
    )
}

fun parseChatResponse(root: JSONObject): ChatResponse {
    val events = (root.optJSONArray("events")?.objects() ?: emptyList()).map(::parseEvent)
    return ChatResponse(
        sessionId = root.optString("sessionId"),
        reply = root.optString("reply"),
        pendingAction = parsePendingAction(root.optJSONObject("pendingAction")),
        events = events,
        mode = root.optString("mode", "fallback"),
        model = root.nullableString("model"),
        warning = root.nullableString("warning"),
        link = parseLink(root.optJSONObject("link")),
    )
}

fun parseConfirmResponse(root: JSONObject): ConfirmResponse {
    val booking = if (root.isNull("booking")) null else root.optJSONObject("booking")?.let(::parseBooking)
    return ConfirmResponse(
        sessionId = root.optString("sessionId"),
        actionId = root.optString("actionId"),
        approved = root.optBoolean("approved", false),
        status = root.optString("status"),
        reply = root.optString("reply"),
        booking = booking,
        link = parseLink(root.optJSONObject("link")),
        actionType = root.nullableString("actionType"),
        repair = root.optJSONObject("repair")?.let(::parseRepairRecord),
        loan = root.optJSONObject("loan")?.let(::parseLibraryLoan),
    )
}
