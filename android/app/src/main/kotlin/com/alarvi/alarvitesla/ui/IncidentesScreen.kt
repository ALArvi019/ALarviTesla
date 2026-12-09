package com.alarvi.alarvitesla.ui

import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.alarvi.alarvitesla.dominio.Textos
import com.alarvi.alarvitesla.red.Incidente

@Composable
fun IncidentesScreen(abrir: (Int) -> Unit, vm: IncidentesVM = viewModel()) {
    val ui by vm.ui.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) { vm.cargar() }

    LazyColumn(
        Modifier.fillMaxSize().padding(horizontal = 16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        item {
            Text("Centinela", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold,
                modifier = Modifier.padding(top = 16.dp))
        }
        item { AvisoError(ui.error) }
        if (ui.cargando && ui.lista.isEmpty()) item { CircularProgressIndicator() }
        if (!ui.cargando && ui.lista.isEmpty()) item { Text("Sin incidentes. Cuando el Centinela vea algo, saldrá aquí.", color = Gris) }
        items(ui.lista, key = { it.id }) { inc -> FilaIncidente(inc) { abrir(inc.id) } }
        item { Text("", Modifier.height(16.dp)) }
    }
}

@Composable
private fun FilaIncidente(inc: Incidente, alPulsar: () -> Unit) {
    Tarjeta(Modifier.clickable(onClick = alPulsar)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Punto(colorSeveridad(inc.severidad))
            Text(Textos.fecha(inc.inicio), fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
            Etiqueta(Textos.severidad(inc.severidad), colorSeveridad(inc.severidad))
        }
        val donde = when (inc.enCasa) { 1 -> ", en casa"; 0 -> ", fuera"; else -> "" }
        val clips = if (inc.clips > 0) ", ${inc.clips} clip(s)" else ""
        Text("${inc.eventos} detección(es), ${Textos.duracion(inc.inicio, inc.fin)}$donde$clips", color = Gris)
        inc.resumen?.let { Text(it) }
    }
}

@Composable
fun DetalleIncidenteScreen(id: Int, volver: () -> Unit, vm: IncidentesVM = viewModel()) {
    val ui by vm.ui.collectAsStateWithLifecycle()
    LaunchedEffect(id) { vm.abrir(id) }
    val d = ui.detalle

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = volver) { Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "Volver") }
            Text("Incidente", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
        }
        AvisoError(ui.error)
        if (d == null || d.id != id) {
            CircularProgressIndicator()
            return@Column
        }
        Tarjeta {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(Textos.fecha(d.inicio), style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f))
                Etiqueta(Textos.severidad(d.severidad), colorSeveridad(d.severidad))
            }
            FilaDato("Duración", Textos.duracion(d.inicio, d.fin))
            FilaDato("Detecciones", d.eventos.toString())
            FilaDato("Saltó la alarma", if (d.alarma == 1) "Sí" else "No", if (d.alarma == 1) Rojo else Verde)
            d.motivoCierre?.let { FilaDato("Terminó por", it) }
        }
        d.resumen?.let { Tarjeta { Titulo("Qué pasó"); Text(it) } }

        Tarjeta {
            Titulo("Línea de tiempo")
            for (p in d.lineaTiempo) {
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Punto(if (p.tipo == "Panic") Rojo else Ambar)
                    Text(Textos.soloHora(p.ts), fontWeight = FontWeight.Medium)
                    Text(Textos.centinela(p.tipo))
                }
            }
            for (c in d.comandos) {
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Punto(if (c.ok == 1) Verde else Gris)
                    Text(Textos.soloHora(c.ts), fontWeight = FontWeight.Medium)
                    Text("${Textos.nombreComando(c.nombre)} (${c.origen})")
                }
            }
        }

        for (clip in d.clips) {
            Tarjeta {
                Titulo("Clip de las ${Textos.soloHora(clip.ts)}")
                Text(clip.descripcion ?: when (clip.estado) {
                    "procesando" -> "Revisándolo..."
                    "error" -> "Claude no pudo revisarlo."
                    else -> "Sin descripción."
                })
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(clip.fotogramas) { f ->
                        val bytes = ui.fotogramas["${clip.carpeta}/$f"]
                        val imagen = remember(bytes) { bytes?.let { BitmapFactory.decodeByteArray(it, 0, it.size)?.asImageBitmap() } }
                        if (imagen != null) {
                            Image(imagen, contentDescription = f, contentScale = ContentScale.Crop,
                                modifier = Modifier.width(220.dp).height(124.dp).clip(RoundedCornerShape(10.dp)))
                        }
                    }
                }
            }
        }
        if (d.clips.isEmpty()) {
            Text("Sin clips. Los vídeos se quedan en el USB del coche, cuando lleguen a la carpeta de clips del servidor se revisarán solos.",
                color = Gris, style = MaterialTheme.typography.bodySmall, modifier = Modifier.fillMaxWidth())
        }
    }
}
