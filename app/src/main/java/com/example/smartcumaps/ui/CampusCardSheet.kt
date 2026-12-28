package com.example.smartcumaps.ui

import android.widget.Toast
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
import androidx.compose.material.icons.rounded.Wallet
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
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
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.CampusCardOverview
import com.example.smartcumaps.data.CampusCardTransaction
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText
import kotlinx.coroutines.launch
import java.util.Locale

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CampusCardSheet(
    api: CampusApi,
    baseUrl: String,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var overview by remember { mutableStateOf<CampusCardOverview?>(null) }
    var loading by remember { mutableStateOf(true) }
    var error by remember { mutableStateOf<String?>(null) }
    var refreshKey by remember { mutableIntStateOf(0) }
    var busyAmount by remember { mutableStateOf<Int?>(null) }
    var topUpError by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(api, refreshKey) {
        loading = true
        error = null
        try {
            overview = api.campusCard()
        } catch (throwable: Throwable) {
            error = friendlyError(throwable, baseUrl)
        } finally {
            loading = false
        }
    }

    val topUp: (Int) -> Unit = { amount ->
        if (busyAmount == null) {
            busyAmount = amount
            topUpError = null
            scope.launch {
                try {
                    overview = api.topUpCampusCard(amount)
                    Toast.makeText(context, "已充值 ¥$amount（演示）", Toast.LENGTH_SHORT).show()
                } catch (throwable: Throwable) {
                    topUpError = friendlyError(throwable, baseUrl)
                } finally {
                    busyAmount = null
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
                title = "校园一卡通",
                subtitle = "查看余额与交易记录，支持模拟充值",
                onDismiss = onDismiss,
                onRefresh = { refreshKey++ },
            )
            Spacer(Modifier.height(14.dp))
            when {
                loading -> LoadingBlock("正在加载校园卡…")
                error != null -> ErrorBlock(error.orEmpty()) { refreshKey++ }
                overview != null -> {
                    val data = overview!!
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(24.dp))
                            .background(
                                Brush.linearGradient(
                                    colors = listOf(Color(0xFF155F49), Color(0xFF5DB388)),
                                ),
                            )
                            .padding(20.dp),
                    ) {
                        Column {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Icon(
                                    imageVector = Icons.Rounded.Wallet,
                                    contentDescription = null,
                                    tint = Color.White,
                                    modifier = Modifier.size(18.dp),
                                )
                                Spacer(Modifier.width(6.dp))
                                Text(
                                    text = "师大智服 · 校园卡",
                                    color = Color.White.copy(alpha = 0.9f),
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.SemiBold,
                                )
                                Spacer(Modifier.weight(1f))
                                Text(
                                    text = "演示卡",
                                    color = Color.White.copy(alpha = 0.72f),
                                    fontSize = 10.sp,
                                )
                            }
                            Spacer(Modifier.height(24.dp))
                            Text(
                                text = "可用余额",
                                color = Color.White.copy(alpha = 0.75f),
                                fontSize = 11.sp,
                            )
                            Text(
                                text = money(data.card.balance),
                                color = Color.White,
                                fontSize = 34.sp,
                                fontWeight = FontWeight.Bold,
                            )
                            Spacer(Modifier.height(16.dp))
                            Text(
                                text = data.card.cardNo,
                                color = Color.White.copy(alpha = 0.84f),
                                fontSize = 12.sp,
                                letterSpacing = 1.6.sp,
                            )
                            Text(
                                text = "持卡人 ${data.card.holder}（@${data.card.username}）",
                                color = Color.White.copy(alpha = 0.78f),
                                fontSize = 11.sp,
                            )
                        }
                    }
                    Spacer(Modifier.height(16.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            text = "模拟充值",
                            fontSize = 14.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = CampusText,
                        )
                        Spacer(Modifier.weight(1f))
                        Text("仅用于演示", fontSize = 11.sp, color = CampusMuted)
                    }
                    Spacer(Modifier.height(8.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        listOf(20, 50, 100).forEach { amount ->
                            Button(
                                onClick = { topUp(amount) },
                                enabled = busyAmount == null,
                                shape = RoundedCornerShape(14.dp),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = CampusGreenLight,
                                    contentColor = CampusGreenDark,
                                    disabledContainerColor = CampusGreenLight.copy(alpha = 0.55f),
                                ),
                                modifier = Modifier.weight(1f),
                            ) {
                                if (busyAmount == amount) {
                                    CircularProgressIndicator(
                                        color = CampusGreenDark,
                                        strokeWidth = 2.dp,
                                        modifier = Modifier.size(15.dp),
                                    )
                                } else {
                                    Text("¥$amount", fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                                }
                            }
                        }
                    }
                    if (topUpError != null) {
                        Spacer(Modifier.height(6.dp))
                        Text(topUpError.orEmpty(), fontSize = 12.sp, color = CampusRed)
                    }
                    Spacer(Modifier.height(18.dp))
                    Text(
                        text = "交易记录",
                        fontSize = 14.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusText,
                    )
                    Spacer(Modifier.height(6.dp))
                    if (data.transactions.isEmpty()) {
                        Text("暂无交易记录", fontSize = 12.sp, color = CampusMuted)
                    } else {
                        data.transactions.forEachIndexed { index, transaction ->
                            CardTransactionRow(transaction)
                            if (index < data.transactions.lastIndex) {
                                HorizontalDivider(color = Color(0xFFEAF2EC))
                            }
                        }
                    }
                    Spacer(Modifier.height(12.dp))
                    Text(
                        text = "本页面为校园卡功能演示，余额与充值均为模拟数据，不会产生真实扣款。",
                        fontSize = 11.sp,
                        lineHeight = 17.sp,
                        color = CampusMuted,
                    )
                }
            }
        }
    }
}

@Composable
private fun CardTransactionRow(transaction: CampusCardTransaction) {
    val positive = transaction.amountCents >= 0
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(transaction.title, fontSize = 13.sp, color = CampusText)
            Spacer(Modifier.height(2.dp))
            Text(shortDateTime(transaction.createdAt), fontSize = 10.5.sp, color = CampusMuted)
        }
        Text(
            text = (if (positive) "+" else "-") + money(kotlin.math.abs(transaction.amount)),
            fontSize = 14.sp,
            fontWeight = FontWeight.SemiBold,
            color = if (positive) CampusGreenDark else CampusText,
        )
    }
}

private fun money(value: Double): String = "¥%.2f".format(Locale.CHINA, value)

private fun shortDateTime(value: String): String {
    val normalized = value.replace("T", " ")
    return if (normalized.length >= 16) normalized.substring(0, 16) else normalized
}
