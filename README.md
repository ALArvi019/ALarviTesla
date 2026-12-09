# ALarviTesla

Vigilancia del Modo Centinela de un Tesla en tiempo real, en una app Android propia y un
servidor en casa. Uso personal, sin hardware en el coche y con la API oficial de Tesla.

No es un producto de Tesla, Inc. ni está asociado a ella.

## Qué hace

* **Avisos al instante.** El coche manda cada cambio del Centinela por Fleet Telemetry y
  la app avisa en segundos: alguien cerca, o la alarma.
* **Incidentes, no ráfagas.** Las detecciones seguidas se agrupan en un incidente con su
  línea de tiempo y una severidad (leve, a vigilar, alarma).
* **Responder desde el aviso.** Pitar, dar las luces o cerrar el coche con un toque, sin
  abrir la app. No hay ningún comando para abrir ni arrancar el coche.
* **Centinela automático.** Se enciende al aparcar fuera de casa y se apaga en casa, o
  sigue un horario semanal. Lo que cambies a mano se respeta.
* **Respuesta automática opcional.** Luces o pitido solos si salta la alarma. Viene apagada.
* **Descuidos.** Coche abierto, puerta o maletero abiertos, ventanilla abierta (más urgente
  si va a llover), presión baja de ruedas, carga cortada o terminada.
* **Claude** (opcional, con Claude Code):
  * Resume cada incidente en dos frases.
  * Escribe un parte cada mañana con lo que pasó y lo que gastó el Centinela en batería y euros.
  * Revisa los clips del Centinela cuando llegan al servidor y describe qué se ve.
  * Chat sobre el coche: viajes, cargas, gasto o incidentes, consultando TeslaMate en solo lectura.

## Cómo está hecho

```
coche ──mTLS──▶ fleet-telemetry ──MQTT──▶ alarvitesla (FastAPI) ──FCM──▶ app Android
                                              │   ▲
                                 tesla-http-proxy  │ mTLS + token
                                  (firma comandos) │
                                              ▼   │
                                        Fleet API de Tesla
```

* `servidor/`: Python, tres contenedores Docker. La lógica de incidentes y reglas es pura y
  tiene tests (`servidor/tests`).
* `android/`: Kotlin y Jetpack Compose. La conexión (URL, certificado de cliente, CA y
  Firebase) se mete en el APK al compilar desde fuera del repo.
* `herramientas/`: certificados, registro en Tesla, login, despliegue y el control de privacidad.

## Privacidad

* Nada privado vive en el repo. `herramientas/comprobar_privacidad.sh` corre en cada commit
  (`git config core.hooksPath .githooks`) y lo para si encuentra claves, tokens, un VIN o
  cualquier cadena de una lista local de datos propios.
* Los tokens de Tesla se guardan cifrados, con la clave fuera de la base de datos.
* La app solo habla con el servidor de casa, con certificado de cliente y una CA propia.
* Claude se lanza con un entorno limpio, sin los secretos de Tesla ni de Firebase, y en el
  chat solo puede leer.
* Para la previsión de lluvia se consulta Open-Meteo con la posición redondeada a un kilómetro.

## Puesta en marcha

Ver [docs/puesta-en-marcha.md](docs/puesta-en-marcha.md).

## Licencia

MIT.
