package com.alarvi.alarvitesla.ui

import android.app.Application
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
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
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.compose.viewModel
import com.alarvi.alarvitesla.AlarviTeslaApp
import com.alarvi.alarvitesla.red.CocheTesla
import com.alarvi.alarvitesla.red.EstadoAlta
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

// ---------------------------------------------------------------- estado

data class PantallaAlta(
    val alta: EstadoAlta? = null,
    val coches: List<CocheTesla>? = null,
    val llave: Boolean? = null,
    val ocupado: String? = null,
    val error: String? = null,
    val mensaje: String? = null,
)

/** Añadir el coche paso a paso. Nada de lo que hace esta pantalla despierta al coche. */
class AltaVM(app: Application) : AndroidViewModel(app) {
    private val aplicacion = app as AlarviTeslaApp
    private val api = aplicacion.api
    private val _ui = MutableStateFlow(PantallaAlta())
    val ui: StateFlow<PantallaAlta> = _ui.asStateFlow()

    init {
        cargar()
        // Lo que llega de la vuelta del login, se haya abierto la pantalla antes o después.
        viewModelScope.launch {
            aplicacion.vueltaTesla.filterNotNull().collect { v ->
                aplicacion.vueltaTesla.value = null
                when {
                    v.error != null -> _ui.update { it.copy(error = "Tesla no ha dado permiso: ${v.error}") }
                    v.codigo.isNullOrBlank() || v.estado.isNullOrBlank() -> _ui.update { it.copy(error = "La vuelta de Tesla ha llegado sin código.") }
                    else -> tarea("Guardando el acceso…") {
                        val r = api.codigoTesla(v.codigo, v.estado)
                        _ui.update { it.copy(coches = r.coches, mensaje = "Cuenta de Tesla vinculada.") }
                    }
                }
            }
        }
    }

    fun cargar() {
        viewModelScope.launch {
            runCatching { api.alta() }
                .onSuccess { a -> _ui.update { it.copy(alta = a, error = null) } }
                .onFailure { e -> _ui.update { it.copy(error = e.message) } }
        }
    }

    fun entrarConTesla() = tarea("Abriendo Tesla…") { abrir(api.loginTesla().url) }

    fun verCoches() = tarea("Buscando tus coches…") {
        val coches = api.cochesTesla()
        _ui.update { it.copy(coches = coches) }
    }

    fun elegir(vin: String) = tarea("Guardando el coche…") {
        api.elegirCoche(vin)
        _ui.update { it.copy(llave = null, mensaje = "Coche elegido.") }
    }

    fun anadirLlave() {
        val enlace = _ui.value.alta?.enlaceLlave.orEmpty()
        if (enlace.isBlank()) {
            _ui.update { it.copy(error = "El servidor no tiene TESLA_DOMINIO.") }
            return
        }
        abrir(enlace)
    }

    fun comprobarLlave() = tarea("Preguntando a Tesla…") {
        val ok = api.llave().emparejada
        _ui.update { it.copy(llave = ok) }
    }

    fun enviarTelemetria() = tarea("Enviando la configuración…") {
        api.configurarTelemetria()
        _ui.update { it.copy(mensaje = "Configuración enviada. El coche la adopta la próxima vez que despierte.") }
    }

    private fun abrir(url: String) {
        val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        try {
            aplicacion.startActivity(intent)
        } catch (e: ActivityNotFoundException) {
            _ui.update { it.copy(error = "No hay navegador para abrir $url") }
        }
    }

    private fun tarea(texto: String, bloque: suspend () -> Unit) {
        if (_ui.value.ocupado != null) return
        _ui.update { it.copy(ocupado = texto, error = null, mensaje = null) }
        viewModelScope.launch {
            runCatching { bloque() }
                .onFailure { e -> _ui.update { it.copy(error = e.message) } }
            _ui.update { it.copy(ocupado = null) }
            cargar()
        }
    }
}

// ---------------------------------------------------------------- pantalla

