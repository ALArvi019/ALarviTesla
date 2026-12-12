"""Todo lo que habla con Tesla: tokens, comandos firmados y configuración de la telemetría.

Los tokens se guardan cifrados con una clave que vive en el entorno, fuera de la base
de datos. Los comandos van por `tesla-http-proxy`, que los firma con la clave privada de
la app. Solo existen los comandos de abajo: no hay abrir, ni arrancar, ni nada más.

Uso desde la línea de órdenes, dentro del contenedor:
    python3 -m alarvitesla.tesla importar      # lee un refresh token por la entrada estándar
    python3 -m alarvitesla.tesla telemetria    # manda la configuración de streaming al coche
    python3 -m alarvitesla.tesla estado        # muestra si el coche ha adoptado la configuración
"""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path
from typing import Any, Optional

import httpx
from cryptography.fernet import Fernet

from .config import Config

# Nombre en la app -> (ruta del comando, cuerpo). La lista cerrada de lo que se puede hacer.
COMANDOS: dict[str, tuple[str, dict]] = {
    "pitar": ("honk_horn", {}),
    "luces": ("flash_lights", {}),
    "cerrar": ("door_lock", {}),
    "centinela_on": ("set_sentry_mode", {"on": True}),
    "centinela_off": ("set_sentry_mode", {"on": False}),
}

# Campos que se piden al coche y cada cuántos segundos como mucho. La mayoría solo se
# mandan cuando cambian, así que el coste real es bajo.
CAMPOS_TELEMETRIA: dict[str, int] = {
    "SentryMode": 1,
    "Locked": 1,
    "DoorState": 1,
    "Gear": 1,
    "FdWindow": 5,
    "FpWindow": 5,
    "RdWindow": 5,
    "RpWindow": 5,
    "VehicleSpeed": 10,
    "Location": 30,
    "LocatedAtHome": 30,
    "DetailedChargeState": 5,
    "ChargePortDoorOpen": 5,
    "Soc": 60,
    "BatteryLevel": 60,
    "TpmsPressureFl": 300,
    "TpmsPressureFr": 300,
    "TpmsPressureRl": 300,
    "TpmsPressureRr": 300,
    "OutsideTemp": 300,
}

# La configuración caduca. Se renueva sola cada mes con este margen.
DIAS_CONFIG_TELEMETRIA = 90


class ErrorTesla(Exception):
    pass


