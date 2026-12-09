package com.alarvi.alarvitesla.dominio

import java.time.Duration
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

/** Textos para la interfaz. Funciones puras, con tests. */
object Textos {
    private val es = Locale.forLanguageTag("es-ES")
    private val fechaHora = DateTimeFormatter.ofPattern("EEE d MMM, HH:mm", es)
    private val hora = DateTimeFormatter.ofPattern("HH:mm", es)

    fun nombreComando(c: String) = when (c) {
        "pitar" -> "Pitar"
        "luces" -> "Luces"
        "cerrar" -> "Cerrar"
        "centinela_on" -> "Encender Centinela"
        "centinela_off" -> "Apagar Centinela"
        else -> c
    }

    fun comandoHecho(c: String) = when (c) {
        "pitar" -> "El coche ha pitado."
        "luces" -> "El coche ha dado las luces."
        "cerrar" -> "El coche está cerrado."
        "centinela_on" -> "Centinela encendido."
        "centinela_off" -> "Centinela apagado."
        else -> "Hecho."
    }

    fun centinela(estado: String?) = when (estado) {
        "Armed" -> "Vigilando"
        "Aware" -> "Ha visto a alguien"
        "Panic" -> "Alarma"
        "Quiet" -> "Vigilando en silencio"
        "Idle" -> "Encendido, en espera"
        "Off" -> "Apagado"
        null -> "Sin datos"
        else -> estado
    }

    fun centinelaEncendido(estado: String?) = estado != null && estado !in setOf("Off", "Unknown")

    fun carga(estado: String?) = when (estado) {
        "Charging" -> "Cargando"
        "Complete" -> "Carga completa"
        "Stopped" -> "Carga parada"
        "NoPower" -> "Enchufado sin corriente"
        "Starting" -> "Empezando a cargar"
        "Disconnected", null -> null
        else -> estado
    }

    fun descuido(clave: String) = when (clave) {
        "abierto" -> "Coche abierto"
        "puerta" -> "Puerta o maletero abierto"
        "ventanilla" -> "Ventanilla abierta"
        "presion" -> "Presión baja"
        else -> clave
    }

    fun severidad(s: String) = when (s) {
        "alta" -> "Alarma"
        "media" -> "A vigilar"
        else -> "Leve"
    }

    fun fecha(iso: String?): String = runCatching { LocalDateTime.parse(iso).format(fechaHora) }.getOrDefault(iso ?: "")

    fun soloHora(iso: String?): String = runCatching { LocalDateTime.parse(iso).format(hora) }.getOrDefault(iso ?: "")

    /** "hace 3 min", "hace 2 h", "hace 4 días". */
    fun hace(iso: String?, ahora: LocalDateTime = LocalDateTime.now()): String {
        val ts = runCatching { LocalDateTime.parse(iso) }.getOrNull() ?: return "nunca"
        val d = Duration.between(ts, ahora)
        return when {
            d.toMinutes() < 1 -> "ahora mismo"
            d.toMinutes() < 60 -> "hace ${d.toMinutes()} min"
            d.toHours() < 24 -> "hace ${d.toHours()} h"
            else -> "hace ${d.toDays()} días"
        }
    }

    fun duracion(inicio: String?, fin: String?): String {
        val a = runCatching { LocalDateTime.parse(inicio) }.getOrNull() ?: return ""
        val b = runCatching { LocalDateTime.parse(fin) }.getOrNull() ?: return "en curso"
        val min = Duration.between(a, b).toMinutes()
        return if (min < 1) "menos de 1 min" else "$min min"
    }

    val DIAS = listOf("L", "M", "X", "J", "V", "S", "D")

    /** Valida "HH:MM". */
    fun horaValida(texto: String) = Regex("^([01]\\d|2[0-3]):[0-5]\\d$").matches(texto)
}
