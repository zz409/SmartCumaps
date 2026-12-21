package com.example.smartcumaps

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import com.example.smartcumaps.ui.CampusApp
import com.example.smartcumaps.ui.theme.SmartCumapsTheme

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            SmartCumapsTheme {
                CampusApp()
            }
        }
    }
}