@Composable
fun AltaScreen(volver: () -> Unit, vm: AltaVM = viewModel()) {
    val ui by vm.ui.collectAsStateWithLifecycle()

    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("Tu coche", style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
            TextButton(onClick = volver) { Text("Volver") }
        }
        AvisoError(ui.error)
        ui.mensaje?.let { Text(it, color = Verde) }
        ui.ocupado?.let {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                CircularProgressIndicator(Modifier.width(20.dp))
                Text(it)
            }
        }

        val a = ui.alta ?: run {
            if (ui.error == null) CircularProgressIndicator()
            return@Column
        }
        val libre = ui.ocupado == null

        if (!a.appTesla) {
            AvisoError("Al servidor le faltan los datos de tu app de Tesla: TESLA_CLIENT_ID, TESLA_CLIENT_SECRET y TESLA_DOMINIO. " +
                "Van en su .env, lo explica docs/puesta-en-marcha.md.")
        }

        Paso(1, "Entra con tu cuenta de Tesla", hecho = a.teslaVinculado) {
            Explicacion("Se abre el navegador con la página de Tesla. Al aceptar vuelves aquí solo.")
            if (a.redireccion.isNotBlank()) {
                Explicacion("En developer.tesla.com tu app tiene que tener este redirect URI: ${a.redireccion}")
            }
            Button(onClick = vm::entrarConTesla, enabled = libre && a.appTesla, modifier = Modifier.fillMaxWidth()) {
                Text(if (a.teslaVinculado) "Volver a entrar" else "Entrar con Tesla")
            }
        }

        Paso(2, "Elige el coche", hecho = a.vin.isNotBlank()) {
            if (a.vin.isNotBlank()) FilaDato("Coche", "VIN acabado en ${a.vin.takeLast(6)}")
            ui.coches?.let { coches ->
                if (coches.isEmpty()) Explicacion("Tu cuenta de Tesla no tiene coches.")
                coches.forEach { c ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(c.nombre, fontWeight = FontWeight.Medium)
                            Explicacion("…${c.vin.takeLast(6)}")
                        }
                        if (c.vin == a.vin) Etiqueta("Este", Verde)
                        else TextButton(onClick = { vm.elegir(c.vin) }, enabled = libre) { Text("Elegir") }
                    }
                }
            }
            OutlinedButton(onClick = vm::verCoches, enabled = libre && a.teslaVinculado, modifier = Modifier.fillMaxWidth()) {
                Text("Ver mis coches")
            }
        }

        Paso(3, "Añade la llave virtual", hecho = ui.llave == true) {
            Explicacion("Hazlo junto al coche y con la app de Tesla en el móvil. Se abre la app de Tesla y te pide aprobarlo con la tarjeta llave. " +
                "Sin la llave el coche no acepta comandos ni telemetría.")
            Button(onClick = vm::anadirLlave, enabled = libre && a.vin.isNotBlank(), modifier = Modifier.fillMaxWidth()) { Text("Añadir la llave") }
            OutlinedButton(onClick = vm::comprobarLlave, enabled = libre && a.vin.isNotBlank(), modifier = Modifier.fillMaxWidth()) {
                Text("Comprobar si está puesta")
            }
            when (ui.llave) {
                true -> Text("La llave está puesta.", color = Verde)
                false -> Text("Tesla dice que todavía no está puesta.", color = Ambar)
                null -> {}
            }
        }

        Paso(4, "Activa la telemetría", hecho = a.telemetriaEnviada != null) {
            if (!a.telemetriaLista) {
                Explicacion("Al servidor le falta TELEMETRIA_HOST, el nombre por el que el coche le manda los datos.")
            } else {
                Explicacion("Le dice al coche que mande el Centinela, las puertas y la batería a tu servidor. " +
                    "El servidor la renueva solo cada mes.")
                a.telemetriaEnviada?.let { FilaDato("Enviada", it.take(16).replace('T', ' ')) }
            }
            Button(onClick = vm::enviarTelemetria, enabled = libre && a.telemetriaLista && a.vin.isNotBlank(), modifier = Modifier.fillMaxWidth()) {
                Text("Enviar la configuración al coche")
            }
        }

        Explicacion("Nada de esta pantalla despierta al coche. Si duerme, adopta la telemetría en cuanto despierte.")
    }
}

@Composable
private fun Paso(numero: Int, titulo: String, hecho: Boolean, contenido: @Composable () -> Unit) {
    Tarjeta {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Titulo("$numero. $titulo", Modifier.weight(1f))
            if (hecho) Etiqueta("Hecho", Verde)
        }
        contenido()
    }
}

@Composable
private fun Explicacion(texto: String) {
    Text(texto, color = Gris, style = MaterialTheme.typography.bodySmall)
}
