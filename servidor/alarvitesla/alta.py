"""Alta del coche desde la app, sin pasar por el ordenador.

1. La app pide la dirección del login de Tesla y la abre en el navegador.
2. Tesla vuelve a la página `vuelta` del dominio de la clave pública, que salta a la app
   con el código. La app se lo pasa al servidor, que lo canjea con el client secret.
   El código solo no sirve de nada sin ese secreto, que nunca sale del servidor.
3. Se elige el coche, se añade la llave virtual con el enlace de Tesla y se manda la
   configuración de la telemetría.
"""
from __future__ import annotations

import secrets
import urllib.parse
from typing import Any, Optional

URL_AUTORIZAR = "https://auth.tesla.com/oauth2/v3/authorize"
ALCANCES = "openid offline_access vehicle_device_data vehicle_location vehicle_cmds"
# Lo que tiene el usuario para volver del navegador con el código.
MINUTOS_ESTADO = 15


def nuevo_estado(ahora: float) -> dict[str, Any]:
    return {"valor": secrets.token_urlsafe(24), "caduca": ahora + MINUTOS_ESTADO * 60}


def estado_valido(guardado: Optional[dict], recibido: str, ahora: float) -> bool:
    if not guardado or not recibido or ahora > guardado.get("caduca", 0):
        return False
    return secrets.compare_digest(str(guardado.get("valor", "")), recibido)


def url_login(client_id: str, redireccion: str, estado: str) -> str:
    return URL_AUTORIZAR + "?" + urllib.parse.urlencode({
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redireccion,
        "scope": ALCANCES,
        "state": estado,
        "locale": "es-ES",
        "prompt_missing_scopes": "true",
    })


def enlace_llave(dominio: str) -> str:
    return f"https://tesla.com/_ak/{dominio}" if dominio else ""


def resumir_coches(respuesta: Any) -> list[dict[str, Any]]:
    """Lo que la app necesita de /api/1/vehicles para elegir coche."""
    coches = []
    for v in respuesta or []:
        vin = str(v.get("vin") or "")
        if vin:
            coches.append({"vin": vin, "nombre": v.get("display_name") or f"Tesla …{vin[-4:]}",
                           "estado": v.get("state")})
    return coches


def vin_valido(vin: str) -> bool:
    return len(vin) == 17 and vin.isalnum()
