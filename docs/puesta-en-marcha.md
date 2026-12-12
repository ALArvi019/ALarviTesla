# Puesta en marcha

Pasos para dejar ALarviTesla funcionando con un coche. Se hacen una vez. Todo lo privado
(claves, tokens, VIN, dominios) se guarda en `~/.config/alarvitesla` del ordenador o en el
`.env` del servidor, nunca en el repo.

## Lo que hace falta

* Un servidor en casa con Docker (una Raspberry Pi 4 sobra), con un broker MQTT y, si se
  quiere el chat sobre el historial, TeslaMate.
* Un dominio o subdominio que apunte a casa (DuckDNS vale) y poder abrir un puerto en el router.
* Una cuenta en [developer.tesla.com](https://developer.tesla.com) con un método de pago.
  Tesla cobra por uso y descuenta 10 $ al mes a cada cuenta, que para un solo coche
  debería cubrir el gasto. Compruébalo en su web antes de empezar.
* Un proyecto de Firebase (gratis) para los avisos al móvil.
* Una suscripción de Claude con Claude Code, para la parte de IA. Es opcional: sin ella
  todo funciona menos los resúmenes, el chat y la revisión de clips.

## 1. Claves y certificados

```bash
herramientas/crear_certificados.sh <host_telemetria> <host_api>
```

`<host_telemetria>` es el nombre por el que el coche llegará al servidor de telemetría y
`<host_api>` el de la API de la app. Pueden ser dos subdominios del mismo dominio.

## 2. Publicar la clave pública

Tesla la busca en `https://<dominio>/.well-known/appspecific/com.tesla.3p.public-key.pem`.
Lo más sencillo es un repositorio con GitHub Pages y dominio propio que solo tenga ese
fichero (y un `.nojekyll` para que GitHub sirva la carpeta oculta). Tesla no admite la
palabra «tesla» en el dominio y exige HTTPS. El nombre de la telemetría tiene que colgar
de este dominio (por ejemplo `telemetria.<dominio>`).

Copia también `herramientas/pagina-vuelta/index.html` a `vuelta/index.html` del mismo sitio.
Es la página a la que vuelve el login de Tesla hecho desde la app, y solo le pasa el código.

## 3. Registrar la app en Tesla

En developer.tesla.com crea una aplicación:

* Allowed origin: `https://<dominio>` (el de la clave pública).
* Redirect URI: `https://<dominio>/vuelta/` para añadir el coche desde la app, y
  `http://localhost:8766/callback` si prefieres hacerlo desde el ordenador.
* Permisos: información del vehículo, ubicación y comandos.

Guarda `TESLA_CLIENT_ID` y `TESLA_CLIENT_SECRET` en `~/.config/alarvitesla/tesla.env` y
registra el dominio (esto solo se puede desde el ordenador):

```bash
herramientas/tesla.py registrar <dominio>   # una vez por región
```

Lo demás se hace desde la app, en **Ajustes, Tu coche**: entrar con Tesla en el navegador,
elegir el coche, añadir la llave virtual y mandar la telemetría. Para eso el `.env` del
servidor necesita `TESLA_CLIENT_ID`, `TESLA_CLIENT_SECRET` y `TESLA_DOMINIO`.

Si prefieres hacerlo desde el ordenador:

```bash
herramientas/tesla.py login                 # abre el navegador, guarda el refresh token
```

Después, desde el móvil con la app de Tesla y cerca del coche, abre
`https://tesla.com/_ak/<dominio>` para añadir la llave virtual. Sin ella el coche no acepta
ni los comandos ni la configuración de telemetría.

## 4. Servidor

1. En el servidor, crea la carpeta del despliegue con un `.env` a partir de
   `servidor/.env.ejemplo` y un `.env.claude` con `CLAUDE_CODE_OAUTH_TOKEN` (sale de
   `claude setup-token`).
2. Si usas TeslaMate para el chat, crea el usuario de solo lectura con
   `herramientas/teslamate_lectura.sql`.
3. Copia la cuenta de servicio de Firebase a `~/.config/alarvitesla/certs/fcm/cuenta-servicio.json`.
4. Despliega: `ALARVITESLA_RPI=usuario@host herramientas/desplegar.sh`.
5. Abre en el router el puerto de telemetría (4443 por defecto) hacia el servidor. Si no puedes o no quieres abrir otro puerto, `herramientas/nginx-sni.plantilla.conf` explica cómo compartir el de las webs repartiendo por nombre.
6. Pon delante de la API un nginx con mTLS. Hay una plantilla en `herramientas/nginx-api.plantilla.conf`.

El servidor manda la configuración de telemetría al coche al arrancar. Para comprobarla:

```bash
docker exec alarvitesla python3 -m alarvitesla.tesla estado
```

`synced: true` quiere decir que el coche ya la ha adoptado. Lo hace la próxima vez que despierta.

## 5. App Android

Crea `~/.config/alarvitesla/android/conexion.properties`:

```properties
url=https://<host_api>:<puerto>/
host_local=<ip del servidor en casa>
puerto_local=443
token=<ALARVITESLA_TOKEN_API del .env>
p12=<ruta>/certs/api/cliente.p12
p12_pass=<contenido de certs/api/cliente.p12.pass>
ca=<ruta>/certs/api/ca.crt
firebase_app_id=<de la consola de Firebase>
firebase_api_key=<de la consola de Firebase>
firebase_proyecto=<id del proyecto>
firebase_remitente=<número del remitente>
```

Y `keystore.properties` con la firma de release. Después:

```bash
cd android
compilar-ligero ./gradlew assembleRelease
```

Las versiones siguientes se publican con `scripts/publicar.sh "notas"` y el móvil se
actualiza solo desde Ajustes.

## 6. Clips del Centinela (opcional)

La API de Tesla no da imágenes. Si quieres que Claude revise los vídeos, tienen que llegar a
la carpeta `clips/` del servidor con la estructura del USB (`TeslaCam/SentryClips/...`).
Puede ser copiándolos a mano o con un USB con wifi que los suba al llegar a casa.
