package com.alarvi.alarvitesla.actualizacion

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.net.Uri
import android.provider.Settings
import com.alarvi.alarvitesla.BuildConfig
import com.alarvi.alarvitesla.red.Api
import com.alarvi.alarvitesla.red.FalloApi
import com.alarvi.alarvitesla.red.Red
import com.alarvi.alarvitesla.red.VersionApp
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import okhttp3.Request
import java.io.File
import java.io.IOException
import java.security.MessageDigest

data class EstadoActualizacion(
    val nueva: VersionApp? = null,
    val progreso: Float? = null,
    val error: String? = null,
    val necesitaPermiso: Boolean = false,
)

/**
 * La app no está en Google Play: las versiones nuevas las sirve el servidor de casa.
 * Se descarga el APK, se comprueba su huella SHA-256 y se instala con PackageInstaller.
 */
class Actualizador(private val contexto: Context, private val api: Api, private val red: Red) {
    private val alcance = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val _estado = MutableStateFlow(EstadoActualizacion())
    val estado: StateFlow<EstadoActualizacion> = _estado.asStateFlow()

    fun comprobar() {
        if (!red.configurada) return
        alcance.launch {
            runCatching { api.version() }
                .onSuccess { v -> _estado.update { it.copy(nueva = v.takeIf { v.versionCode > BuildConfig.VERSION_CODE }, error = null) } }
                .onFailure { e -> if (!(e is FalloApi && e.http == 404)) _estado.update { it.copy(error = e.message) } }
        }
    }

    fun puedeInstalar() = contexto.packageManager.canRequestPackageInstalls()

    fun abrirAjustesDePermiso() {
        contexto.startActivity(
            Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${contexto.packageName}"))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        )
    }

    fun instalar() {
        val v = _estado.value.nueva ?: return
        if (_estado.value.progreso != null) return
        if (!puedeInstalar()) {
            _estado.update { it.copy(necesitaPermiso = true) }
            return
        }
        _estado.update { it.copy(progreso = 0f, error = null, necesitaPermiso = false) }
        alcance.launch {
            try {
                lanzarInstalacion(descargar(v))
                _estado.update { it.copy(progreso = null) }
            } catch (e: IOException) {
                _estado.update { it.copy(progreso = null, error = e.message ?: "No se ha podido descargar.") }
            } catch (_: Exception) {
                _estado.update { it.copy(progreso = null, error = "No se ha podido instalar la actualización.") }
            }
        }
    }

    fun instalacionFallida(detalle: String?) {
        _estado.update { it.copy(progreso = null, error = "No se ha podido instalar" + (detalle?.let { d -> ": $d" } ?: ".")) }
    }

    private suspend fun descargar(v: VersionApp): File = withContext(Dispatchers.IO) {
        if (!Regex("[0-9a-f]{64}").matches(v.sha256)) throw IOException("La versión publicada no trae huella, no se instala.")
        val carpeta = File(contexto.cacheDir, "actualizacion").apply { deleteRecursively(); mkdirs() }
        val destino = File(carpeta, "alarvitesla-${v.version}.apk")
        val peticion = Request.Builder().url(red.base.newBuilder().addPathSegments("app/apk").build()).build()
        val resumen = MessageDigest.getInstance("SHA-256")
        red.lenta.newCall(peticion).execute().use { r ->
            if (!r.isSuccessful) throw IOException("No se ha podido descargar la versión nueva (${r.code}).")
            val total = r.body.contentLength().takeIf { it > 0 } ?: v.tamano
            var leido = 0L
            r.body.byteStream().use { entrada ->
                destino.outputStream().use { salida ->
                    val buffer = ByteArray(64 * 1024)
                    while (true) {
                        val n = entrada.read(buffer)
                        if (n < 0) break
                        salida.write(buffer, 0, n)
                        resumen.update(buffer, 0, n)
                        leido += n
                        if (total > 0) _estado.update { it.copy(progreso = (leido.toFloat() / total).coerceIn(0f, 1f)) }
                    }
                }
            }
        }
        val huella = resumen.digest().joinToString("") { "%02x".format(it) }
        if (!huella.equals(v.sha256, ignoreCase = true)) {
            destino.delete()
            throw IOException("La descarga ha llegado dañada. Prueba otra vez.")
        }
        destino
    }

    private fun lanzarInstalacion(apk: File) {
        val instalador = contexto.packageManager.packageInstaller
        val sesion = instalador.openSession(instalador.createSession(PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)))
        try {
            apk.inputStream().use { entrada ->
                sesion.openWrite("alarvitesla.apk", 0, apk.length()).use { salida -> entrada.copyTo(salida); sesion.fsync(salida) }
            }
            val intent = Intent(contexto, InstalacionReceiver::class.java).setAction(InstalacionReceiver.ACCION)
            val pendiente = PendingIntent.getBroadcast(contexto, 0, intent, PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_MUTABLE)
            sesion.commit(pendiente.intentSender)
        } catch (e: Exception) {
            sesion.abandon()
            throw e
        } finally {
            sesion.close()
        }
    }
}
