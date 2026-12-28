package com.example.smartcumaps.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.ChatBubbleOutline
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.Logout
import androidx.compose.material.icons.rounded.Mail
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.AccountUser
import com.example.smartcumaps.ui.theme.CampusBg
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusGreenLight
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText

@Composable
fun ProfileScreen(
    user: AccountUser,
    baseUrl: String,
    showNavBar: Boolean = true,
    navBar: @Composable () -> Unit = {},
    onOpenSettings: () -> Unit = {},
    onOpenMessages: () -> Unit = {},
    onOpenMail: () -> Unit = {},
    onLogout: () -> Unit,
) {
    var confirmLogout by remember { mutableStateOf(false) }
    val initial = user.displayName.trim().firstOrNull()?.toString() ?: "我"

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(CampusBg),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .statusBarsPadding()
                .navigationBarsPadding(),
        ) {
            Column(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp),
            ) {
                Spacer(Modifier.height(18.dp))
                Text(
                    text = "我的",
                    fontSize = 28.sp,
                    fontWeight = FontWeight.ExtraBold,
                    color = CampusText,
                )
                Spacer(Modifier.height(3.dp))
                Text(
                    text = "账号、校园邮箱与登录设置",
                    fontSize = 12.sp,
                    color = CampusMuted,
                )
                Spacer(Modifier.height(16.dp))

                Surface(
                    shape = RoundedCornerShape(24.dp),
                    color = Color.White,
                    border = BorderStroke(1.dp, Color(0xFFE4EEE8)),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Column(modifier = Modifier.padding(18.dp)) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Box(
                                modifier = Modifier
                                    .size(62.dp)
                                    .clip(CircleShape)
                                    .background(CampusGreen),
                                contentAlignment = Alignment.Center,
                            ) {
                                Text(
                                    text = initial.uppercase(),
                                    fontSize = 25.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = Color.White,
                                )
                            }
                            Spacer(Modifier.width(13.dp))
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = user.displayName,
                                    fontSize = 20.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = CampusText,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                )
                                Spacer(Modifier.height(2.dp))
                                Text(
                                    text = "@${user.username}",
                                    fontSize = 12.sp,
                                    color = CampusMuted,
                                )
                            }
                            Surface(
                                shape = RoundedCornerShape(50),
                                color = CampusGreenLight,
                            ) {
                                Text(
                                    text = "已登录",
                                    fontSize = 10.5.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    color = CampusGreenDark,
                                    modifier = Modifier.padding(
                                        horizontal = 9.dp,
                                        vertical = 5.dp,
                                    ),
                                )
                            }
                        }
                        Spacer(Modifier.height(16.dp))
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(1.dp)
                                .background(Color(0xFFEAF1ED)),
                        )
                        Spacer(Modifier.height(11.dp))
                        ProfileInfoRow(label = "账号编号", value = "#${user.id}")
                        ProfileInfoRow(
                            label = "校园邮箱",
                            value = "${user.username}@campus.local",
                        )
                        if (user.createdAt.isNotBlank()) {
                            ProfileInfoRow(
                                label = "注册时间",
                                value = formatProfileTime(user.createdAt),
                            )
                        }
                    }
                }

                Spacer(Modifier.height(17.dp))
                Text(
                    text = "我的服务",
                    fontSize = 14.sp,
                    fontWeight = FontWeight.Bold,
                    color = CampusText,
                )
                Spacer(Modifier.height(9.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                ) {
                    ProfileShortcut(
                        title = "消息",
                        subtitle = "同学私信",
                        icon = Icons.Rounded.ChatBubbleOutline,
                        onClick = onOpenMessages,
                        modifier = Modifier.weight(1f),
                    )
                    ProfileShortcut(
                        title = "邮箱",
                        subtitle = "校园邮箱",
                        icon = Icons.Rounded.Mail,
                        onClick = onOpenMail,
                        modifier = Modifier.weight(1f),
                    )
                }

                Spacer(Modifier.height(14.dp))
                Surface(
                    shape = RoundedCornerShape(18.dp),
                    color = Color.White,
                    border = BorderStroke(1.dp, Color(0xFFE4EEE8)),
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(18.dp))
                        .clickable(onClick = onOpenSettings),
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Box(
                            modifier = Modifier
                                .size(38.dp)
                                .clip(RoundedCornerShape(12.dp))
                                .background(CampusGreenLight),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.Settings,
                                contentDescription = null,
                                tint = CampusGreenDark,
                                modifier = Modifier.size(20.dp),
                            )
                        }
                        Spacer(Modifier.width(10.dp))
                        Column(modifier = Modifier.weight(1f)) {
                            Text(
                                text = "服务器与连接",
                                fontSize = 14.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = CampusText,
                            )
                            Text(
                                text = baseUrl,
                                fontSize = 11.sp,
                                color = CampusMuted,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                            )
                        }
                        Icon(
                            imageVector = Icons.Rounded.ChevronRight,
                            contentDescription = null,
                            tint = CampusMuted,
                        )
                    }
                }

                Spacer(Modifier.height(18.dp))
                Button(
                    onClick = { confirmLogout = true },
                    shape = RoundedCornerShape(18.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = Color(0xFFFDECEB),
                        contentColor = CampusRed,
                    ),
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(52.dp),
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Logout,
                        contentDescription = null,
                        tint = CampusRed,
                        modifier = Modifier.size(19.dp),
                    )
                    Spacer(Modifier.width(7.dp))
                    Text(
                        text = "退出登录",
                        fontSize = 15.sp,
                        fontWeight = FontWeight.SemiBold,
                        color = CampusRed,
                    )
                }
                Spacer(Modifier.height(8.dp))
                Text(
                    text = "退出后会清除本机登录状态，并注销当前设备上的登录令牌。",
                    fontSize = 11.sp,
                    lineHeight = 17.sp,
                    color = CampusMuted,
                    modifier = Modifier.padding(horizontal = 4.dp),
                )
                Spacer(Modifier.height(22.dp))
            }

            if (showNavBar) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 6.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    navBar()
                }
            }
        }
    }

    if (confirmLogout) {
        AlertDialog(
            onDismissRequest = { confirmLogout = false },
            title = { Text("退出登录？", fontWeight = FontWeight.Bold) },
            text = {
                Text(
                    text = "退出后需要重新输入账号和密码才能登录，本机保存的登录状态会被清除。",
                    fontSize = 13.sp,
                    lineHeight = 20.sp,
                    color = CampusText,
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        confirmLogout = false
                        onLogout()
                    },
                    shape = RoundedCornerShape(18.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = CampusRed),
                ) {
                    Text("确认退出", color = Color.White)
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmLogout = false }) {
                    Text("取消", color = CampusMuted)
                }
            },
            containerColor = Color.White,
            shape = RoundedCornerShape(22.dp),
        )
    }
}

