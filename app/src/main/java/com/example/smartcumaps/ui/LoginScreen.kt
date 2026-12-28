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
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Info
import androidx.compose.material.icons.rounded.School
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.smartcumaps.data.ApiException
import com.example.smartcumaps.data.AuthSession
import com.example.smartcumaps.data.CampusApi
import com.example.smartcumaps.data.HealthInfo
import com.example.smartcumaps.data.friendlyError
import com.example.smartcumaps.ui.theme.CampusBg
import com.example.smartcumaps.ui.theme.CampusGreen
import com.example.smartcumaps.ui.theme.CampusGreenDark
import com.example.smartcumaps.ui.theme.CampusMuted
import com.example.smartcumaps.ui.theme.CampusOrange
import com.example.smartcumaps.ui.theme.CampusOutline
import com.example.smartcumaps.ui.theme.CampusRed
import com.example.smartcumaps.ui.theme.CampusText
import kotlinx.coroutines.launch

/**
 * Account gate for the Android client.  Login and registration both return an
 * opaque bearer token which the app stores and sends with subsequent requests.
 */
@Composable
fun LoginScreen(
    api: CampusApi,
    baseUrl: String,
    health: HealthInfo?,
    healthLoading: Boolean,
    healthError: String?,
    initialNotice: String?,
    onAuthenticated: (AuthSession) -> Unit,
    onOpenSettings: () -> Unit,
) {
    var registering by rememberSaveable { mutableStateOf(false) }
    var username by rememberSaveable { mutableStateOf("") }
    var displayName by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var confirmPassword by remember { mutableStateOf("") }
    var showPassword by remember { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var formError by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()

    fun switchMode(toRegister: Boolean) {
        if (busy || registering == toRegister) return
        registering = toRegister
        formError = null
        confirmPassword = ""
    }

    fun submit() {
        if (busy) return
        val name = username.trim()
        val problem = when {
            name.isEmpty() -> "请输入账号"
            !Regex("^[A-Za-z0-9_]{3,20}$").matches(name) ->
                "账号需为 3–20 位字母、数字或下划线"
            password.isEmpty() -> "请输入密码"
            registering && password.length < 6 -> "密码至少需要 6 位"
            registering && password.length > 64 -> "密码最多 64 位"
            registering && password != confirmPassword -> "两次输入的密码不一致"
            registering && displayName.trim().length > 30 -> "昵称最多 30 个字符"
            else -> null
        }
        if (problem != null) {
            formError = problem
            return
        }
        busy = true
        formError = null
        scope.launch {
            try {
                val session = if (registering) {
                    api.register(name, displayName.trim(), password)
                } else {
                    api.login(name, password)
                }
                onAuthenticated(session)
            } catch (error: Throwable) {
                formError = if (error is ApiException) {
                    error.message?.takeIf { it.isNotBlank() } ?: "操作失败，请稍后再试"
                } else {
                    friendlyError(error, baseUrl)
                }
            } finally {
                busy = false
            }
        }
    }

    val message = formError ?: initialNotice
    val messageIsError = formError != null
    val serverStatus = when {
        healthLoading || (health == null && healthError == null) -> "正在检测服务连接…"
        healthError != null -> "无法连接服务端，点击检查服务器地址"
        health?.mode == "model" -> "服务端在线 · 本地模型已就绪"
        health != null -> "服务端在线 · 当前为规则模式"
        else -> "点击配置服务器地址"
    }
    val serverStatusColor = when {
        healthError != null -> CampusOrange
        health != null -> CampusGreenDark
        else -> CampusMuted
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(CampusBg),
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .navigationBarsPadding()
                .imePadding(),
        ) {
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(
                        Brush.linearGradient(
                            colors = listOf(Color(0xFF217E57), Color(0xFF65BF91)),
                        ),
                    ),
            ) {
                Column(
                    modifier = Modifier
                        .statusBarsPadding()
                        .padding(start = 24.dp, end = 24.dp, top = 28.dp, bottom = 72.dp),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Box(
                            modifier = Modifier
                                .size(44.dp)
                                .clip(RoundedCornerShape(14.dp))
                                .background(Color.White.copy(alpha = 0.18f)),
                            contentAlignment = Alignment.Center,
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.AutoAwesome,
                                contentDescription = null,
                                tint = Color.White,
                                modifier = Modifier.size(24.dp),
                            )
                        }
                        Spacer(Modifier.width(11.dp))
                        Column {
                            Text(
                                text = "师大智服",
                                color = Color.White,
                                fontSize = 21.sp,
                                fontWeight = FontWeight.Bold,
                            )
                            Text(
                                text = "SmartCumaps · 校园服务",
                                color = Color.White.copy(alpha = 0.78f),
                                fontSize = 11.sp,
                            )
                        }
                    }
                    Spacer(Modifier.height(34.dp))
                    Text(
                        text = if (registering) "创建你的账号" else "欢迎回来",
                        color = Color.White,
                        fontSize = 28.sp,
                        fontWeight = FontWeight.Bold,
                    )
                    Spacer(Modifier.height(6.dp))
                    Text(
                        text = if (registering) {
                            "注册后即可预约教室、提交报修和借阅图书"
                        } else {
                            "登录后继续你的校园服务与智能助手"
                        },
                        color = Color.White.copy(alpha = 0.85f),
                        fontSize = 13.sp,
                    )
                }
            }

            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .offset(y = (-36).dp)
                    .padding(horizontal = 16.dp),
                shape = RoundedCornerShape(26.dp),
                color = Color.White,
                shadowElevation = 8.dp,
            ) {
                Column(modifier = Modifier.padding(20.dp)) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(14.dp))
                            .background(Color(0xFFEEF4EF))
                            .padding(4.dp),
                    ) {
                        ModeTab(
                            label = "登录",
                            selected = !registering,
                            enabled = !busy,
                            modifier = Modifier.weight(1f),
                            onClick = { switchMode(false) },
                        )
                        ModeTab(
                            label = "注册",
                            selected = registering,
                            enabled = !busy,
                            modifier = Modifier.weight(1f),
                            onClick = { switchMode(true) },
                        )
                    }
                    Spacer(Modifier.height(16.dp))

                    if (message != null) {
                        Surface(
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(13.dp),
                            color = if (messageIsError) Color(0xFFFFF1EF) else Color(0xFFFFF7E8),
                            border = BorderStroke(
                                1.dp,
                                if (messageIsError) Color(0xFFF2D4CF) else Color(0xFFF0DFC4),
                            ),
                        ) {
                            Text(
                                text = message,
                                color = if (messageIsError) CampusRed else CampusOrange,
                                fontSize = 12.sp,
                                lineHeight = 18.sp,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                            )
                        }
                        Spacer(Modifier.height(12.dp))
                    }

                    if (registering) {
                        AuthTextField(
                            value = displayName,
                            onValueChange = { if (it.length <= 30) displayName = it },
                            label = "昵称（选填）",
                            placeholder = "例如：小明",
                            enabled = !busy,
                            keyboardType = KeyboardType.Text,
                            imeAction = ImeAction.Next,
                        )
                        Spacer(Modifier.height(10.dp))
                    }
                    AuthTextField(
                        value = username,
                        onValueChange = { if (it.length <= 20) username = it },
                        label = "账号",
                        placeholder = "3–20 位字母、数字或下划线",
                        enabled = !busy,
                        keyboardType = KeyboardType.Ascii,
                        imeAction = ImeAction.Next,
                    )
                    Spacer(Modifier.height(10.dp))
                    AuthTextField(
                        value = password,
                        onValueChange = { if (it.length <= 64) password = it },
                        label = "密码",
                        placeholder = if (registering) "至少 6 位" else "输入密码",
                        enabled = !busy,
                        keyboardType = KeyboardType.Password,
                        imeAction = if (registering) ImeAction.Next else ImeAction.Done,
                        isPassword = true,
                        showPassword = showPassword,
                        onTogglePassword = { showPassword = !showPassword },
                        keyboardActions = if (registering) {
                            KeyboardActions.Default
                        } else {
                            KeyboardActions(onDone = { submit() })
                        },
                    )
                    if (registering) {
                        Spacer(Modifier.height(10.dp))
                        AuthTextField(
                            value = confirmPassword,
                            onValueChange = { if (it.length <= 64) confirmPassword = it },
                            label = "确认密码",
                            placeholder = "再次输入密码",
                            enabled = !busy,
                            keyboardType = KeyboardType.Password,
                            imeAction = ImeAction.Done,
                            isPassword = true,
                            showPassword = showPassword,
                            keyboardActions = KeyboardActions(onDone = { submit() }),
                        )
                    }
                    Spacer(Modifier.height(18.dp))
                    Button(
                        onClick = { submit() },
                        enabled = !busy,
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(52.dp),
                        shape = RoundedCornerShape(16.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = CampusGreen,
                            disabledContainerColor = CampusGreen.copy(alpha = 0.55f),
                        ),
                    ) {
                        if (busy) {
                            CircularProgressIndicator(
                                color = Color.White,
                                strokeWidth = 2.dp,
                                modifier = Modifier.size(18.dp),
                            )
                            Spacer(Modifier.width(8.dp))
                        }
                        Text(
                            text = when {
                                busy && registering -> "正在注册…"
                                busy -> "正在登录…"
                                registering -> "注册并进入"
                                else -> "登录"
                            },
                            color = Color.White,
                            fontSize = 15.sp,
                            fontWeight = FontWeight.SemiBold,
                        )
                    }
                    Spacer(Modifier.height(12.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Icon(
                            imageVector = Icons.Rounded.School,
                            contentDescription = null,
                            tint = CampusMuted,
                            modifier = Modifier.size(14.dp),
                        )
                        Spacer(Modifier.width(5.dp))
                        Text(
                            text = "登录后，预约、报修与借阅记录按账号隔离",
                            color = CampusMuted,
                            fontSize = 11.sp,
                            lineHeight = 16.sp,
                        )
                    }
                }
            }

            Surface(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 16.dp)
                    .offset(y = (-20).dp)
                    .clip(RoundedCornerShape(18.dp))
                    .clickable(enabled = !busy, onClick = onOpenSettings),
                shape = RoundedCornerShape(18.dp),
                color = Color.White,
                border = BorderStroke(1.dp, CampusOutline),
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 13.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Info,
                        contentDescription = null,
                        tint = CampusGreenDark,
                        modifier = Modifier.size(20.dp),
                    )
                    Spacer(Modifier.width(10.dp))
                    Column(modifier = Modifier.weight(1f)) {
                        Text(
                            text = "服务器与连接",
                            color = CampusMuted,
                            fontSize = 11.sp,
                        )
                        Text(
                            text = baseUrl,
                            color = CampusText,
                            fontSize = 12.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Spacer(Modifier.height(2.dp))
                        Text(
                            text = serverStatus,
                            color = serverStatusColor,
                            fontSize = 10.5.sp,
                        )
                    }
                    Spacer(Modifier.width(8.dp))
                    Icon(
                        imageVector = Icons.Rounded.Settings,
                        contentDescription = "修改服务器地址",
                        tint = CampusMuted,
                        modifier = Modifier.size(20.dp),
                    )
                }
            }
            Spacer(Modifier.height(24.dp))
        }
    }
}

