"""Convierte los valores que manda Fleet Telemetry a tipos de Python sencillos.

El coche decide el tipo de cada campo y puede cambiarlo entre versiones de software:
la velocidad puede llegar como 12.3 o como "12.3", y un enum como "SentryModeStateAware"
o, sin `prefer_typed`, como texto suelto. Todo pasa por aquí antes de usarse.
"""
from __future__ import annotations

import json
from typing import Any, Optional

# Prefijos de los enums de Fleet Telemetry. Se quitan para guardar solo el estado.
PREFIJOS = (
    "SentryModeState",
    "ShiftState",
    "WindowState",
    "DetailedChargeState",
    "ChargePortLatch",
)


def decodificar(crudo: bytes | str) -> Any:
    """El payload de MQTT es JSON. Si no lo es, se devuelve el texto tal cual."""
    if isinstance(crudo, bytes):
        crudo = crudo.decode("utf-8", errors="replace")
    try:
        return json.loads(crudo)
    except (ValueError, TypeError):
        return crudo


def enum(valor: Any) -> Optional[str]:
    """`SentryModeStateAware` pasa a `Aware`. `None` y vacíos pasan a `None`."""
    if valor is None:
        return None
    texto = str(valor).strip()
    if not texto:
        return None
    for prefijo in PREFIJOS:
        if texto.startswith(prefijo) and len(texto) > len(prefijo):
            return texto[len(prefijo):]
    return texto


def numero(valor: Any) -> Optional[float]:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def booleano(valor: Any) -> Optional[bool]:
    if isinstance(valor, bool):
        return valor
    if valor is None:
        return None
    texto = str(valor).strip().lower()
    if texto in ("true", "1", "yes"):
        return True
    if texto in ("false", "0", "no"):
        return False
    return None


def ubicacion(valor: Any) -> Optional[tuple[float, float]]:
    if isinstance(valor, dict):
        lat, lon = numero(valor.get("latitude")), numero(valor.get("longitude"))
        if lat is not None and lon is not None:
            return lat, lon
    return None


def puertas(valor: Any) -> Optional[dict[str, bool]]:
    """`DoorState` llega como un objeto con un booleano por puerta y maletero."""
    if isinstance(valor, dict):
        return {k: bool(v) for k, v in valor.items()}
    return None


def normalizar(campo: str, valor: Any) -> Any:
    """Da a cada campo conocido su tipo. Los desconocidos se guardan sin tocar."""
    if campo in ("SentryMode", "Gear", "DetailedChargeState", "ChargePortLatch") or campo.endswith("Window"):
        return enum(valor)
    if campo in ("Locked", "ChargePortDoorOpen", "LocatedAtHome", "LocatedAtWork", "GuestModeEnabled"):
        return booleano(valor)
    if campo == "Location":
        return ubicacion(valor)
    if campo == "DoorState":
        return puertas(valor)
    if campo in ("Soc", "BatteryLevel", "VehicleSpeed", "OutsideTemp") or campo.startswith("TpmsPressure"):
        return numero(valor)
    return valor
