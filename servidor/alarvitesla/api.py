"""API para la app Android.

Va detrás de Nginx Proxy Manager con certificado de cliente (mTLS) y, además, cada
petición lleva un token. Escrita para FastAPI 0.92 y pydantic 1, las de Debian bookworm.
"""
from __future__ import annotations

import json
import logging
import secrets
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .config import Config
from .motor import Motor
from .tesla import COMANDOS

log = logging.getLogger(__name__)

config = Config()
motor = Motor(config)
app = FastAPI(title="ALarviTesla", docs_url=None, redoc_url=None, openapi_url=None)


def autorizado(authorization: str = Header(default="")) -> None:
    esperado = f"Bearer {config.token_api}"
    if not config.token_api or not secrets.compare_digest(authorization, esperado):
        raise HTTPException(status_code=401, detail="No autorizado")


@app.on_event("startup")
def al_arrancar() -> None:
    motor.arrancar()


@app.on_event("shutdown")
def al_parar() -> None:
    motor.parar()


@app.get("/salud")
def salud() -> dict:
    return {"ok": True}


# ------------------------------------------------------------ estado y comandos

@app.get("/estado", dependencies=[Depends(autorizado)])
def estado() -> dict:
    crudo = motor.db.estado()
    valores = {campo: info["valor"] for campo, info in crudo.items()}
    recibido = max((info["recibido"] for info in crudo.values()), default=None)
    pos = valores.get("Location")
    from . import reglas

    en_casa = reglas.en_casa(motor._estado_reglas(), config.casa, config.casa_radio_m)
    return {
        "centinela": valores.get("SentryMode"),
        "cerrado": valores.get("Locked"),
        "marcha": valores.get("Gear"),
        "bateria": valores.get("Soc") or valores.get("BatteryLevel"),
        "carga": valores.get("DetailedChargeState"),
        "puertas": valores.get("DoorState"),
        "ventanillas": {c: valores.get(c) for c in ("FdWindow", "FpWindow", "RdWindow", "RpWindow")},
        "presiones": {r: valores.get(f"TpmsPressure{r}") for r in ("Fl", "Fr", "Rl", "Rr")},
        "temperatura_exterior": valores.get("OutsideTemp"),
        "en_casa": en_casa,
        "con_ubicacion": bool(pos),
        "conexion": valores.get("_conexion"),
        "actualizado": recibido,
        "incidente_abierto": motor.agrupador.abierto.id if motor.agrupador.abierto else None,
        "descuidos": sorted(motor._descuidos_activos),
        "tesla_vinculado": motor.tesla.tiene_tokens(),
        "ia_disponible": motor.claude.disponible,
        "avisos_disponibles": motor.avisador.disponible,
    }


@app.post("/comando/{nombre}", dependencies=[Depends(autorizado)])
def comando(nombre: str) -> dict:
    if nombre not in COMANDOS:
        raise HTTPException(status_code=404, detail="Comando desconocido")
    return motor.comando(nombre, "app")


# ------------------------------------------------------------ incidentes y avisos

@app.get("/incidentes", dependencies=[Depends(autorizado)])
def incidentes(limite: int = 50) -> list[dict]:
    return motor.db.filas(
        "SELECT id, inicio, fin, severidad, eventos, alarma, en_casa, resumen, motivo_cierre, "
        "(SELECT COUNT(*) FROM clips c WHERE c.incidente_id = i.id) AS clips "
        "FROM incidentes i ORDER BY inicio DESC LIMIT ?", (min(limite, 500),))


@app.get("/incidentes/{incidente_id}", dependencies=[Depends(autorizado)])
def incidente(incidente_id: int) -> dict:
    fila = motor.db.fila("SELECT id, inicio, fin, severidad, eventos, alarma, en_casa, resumen, motivo_cierre "
                         "FROM incidentes WHERE id = ?", (incidente_id,))
    if not fila:
        raise HTTPException(status_code=404, detail="No existe")
    fila["linea_tiempo"] = motor.db.filas("SELECT ts, tipo FROM eventos WHERE incidente_id = ? ORDER BY ts", (incidente_id,))
    fila["comandos"] = motor.db.filas(
        "SELECT ts, nombre, origen, ok FROM comandos WHERE ts BETWEEN ? AND COALESCE(?, datetime('now', 'localtime')) ORDER BY ts",
        (fila["inicio"], fila["fin"]))
    clips = motor.db.filas("SELECT carpeta, ts, motivo, estado, descripcion FROM clips WHERE incidente_id = ? ORDER BY ts",
                           (incidente_id,))
    for clip in clips:
        carpeta = config.datos / "fotogramas" / clip["carpeta"]
        clip["fotogramas"] = sorted(f.name for f in carpeta.glob("*.jpg")) if carpeta.is_dir() else []
    fila["clips"] = clips
    return fila


@app.get("/fotograma/{carpeta}/{nombre}", dependencies=[Depends(autorizado)])
def fotograma(carpeta: str, nombre: str) -> FileResponse:
    base = (config.datos / "fotogramas").resolve()
    ruta = (base / carpeta / nombre).resolve()
    if base not in ruta.parents or ruta.suffix != ".jpg" or not ruta.exists():
        raise HTTPException(status_code=404, detail="No existe")
    return FileResponse(ruta, media_type="image/jpeg")


