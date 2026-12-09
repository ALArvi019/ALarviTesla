package com.alarvi.alarvitesla.avisos

import android.Manifest
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.alarvi.alarvitesla.R
import com.alarvi.alarvitesla.dominio.Textos
import com.alarvi.alarvitesla.ui.MainActivity

object Notificaciones {
    const val CANAL_ALARMA = "alarma"
    const val CANAL_CENTINELA = "centinela"
    const val CANAL_DESCUIDOS = "descuidos"
    const val CANAL_INFORMES = "informes"

    fun crearCanales(contexto: Context) {
        val gestor = contexto.getSystemService(NotificationManager::class.java)
        gestor.createNotificationChannels(listOf(
            NotificationChannel(CANAL_ALARMA, "Alarma del coche", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Cuando salta la alarma del Centinela"
                enableVibration(true)
                vibrationPattern = longArrayOf(0, 600, 200, 600, 200, 600)
                lightColor = Color.RED
            },
            NotificationChannel(CANAL_CENTINELA, "Movimiento junto al coche", NotificationManager.IMPORTANCE_HIGH).apply {
                description = "Cuando el Centinela detecta a alguien cerca"
            },
            NotificationChannel(CANAL_DESCUIDOS, "Descuidos y carga", NotificationManager.IMPORTANCE_DEFAULT).apply {
                description = "Coche abierto, ventanillas, presión de ruedas y carga"
            },
            NotificationChannel(CANAL_INFORMES, "Partes e informes", NotificationManager.IMPORTANCE_LOW).apply {
                description = "El parte diario y los clips revisados"
            },
        ))
    }

    fun canalPara(tipo: String): String = when {
        tipo == "alarma" -> CANAL_ALARMA
        tipo == "incidente" -> CANAL_CENTINELA
        tipo in setOf("informe", "clip", "prueba") -> CANAL_INFORMES
        else -> CANAL_DESCUIDOS
    }

    fun mostrar(
        contexto: Context,
        etiqueta: String,
        titulo: String,
        texto: String,
        canal: String,
        acciones: List<String> = emptyList(),
        incidenteId: Int? = null,
    ) {
        if (ContextCompat.checkSelfPermission(contexto, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val abrir = Intent(contexto, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP)
            .putExtra(MainActivity.EXTRA_INCIDENTE, incidenteId ?: -1)
        val pendienteAbrir = PendingIntent.getActivity(contexto, etiqueta.hashCode(), abrir,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)

        val n = NotificationCompat.Builder(contexto, canal)
            .setSmallIcon(R.drawable.ic_notificacion)
            .setContentTitle(titulo)
            .setContentText(texto)
            .setStyle(NotificationCompat.BigTextStyle().bigText(texto))
            .setContentIntent(pendienteAbrir)
            .setAutoCancel(true)
            .setOnlyAlertOnce(false)
            .setCategory(if (canal == CANAL_ALARMA) NotificationCompat.CATEGORY_ALARM else NotificationCompat.CATEGORY_STATUS)
            .setPriority(if (canal == CANAL_INFORMES) NotificationCompat.PRIORITY_LOW else NotificationCompat.PRIORITY_HIGH)

        for (accion in acciones) {
            val intent = Intent(contexto, AccionReceiver::class.java)
                .setAction(AccionReceiver.ACCION)
                .putExtra(AccionReceiver.EXTRA_COMANDO, accion)
                .putExtra(AccionReceiver.EXTRA_ETIQUETA, etiqueta)
            val pendiente = PendingIntent.getBroadcast(contexto, (etiqueta + accion).hashCode(), intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
            n.addAction(0, Textos.nombreComando(accion), pendiente)
        }
        runCatching { NotificationManagerCompat.from(contexto).notify(etiqueta, 1, n.build()) }
    }

    /** Sustituye la notificación por el resultado de la acción, sin sonar otra vez. */
    fun resultado(contexto: Context, etiqueta: String, texto: String) {
        if (ContextCompat.checkSelfPermission(contexto, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) return
        val n = NotificationCompat.Builder(contexto, CANAL_INFORMES)
            .setSmallIcon(R.drawable.ic_notificacion)
            .setContentTitle("ALarviTesla")
            .setContentText(texto)
            .setAutoCancel(true)
            .setTimeoutAfter(60_000)
            .build()
        runCatching { NotificationManagerCompat.from(contexto).notify(etiqueta, 1, n) }
    }
}