@Composable
private fun ProfileInfoRow(label: String, value: String) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 4.dp),
        verticalAlignment = Alignment.Top,
    ) {
        Text(
            text = label,
            fontSize = 11.5.sp,
            color = CampusMuted,
            modifier = Modifier.width(66.dp),
        )
        Text(
            text = value,
            fontSize = 12.5.sp,
            fontWeight = FontWeight.Medium,
            color = CampusText,
            modifier = Modifier.weight(1f),
        )
    }
}

@Composable
private fun ProfileShortcut(
    title: String,
    subtitle: String,
    icon: ImageVector,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = Color.White,
        border = BorderStroke(1.dp, CampusOutline),
        modifier = modifier
            .clip(RoundedCornerShape(18.dp))
            .clickable(onClick = onClick),
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 13.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier
                    .size(36.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(CampusGreenLight),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    imageVector = icon,
                    contentDescription = null,
                    tint = CampusGreenDark,
                    modifier = Modifier.size(19.dp),
                )
            }
            Spacer(Modifier.width(9.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = title,
                    fontSize = 14.sp,
                    fontWeight = FontWeight.SemiBold,
                    color = CampusText,
                )
                Text(
                    text = subtitle,
                    fontSize = 10.5.sp,
                    color = CampusMuted,
                )
            }
            Icon(
                imageVector = Icons.Rounded.ChevronRight,
                contentDescription = null,
                tint = CampusMuted,
                modifier = Modifier.size(18.dp),
            )
        }
    }
}

private fun formatProfileTime(value: String): String {
    val normalized = value.replace("T", " ")
    return if (normalized.length >= 16) normalized.substring(0, 16) else normalized
}
