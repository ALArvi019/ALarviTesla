"""Configuración desde variables de entorno. Nada privado vive en el código."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


def _texto(nombre: str, defecto: str = "") -> str:
    return os.environ.get(nombre, defecto).strip()


def _numero(nombre: str, defecto: float) -> float:
    valor = _texto(nombre)
    return float(valor) if valor else defecto


@dataclass
class Config:
    # Datos persistentes: base de datos, tokens cifrados, informes.
    datos: Path = field(default_factory=lambda: Path(_texto("ALARVITESLA_DATOS", "/datos")))
    # Token que la app manda en cada petición, además del certificado de cliente.
    token_api: str = field(default_factory=lambda: _texto("ALARVITESLA_TOKEN_API"))
    # Clave Fernet para cifrar los tokens de Tesla. Va en el .env, nunca en la base de datos.
    clave_cifrado: str = field(default_factory=lambda: _texto("ALARVITESLA_CLAVE"))

    # Tesla
    client_id: str = field(default_factory=lambda: _texto("TESLA_CLIENT_ID"))
    client_secret: str = field(default_factory=lambda: _texto("TESLA_CLIENT_SECRET"))
    audiencia: str = field(default_factory=lambda: _texto("TESLA_AUDIENCIA", "https://fleet-api.prd.eu.vn.cloud.tesla.com"))
    url_token: str = field(default_factory=lambda: _texto("TESLA_URL_TOKEN", "https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token"))
    # El proxy firma los comandos con la clave privada de la app.
    url_proxy: str = field(default_factory=lambda: _texto("TESLA_PROXY", "https://alarvitesla-proxy:4443"))
    ca_proxy: str = field(default_factory=lambda: _texto("TESLA_PROXY_CA", "/certs/proxy/tls-cert.pem"))
    # Si está vacío se elige desde la app, que lo guarda en la base de datos.
    vin: str = field(default_factory=lambda: _texto("TESLA_VIN"))
    # Dominio que publica la clave pública. Sirve para el enlace de la llave virtual y
    # para la página a la que vuelve el login de Tesla hecho desde la app.
    dominio: str = field(default_factory=lambda: _texto("TESLA_DOMINIO"))
    redireccion_app: str = field(default_factory=lambda: _texto("TESLA_REDIRECCION_APP"))

    # Fleet Telemetry: el servidor que recibe al coche y el broker MQTT al que publica.
    telemetria_host: str = field(default_factory=lambda: _texto("TELEMETRIA_HOST"))
    # Puerto por el que entra el coche desde fuera. Si el router lo lleva a otro sitio
    # (por ejemplo a un nginx que reparte por nombre), va en TELEMETRIA_PUERTO_COCHE.
    telemetria_puerto: int = field(default_factory=lambda: int(_numero("TELEMETRIA_PUERTO_COCHE", _numero("TELEMETRIA_PUERTO", 4443))))
    telemetria_ca: str = field(default_factory=lambda: _texto("TELEMETRIA_CA", "/certs/telemetria/ca.crt"))
    mqtt_host: str = field(default_factory=lambda: _texto("MQTT_HOST", "localhost"))
    mqtt_puerto: int = field(default_factory=lambda: int(_numero("MQTT_PUERTO", 1883)))
    mqtt_base: str = field(default_factory=lambda: _texto("MQTT_BASE", "alarvitesla"))

    # Casa: solo si el coche no manda LocatedAtHome.
    casa_lat: Optional[float] = field(default_factory=lambda: _numero("CASA_LAT", 0) or None)
    casa_lon: Optional[float] = field(default_factory=lambda: _numero("CASA_LON", 0) or None)
    casa_radio_m: float = field(default_factory=lambda: _numero("CASA_RADIO_M", 150))

    # Batería y precio para pasar el gasto del Centinela a euros.
    bateria_kwh: float = field(default_factory=lambda: _numero("BATERIA_KWH", 57.5))
    precio_kwh: float = field(default_factory=lambda: _numero("PRECIO_KWH", 0.15))

    # Firebase Cloud Messaging (HTTP v1) con una cuenta de servicio.
    fcm_cuenta_servicio: str = field(default_factory=lambda: _texto("FCM_CUENTA_SERVICIO", "/certs/fcm/cuenta-servicio.json"))

    # Claude Code sin pantalla, con el token de `claude setup-token` en CLAUDE_CODE_OAUTH_TOKEN.
    claude_bin: str = field(default_factory=lambda: _texto("CLAUDE_BIN", "claude"))
    claude_modelo: str = field(default_factory=lambda: _texto("CLAUDE_MODELO"))

    # Clips del Centinela copiados del USB del coche (carpeta TeslaCam).
    clips: Path = field(default_factory=lambda: Path(_texto("ALARVITESLA_CLIPS", "/clips")))

    # TeslaMate, para el chat y el informe. Usuario de solo lectura.
    pg_dsn_disponible: bool = field(default_factory=lambda: bool(_texto("PGHOST")))

    @property
    def casa(self) -> Optional[tuple[float, float]]:
        if self.casa_lat is None or self.casa_lon is None:
            return None
        return self.casa_lat, self.casa_lon

    @property
    def redireccion(self) -> str:
        if self.redireccion_app:
            return self.redireccion_app
        return f"https://{self.dominio}/vuelta/" if self.dominio else ""

    @property
    def db(self) -> Path:
        return self.datos / "alarvitesla.db"
