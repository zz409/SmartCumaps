package com.example.smartcumaps.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.AccountUser
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.HealthInfo
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOrange
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText

@Composable
fun ServerSettingsDialog(
    baseUrl: String,
    health: HealthInfo?,
    healthLoading: Boolean,
    healthError: String?,
    onDismiss: () -> Unit,
    onSave: (String) -> Unit,
    account: AccountUser? = null,
    onLogout: (() -> Unit)? = null,
) {
    var text by rememberSaveable { mutableStateOf(baseUrl) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = {
            Text(
                if (account != null) "设置与账号" else "服务器设置",
                fontWeight = FontWeight.Bold,
            )
        },
        text = {
            Column {
                Text(
                    text = "后端地址",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusText,
                )
                Spacer(Modifier.height(6.dp))
                OutlinedTextField(
                    value = text,
                    onValueChange = { text = it },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                    placeholder = { Text(CampusApi.DEFAULT_BASE_URL, fontSize = 13.sp, color = CampusMuted) },
                    shape = RoundedCornerShape(14.dp),
                    keyboardOptions = KeyboardOptions(
                        keyboardType = KeyboardType.Uri,
                        imeAction = ImeAction.Done,
                    ),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = CampusGreen,
                        focusedLabelColor = CampusGreen,
                        cursorColor = CampusGreen,
                    ),
                )
                Spacer(Modifier.height(8.dp))
                Text(
                    text = "模拟器默认：${CampusApi.DEFAULT_BASE_URL}\n真机请填写电脑的局域网地址，例如 http://192.168.1.100:8000" +
                        if (account != null) "\n修改服务器地址会退出当前登录。" else "",
                    fontSize = 11.sp,
                    lineHeight = 16.sp,
                    color = CampusMuted,
                )
                Spacer(Modifier.height(12.dp))
                when {
                    healthLoading || (health == null && healthError == null) -> {
                        Text("正在检测连接…", fontSize = 12.sp, color = CampusMuted)
                    }

                    healthError != null -> {
                        Text(healthError, fontSize = 12.sp, color = CampusRed)
                    }

                    health != null && health.mode == "model" -> {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(
                                modifier = Modifier
                                    .size(7.dp)
                                    .clip(CircleShape)
                                    .background(CampusGreen),
                            )
                            Spacer(Modifier.size(6.dp))
                            Text(
                                text = "已连接 · 本地模型 ${health.model}",
                                fontSize = 12.sp,
                                color = CampusGreenDark,
                            )
                        }
                    }

                    health != null -> {
                        Text(
                            text = "后端已连接 · 本地模型尚未就绪，将使用规则模式",
                            fontSize = 12.sp,
                            color = CampusOrange,
                        )
                        if (health.warning != null) {
                            Spacer(Modifier.height(4.dp))
                            Text(
                                text = health.warning,
                                fontSize = 11.sp,
                                lineHeight = 16.sp,
                                color = CampusMuted,
                            )
                        }
                    }
                }
                if (account != null) {
                    Spacer(Modifier.height(14.dp))
                    HorizontalDivider(color = CampusOutline)
                    Spacer(Modifier.height(10.dp))
                    Text(
                        text = "当前账号",
                        fontSize = 12.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusMuted,
                    )
                    Spacer(Modifier.height(4.dp))
                    Text(
                        text = account.displayName,
                        fontSize = 16.sp,
                        fontWeight = FontWeight.Bold,
                        color = CampusText,
                    )
                    Text(
                        text = "@${account.username}",
                        fontSize = 12.sp,
                        color = CampusMuted,
                    )
                    if (onLogout != null) {
                        TextButton(onClick = onLogout) {
                            Text("退出登录", color = CampusRed, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = { onSave(text) },
                shape = RoundedCornerShape(20.dp),
                colors = ButtonDefaults.buttonColors(containerColor = CampusGreen),
            ) {
                Text("保存并连接", color = Color.White)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("取消", color = CampusMuted)
            }
        },
        containerColor = Color.White,
        shape = RoundedCornerShape(22.dp),
    )
}
