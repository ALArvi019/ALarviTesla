package com.alarvi.alarvitesla.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Campaign
import androidx.compose.material.icons.filled.Highlight
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Button
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.alarvi.alarvitesla.dominio.Textos
import com.alarvi.alarvitesla.red.Estado

@Composable
fun CocheScreen(abrirIncidente: (Int) -> Unit, abrirAlta: () -> Unit, vm: CocheVM = viewModel()) {
    val ui by vm.ui.collectAsStateWithLifecycle()
    var confirmarPitar by remember { mutableStateOf(false) }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        Text("Tu coche", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        AvisoError(ui.error)
        val e = ui.estado
        if (e == null) {
            if (ui.cargando) CircularProgressIndicator()
            return@Column
        }
        if (!e.teslaVinculado) {
            AvisoError("Todavía no has añadido tu coche.")
            Button(onClick = abrirAlta, modifier = Modifier.fillMaxWidth()) { Text("Añadir mi coche") }
        }

        EstadoCentinela(e, abrirIncidente)
        Datos(e)
        if (e.descuidos.isNotEmpty()) {
            Tarjeta {
                Titulo("Ojo")
                for (d in e.descuidos) Text("• ${Textos.descuido(d)}", color = Ambar)
            }
        }

        Titulo("Acciones")
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Boton("Pitar", Icons.Filled.Campaign, ui.enviando == "pitar", Modifier.weight(1f)) { confirmarPitar = true }
            Boton("Luces", Icons.Filled.Highlight, ui.enviando == "luces", Modifier.weight(1f)) { vm.comando("luces") }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Boton("Cerrar", Icons.Filled.Lock, ui.enviando == "cerrar", Modifier.weight(1f)) { vm.comando("cerrar") }
            val encendido = Textos.centinelaEncendido(e.centinela)
            val nombre = if (encendido) "centinela_off" else "centinela_on"
            Boton(if (encendido) "Apagar Centinela" else "Encender Centinela", Icons.Filled.Shield,
                ui.enviando == nombre, Modifier.weight(1f)) { vm.comando(nombre) }
        }
        ui.mensaje?.let { Text(it, color = MaterialTheme.colorScheme.secondary) }

        Tarjeta {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Titulo("Parte del Centinela", Modifier.weight(1f))
                TextButton(onClick = vm::informeAhora, enabled = ui.enviando == null) { Text("Hacer ahora") }
            }
            if (ui.enviando == "informe") CircularProgressIndicator()
            Text(ui.informe?.texto ?: "Todavía no hay ningún parte.")
            ui.informe?.let { Text(it.fecha, style = MaterialTheme.typography.labelSmall, color = Gris) }
        }
    }

    if (confirmarPitar) {
        AlertDialog(
            onDismissRequest = { confirmarPitar = false },
            title = { Text("Pitar") },
            text = { Text("El coche pitará ahora mismo, se oye en toda la calle.") },
            confirmButton = { TextButton(onClick = { confirmarPitar = false; vm.comando("pitar") }) { Text("Pitar") } },
            dismissButton = { TextButton(onClick = { confirmarPitar = false }) { Text("Cancelar") } },
        )
    }
}

@Composable
private fun EstadoCentinela(e: Estado, abrirIncidente: (Int) -> Unit) {
    val color = when (e.centinela) {
        "Panic" -> Rojo
        "Aware" -> Ambar
        "Armed", "Quiet", "Idle" -> Verde
        else -> Gris
    }
    Tarjeta(Modifier.clickable(enabled = e.incidenteAbierto != null) { e.incidenteAbierto?.let(abrirIncidente) }) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Punto(color)
            Text("Centinela: ${Textos.centinela(e.centinela)}", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.SemiBold)
        }
        if (e.incidenteAbierto != null) Etiqueta("Incidente en curso, toca para verlo", Ambar)
        Text("Último dato del coche ${Textos.hace(e.actualizado)}" + if (e.conexion == "DISCONNECTED") ", ahora dormido" else "",
            color = Gris, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun Datos(e: Estado) {
    Tarjeta {
        FilaDato("Cerrado", when (e.cerrado) { true -> "Sí"; false -> "No"; null -> "?" }, if (e.cerrado == false) Ambar else Verde)
        FilaDato("Batería", e.bateria?.let { "${it.toInt()} %" } ?: "?")
        Textos.carga(e.carga)?.let { FilaDato("Carga", it) }
        FilaDato("Dónde", when (e.enCasa) { true -> "En casa"; false -> "Fuera de casa"; null -> "?" })
        e.temperaturaExterior?.let { FilaDato("Fuera", "${"%.0f".format(it)} °C") }
        val presiones = e.presiones.values.filterNotNull()
        if (presiones.isNotEmpty()) FilaDato("Ruedas", presiones.joinToString("  ") { "%.1f".format(it) } + " bar")
    }
}

@Composable
private fun Boton(texto: String, icono: ImageVector, ocupado: Boolean, modifier: Modifier, accion: () -> Unit) {
    FilledTonalButton(onClick = accion, modifier = modifier.height(64.dp), enabled = !ocupado) {
        if (ocupado) CircularProgressIndicator(Modifier.padding(4.dp))
        else {
            Icon(icono, contentDescription = null)
            Text("  $texto")
        }
    }
}
