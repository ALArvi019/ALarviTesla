package com.alarvi.alarvitesla.avisos

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import com.alarvi.alarvitesla.AlarviTeslaApp
import com.alarvi.alarvitesla.dominio.Textos
import kotlinx.coroutines.launch

/** Los botones de la notificación: pitar, luces o cerrar, sin abrir la app. */
class AccionReceiver : BroadcastReceiver() {

    override fun onReceive(contexto: Context, intent: Intent) {
        val comando = intent.getStringExtra(EXTRA_COMANDO) ?: return
        val etiqueta = intent.getStringExtra(EXTRA_ETIQUETA) ?: "accion"
        val app = contexto.applicationContext as AlarviTeslaApp
        val pendiente = goAsync()
        Notificaciones.resultado(contexto, etiqueta, "${Textos.nombreComando(comando)}: enviando al coche...")
        app.alcance.launch {
            val texto = runCatching { app.api.comando(comando) }.fold(
                onSuccess = { r -> if (r.ok) Textos.comandoHecho(comando) else "No se pudo: ${r.error ?: "el coche no responde"}" },
                onFailure = { e -> "No se pudo: ${e.message}" },
            )
            Notificaciones.resultado(contexto, etiqueta, texto)
            pendiente.finish()
        }
    }

    companion object {
        const val ACCION = "com.alarvi.alarvitesla.ACCION"
        const val EXTRA_COMANDO = "comando"
        const val EXTRA_ETIQUETA = "etiqueta"
    }
}
