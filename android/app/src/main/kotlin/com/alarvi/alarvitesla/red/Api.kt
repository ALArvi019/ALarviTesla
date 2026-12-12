package com.alarvi.alarvitesla.red

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonNamingStrategy
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException

class FalloApi(val http: Int, mensaje: String) : IOException(mensaje)

@OptIn(ExperimentalSerializationApi::class)
val json = Json {
    ignoreUnknownKeys = true
    explicitNulls = false
    encodeDefaults = true
    namingStrategy = JsonNamingStrategy.SnakeCase
}

/** Las llamadas a la API del servidor. Todas en el hilo de entrada y salida. */
class Api(private val red: Red) {

    private val tipoJson = "application/json".toMediaType()

    private suspend fun texto(metodo: String, ruta: String, cuerpo: String? = null, cliente: OkHttpClient = red.api): String =
        withContext(Dispatchers.IO) {
            // addPathSegments codificaría el '?', así que la consulta va aparte.
            val (camino, consulta) = ruta.trimStart('/').split('?', limit = 2).let { it[0] to it.getOrNull(1) }
            val url = red.base.newBuilder().addPathSegments(camino).encodedQuery(consulta).build()
            val req = Request.Builder().url(url).method(metodo, cuerpo?.toRequestBody(tipoJson)).build()
            cliente.newCall(req).execute().use { r ->
                val body = r.body.string()
                if (!r.isSuccessful) {
                    val detalle = runCatching { json.parseToJsonElement(body).toString() }.getOrDefault(body).take(200)
                    throw FalloApi(r.code, mensajeDeError(r.code, detalle))
                }
                body
            }
        }

    private fun mensajeDeError(codigo: Int, detalle: String) = when (codigo) {
        401 -> "El servidor no reconoce la app. Hace falta volver a instalarla con la conexión buena."
        502, 503 -> "El servidor no ha podido hablar con el coche o con Claude. $detalle"
        else -> "Error $codigo del servidor. $detalle"
    }

    suspend fun estado(): Estado = json.decodeFromString(texto("GET", "estado"))
    suspend fun comando(nombre: String): ResultadoComando = json.decodeFromString(texto("POST", "comando/$nombre", "{}"))
    suspend fun incidentes(): List<Incidente> = json.decodeFromString(texto("GET", "incidentes"))
    suspend fun incidente(id: Int): DetalleIncidente = json.decodeFromString(texto("GET", "incidentes/$id"))
    suspend fun avisos(): List<Aviso> = json.decodeFromString(texto("GET", "avisos"))
    suspend fun ajustes(): Ajustes = json.decodeFromString(texto("GET", "ajustes"))
    suspend fun guardarAjustes(a: Ajustes): Ajustes = json.decodeFromString(texto("PUT", "ajustes", json.encodeToString(Ajustes.serializer(), a)))
    suspend fun informes(): List<Informe> = json.decodeFromString(texto("GET", "informes?limite=7"))
    suspend fun informeAhora(): Informe = json.decodeFromString(texto("POST", "informes/ahora", "{}", red.lenta))
    suspend fun historialChat(): List<MensajeChat> = json.decodeFromString(texto("GET", "chat"))
    suspend fun chat(mensaje: String, nueva: Boolean): RespuestaChat =
        json.decodeFromString(texto("POST", "chat", json.encodeToString(PeticionChat.serializer(), PeticionChat(mensaje, nueva)), red.lenta))
    suspend fun altaDispositivo(token: String) { texto("POST", "dispositivo", json.encodeToString(Dispositivo.serializer(), Dispositivo(token))) }
    suspend fun avisoPrueba() { texto("POST", "aviso-prueba", "{}") }
    suspend fun configurarTelemetria(): String = texto("POST", "telemetria/configurar", "{}", red.lenta)
    suspend fun alta(): EstadoAlta = json.decodeFromString(texto("GET", "alta"))
    suspend fun loginTesla(): UrlLogin = json.decodeFromString(texto("POST", "alta/login", "{}"))
    suspend fun codigoTesla(codigo: String, estado: String): CochesDeLaCuenta =
        json.decodeFromString(texto("POST", "alta/codigo", json.encodeToString(CodigoTesla.serializer(), CodigoTesla(codigo, estado)), red.lenta))
    suspend fun cochesTesla(): List<CocheTesla> = json.decodeFromString(texto("GET", "alta/coches", cliente = red.lenta))
    suspend fun elegirCoche(vin: String) { texto("POST", "alta/coche", json.encodeToString(Eleccion.serializer(), Eleccion(vin)), red.lenta) }
    suspend fun llave(): Llave = json.decodeFromString(texto("GET", "alta/llave", cliente = red.lenta))
    suspend fun version(): VersionApp = json.decodeFromString(texto("GET", "app/version"))

    suspend fun fotograma(carpeta: String, nombre: String): ByteArray = withContext(Dispatchers.IO) {
        val url = red.base.newBuilder().addPathSegment("fotograma").addPathSegment(carpeta).addPathSegment(nombre).build()
        red.api.newCall(Request.Builder().url(url).build()).execute().use { r ->
            if (!r.isSuccessful) throw FalloApi(r.code, "No se pudo cargar la imagen")
            r.body.bytes()
        }
    }

    @kotlinx.serialization.Serializable
    private data class PeticionChat(val mensaje: String, val nueva: Boolean)

    @kotlinx.serialization.Serializable
    private data class CodigoTesla(val codigo: String, val estado: String)

    @kotlinx.serialization.Serializable
    private data class Eleccion(val vin: String)

    @kotlinx.serialization.Serializable
    private data class Dispositivo(val token: String)
}
