package com.alarvi.alarvitesla.ui

import android.Manifest
import android.content.Intent
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DirectionsCar
import androidx.compose.material.icons.filled.Forum
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.alarvi.alarvitesla.AlarviTeslaApp
import com.alarvi.alarvitesla.VueltaTesla

class MainActivity : ComponentActivity() {

    private var incidentePedido by mutableIntStateOf(-1)
    private var abrirAlta by mutableIntStateOf(0)

    private val pedirPermiso = registerForActivityResult(ActivityResultContracts.RequestPermission()) { concedido ->
        if (concedido) (application as AlarviTeslaApp).registrarMovil()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        incidentePedido = intent.getIntExtra(EXTRA_INCIDENTE, -1)
        recogerVuelta(intent)
        if (Build.VERSION.SDK_INT >= 33) pedirPermiso.launch(Manifest.permission.POST_NOTIFICATIONS)
        setContent {
            TemaAlarvi { Raiz(incidentePedido, abrirAlta) { incidentePedido = -1 } }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        incidentePedido = intent.getIntExtra(EXTRA_INCIDENTE, -1)
        recogerVuelta(intent)
    }

    /** La página de vuelta del login de Tesla abre la app con alarvitesla://vuelta?code=...&state=... */
    private fun recogerVuelta(intent: Intent) {
        val datos = intent.data ?: return
        if (datos.scheme != "alarvitesla" || datos.host != "vuelta") return
        (application as AlarviTeslaApp).vueltaTesla.value = VueltaTesla(
            codigo = datos.getQueryParameter("code"),
            estado = datos.getQueryParameter("state"),
            error = datos.getQueryParameter("error_description") ?: datos.getQueryParameter("error"),
        )
        abrirAlta++
    }

    companion object {
        const val EXTRA_INCIDENTE = "incidente"
    }
}

private data class Pestana(val ruta: String, val nombre: String, val icono: ImageVector)

private val PESTANAS = listOf(
    Pestana("coche", "Coche", Icons.Filled.DirectionsCar),
    Pestana("incidentes", "Centinela", Icons.Filled.Shield),
    Pestana("chat", "Chat", Icons.Filled.Forum),
    Pestana("ajustes", "Ajustes", Icons.Filled.Settings),
)

@Composable
private fun Raiz(incidentePedido: Int, abrirAlta: Int, alAbrirIncidente: () -> Unit) {
    val nav = rememberNavController()
    LaunchedEffect(abrirAlta) {
        if (abrirAlta > 0) nav.navigate("alta") { launchSingleTop = true }
    }
    LaunchedEffect(incidentePedido) {
        if (incidentePedido > 0) {
            nav.navigate("incidente/$incidentePedido")
            alAbrirIncidente()
        }
    }
    Scaffold(bottomBar = { Barra(nav) }) { relleno ->
        NavHost(nav, startDestination = "coche", modifier = Modifier.padding(relleno)) {
            composable("coche") { CocheScreen(abrirIncidente = { nav.navigate("incidente/$it") }, abrirAlta = { nav.navigate("alta") }) }
            composable("incidentes") { IncidentesScreen(abrir = { nav.navigate("incidente/$it") }) }
            composable("incidente/{id}", arguments = listOf(navArgument("id") { type = NavType.IntType })) { e ->
                DetalleIncidenteScreen(id = e.arguments?.getInt("id") ?: 0, volver = { nav.popBackStack() })
            }
            composable("chat") { ChatScreen() }
            composable("ajustes") { AjustesScreen(abrirAlta = { nav.navigate("alta") }) }
            composable("alta") { AltaScreen(volver = { nav.popBackStack() }) }
        }
    }
}

@Composable
private fun Barra(nav: NavHostController) {
    val actual by nav.currentBackStackEntryAsState()
    val ruta = actual?.destination?.route
    NavigationBar {
        for (p in PESTANAS) {
            NavigationBarItem(
                selected = ruta == p.ruta || (p.ruta == "incidentes" && ruta?.startsWith("incidente/") == true) ||
                    (p.ruta == "ajustes" && ruta == "alta"),
                onClick = {
                    nav.navigate(p.ruta) {
                        popUpTo("coche") { saveState = true }
                        launchSingleTop = true
                        restoreState = true
                    }
                },
                icon = { Icon(p.icono, contentDescription = null) },
                label = { Text(p.nombre) },
            )
        }
    }
}
