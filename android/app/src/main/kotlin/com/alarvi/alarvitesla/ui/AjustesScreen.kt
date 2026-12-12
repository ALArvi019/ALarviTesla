package com.alarvi.alarvitesla.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.alarvi.alarvitesla.BuildConfig
import com.alarvi.alarvitesla.dominio.Textos
import com.alarvi.alarvitesla.red.Ventana

@Composable
fun AjustesScreen(abrirAlta: () -> Unit, vm: AjustesVM = viewModel()) {
    val ui by vm.ui.collectAsStateWithLifecycle()
    val act by vm.actualizador.estado.collectAsStateWithLifecycle()

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Ajustes", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            if (ui.guardando) CircularProgressIndicator(Modifier.width(20.dp))
        }
        AvisoError(ui.error)
        ui.mensaje?.let { Text(it, color = MaterialTheme.colorScheme.secondary) }

        act.nueva?.let { v ->
            Tarjeta {
                Titulo("Versión nueva: ${v.version}")
                v.notas?.let { Text(it) }
                act.progreso?.let { LinearProgressIndicator(progress = { it }, modifier = Modifier.fillMaxWidth()) }
                if (act.necesitaPermiso) {
                    Text("Android pide permiso para instalar apps desde esta.")
                    OutlinedButton(onClick = vm.actualizador::abrirAjustesDePermiso) { Text("Dar permiso") }
                }
                Button(onClick = vm.actualizador::instalar, enabled = act.progreso == null) { Text("Actualizar") }
            }
        }
        act.error?.let { AvisoError(it) }

        val a = ui.ajustes ?: run {
            if (ui.error == null) CircularProgressIndicator()
            return@Column
        }

        Tarjeta {
            Titulo("Centinela automático")
            Interruptor("Encender fuera de casa, apagar en casa", a.centinelaUbicacionActivo) { v ->
                vm.cambiar { it.copy(centinelaUbicacionActivo = v) }
            }
            Interruptor("Seguir un horario semanal", a.centinelaHorarioActivo) { v -> vm.cambiar { it.copy(centinelaHorarioActivo = v) } }
            if (a.centinelaHorarioActivo) {
                a.centinelaHorario.forEachIndexed { i, ventana ->
                    EditorVentana(ventana,
                        alCambiar = { nueva -> vm.cambiar { it.copy(centinelaHorario = it.centinelaHorario.toMutableList().also { l -> l[i] = nueva }) } },
                        alBorrar = { vm.cambiar { it.copy(centinelaHorario = it.centinelaHorario.filterIndexed { j, _ -> j != i }) } })
                }
                TextButton(onClick = { vm.cambiar { it.copy(centinelaHorario = it.centinelaHorario + Ventana()) } }) { Text("Añadir franja") }
            }
            Text("Si lo cambias a mano en el coche, se respeta hasta que cambie la situación (aparcar en otro sitio o empezar otra franja).",
                color = Gris, style = MaterialTheme.typography.bodySmall)
        }

        Tarjeta {
            Titulo("Respuesta automática")
            Text("El coche reacciona solo, sin esperar a que mires el móvil. Está apagado salvo que lo actives.",
                color = Gris, style = MaterialTheme.typography.bodySmall)
            Interruptor("Luces si salta la alarma", "luces" in a.respuestaAuto.alarma) { v ->
                vm.cambiar { it.copy(respuestaAuto = it.respuestaAuto.copy(alarma = alternar(it.respuestaAuto.alarma, "luces", v))) }
            }
            Interruptor("Pitar si salta la alarma", "pitar" in a.respuestaAuto.alarma) { v ->
                vm.cambiar { it.copy(respuestaAuto = it.respuestaAuto.copy(alarma = alternar(it.respuestaAuto.alarma, "pitar", v))) }
            }
            Interruptor("Luces si alguien ronda el coche", "luces" in a.respuestaAuto.media) { v ->
                vm.cambiar { it.copy(respuestaAuto = it.respuestaAuto.copy(media = alternar(it.respuestaAuto.media, "luces", v))) }
            }
            Interruptor("Solo dentro del horario", a.respuestaAuto.soloEnHorario) { v ->
                vm.cambiar { it.copy(respuestaAuto = it.respuestaAuto.copy(soloEnHorario = v)) }
            }
        }

        Tarjeta {
            Titulo("Avisos de descuidos")
            Interruptor("Activados", a.descuidos.activo) { v -> vm.cambiar { it.copy(descuidos = it.descuidos.copy(activo = v)) } }
            Interruptor("También en casa", a.descuidos.tambienEnCasa) { v -> vm.cambiar { it.copy(descuidos = it.descuidos.copy(tambienEnCasa = v)) } }
            Interruptor("Avisar al terminar de cargar", a.descuidos.avisarCargaCompleta) { v ->
                vm.cambiar { it.copy(descuidos = it.descuidos.copy(avisarCargaCompleta = v)) }
            }
            CampoNumero("Minutos abierto antes de avisar", a.descuidos.minutosAbierto.toString()) { t ->
                t.toIntOrNull()?.takeIf { it in 1..120 }?.let { n -> vm.cambiar { it.copy(descuidos = it.descuidos.copy(minutosAbierto = n)) } }
            }
            CampoNumero("Presión mínima (bar)", a.descuidos.presionMinimaBar.toString()) { t ->
                t.replace(',', '.').toDoubleOrNull()?.takeIf { it in 1.5..3.5 }?.let { n -> vm.cambiar { it.copy(descuidos = it.descuidos.copy(presionMinimaBar = n)) } }
            }
        }

        Tarjeta {
            Titulo("Claude")
            Interruptor("Resumir cada incidente", a.resumenIa) { v -> vm.cambiar { it.copy(resumenIa = v) } }
            Interruptor("Parte diario del Centinela", a.informeDiario.activo) { v -> vm.cambiar { it.copy(informeDiario = it.informeDiario.copy(activo = v)) } }
            CampoHora("Hora del parte", a.informeDiario.hora) { h -> vm.cambiar { it.copy(informeDiario = it.informeDiario.copy(hora = h)) } }
        }

        Tarjeta {
            Titulo("Tu coche")
            Text("Entrar con tu cuenta de Tesla, elegir el coche, la llave virtual y la telemetría.",
                color = Gris, style = MaterialTheme.typography.bodySmall)
            Button(onClick = abrirAlta, modifier = Modifier.fillMaxWidth()) { Text("Añadir o cambiar el coche") }
        }

        Tarjeta {
            Titulo("Comprobaciones")
            OutlinedButton(onClick = vm::probarAvisos, modifier = Modifier.fillMaxWidth()) { Text("Mandar un aviso de prueba") }
            OutlinedButton(onClick = vm::configurarTelemetria, modifier = Modifier.fillMaxWidth()) { Text("Reenviar la configuración al coche") }
            OutlinedButton(onClick = vm.actualizador::comprobar, modifier = Modifier.fillMaxWidth()) { Text("Buscar actualización") }
            Text("Versión ${BuildConfig.VERSION_NAME}", color = Gris, style = MaterialTheme.typography.bodySmall)
        }
    }
}

