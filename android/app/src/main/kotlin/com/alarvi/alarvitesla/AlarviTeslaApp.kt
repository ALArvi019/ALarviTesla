package com.alarvi.alarvitesla

import android.app.Application
import android.util.Log
import com.alarvi.alarvitesla.actualizacion.Actualizador
import com.alarvi.alarvitesla.avisos.Notificaciones
import com.alarvi.alarvitesla.red.Api
import com.alarvi.alarvitesla.red.Red
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseOptions
import com.google.firebase.messaging.FirebaseMessaging
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await

/** Punto de entrada. Guarda las piezas compartidas, sin inyección de dependencias. */
class AlarviTeslaApp : Application() {

    lateinit var red: Red
        private set
    lateinit var api: Api
        private set
    lateinit var actualizador: Actualizador
        private set

    val alcance = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    /** Lo que trae la vuelta del login de Tesla, hasta que la pantalla del alta lo recoge. */
    val vueltaTesla = MutableStateFlow<VueltaTesla?>(null)

    override fun onCreate() {
        super.onCreate()
        red = Red(this)
        api = Api(red)
        actualizador = Actualizador(this, api, red)
        Notificaciones.crearCanales(this)
        arrancarFirebase()
    }

    val firebaseConfigurado: Boolean
        get() = BuildConfig.FIREBASE_APP_ID.isNotBlank() && BuildConfig.FIREBASE_API_KEY.isNotBlank()

    /** Firebase se arranca con los datos de la configuración privada, sin google-services.json. */
    private fun arrancarFirebase() {
        if (!firebaseConfigurado || FirebaseApp.getApps(this).isNotEmpty()) return
        val opciones = FirebaseOptions.Builder()
            .setApplicationId(BuildConfig.FIREBASE_APP_ID)
            .setApiKey(BuildConfig.FIREBASE_API_KEY)
            .setProjectId(BuildConfig.FIREBASE_PROYECTO)
            .setGcmSenderId(BuildConfig.FIREBASE_REMITENTE)
            .build()
        FirebaseApp.initializeApp(this, opciones)
        registrarMovil()
    }

    /** Da de alta el token de este móvil en el servidor. Se repite en cada arranque: no cuesta nada. */
    fun registrarMovil(token: String? = null) {
        if (!firebaseConfigurado || !red.configurada) return
        alcance.launch {
            runCatching {
                val t = token ?: FirebaseMessaging.getInstance().token.await()
                api.altaDispositivo(t)
            }.onFailure { Log.w("ALarviTesla", "No se pudo registrar el móvil para avisos", it) }
        }
    }
}

data class VueltaTesla(val codigo: String?, val estado: String?, val error: String?)