@app.get("/avisos", dependencies=[Depends(autorizado)])
def avisos(limite: int = 100) -> list[dict]:
    return motor.db.filas("SELECT id, ts, tipo, titulo, texto, incidente_id FROM avisos ORDER BY id DESC LIMIT ?",
                          (min(limite, 500),))


# ------------------------------------------------------------ ajustes y dispositivos

@app.get("/ajustes", dependencies=[Depends(autorizado)])
def leer_ajustes() -> dict:
    return {k: v for k, v in motor.db.ajustes().items() if not k.startswith("_")}


@app.put("/ajustes", dependencies=[Depends(autorizado)])
def cambiar_ajustes(cambios: dict[str, Any]) -> dict:
    try:
        resultado = motor.db.guardar_ajustes({k: v for k, v in cambios.items() if not k.startswith("_")})
    except KeyError as e:
        raise HTTPException(status_code=400, detail=f"Ajuste desconocido: {e}")
    # Una regla nueva se aplica en la siguiente vuelta aunque la decisión no cambie.
    motor._ultimo_deseo = None
    motor.db.guardar_interno("_centinela_deseado", None)
    return {k: v for k, v in resultado.items() if not k.startswith("_")}


class Dispositivo(BaseModel):
    token: str


@app.post("/dispositivo", dependencies=[Depends(autorizado)])
def alta_dispositivo(d: Dispositivo) -> dict:
    motor.db.ejecutar("INSERT INTO dispositivos (token, alta) VALUES (?, datetime('now', 'localtime')) "
                      "ON CONFLICT(token) DO NOTHING", (d.token,))
    return {"ok": True}


@app.post("/aviso-prueba", dependencies=[Depends(autorizado)])
def aviso_prueba() -> dict:
    motor.avisador.enviar("prueba", "Prueba de avisos", "Si ves esto, los avisos llegan bien.",
                          acciones=["luces"], etiqueta="prueba")
    return {"ok": True}


# ------------------------------------------------------------ informes

@app.get("/informes", dependencies=[Depends(autorizado)])
def informes(limite: int = 30) -> list[dict]:
    filas = motor.db.filas("SELECT fecha, texto, datos FROM informes ORDER BY fecha DESC LIMIT ?", (min(limite, 365),))
    for f in filas:
        f["datos"] = json.loads(f["datos"])
    return filas


@app.post("/informes/ahora", dependencies=[Depends(autorizado)])
def informe_ahora() -> dict:
    return motor.generar_informe(avisar=False)


# ------------------------------------------------------------ chat

class Mensaje(BaseModel):
    mensaje: str
    nueva: bool = False


@app.post("/chat", dependencies=[Depends(autorizado)])
def chat(m: Mensaje) -> dict:
    if not motor.claude.disponible:
        raise HTTPException(status_code=503, detail="Claude no está configurado en el servidor")
    texto = m.mensaje.strip()
    if not texto:
        raise HTTPException(status_code=400, detail="Mensaje vacío")
    sesion = None if m.nueva else motor.db.interno("_chat_sesion")
    try:
        respuesta, nueva_sesion = motor.claude.chat(texto[:4000], sesion, config.db)
    except Exception as e:
        log.exception("Fallo en el chat")
        raise HTTPException(status_code=502, detail=f"Claude no ha podido responder: {str(e)[:200]}")
    motor.db.guardar_interno("_chat_sesion", nueva_sesion)
    historial = motor.db.interno("_chat_historial", [])
    if m.nueva:
        historial = []
    historial = (historial + [{"de": "yo", "texto": texto}, {"de": "claude", "texto": respuesta}])[-100:]
    motor.db.guardar_interno("_chat_historial", historial)
    return {"respuesta": respuesta}


@app.get("/chat", dependencies=[Depends(autorizado)])
def chat_historial() -> list[dict]:
    return motor.db.interno("_chat_historial", [])


# ------------------------------------------------------------ telemetría y actualización de la app

@app.get("/telemetria", dependencies=[Depends(autorizado)])
def telemetria() -> dict:
    try:
        return motor.tesla.estado_telemetria()
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])


@app.post("/telemetria/configurar", dependencies=[Depends(autorizado)])
def configurar_telemetria() -> dict:
    try:
        resultado = motor.tesla.configurar_telemetria()
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e)[:300])
    motor.db.guardar_interno("_telemetria_configurada", None)
    return resultado


def _dir_app() -> Path:
    return config.datos / "app"


@app.get("/app/version", dependencies=[Depends(autorizado)])
def version_app() -> dict:
    ruta = _dir_app() / "version.json"
    if not ruta.exists():
        raise HTTPException(status_code=404, detail="Sin versión publicada")
    return json.loads(ruta.read_text())


@app.get("/app/apk", dependencies=[Depends(autorizado)])
def apk() -> FileResponse:
    ruta = _dir_app() / "alarvitesla.apk"
    if not ruta.exists():
        raise HTTPException(status_code=404, detail="Sin APK publicado")
    return FileResponse(ruta, media_type="application/vnd.android.package-archive", filename="alarvitesla.apk")