private fun alternar(lista: List<String>, valor: String, activo: Boolean) =
    if (activo) (lista + valor).distinct() else lista - valor

@Composable
private fun Interruptor(texto: String, valor: Boolean, alCambiar: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(texto, modifier = Modifier.weight(1f))
        Switch(checked = valor, onCheckedChange = alCambiar)
    }
}

@Composable
private fun CampoNumero(etiqueta: String, valor: String, alConfirmar: (String) -> Unit) {
    var texto by remember(valor) { mutableStateOf(valor) }
    Row(verticalAlignment = Alignment.CenterVertically) {
        OutlinedTextField(texto, { texto = it }, label = { Text(etiqueta) }, singleLine = true, modifier = Modifier.weight(1f))
        if (texto != valor) TextButton(onClick = { alConfirmar(texto) }) { Text("Guardar") }
    }
}

@Composable
private fun CampoHora(etiqueta: String, valor: String, alConfirmar: (String) -> Unit) {
    var texto by remember(valor) { mutableStateOf(valor) }
    Row(verticalAlignment = Alignment.CenterVertically) {
        OutlinedTextField(texto, { texto = it }, label = { Text(etiqueta) }, singleLine = true,
            isError = !Textos.horaValida(texto), modifier = Modifier.weight(1f))
        if (texto != valor && Textos.horaValida(texto)) TextButton(onClick = { alConfirmar(texto) }) { Text("Guardar") }
    }
}

@Composable
private fun EditorVentana(v: Ventana, alCambiar: (Ventana) -> Unit, alBorrar: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            Textos.DIAS.forEachIndexed { i, d ->
                FilterChip(selected = i in v.dias, onClick = {
                    alCambiar(v.copy(dias = if (i in v.dias) v.dias - i else (v.dias + i).sorted()))
                }, label = { Text(d) })
            }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { CampoHora("Desde", v.desde) { alCambiar(v.copy(desde = it)) } }
            Column(Modifier.weight(1f)) { CampoHora("Hasta", v.hasta) { alCambiar(v.copy(hasta = it)) } }
            TextButton(onClick = alBorrar) { Text("Quitar") }
        }
    }
}
