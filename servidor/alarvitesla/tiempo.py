"""Va a llover? Open-Meteo, sin clave. Las coordenadas se redondean a dos decimales
(un kilómetro más o menos) antes de salir de casa."""
from __future__ import annotations

import logging
import time
from typing import Optional

import httpx

log = logging.getLogger(__name__)
URL = "https://api.open-meteo.com/v1/forecast"
_cache: dict[tuple[float, float], tuple[float, bool]] = {}


def lluvia_prevista(pos: Optional[tuple[float, float]], horas: int = 6, umbral_pct: int = 50) -> bool:
    if not pos:
        return False
    clave = (round(pos[0], 2), round(pos[1], 2))
    guardado = _cache.get(clave)
    if guardado and time.time() - guardado[0] < 1800:
        return guardado[1]
    try:
        r = httpx.get(URL, timeout=10, params={
            "latitude": clave[0], "longitude": clave[1],
            "hourly": "precipitation_probability", "forecast_hours": horas, "timezone": "auto",
        })
        r.raise_for_status()
        probabilidades = r.json().get("hourly", {}).get("precipitation_probability", []) or []
        resultado = any((p or 0) >= umbral_pct for p in probabilidades)
    except (httpx.HTTPError, ValueError):
        log.warning("No se pudo consultar la previsión")
        return False
    _cache[clave] = (time.time(), resultado)
    return resultado
