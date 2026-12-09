package com.alarvi.alarvitesla.actualizacion

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import com.alarvi.alarvitesla.AlarviTeslaApp

/** Recibe el resultado del instalador. Si Android pide confirmación, abre su pantalla. */
class InstalacionReceiver : BroadcastReceiver() {

    override fun onReceive(contexto: Context, intent: Intent) {
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, -1)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION")
                val confirmar = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)
                confirmar?.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)?.let { runCatching { contexto.startActivity(it) } }
            }
            PackageInstaller.STATUS_SUCCESS, -1 -> Unit
            else -> (contexto.applicationContext as AlarviTeslaApp).actualizador
                .instalacionFallida(intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE))
        }
    }

    companion object {
        const val ACCION = "com.alarvi.alarvitesla.INSTALACION"
    }
}
