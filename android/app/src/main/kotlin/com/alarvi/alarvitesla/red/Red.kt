package com.alarvi.alarvitesla.red

import android.content.Context
import com.alarvi.alarvitesla.BuildConfig
import okhttp3.Dns
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Response
import java.io.IOException
import java.io.InterruptedIOException
import java.net.ConnectException
import java.net.InetAddress
import java.net.NoRouteToHostException
import java.net.SocketException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import java.security.KeyStore
import java.security.cert.CertificateFactory
import java.util.concurrent.TimeUnit
import javax.net.ssl.KeyManagerFactory
import javax.net.ssl.SSLContext
import javax.net.ssl.SSLHandshakeException
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager

/**
 * La conexión con el servidor de casa. Va metida en el APK al compilar: URL, token,
 * certificado de cliente y la CA propia que firma el certificado del servidor.
 *
 * Desde la wifi de casa el dominio público no llega (el router no hace hairpin), así que
 * si falla la ruta externa se prueba la local: el mismo nombre, resuelto a la IP de la
 * Raspberry y con su puerto, para que el certificado siga valiendo.
 */
class Red(private val contexto: Context) {

    val base: HttpUrl = BuildConfig.API_URL.ifBlank { "https://localhost/" }.toHttpUrl()

    val configurada: Boolean get() = BuildConfig.API_URL.isNotBlank()

    val api: OkHttpClient by lazy { construir(lectura = 30) }

    /** El chat con Claude puede tardar un par de minutos. */
    val lenta: OkHttpClient by lazy { construir(lectura = 280) }

    private fun construir(lectura: Long): OkHttpClient {
        val raiz = base(lectura).addInterceptor { chain ->
            chain.proceed(chain.request().newBuilder().header("Authorization", "Bearer ${BuildConfig.API_TOKEN}").build())
        }.build()
        if (BuildConfig.HOST_LOCAL.isBlank()) return raiz
        val local = raiz.newBuilder()
            .dns(DnsCasa(base.host, BuildConfig.HOST_LOCAL))
            .addInterceptor { chain ->
                val req = chain.request()
                val url = if (req.url.host.equals(base.host, true)) req.url.newBuilder().port(BuildConfig.PUERTO_LOCAL).build() else req.url
                chain.proceed(req.newBuilder().url(url).build())
            }
            .build()
        return raiz.newBuilder().addInterceptor(InterceptorDeRuta(local)).build()
    }

    private fun base(lectura: Long): OkHttpClient.Builder {
        val builder = OkHttpClient.Builder()
            .connectTimeout(8, TimeUnit.SECONDS)
            .readTimeout(lectura, TimeUnit.SECONDS)
            .writeTimeout(20, TimeUnit.SECONDS)
        val trust = trustManager()
        val ssl = SSLContext.getInstance("TLS")
        ssl.init(keyManagers(), arrayOf(trust), null)
        return builder.sslSocketFactory(ssl.socketFactory, trust)
    }

    /** Solo se confía en la CA propia: ni siquiera una CA pública puede suplantar al servidor. */
    private fun trustManager(): X509TrustManager {
        val tmf = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
        val ca = runCatching { contexto.assets.open("ca.crt").use { CertificateFactory.getInstance("X.509").generateCertificate(it) } }.getOrNull()
        if (ca == null) {
            tmf.init(null as KeyStore?)
        } else {
            val ks = KeyStore.getInstance(KeyStore.getDefaultType()).apply { load(null, null); setCertificateEntry("ca", ca) }
            tmf.init(ks)
        }
        return tmf.trustManagers.filterIsInstance<X509TrustManager>().first()
    }

    private fun keyManagers() = runCatching {
        val datos = contexto.assets.open("cliente.p12").use { it.readBytes() }
        val clave = BuildConfig.P12_PASS.toCharArray()
        val ks = KeyStore.getInstance("PKCS12").apply { load(datos.inputStream(), clave) }
        KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm()).apply { init(ks, clave) }.keyManagers
    }.getOrNull()

    private class DnsCasa(private val externo: String, private val local: String) : Dns {
        override fun lookup(hostname: String): List<InetAddress> =
            if (hostname.equals(externo, true)) InetAddress.getAllByName(local).toList() else Dns.SYSTEM.lookup(hostname)
    }

    /** Prueba primero la ruta que funcionó la última vez. */
    private class InterceptorDeRuta(private val local: OkHttpClient) : Interceptor {
        @Volatile private var usarLocal = false

        override fun intercept(chain: Interceptor.Chain): Response {
            val req = chain.request()
            val orden = if (usarLocal) listOf(true, false) else listOf(false, true)
            var primerFallo: IOException? = null
            for (esLocal in orden) {
                try {
                    val r = if (esLocal) local.newCall(req).execute() else chain.proceed(req)
                    usarLocal = esLocal
                    return r
                } catch (e: IOException) {
                    if (chain.call().isCanceled() || !esFalloDeRuta(e)) throw e
                    if (primerFallo == null) primerFallo = e
                }
            }
            throw primerFallo ?: IOException("Sin ruta al servidor")
        }

        private fun esFalloDeRuta(e: IOException): Boolean = when (e) {
            is UnknownHostException, is ConnectException, is NoRouteToHostException,
            is SocketTimeoutException, is SSLHandshakeException -> true
            is InterruptedIOException -> false
            is SocketException -> true
            else -> e.cause is SSLHandshakeException
        }
    }
}
