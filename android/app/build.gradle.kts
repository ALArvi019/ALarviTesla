import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

// La versión se cambia aquí. El código de Android sale de ella y siempre crece.
val versionNombre = "0.1.0"
val versionPartes = versionNombre.split(".").map { it.toInt() }
val versionCodigo = versionPartes[0] * 10_000 + versionPartes[1] * 100 + versionPartes[2]

// Todo lo privado vive fuera del repo, en ~/.config/alarvitesla/android:
//   conexion.properties  url, host_local, puerto_local, token, p12, p12_pass, ca,
//                        firebase_app_id, firebase_api_key, firebase_proyecto, firebase_remitente
//   keystore.properties  storeFile, storePassword, keyAlias, keyPassword
val dirConfig = System.getenv("ALARVITESLA_ANDROID_CONFIG")
    ?: "${System.getProperty("user.home")}/.config/alarvitesla/android"

fun leer(nombre: String) = Properties().apply {
    file("$dirConfig/$nombre").takeIf { it.exists() }?.inputStream()?.use { load(it) }
}

val propsFirma = leer("keystore.properties")
val firmaReleaseCompleta = listOf("storeFile", "storePassword", "keyAlias", "keyPassword")
    .all { !propsFirma.getProperty(it).isNullOrBlank() } && file(propsFirma.getProperty("storeFile")).exists()

val conexion = leer("conexion.properties")
val dirAssetsConexion = layout.buildDirectory.dir("generated/conexion")

fun cadena(nombre: String) = "\"" + (conexion.getProperty(nombre) ?: "").replace("\\", "\\\\").replace("\"", "\\\"") + "\""

android {
    namespace = "com.alarvi.alarvitesla"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.alarvi.alarvitesla"
        minSdk = 29
        targetSdk = 36
        versionCode = versionCodigo
        versionName = versionNombre
        buildConfigField("String", "API_URL", cadena("url"))
        buildConfigField("String", "HOST_LOCAL", cadena("host_local"))
        buildConfigField("int", "PUERTO_LOCAL", conexion.getProperty("puerto_local") ?: "443")
        buildConfigField("String", "API_TOKEN", cadena("token"))
        buildConfigField("String", "P12_PASS", cadena("p12_pass"))
        buildConfigField("String", "FIREBASE_APP_ID", cadena("firebase_app_id"))
        buildConfigField("String", "FIREBASE_API_KEY", cadena("firebase_api_key"))
        buildConfigField("String", "FIREBASE_PROYECTO", cadena("firebase_proyecto"))
        buildConfigField("String", "FIREBASE_REMITENTE", cadena("firebase_remitente"))
    }

    sourceSets["main"].assets.srcDir(dirAssetsConexion)

    signingConfigs {
        if (firmaReleaseCompleta) {
            create("release") {
                storeFile = file(propsFirma.getProperty("storeFile"))
                storePassword = propsFirma.getProperty("storePassword")
                keyAlias = propsFirma.getProperty("keyAlias")
                keyPassword = propsFirma.getProperty("keyPassword")
            }
        }
    }
    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.findByName("release")
        }
    }
    lint {
        abortOnError = true
        disable += listOf("GradleDependency", "NewerVersionAvailable", "AndroidGradlePluginVersion", "UseKtx", "ObsoleteSdkInt")
    }
    buildFeatures {
        compose = true
        buildConfig = true
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlin {
        compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) }
    }
}

val copiarCertificados by tasks.registering(Copy::class) {
    description = "Mete el certificado de cliente y la CA de la API en los assets del APK"
    conexion.getProperty("p12")?.let { p -> if (file(p).exists()) from(p) { rename { "cliente.p12" } } }
    conexion.getProperty("ca")?.let { c -> if (file(c).exists()) from(c) { rename { "ca.crt" } } }
    into(dirAssetsConexion)
}
tasks.named("preBuild") { dependsOn(copiarCertificados) }

dependencies {
    implementation(platform(libs.compose.bom))
    implementation(libs.core.ktx)
    implementation(libs.activity.compose)
    // Firebase arrastra un Fragment antiguo que rompe registerForActivityResult.
    implementation(libs.fragment)
    implementation(libs.lifecycle.runtime.compose)
    implementation(libs.lifecycle.viewmodel.compose)
    implementation(libs.navigation.compose)
    implementation(libs.compose.ui)
    implementation(libs.compose.material3)
    implementation(libs.compose.icons)
    implementation(libs.okhttp)
    implementation(libs.serialization.json)
    implementation(libs.coroutines.android)
    implementation(libs.coroutines.play)
    implementation(platform(libs.firebase.bom))
    implementation(libs.firebase.messaging)
    debugImplementation(libs.compose.ui.tooling)
    testImplementation(libs.junit)
}

gradle.taskGraph.whenReady {
    val pideRelease = allTasks.any { it.project == project && it.name in setOf("assembleRelease", "bundleRelease", "packageRelease") }
    if (pideRelease && !firmaReleaseCompleta) {
        throw GradleException("No hay firma de release en $dirConfig/keystore.properties. No se firma con la clave de debug.")
    }
}
