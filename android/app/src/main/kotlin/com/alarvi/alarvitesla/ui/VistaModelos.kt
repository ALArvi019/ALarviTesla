package com.alarvi.alarvitesla.ui

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.alarvi.alarvitesla.AlarviTeslaApp
import com.alarvi.alarvitesla.dominio.Textos
import com.alarvi.alarvitesla.red.Ajustes
import com.alarvi.alarvitesla.red.DetalleIncidente
import com.alarvi.alarvitesla.red.Estado
import com.alarvi.alarvitesla.red.Incidente
import com.alarvi.alarvitesla.red.Informe
import com.alarvi.alarvitesla.red.MensajeChat
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

private val Application.app get() = this as AlarviTeslaApp

// ---------------------------------------------------------------- coche

data class PantallaCoche(
    val estado: Estado? = null,
    val informe: Informe? = null,
    val cargando: Boolean = true,
    val error: String? = null,
    val enviando: String? = null,
    val mensaje: String? = null,
)

class CocheVM(app: Application) : AndroidViewModel(app) {
    private val api = app.app.api
    private val _ui = MutableStateFlow(PantallaCoche())
    val ui: StateFlow<PantallaCoche> = _ui.asStateFlow()

    init {
        // Mientras la pantalla está abierta, el estado se refresca solo cada 20 segundos.
        viewModelScope.launch {
            while (isActive) {
                cargar()
                delay(20_000)
            }
        }
    }

    fun cargar() {
        viewModelScope.launch {
            runCatching { api.estado() }
                .onSuccess { e -> _ui.update { it.copy(estado = e, cargando = false, error = null) } }
                .onFailure { e -> _ui.update { it.copy(cargando = false, error = e.message) } }
            runCatching { api.informes().firstOrNull() }.onSuccess { i -> _ui.update { it.copy(informe = i) } }
        }
    }

    fun comando(nombre: String) {
        if (_ui.value.enviando != null) return
        _ui.update { it.copy(enviando = nombre, mensaje = null) }
        viewModelScope.launch {
            val texto = runCatching { api.comando(nombre) }.fold(
                onSuccess = { r -> if (r.ok) Textos.comandoHecho(nombre) else "No se pudo: ${r.error ?: "el coche no responde"}" },
                onFailure = { e -> "No se pudo: ${e.message}" },
            )
            _ui.update { it.copy(enviando = null, mensaje = texto) }
            delay(3_000)
            cargar()
        }
    }

    fun informeAhora() {
        _ui.update { it.copy(enviando = "informe") }
        viewModelScope.launch {
            runCatching { api.informeAhora() }
                .onSuccess { i -> _ui.update { it.copy(informe = i, enviando = null) } }
                .onFailure { e -> _ui.update { it.copy(enviando = null, mensaje = e.message) } }
        }
    }

    fun mensajeVisto() = _ui.update { it.copy(mensaje = null) }
}

// ---------------------------------------------------------------- incidentes

data class PantallaIncidentes(
    val lista: List<Incidente> = emptyList(),
    val cargando: Boolean = true,
    val error: String? = null,
    val detalle: DetalleIncidente? = null,
    val fotogramas: Map<String, ByteArray> = emptyMap(),
)

class IncidentesVM(app: Application) : AndroidViewModel(app) {
    private val api = app.app.api
    private val _ui = MutableStateFlow(PantallaIncidentes())
    val ui: StateFlow<PantallaIncidentes> = _ui.asStateFlow()

    fun cargar() {
        _ui.update { it.copy(cargando = true) }
        viewModelScope.launch {
            runCatching { api.incidentes() }
                .onSuccess { l -> _ui.update { it.copy(lista = l, cargando = false, error = null) } }
                .onFailure { e -> _ui.update { it.copy(cargando = false, error = e.message) } }
        }
    }

