package com.example.smartcumaps.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

private val CampusColorScheme = lightColorScheme(
    primary = CampusGreen,
    onPrimary = Color.White,
    primaryContainer = CampusGreenLight,
    onPrimaryContainer = CampusGreenDark,
    secondary = Color(0xFF4F8F7A),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFDDF3EA),
    onSecondaryContainer = Color(0xFF173F31),
    tertiary = CampusOrange,
    onTertiary = Color.White,
    background = CampusBg,
    onBackground = CampusText,
    surface = CampusCard,
    onSurface = CampusText,
    surfaceVariant = Color(0xFFEDF2EF),
    onSurfaceVariant = CampusMuted,
    outline = CampusOutline,
    error = CampusRed,
    onError = Color.White,
)

@Composable
fun SmartCumapsTheme(
    darkTheme: Boolean = false,
    dynamicColor: Boolean = false,
    content: @Composable () -> Unit,
) {
    // The campus look is deliberately light and green, following the reference workbench.
    MaterialTheme(
        colorScheme = CampusColorScheme,
        typography = Typography,
        content = content,
    )
}
