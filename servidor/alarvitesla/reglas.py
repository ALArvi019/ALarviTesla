"""Reglas del coche: horario del Centinela, ubicación y descuidos al aparcar.

Lógica pura. Recibe el estado del coche como un diccionario campo -> Valor (valor y
momento en que cambió) y la hora actual, y devuelve decisiones. Quien la llama se
encarga de mandar comandos y avisos.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any, Optional


@dataclass
class Valor:
    valor: Any
    desde: datetime


Estado = dict[str, Valor]


def _v(estado: Estado, campo: str) -> Any:
    item = estado.get(campo)
    return item.valor if item else None


def _desde(estado: Estado, campo: str) -> Optional[datetime]:
    item = estado.get(campo)
    return item.desde if item else None


# ---------------------------------------------------------------- horario semanal

def _hora(texto: str) -> time:
    h, m = texto.split(":")
    return time(int(h), int(m))


def dentro_de_horario(ahora: datetime, ventanas: list[dict]) -> bool:
    """Cada ventana es {"dias": [0..6], "desde": "HH:MM", "hasta": "HH:MM"}, lunes = 0.

    Si `hasta` es menor o igual que `desde`, la ventana cruza la medianoche y pertenece
    al día en que empieza: {"dias": [4], "desde": "22:00", "hasta": "08:00"} cubre la
    noche del viernes al sábado.
    """
    for v in ventanas:
        desde, hasta = _hora(v["desde"]), _hora(v["hasta"])
        dias = v.get("dias", list(range(7)))
        hoy, ayer = ahora.weekday(), (ahora.weekday() - 1) % 7
        actual = ahora.time()
        if desde < hasta:
            if hoy in dias and desde <= actual < hasta:
                return True
        else:
            if hoy in dias and actual >= desde:
                return True
            if ayer in dias and actual < hasta:
                return True
    return False


# ---------------------------------------------------------------- ubicación

def distancia_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distancia en metros entre dos puntos (lat, lon), fórmula del semiverseno."""
    r = 6_371_000
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def en_casa(estado: Estado, casa: Optional[tuple[float, float]], radio_m: float) -> Optional[bool]:
    """Usa la casa que el coche tiene guardada. Si no la manda, la de la configuración."""
    marcada = _v(estado, "LocatedAtHome")
    if marcada is not None:
        return bool(marcada)
    pos = _v(estado, "Location")
    if pos and casa:
        return distancia_m(tuple(pos), casa) <= radio_m
    return None


def aparcado(estado: Estado) -> bool:
    return _v(estado, "Gear") in ("P", None, "SNA", "Unknown") and (_v(estado, "VehicleSpeed") or 0) < 1


def aparcado_desde(estado: Estado) -> Optional[datetime]:
    if not aparcado(estado):
        return None
    return _desde(estado, "Gear")


# ---------------------------------------------------------------- Centinela automático

def centinela_deseado(
    estado: Estado,
    ahora: datetime,
    ajustes: dict,
    casa: Optional[tuple[float, float]],
    radio_m: float,
) -> Optional[bool]:
    """Qué estado del Centinela piden las reglas activas. `None` si ninguna dice nada.

    * Horario: dentro de una ventana, encendido. Fuera, apagado.
    * Ubicación: aparcado fuera de casa, encendido. En casa, apagado, salvo que el
      horario pida vigilar también allí.

    Quien llama solo manda el comando cuando la decisión cambia respecto a la anterior,
    así un cambio a mano desde el coche o la app de Tesla no se pisa hasta el siguiente
    cambio de situación.
    """
    usar_horario = ajustes.get("centinela_horario_activo", False)
    usar_ubicacion = ajustes.get("centinela_ubicacion_activo", False)
    if not (usar_horario or usar_ubicacion):
        return None

    horario = dentro_de_horario(ahora, ajustes.get("centinela_horario", [])) if usar_horario else None
    if not usar_ubicacion:
        return horario

    if not aparcado(estado):
        return horario
    casa_ahora = en_casa(estado, casa, radio_m)
    if casa_ahora is None:
        return horario
    if casa_ahora:
        return bool(horario) if usar_horario else False
    return True


# ---------------------------------------------------------------- respuestas automáticas

def respuestas_automaticas(tipo: str, severidad: str, ahora: datetime, ajustes: dict) -> list[str]:
    """Comandos a mandar solos ante un incidente. Solo si se han activado en ajustes.

    `ajustes["respuesta_auto"]` = {"alarma": ["luces", "pitar"], "media": ["luces"],
    "solo_en_horario": true}.
    """
    conf = ajustes.get("respuesta_auto") or {}
    if conf.get("solo_en_horario", True) and not dentro_de_horario(ahora, ajustes.get("centinela_horario", [])):
        return []
    if tipo == "alarma":
        return list(conf.get("alarma", []))
    if severidad in ("media", "alta"):
        return list(conf.get("media", []))
    return []


