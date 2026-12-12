package com.alarvi.alarvitesla.red

import kotlinx.serialization.Serializable

// Los nombres van en snake_case en el JSON. La conversión la hace el Json de Api.kt.

@Serializable
data class Estado(
    val centinela: String? = null,
    val cerrado: Boolean? = null,
    val marcha: String? = null,
    val bateria: Double? = null,
    val carga: String? = null,
    val puertas: Map<String, Boolean>? = null,
    val ventanillas: Map<String, String?> = emptyMap(),
    val presiones: Map<String, Double?> = emptyMap(),
    val temperaturaExterior: Double? = null,
    val enCasa: Boolean? = null,
    val conUbicacion: Boolean = false,
    val conexion: String? = null,
    val actualizado: String? = null,
    val incidenteAbierto: Int? = null,
    val descuidos: List<String> = emptyList(),
    val teslaVinculado: Boolean = false,
    val iaDisponible: Boolean = false,
    val avisosDisponibles: Boolean = false,
)

@Serializable
data class Incidente(
    val id: Int,
    val inicio: String,
    val fin: String? = null,
    val severidad: String = "baja",
    val eventos: Int = 0,
    val alarma: Int = 0,
    val enCasa: Int? = null,
    val resumen: String? = null,
    val motivoCierre: String? = null,
    val clips: Int = 0,
)

@Serializable
data class PuntoLinea(val ts: String, val tipo: String)

@Serializable
data class ComandoHecho(val ts: String, val nombre: String, val origen: String, val ok: Int)

@Serializable
data class Clip(
    val carpeta: String,
    val ts: String,
    val motivo: String? = null,
    val estado: String,
    val descripcion: String? = null,
    val fotogramas: List<String> = emptyList(),
)

@Serializable
data class DetalleIncidente(
    val id: Int,
    val inicio: String,
    val fin: String? = null,
    val severidad: String = "baja",
    val eventos: Int = 0,
    val alarma: Int = 0,
    val enCasa: Int? = null,
    val resumen: String? = null,
    val motivoCierre: String? = null,
    val lineaTiempo: List<PuntoLinea> = emptyList(),
    val comandos: List<ComandoHecho> = emptyList(),
    val clips: List<Clip> = emptyList(),
)

@Serializable
data class Aviso(val id: Int, val ts: String, val tipo: String, val titulo: String, val texto: String, val incidenteId: Int? = null)

@Serializable
data class Ventana(val dias: List<Int> = (0..6).toList(), val desde: String = "23:00", val hasta: String = "07:30")

@Serializable
data class RespuestaAuto(
    val alarma: List<String> = emptyList(),
    val media: List<String> = emptyList(),
    val soloEnHorario: Boolean = true,
)

@Serializable
data class AjustesDescuidos(
    val activo: Boolean = true,
    val tambienEnCasa: Boolean = false,
    val minutosAbierto: Int = 10,
    val minutosPuerta: Int = 5,
    val minutosVentanilla: Int = 10,
    val presionMinimaBar: Double = 2.6,
    val avisarCargaCompleta: Boolean = true,
)

@Serializable
data class InformeDiario(val activo: Boolean = true, val hora: String = "08:30")

@Serializable
data class Ajustes(
    val centinelaHorarioActivo: Boolean = false,
    val centinelaHorario: List<Ventana> = listOf(Ventana()),
    val centinelaUbicacionActivo: Boolean = false,
    val respuestaAuto: RespuestaAuto = RespuestaAuto(),
    val descuidos: AjustesDescuidos = AjustesDescuidos(),
    val informeDiario: InformeDiario = InformeDiario(),
    val resumenIa: Boolean = true,
)

@Serializable
data class Informe(val fecha: String, val texto: String)

@Serializable
data class MensajeChat(val de: String, val texto: String)

@Serializable
data class RespuestaChat(val respuesta: String)

@Serializable
data class ResultadoComando(val ok: Boolean, val error: String? = null)

@Serializable
data class VersionApp(val version: String, val versionCode: Int, val sha256: String, val tamano: Long = 0, val notas: String? = null)

@Serializable
data class EstadoAlta(
    val appTesla: Boolean = false,
    val dominio: String = "",
    val redireccion: String = "",
    val teslaVinculado: Boolean = false,
    val vin: String = "",
    val enlaceLlave: String = "",
    val telemetriaLista: Boolean = false,
    val telemetriaEnviada: String? = null,
)

@Serializable
data class UrlLogin(val url: String)

@Serializable
data class CocheTesla(val vin: String, val nombre: String, val estado: String? = null)

@Serializable
data class CochesDeLaCuenta(val coches: List<CocheTesla> = emptyList(), val vin: String = "")

@Serializable
data class Llave(val emparejada: Boolean)
