package com.example.smartcumaps.ui

import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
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
import androidx.compose.material.icons.rounded.MenuBook
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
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
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.LibraryBook
import com.example.smartcumaps.data.LibraryLoan
import com.example.smartcumaps.data.PlatformTime
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOrange
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusText
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LibrarySheet(
    api: CampusApi,
    baseUrl: String,
    initialTab: Int = 0,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val context = LocalContext.current

    var tab by rememberSaveable { mutableIntStateOf(initialTab) }
    var query by rememberSaveable { mutableStateOf("") }

    var books by remember { mutableStateOf<List<LibraryBook>>(emptyList()) }
    var booksLoading by remember { mutableStateOf(true) }
    var booksError by remember { mutableStateOf<String?>(null) }

    var loans by remember { mutableStateOf<List<LibraryLoan>>(emptyList()) }
    var loansLoading by remember { mutableStateOf(true) }
    var loansError by remember { mutableStateOf<String?>(null) }

    var refreshKey by remember { mutableIntStateOf(0) }
    var busyBookId by remember { mutableStateOf<Int?>(null) }
    var busyLoanId by remember { mutableStateOf<Int?>(null) }

    LaunchedEffect(api, refreshKey) {
        booksLoading = true
        booksError = null
        try {
            books = api.libraryBooks()
        } catch (throwable: Throwable) {
            booksError = friendlyError(throwable, baseUrl)
        } finally {
            booksLoading = false
        }
    }

    LaunchedEffect(api, refreshKey) {
        loansLoading = true
        loansError = null
        try {
            loans = api.libraryLoans()
        } catch (throwable: Throwable) {
            loansError = friendlyError(throwable, baseUrl)
        } finally {
            loansLoading = false
        }
    }

    val borrowedBookIds = loans.map { it.bookId }.toSet()
    val filteredBooks = remember(books, query) {
        val needle = query.trim()
        if (needle.isEmpty()) {
            books
        } else {
            books.filter { book ->
                book.title.contains(needle, ignoreCase = true) ||
                    book.author.contains(needle, ignoreCase = true) ||
                    book.category.contains(needle, ignoreCase = true) ||
                    book.callNumber.contains(needle, ignoreCase = true)
            }
        }
    }

    val borrowBook: (LibraryBook) -> Unit = { book ->
        if (busyBookId == null) {
            busyBookId = book.id
            scope.launch {
                try {
                    val loan = api.borrowBook(book.id)
                    tab = 1
                    refreshKey++
                    Toast.makeText(
                        context,
                        "借阅成功，应还日期：${libraryDate(loan.dueDate)}",
                        Toast.LENGTH_SHORT,
                    ).show()
                } catch (throwable: Throwable) {
                    Toast.makeText(
                        context,
                        friendlyError(throwable, baseUrl),
                        Toast.LENGTH_LONG,
                    ).show()
                } finally {
                    busyBookId = null
                }
            }
        }
    }

    val returnLoan: (LibraryLoan) -> Unit = { loan ->
        if (busyLoanId == null) {
            busyLoanId = loan.id
            scope.launch {
                try {
                    api.returnLoan(loan.id)
                    refreshKey++
                    Toast.makeText(
                        context,
                        "已归还《${loan.bookTitle}》",
                        Toast.LENGTH_SHORT,
                    ).show()
                } catch (throwable: Throwable) {
                    Toast.makeText(
                        context,
                        friendlyError(throwable, baseUrl),
                        Toast.LENGTH_LONG,
                    ).show()
                    refreshKey++
                } finally {
                    busyLoanId = null
                }
            }
        }
    }

    val renewLoan: (LibraryLoan) -> Unit = { loan ->
        if (busyLoanId == null) {
            busyLoanId = loan.id
            scope.launch {
                try {
                    val updated = api.renewLoan(loan.id)
                    refreshKey++
                    Toast.makeText(
                        context,
                        "续借成功，应还日期延长至：${libraryDate(updated.dueDate)}",
                        Toast.LENGTH_SHORT,
                    ).show()
                } catch (throwable: Throwable) {
                    Toast.makeText(
                        context,
                        friendlyError(throwable, baseUrl),
                        Toast.LENGTH_LONG,
                    ).show()
                    refreshKey++
                } finally {
                    busyLoanId = null
                }
            }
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
                title = "图书借阅",
                subtitle = "查询馆藏图书，借书、还书和申请续借",
                onDismiss = onDismiss,
                onRefresh = { refreshKey++ },
            )
            LibraryTabSwitcher(selected = tab, onSelect = { tab = it })
            Spacer(Modifier.height(14.dp))

            if (tab == 0) {
                OutlinedTextField(
                    value = query,
                    onValueChange = { if (it.length <= 40) query = it },
                    label = { Text("搜索馆藏") },
                    placeholder = { Text("书名、作者或分类") },
                    leadingIcon = {
                        Icon(
                            imageVector = Icons.Rounded.Search,
                            contentDescription = null,
                            tint = CampusMuted,
                        )
                    },
                    singleLine = true,
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.fillMaxWidth(),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = CampusGreen,
                        focusedLabelColor = CampusGreen,
                        cursorColor = CampusGreen,
                    ),
                )
                Spacer(Modifier.height(12.dp))
                when {
                    booksLoading -> LoadingBlock("正在加载馆藏图书…")
                    booksError != null -> ErrorBlock(booksError.orEmpty()) { refreshKey++ }
                    filteredBooks.isEmpty() -> EmptyBlock(
                        icon = Icons.Rounded.MenuBook,
                        title = if (query.isBlank()) "图书馆暂时没有馆藏" else "没有找到相关图书",
                        subtitle = if (query.isBlank()) "请稍后刷新重试" else "换个书名或作者试试",
                    )

                    else -> {
                        Text(
                            text = "共 ${filteredBooks.size} 本馆藏，借阅期限 14 天",
                            fontSize = 12.sp,
                            color = CampusMuted,
                        )
                        Spacer(Modifier.height(10.dp))
                        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            filteredBooks.forEach { book ->
                                LibraryBookCard(
                                    book = book,
                                    alreadyBorrowed = book.id in borrowedBookIds,
                                    busy = busyBookId == book.id,
                                    anyBusy = busyBookId != null,
                                    onBorrow = { borrowBook(book) },
                                )
                            }
                        }
                    }
                }
            } else {
                Text(
                    text = "借阅期限 14 天；每本可续借 1 次，每次延长 7 天，逾期不能续借。",
                    fontSize = 11.sp,
                    lineHeight = 17.sp,
                    color = CampusMuted,
                )
                Spacer(Modifier.height(12.dp))
                when {
                    loansLoading -> LoadingBlock("正在加载我的借阅…")
                    loansError != null -> ErrorBlock(loansError.orEmpty()) { refreshKey++ }
                    loans.isEmpty() -> EmptyBlock(
                        icon = Icons.Rounded.MenuBook,
                        title = "还没有借阅中的图书",
                        subtitle = "去馆藏图书里挑一本吧",
                        actionLabel = "去借书",
                        onAction = { tab = 0 },
                    )

                    else -> {
                        Text(
                            text = "当前借阅 ${loans.size} 本",
                            fontSize = 12.sp,
                            color = CampusMuted,
                        )
                        Spacer(Modifier.height(10.dp))
                        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            loans.forEach { loan ->
                                LibraryLoanCard(
                                    loan = loan,
                                    busy = busyLoanId == loan.id,
                                    anyBusy = busyLoanId != null,
                                    onRenew = { renewLoan(loan) },
                                    onReturn = { returnLoan(loan) },
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun LibraryTabSwitcher(selected: Int, onSelect: (Int) -> Unit) {
    val labels = listOf("馆藏图书", "我的借阅")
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
                )
            }
        }
    }
}

@Composable
private fun LibraryBookCard(
    book: LibraryBook,
    alreadyBorrowed: Boolean,
    busy: Boolean,
    anyBusy: Boolean,
    onBorrow: () -> Unit,
) {
    val availableColor = if (book.availableCopies > 0) CampusGreenLight else Color(0xFFFFF1E6)
    val availableTextColor = if (book.availableCopies > 0) CampusGreenDark else CampusOrange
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
                        imageVector = Icons.Rounded.MenuBook,
                        contentDescription = null,
                        tint = CampusGreenDark,
                        modifier = Modifier.size(22.dp),
                    )
                }
                Spacer(Modifier.width(12.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "《${book.title}》",
                        fontSize = 15.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusText,
                    )
                    Spacer(Modifier.height(2.dp))
                    Text(
                        text = "${book.author} · ${book.category}",
                        fontSize = 12.sp,
                        color = CampusMuted,
                    )
                }
                Surface(shape = RoundedCornerShape(10.dp), color = availableColor) {
                    Text(
                        text = if (book.availableCopies > 0) "可借 ${book.availableCopies}/${book.totalCopies}" else "已借完",
                        fontSize = 10.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = availableTextColor,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                    )
                }
            }
            if (book.description.isNotBlank()) {
                Spacer(Modifier.height(9.dp))
                Text(
                    text = book.description,
                    fontSize = 12.sp,
                    lineHeight = 18.sp,
                    color = CampusText,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                )
            }
            Spacer(Modifier.height(10.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    text = "馆藏号 ${book.callNumber}",
                    fontSize = 11.sp,
                    color = CampusMuted,
                    modifier = Modifier.weight(1f),
                )
                Button(
                    onClick = onBorrow,
                    enabled = !busy && !anyBusy && !alreadyBorrowed && book.availableCopies > 0,
                    shape = RoundedCornerShape(20.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
                ) {
                    if (busy) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            color = Color.White,
                            strokeWidth = 2.dp,
                        )
                    } else {
                        Text(
                            text = when {
                                alreadyBorrowed -> "已借阅"
                                book.availableCopies <= 0 -> "暂无可借"
                                else -> "借阅"
                            },
                            fontSize = 13.sp,
                            fontWeight = FontWeight.SemiBold,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun LibraryLoanCard(
    loan: LibraryLoan,
    busy: Boolean,
    anyBusy: Boolean,
    onRenew: () -> Unit,
    onReturn: () -> Unit,
) {
    val dueLabel = libraryDate(loan.dueDate)
    val overdue = loan.overdue
    val cardColor = if (overdue) Color(0xFFFFF8F1) else Color(0xFFF8FBF9)
    val borderColor = if (overdue) Color(0xFFFFE0C5) else Color(0xFFE7F0EA)
    val statusColor = if (overdue) Color(0xFFFFF1E6) else CampusGreenLight
    val statusTextColor = if (overdue) CampusOrange else CampusGreenDark
    val renewHint = when {
        overdue -> "已逾期，请尽快归还，暂不能续借"
        loan.renewCount >= loan.maxRenewals -> "已续借 ${loan.renewCount}/${loan.maxRenewals} 次，不能再次续借"
        else -> "可续借，延长 7 天"
    }
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = cardColor,
        border = BorderStroke(1.dp, borderColor),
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
                        imageVector = Icons.Rounded.MenuBook,
                        contentDescription = null,
                        tint = CampusGreenDark,
                        modifier = Modifier.size(22.dp),
                    )
                }
                Spacer(Modifier.width(12.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "《${loan.bookTitle}》",
                        fontSize = 15.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusText,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Spacer(Modifier.height(2.dp))
                    Text(
                        text = "${loan.author} · 借阅编号 #${loan.id}",
                        fontSize = 12.sp,
                        color = CampusMuted,
                    )
                }
                Surface(shape = RoundedCornerShape(10.dp), color = statusColor) {
                    Text(
                        text = loan.statusLabel,
                        fontSize = 10.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = statusTextColor,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                    )
                }
            }
            Spacer(Modifier.height(12.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = Icons.Rounded.Schedule,
                    contentDescription = null,
                    tint = if (overdue) CampusOrange else CampusGreenDark,
                    modifier = Modifier.size(16.dp),
                )
                Spacer(Modifier.width(5.dp))
                Text(
                    text = "应还日期：$dueLabel",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = if (overdue) CampusOrange else CampusText,
                )
            }
            Spacer(Modifier.height(4.dp))
            Text(
                text = "借阅时间：${libraryTimestamp(loan.borrowedAt)}",
                fontSize = 11.sp,
                color = CampusMuted,
            )
            Spacer(Modifier.height(6.dp))
            Text(
                text = renewHint,
                fontSize = 11.sp,
                color = if (overdue) CampusOrange else CampusMuted,
            )
            Spacer(Modifier.height(10.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                OutlinedButton(
                    onClick = onRenew,
                    enabled = !busy && !anyBusy && loan.canRenew,
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(20.dp),
                    colors = ButtonDefaults.outlinedButtonColors(contentColor = CampusGreenDark),
                ) {
                    Text(text = if (busy) "处理中…" else "申请续借", fontSize = 13.sp)
                }
                Button(
                    onClick = onReturn,
                    enabled = !busy && !anyBusy,
                    modifier = Modifier.weight(1f),
                    shape = RoundedCornerShape(20.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
                ) {
                    Text(text = "归还", fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                }
            }
        }
    }
}

private fun libraryDate(isoDate: String): String {
    val monthDay = PlatformTime.monthDay(isoDate)
    val weekday = PlatformTime.weekdayName(isoDate)
    return if (weekday.isBlank()) isoDate else "$monthDay $weekday"
}

private fun libraryTimestamp(value: String): String {
    return value.take(16).replace("T", " ")
}
