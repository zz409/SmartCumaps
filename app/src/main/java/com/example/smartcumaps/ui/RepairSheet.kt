package com.example.smartcumaps.ui

import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.material.icons.rounded.Build
import androidx.compose.material.icons.rounded.Place
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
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
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.RepairOption
import com.example.smartcumaps.data.RepairRecord
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText
import kotlinx.coroutines.launch

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun RepairSheet(
    api: CampusApi,
    baseUrl: String,
    initialTab: Int = 0,
    preferredOptionId: String? = null,
    sheetTitle: String = "后勤报修",
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val scope = rememberCoroutineScope()
    val context = LocalContext.current

    var tab by rememberSaveable { mutableIntStateOf(initialTab) }
    var options by remember { mutableStateOf<List<RepairOption>>(emptyList()) }
    var optionsLoading by remember { mutableStateOf(true) }
    var optionsError by remember { mutableStateOf<String?>(null) }

    var records by remember { mutableStateOf<List<RepairRecord>>(emptyList()) }
    var recordsLoading by remember { mutableStateOf(true) }
    var recordsError by remember { mutableStateOf<String?>(null) }

    var refreshKey by remember { mutableIntStateOf(0) }
    var selectedOptionId by rememberSaveable { mutableStateOf<String?>(null) }
    var location by rememberSaveable { mutableStateOf("") }
    var description by rememberSaveable { mutableStateOf("") }
    var submitting by remember { mutableStateOf(false) }
    var formError by remember { mutableStateOf<String?>(null) }

    LaunchedEffect(api, refreshKey) {
        optionsLoading = true
        optionsError = null
        try {
            options = api.repairOptions()
            if (selectedOptionId != null && options.none { it.id == selectedOptionId }) {
                selectedOptionId = null
            }
            if (selectedOptionId == null && preferredOptionId != null &&
                options.any { it.id == preferredOptionId }
            ) {
                selectedOptionId = preferredOptionId
            }
        } catch (throwable: Throwable) {
            optionsError = friendlyError(throwable, baseUrl)
        } finally {
            optionsLoading = false
        }
    }

    LaunchedEffect(api, refreshKey) {
        recordsLoading = true
        recordsError = null
        try {
            records = api.repairs()
        } catch (throwable: Throwable) {
            recordsError = friendlyError(throwable, baseUrl)
        } finally {
            recordsLoading = false
        }
    }

    val chosenOption = options.firstOrNull { it.id == selectedOptionId }
    val submitRepair: () -> Unit = {
        val option = options.firstOrNull { it.id == selectedOptionId }
        when {
            option == null -> formError = "请选择一个报修项目"
            location.isBlank() -> formError = "请填写报修地点"
            option.requiresDescription && description.isBlank() ->
                formError = "“其他”报修需要填写问题描述"

            !submitting -> {
                submitting = true
                formError = null
                scope.launch {
                    try {
                        val record = api.createRepair(
                            option.id,
                            location.trim(),
                            description.trim(),
                        )
                        selectedOptionId = null
                        location = ""
                        description = ""
                        tab = 1
                        refreshKey++
                        Toast.makeText(
                            context,
                            "报修已提交，记录编号 #${record.id}",
                            Toast.LENGTH_SHORT,
                        ).show()
                    } catch (throwable: Throwable) {
                        formError = friendlyError(throwable, baseUrl)
                    } finally {
                        submitting = false
                    }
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
                title = sheetTitle,
                subtitle = if (preferredOptionId == "network") {
                    "校园网问题会提交到后勤报修记录，可随时查看处理进度"
                } else {
                    "选择常见报修项目并提交，提交后会生成记录"
                },
                onDismiss = onDismiss,
                onRefresh = { refreshKey++ },
            )
            RepairTabSwitcher(selected = tab, onSelect = { tab = it })
            Spacer(Modifier.height(14.dp))

            if (tab == 0) {
                when {
                    optionsLoading -> LoadingBlock("正在加载报修项目…")
                    optionsError != null -> ErrorBlock(optionsError.orEmpty()) { refreshKey++ }
                    else -> {
                        Text(
                            text = "常见报修项目",
                            fontSize = 14.sp,
                            fontWeight = FontWeight.SemiBold,
                            color = CampusText,
                        )
                        Spacer(Modifier.height(8.dp))
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                        ) {
                            options.forEach { option ->
                                val selected = option.id == selectedOptionId
                                Box(
                                    modifier = Modifier
                                        .clip(RoundedCornerShape(16.dp))
                                        .background(
                                            if (selected) CampusGreen else Color(0xFFF5F8F6),
                                        )
                                        .border(
                                            width = 1.dp,
                                            color = if (selected) CampusGreen else Color(0xFFE2ECE6),
                                            shape = RoundedCornerShape(16.dp),
                                        )
                                        .clickable {
                                            selectedOptionId = option.id
                                            formError = null
                                        }
                                        .padding(horizontal = 12.dp, vertical = 9.dp),
                                ) {
                                    Text(
                                        text = option.label,
                                        fontSize = 12.sp,
                                        fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                                        color = if (selected) Color.White else CampusText,
                                    )
                                }
                            }
                        }
                        chosenOption?.hint?.takeIf { it.isNotBlank() }?.let { hint ->
                            Spacer(Modifier.height(8.dp))
                            Text(hint, fontSize = 11.sp, color = CampusMuted)
                        }
                        Spacer(Modifier.height(14.dp))
                        OutlinedTextField(
                            value = location,
                            onValueChange = {
                                if (it.length <= 80) {
                                    location = it
                                    formError = null
                                }
                            },
                            label = { Text("报修地点") },
                            placeholder = { Text("例如：恕园1号楼101") },
                            singleLine = true,
                            shape = RoundedCornerShape(14.dp),
                            modifier = Modifier.fillMaxWidth(),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = CampusGreen,
                                focusedLabelColor = CampusGreen,
                                cursorColor = CampusGreen,
                            ),
                        )
                        Spacer(Modifier.height(10.dp))
                        OutlinedTextField(
                            value = description,
                            onValueChange = {
                                if (it.length <= 500) {
                                    description = it
                                    formError = null
                                }
                            },
                            label = {
                                Text(
                                    if (chosenOption?.requiresDescription == true) {
                                        "问题描述（必填）"
                                    } else {
                                        "问题描述（选填）"
                                    },
                                )
                            },
                            placeholder = {
                                Text(
                                    if (chosenOption?.requiresDescription == true) {
                                        "请描述具体问题，例如：门禁刷卡失灵"
                                    } else {
                                        "例如：从昨晚开始一直滴水"
                                    },
                                )
                            },
                            minLines = 2,
                            maxLines = 4,
                            shape = RoundedCornerShape(14.dp),
                            modifier = Modifier.fillMaxWidth(),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = CampusGreen,
                                focusedLabelColor = CampusGreen,
                                cursorColor = CampusGreen,
                            ),
                        )
                        formError?.let { error ->
                            Spacer(Modifier.height(8.dp))
                            Text(error, fontSize = 12.sp, color = CampusRed)
                        }
                        Spacer(Modifier.height(14.dp))
                        Button(
                            onClick = submitRepair,
                            enabled = !submitting,
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(48.dp),
                            shape = RoundedCornerShape(24.dp),
                            colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
                        ) {
                            if (submitting) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(18.dp),
                                    color = Color.White,
                                    strokeWidth = 2.dp,
                                )
                            } else {
                                Text(
                                    text = "提交报修",
                                    color = Color.White,
                                    fontWeight = FontWeight.SemiBold,
                                )
                            }
                        }
                        Spacer(Modifier.height(6.dp))
                        Text(
                            text = "提交后会生成报修记录，可在“报修记录”中查看。",
                            fontSize = 11.sp,
                            color = CampusMuted,
                        )
                    }
                }
            } else {
                when {
                    recordsLoading -> LoadingBlock("正在加载报修记录…")
                    recordsError != null -> ErrorBlock(recordsError.orEmpty()) { refreshKey++ }
                    records.isEmpty() -> EmptyBlock(
                        icon = Icons.Rounded.Build,
                        title = "还没有报修记录",
                        subtitle = "切换到“我要报修”提交第一条报修",
                        actionLabel = "去报修",
                        onAction = { tab = 0 },
                    )

                    else -> {
                        Text(
                            text = "共 ${records.size} 条报修记录",
                            fontSize = 12.sp,
                            color = CampusMuted,
                        )
                        Spacer(Modifier.height(10.dp))
                        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                            records.forEach { record ->
                                RepairRecordCard(record)
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun RepairTabSwitcher(selected: Int, onSelect: (Int) -> Unit) {
    val labels = listOf("我要报修", "报修记录")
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
private fun RepairRecordCard(record: RepairRecord) {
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
                        imageVector = Icons.Rounded.Build,
                        contentDescription = null,
                        tint = CampusGreenDark,
                        modifier = Modifier.size(22.dp),
                    )
                }
                Spacer(Modifier.width(12.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "#${record.id} ${record.optionLabel}",
                        fontSize = 15.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusText,
                    )
                    Spacer(Modifier.height(2.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Rounded.Place,
                            contentDescription = null,
                            tint = CampusMuted,
                            modifier = Modifier.size(13.dp),
                        )
                        Spacer(Modifier.width(3.dp))
                        Text(
                            text = record.location,
                            fontSize = 12.sp,
                            color = CampusMuted,
                        )
                    }
                }
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = CampusGreenLight,
                ) {
                    Text(
                        text = record.statusLabel.ifBlank { "已提交" },
                        fontSize = 10.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusGreenDark,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                    )
                }
            }
            if (record.description.isNotBlank()) {
                Spacer(Modifier.height(10.dp))
                Text(
                    text = "问题：${record.description}",
                    fontSize = 12.sp,
                    lineHeight = 18.sp,
                    color = CampusText,
                )
            }
            Spacer(Modifier.height(8.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(
                    imageVector = Icons.Rounded.Schedule,
                    contentDescription = null,
                    tint = CampusMuted,
                    modifier = Modifier.size(13.dp),
                )
                Spacer(Modifier.width(4.dp))
                Text(
                    text = formatSubmissionTime(record.createdAt),
                    fontSize = 11.sp,
                    color = CampusMuted,
                )
            }
        }
    }
}

private fun formatSubmissionTime(value: String): String {
    return value.take(16).replace("T", " ")
}
