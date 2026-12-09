package com.alarvi.alarvitesla.avisos

import com.alarvi.alarvitesla.AlarviTeslaApp
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage

/**
 * Recibe los avisos del servidor por Firebase. Llegan como mensajes de datos y la
 * notificación se monta aquí, con los botones que pida el servidor.
 */
class Mensajeria : FirebaseMessagingService() {

    override fun onNewToken(token: String) {
        (application as AlarviTeslaApp).registrarMovil(token)
    }

    override fun onMessageReceived(mensaje: RemoteMessage) {
        val d = mensaje.data
        val tipo = d["tipo"] ?: return
        Notificaciones.mostrar(
            contexto = this,
            etiqueta = d["etiqueta"] ?: "aviso-${d["aviso_id"]}",
            titulo = d["titulo"] ?: "ALarviTesla",
            texto = d["texto"] ?: "",
            canal = Notificaciones.canalPara(tipo),
            acciones = d["acciones"].orEmpty().split(",").filter { it.isNotBlank() },
            incidenteId = d["incidente_id"]?.toIntOrNull(),
        )
    }
}