class Tesla:
    def __init__(self, config: Config):
        self.config = config
        self._cerrojo = threading.Lock()
        self._ruta_tokens = config.datos / "tesla_tokens.enc"
        self._cifrado = Fernet(config.clave_cifrado.encode()) if config.clave_cifrado else None

    # ------------------------------------------------------------ tokens

    def _leer_tokens(self) -> dict:
        if not self._cifrado or not self._ruta_tokens.exists():
            raise ErrorTesla("No hay tokens de Tesla. Hay que hacer el login (docs/puesta-en-marcha.md).")
        return json.loads(self._cifrado.decrypt(self._ruta_tokens.read_bytes()))

    def _guardar_tokens(self, tokens: dict) -> None:
        if not self._cifrado:
            raise ErrorTesla("Falta ALARVITESLA_CLAVE para cifrar los tokens.")
        temporal = self._ruta_tokens.with_suffix(".tmp")
        temporal.write_bytes(self._cifrado.encrypt(json.dumps(tokens).encode()))
        temporal.chmod(0o600)
        temporal.replace(self._ruta_tokens)

    def _refrescar(self, refresh_token: str) -> dict:
        r = httpx.post(self.config.url_token, data={
            "grant_type": "refresh_token",
            "client_id": self.config.client_id,
            "refresh_token": refresh_token,
        }, timeout=30)
        if r.status_code != 200:
            raise ErrorTesla(f"Tesla no renueva el token ({r.status_code}): {r.text[:200]}")
        datos = r.json()
        tokens = {
            "access_token": datos["access_token"],
            # El refresh token es de un solo uso: hay que guardar el nuevo al momento.
            "refresh_token": datos.get("refresh_token", refresh_token),
            "expira": time.time() + int(datos.get("expires_in", 28800)),
        }
        self._guardar_tokens(tokens)
        return tokens

    def importar(self, refresh_token: str) -> None:
        with self._cerrojo:
            self._refrescar(refresh_token.strip())

    def token(self) -> str:
        with self._cerrojo:
            tokens = self._leer_tokens()
            if tokens.get("expira", 0) - time.time() < 300:
                tokens = self._refrescar(tokens["refresh_token"])
            return tokens["access_token"]

    def canjear_codigo(self, codigo: str, redireccion: str) -> None:
        """Canjea el código del login hecho desde la app y guarda los tokens cifrados."""
        r = httpx.post(self.config.url_token, data={
            "grant_type": "authorization_code",
            "client_id": self.config.client_id,
            "client_secret": self.config.client_secret,
            "code": codigo,
            "audience": self.config.audiencia,
            "redirect_uri": redireccion,
        }, timeout=30)
        if r.status_code != 200:
            raise ErrorTesla(f"Tesla no acepta el código ({r.status_code}): {r.text[:200]}")
        datos = r.json()
        with self._cerrojo:
            self._guardar_tokens({
                "access_token": datos["access_token"],
                "refresh_token": datos["refresh_token"],
                "expira": time.time() + int(datos.get("expires_in", 28800)),
            })

    def tiene_tokens(self) -> bool:
        return self._ruta_tokens.exists()

    # ------------------------------------------------------------ peticiones

    def _peticion(self, metodo: str, ruta: str, cuerpo: Optional[dict] = None, timeout: float = 30) -> dict:
        url = self.config.url_proxy.rstrip("/") + ruta
        r = httpx.request(
            metodo, url, json=cuerpo, timeout=timeout,
            headers={"Authorization": f"Bearer {self.token()}"},
            verify=self.config.ca_proxy if Path(self.config.ca_proxy).exists() else True,
        )
        try:
            datos = r.json()
        except ValueError:
            datos = {"texto": r.text[:300]}
        if r.status_code >= 400:
            raise ErrorTesla(f"{r.status_code}: {json.dumps(datos)[:300]}")
        return datos

    def coches(self) -> list[dict]:
        """Los coches de la cuenta. Leer la lista no despierta a ninguno."""
        return self._peticion("GET", "/api/1/vehicles").get("response") or []

    def llave_emparejada(self) -> bool:
        """Si el coche tiene la llave virtual de la app. Tampoco despierta al coche."""
        datos = self._peticion("POST", "/api/1/vehicles/fleet_status", {"vins": [self.config.vin]})
        return self.config.vin in ((datos.get("response") or {}).get("key_paired_vins") or [])

    def despertar(self, espera: float = 40) -> bool:
        self._peticion("POST", f"/api/1/vehicles/{self.config.vin}/wake_up")
        limite = time.time() + espera
        while time.time() < limite:
            time.sleep(4)
            datos = self._peticion("GET", f"/api/1/vehicles/{self.config.vin}")
            if (datos.get("response") or {}).get("state") == "online":
                return True
        return False

    def comando(self, nombre: str) -> dict:
        if nombre not in COMANDOS:
            raise ErrorTesla(f"Comando desconocido: {nombre}")
        ruta, cuerpo = COMANDOS[nombre]
        destino = f"/api/1/vehicles/{self.config.vin}/command/{ruta}"
        try:
            return self._peticion("POST", destino, cuerpo)
        except ErrorTesla as e:
            # Dormido o sin conexión: se despierta una vez y se reintenta.
            if not any(s in str(e).lower() for s in ("408", "asleep", "offline", "unavailable")):
                raise
            if not self.despertar():
                raise ErrorTesla("El coche no despierta, puede estar sin cobertura.") from e
            return self._peticion("POST", destino, cuerpo)

    # ------------------------------------------------------------ telemetría

    def configurar_telemetria(self) -> dict:
        c = self.config
        if not c.vin:
            raise ErrorTesla("Todavía no hay coche elegido.")
        if not (c.telemetria_host and Path(c.telemetria_ca).exists()):
            raise ErrorTesla("Faltan TELEMETRIA_HOST o el certificado de la CA de telemetría.")
        cuerpo = {
            "vins": [c.vin],
            "config": {
                "hostname": c.telemetria_host,
                "port": c.telemetria_puerto,
                "ca": Path(c.telemetria_ca).read_text(),
                "prefer_typed": True,
                "exp": int(time.time()) + DIAS_CONFIG_TELEMETRIA * 86400,
                "fields": {campo: {"interval_seconds": s} for campo, s in CAMPOS_TELEMETRIA.items()},
                "alert_types": ["service"],
            },
        }
        return self._peticion("POST", "/api/1/vehicles/fleet_telemetry_config", cuerpo, timeout=60)

    def estado_telemetria(self) -> dict[str, Any]:
        config = self._peticion("GET", f"/api/1/vehicles/{self.config.vin}/fleet_telemetry_config")
        errores = self._peticion("GET", f"/api/1/vehicles/{self.config.vin}/fleet_telemetry_errors")
        return {"config": config.get("response"), "errores": errores.get("response")}


def main() -> None:
    tesla = Tesla(Config())
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if orden == "importar":
        tesla.importar(sys.stdin.read())
        print("Tokens guardados y cifrados.")
    elif orden == "telemetria":
        print(json.dumps(tesla.configurar_telemetria(), indent=2))
    elif orden == "estado":
        print(json.dumps(tesla.estado_telemetria(), indent=2))
    elif orden in COMANDOS:
        print(json.dumps(tesla.comando(orden), indent=2))
    else:
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
