package com.alarvi.alarvitesla.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel

private val SUGERENCIAS = listOf(
    "Cuánto me he gastado en cargar este mes?",
    "Qué pasó anoche con el Centinela?",
    "Cuántos kilómetros he hecho esta semana?",
)

@Composable
fun ChatScreen(vm: ChatVM = viewModel()) {
    val ui by vm.ui.collectAsStateWithLifecycle()
    var texto by rememberSaveable { mutableStateOf("") }
    val lista = rememberLazyListState()
    LaunchedEffect(ui.mensajes.size, ui.pensando) {
        val total = ui.mensajes.size + if (ui.pensando) 1 else 0
        if (total > 0) lista.animateScrollToItem(total - 1)
    }

    Column(Modifier.fillMaxSize().imePadding()) {
        Row(Modifier.fillMaxWidth().padding(16.dp, 16.dp, 8.dp, 0.dp), verticalAlignment = Alignment.CenterVertically) {
            Text("Chat del coche", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            TextButton(onClick = vm::nuevaConversacion) { Text("Nueva") }
        }
        LazyColumn(
            Modifier.weight(1f).fillMaxWidth().padding(horizontal = 12.dp),
            state = lista,
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (ui.mensajes.isEmpty()) {
                item { Text("Pregunta lo que quieras sobre el coche: viajes, cargas, gasto, incidentes...", color = Gris, modifier = Modifier.padding(8.dp)) }
                items(SUGERENCIAS) { s -> TextButton(onClick = { vm.enviar(s) }) { Text(s) } }
            }
            items(ui.mensajes) { m -> Burbuja(m.texto, mia = m.de == "yo") }
            if (ui.pensando) item { Row(Modifier.padding(8.dp)) { CircularProgressIndicator(); Text("  Consultando los datos...", color = Gris) } }
            ui.error?.let { item { AvisoError(it) } }
        }
        Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically) {
            OutlinedTextField(
                value = texto, onValueChange = { texto = it }, modifier = Modifier.weight(1f),
                placeholder = { Text("Escribe una pregunta") }, maxLines = 4,
            )
            IconButton(onClick = { vm.enviar(texto); texto = "" }, enabled = texto.isNotBlank() && !ui.pensando) {
                Icon(Icons.AutoMirrored.Filled.Send, contentDescription = "Enviar")
            }
        }
    }
}

@Composable
private fun Burbuja(texto: String, mia: Boolean) {
    Box(Modifier.fillMaxWidth(), contentAlignment = if (mia) Alignment.CenterEnd else Alignment.CenterStart) {
        Surface(
            color = if (mia) Ambar.copy(alpha = 0.18f) else MaterialTheme.colorScheme.surfaceContainerHigh,
            shape = RoundedCornerShape(14.dp),
            modifier = Modifier.widthIn(max = 320.dp),
        ) {
            SelectionContainer { Text(texto, modifier = Modifier.padding(12.dp)) }
        }
    }
}