    fun abrir(id: Int) {
        _ui.update { it.copy(detalle = null, fotogramas = emptyMap()) }
        viewModelScope.launch {
            runCatching { api.incidente(id) }
                .onSuccess { d ->
                    _ui.update { it.copy(detalle = d, error = null) }
                    for (clip in d.clips) for (f in clip.fotogramas) {
                        runCatching { api.fotograma(clip.carpeta, f) }
                            .onSuccess { bytes -> _ui.update { it.copy(fotogramas = it.fotogramas + ("${clip.carpeta}/$f" to bytes)) } }
                    }
                }
                .onFailure { e -> _ui.update { it.copy(error = e.message) } }
        }
    }
}

// ---------------------------------------------------------------- chat

data class PantallaChat(
    val mensajes: List<MensajeChat> = emptyList(),
    val pensando: Boolean = false,
    val error: String? = null,
)

class ChatVM(app: Application) : AndroidViewModel(app) {
    private val api = app.app.api
    private val _ui = MutableStateFlow(PantallaChat())
    val ui: StateFlow<PantallaChat> = _ui.asStateFlow()
    private var nueva = false

    init {
        viewModelScope.launch {
            runCatching { api.historialChat() }.onSuccess { h -> _ui.update { it.copy(mensajes = h) } }
        }
    }

    fun enviar(texto: String) {
        val limpio = texto.trim()
        if (limpio.isEmpty() || _ui.value.pensando) return
        _ui.update { it.copy(mensajes = it.mensajes + MensajeChat("yo", limpio), pensando = true, error = null) }
        val empezar = nueva
        nueva = false
        viewModelScope.launch {
            runCatching { api.chat(limpio, empezar) }
                .onSuccess { r -> _ui.update { it.copy(mensajes = it.mensajes + MensajeChat("claude", r.respuesta), pensando = false) } }
                .onFailure { e -> _ui.update { it.copy(pensando = false, error = e.message) } }
        }
    }

    fun nuevaConversacion() {
        nueva = true
        _ui.update { PantallaChat() }
    }
}

// ---------------------------------------------------------------- ajustes

data class PantallaAjustes(
    val ajustes: Ajustes? = null,
    val guardando: Boolean = false,
    val error: String? = null,
    val mensaje: String? = null,
)

class AjustesVM(app: Application) : AndroidViewModel(app) {
    private val api = app.app.api
    val actualizador = app.app.actualizador
    private val _ui = MutableStateFlow(PantallaAjustes())
    val ui: StateFlow<PantallaAjustes> = _ui.asStateFlow()

    init {
        viewModelScope.launch {
            runCatching { api.ajustes() }
                .onSuccess { a -> _ui.update { it.copy(ajustes = a) } }
                .onFailure { e -> _ui.update { it.copy(error = e.message) } }
        }
        actualizador.comprobar()
    }

    fun cambiar(f: (Ajustes) -> Ajustes) {
        val actual = _ui.value.ajustes ?: return
        val nuevo = f(actual)
        _ui.update { it.copy(ajustes = nuevo, guardando = true) }
        viewModelScope.launch {
            runCatching { api.guardarAjustes(nuevo) }
                .onSuccess { a -> _ui.update { it.copy(ajustes = a, guardando = false, error = null) } }
                .onFailure { e -> _ui.update { it.copy(ajustes = actual, guardando = false, error = e.message) } }
        }
    }

    fun probarAvisos() = accion("Aviso de prueba enviado. Debería llegar en unos segundos.") { api.avisoPrueba() }

    fun configurarTelemetria() = accion("Configuración enviada. El coche la adopta cuando está despierto.") { api.configurarTelemetria() }

    private fun accion(ok: String, bloque: suspend () -> Unit) {
        viewModelScope.launch {
            runCatching { bloque() }
                .onSuccess { _ui.update { it.copy(mensaje = ok) } }
                .onFailure { e -> _ui.update { it.copy(mensaje = "No se pudo: ${e.message}") } }
        }
    }

    fun mensajeVisto() = _ui.update { it.copy(mensaje = null) }
}
