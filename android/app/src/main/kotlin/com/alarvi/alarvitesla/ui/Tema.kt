package com.alarvi.alarvitesla.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val Ambar = Color(0xFFFFB020)
val Rojo = Color(0xFFFF5A52)
val Verde = Color(0xFF4CC38A)
val Gris = Color(0xFF8A93A3)

private val colores = darkColorScheme(
    primary = Ambar,
    onPrimary = Color(0xFF1B1300),
    secondary = Color(0xFF7FB2FF),
    background = Color(0xFF0F1115),
    onBackground = Color(0xFFE8EAEE),
    surface = Color(0xFF171A21),
    onSurface = Color(0xFFE8EAEE),
    surfaceVariant = Color(0xFF222632),
    onSurfaceVariant = Color(0xFFB4BBC8),
    surfaceContainer = Color(0xFF171A21),
    surfaceContainerHigh = Color(0xFF1E222B),
    error = Rojo,
)

@Composable
fun TemaAlarvi(contenido: @Composable () -> Unit) {
    MaterialTheme(colorScheme = colores, content = contenido)
}

fun colorSeveridad(s: String) = when (s) {
    "alta" -> Rojo
    "media" -> Ambar
    else -> Gris
}