# ---------------------------------------------------------------- descuidos

@dataclass
class Descuido:
    clave: str
    titulo: str
    texto: str
    # Comando que arregla el descuido desde la notificación, si lo hay.
    accion: Optional[str] = None


NOMBRE_PUERTA = {
    "DriverFront": "la puerta del conductor",
    "PassengerFront": "la puerta del copiloto",
    "DriverRear": "la puerta trasera izquierda",
    "PassengerRear": "la puerta trasera derecha",
    "TrunkFront": "el maletero delantero",
    "TrunkRear": "el maletero",
}
VENTANILLAS = ("FdWindow", "FpWindow", "RdWindow", "RpWindow")
RUEDAS = {"Fl": "delantera izquierda", "Fr": "delantera derecha", "Rl": "trasera izquierda", "Rr": "trasera derecha"}


def _lleva(desde: Optional[datetime], ahora: datetime, minutos: float) -> bool:
    return desde is not None and ahora - desde >= timedelta(minutes=minutos)


def descuidos(
    estado: Estado,
    ahora: datetime,
    ajustes: dict,
    casa: Optional[tuple[float, float]],
    radio_m: float,
    lluvia_prevista: bool = False,
) -> list[Descuido]:
    """Lo que está mal ahora mismo. Quien llama avisa una vez por clave hasta que se arregla."""
    conf = ajustes.get("descuidos") or {}
    if not conf.get("activo", True):
        return []
    resultado: list[Descuido] = []
    parado = aparcado_desde(estado)
    casa_ahora = en_casa(estado, casa, radio_m)
    vigilar_aqui = not casa_ahora or conf.get("tambien_en_casa", False)

    if parado and vigilar_aqui:
        minutos_abierto = conf.get("minutos_abierto", 10)
        if _v(estado, "Locked") is False:
            desde = max(parado, _desde(estado, "Locked") or parado)
            if _lleva(desde, ahora, minutos_abierto):
                resultado.append(Descuido("abierto", "El coche está abierto",
                                          f"Lleva más de {minutos_abierto} min aparcado sin cerrar.", "cerrar"))

        puertas = _v(estado, "DoorState") or {}
        abiertas = [str(NOMBRE_PUERTA.get(k, k)) for k, v in puertas.items() if v]
        if abiertas and _lleva(max(parado, _desde(estado, "DoorState") or parado), ahora, conf.get("minutos_puerta", 5)):
            resultado.append(Descuido("puerta", "Algo se ha quedado abierto", "Está abierta " + ", ".join(abiertas) + "."))

        abiertas_v = [c for c in VENTANILLAS if _v(estado, c) not in (None, "Closed", "Unknown")]
        if abiertas_v:
            desde_v = max([parado] + [_desde(estado, c) or parado for c in abiertas_v])
            if _lleva(desde_v, ahora, conf.get("minutos_ventanilla", 10)):
                if lluvia_prevista:
                    resultado.append(Descuido("ventanilla", "Ventanilla abierta y va a llover",
                                              f"Hay {len(abiertas_v)} ventanilla(s) abierta(s) y se espera lluvia."))
                else:
                    resultado.append(Descuido("ventanilla", "Ventanilla abierta",
                                              f"Hay {len(abiertas_v)} ventanilla(s) abierta(s) con el coche aparcado."))

    umbral = conf.get("presion_minima_bar", 2.6)
    bajas = []
    for sufijo, nombre in RUEDAS.items():
        presion = _v(estado, f"TpmsPressure{sufijo}")
        if presion is not None and 0.5 < presion < umbral:
            bajas.append(f"{nombre} {presion:.1f} bar")
    if bajas:
        resultado.append(Descuido("presion", "Presión baja", "Rueda " + ", ".join(bajas) + "."))

    return resultado


def aviso_de_carga(anterior: Optional[str], actual: Optional[str], ajustes: dict) -> Optional[Descuido]:
    """Cambios del estado de carga que merecen aviso."""
    conf = ajustes.get("descuidos") or {}
    if anterior == "Charging" and actual in ("Disconnected", "NoPower"):
        motivo = "Han desenchufado el cable" if actual == "Disconnected" else "Se ha ido la corriente"
        return Descuido("carga_cortada", "Carga interrumpida", f"{motivo} antes de terminar.")
    if anterior == "Charging" and actual == "Complete" and conf.get("avisar_carga_completa", True):
        return Descuido("carga_completa", "Carga completada", "El coche ha terminado de cargar.")
    return None