@Composable
private fun ModeTab(
    label: String,
    selected: Boolean,
    enabled: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(11.dp))
            .background(if (selected) Color.White else Color.Transparent)
            .clickable(enabled = enabled, onClick = onClick)
            .padding(vertical = 9.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text = label,
            color = if (selected) CampusGreenDark else CampusMuted,
            fontSize = 14.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Medium,
        )
    }
}

@Composable
private fun AuthTextField(
    value: String,
    onValueChange: (String) -> Unit,
    label: String,
    placeholder: String,
    enabled: Boolean,
    keyboardType: KeyboardType,
    imeAction: ImeAction,
    modifier: Modifier = Modifier,
    isPassword: Boolean = false,
    showPassword: Boolean = false,
    onTogglePassword: (() -> Unit)? = null,
    keyboardActions: KeyboardActions = KeyboardActions.Default,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = modifier.fillMaxWidth(),
        enabled = enabled,
        singleLine = true,
        label = { Text(label, fontSize = 12.sp) },
        placeholder = {
            Text(
                text = placeholder,
                fontSize = 13.sp,
                color = Color(0xFF9BAA9F),
            )
        },
        shape = RoundedCornerShape(15.dp),
        keyboardOptions = KeyboardOptions(
            keyboardType = keyboardType,
            imeAction = imeAction,
        ),
        keyboardActions = keyboardActions,
        visualTransformation = if (isPassword && !showPassword) {
            PasswordVisualTransformation()
        } else {
            VisualTransformation.None
        },
        trailingIcon = if (isPassword && onTogglePassword != null) {
            {
                IconButton(onClick = onTogglePassword, enabled = enabled) {
                    Icon(
                        imageVector = if (showPassword) {
                            Icons.Rounded.VisibilityOff
                        } else {
                            Icons.Rounded.Visibility
                        },
                        contentDescription = if (showPassword) "隐藏密码" else "显示密码",
                        tint = CampusMuted,
                    )
                }
            }
        } else {
            null
        },
        colors = OutlinedTextFieldDefaults.colors(
            focusedBorderColor = CampusGreen,
            unfocusedBorderColor = CampusOutline,
            focusedLabelColor = CampusGreen,
            unfocusedLabelColor = CampusMuted,
            cursorColor = CampusGreen,
            focusedContainerColor = Color.White,
            unfocusedContainerColor = Color.White,
        ),
    )
}
