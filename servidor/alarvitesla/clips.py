"""Revisión de los clips del Centinela con Claude.

La API de Tesla no da imágenes: los vídeos se quedan en el USB del coche. Cuando llegan
a la carpeta de clips (copiados a mano o con un USB con wifi tipo teslausb), aquí se
buscan las carpetas nuevas de `TeslaCam/SentryClips`, se sacan unos fotogramas del
momento del evento con ffmpeg y Claude describe lo que se ve.

Cada carpeta del Centinela trae un `event.json` con la hora y el motivo del evento, y
vídeos de un minuto por cámara: `2026-12-04_23-01-00-front.mp4`, `-back`,
`-left_repeater`, `-right_repeater` y, en coches recientes, `-left_pillar` y `-right_pillar`.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

CAMARAS = ("front", "back", "left_repeater", "right_repeater")
# Segundos respecto al evento en los que se saca un fotograma.
MOMENTOS = (-4, 0, 4)
PATRON_VIDEO = re.compile(r"^(\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2})-(.+)\.mp4$")


def _fecha(texto: str) -> datetime:
    return datetime.strptime(texto, "%Y-%m-%d_%H-%M-%S")


def leer_evento(carpeta: Path) -> Optional[dict]:
    ruta = carpeta / "event.json"
    if ruta.exists():
        try:
            datos = json.loads(ruta.read_text())
            ts = datetime.fromisoformat(str(datos.get("timestamp")).replace("Z", ""))
            return {"ts": ts, "motivo": datos.get("reason"), "camara": datos.get("camera")}
        except (ValueError, TypeError):
            pass
    # Sin event.json se toma la hora del nombre de la carpeta.
    try:
        return {"ts": _fecha(carpeta.name), "motivo": None, "camara": None}
    except ValueError:
        return None


def carpetas_nuevas(raiz: Path, conocidas: set[str]) -> list[Path]:
    base = raiz / "TeslaCam" / "SentryClips"
    if not base.is_dir():
        base = raiz / "SentryClips"
    if not base.is_dir():
        return []
    return sorted(c for c in base.iterdir() if c.is_dir() and c.name not in conocidas)


def videos_del_momento(carpeta: Path, ts: datetime) -> dict[str, tuple[Path, float]]:
    """Por cada cámara, el vídeo que contiene el instante `ts` y el segundo dentro de él."""
    por_camara: dict[str, list[tuple[datetime, Path]]] = {}
    for video in carpeta.glob("*.mp4"):
        m = PATRON_VIDEO.match(video.name)
        if m:
            por_camara.setdefault(m.group(2), []).append((_fecha(m.group(1)), video))
    resultado = {}
    for camara in CAMARAS:
        candidatos = sorted(v for v in por_camara.get(camara, []) if v[0] <= ts)
        if candidatos:
            inicio, video = candidatos[-1]
            resultado[camara] = (video, max(0.0, (ts - inicio).total_seconds()))
    return resultado


def sacar_fotogramas(carpeta: Path, ts: datetime, destino: Path) -> list[Path]:
    destino.mkdir(parents=True, exist_ok=True)
    fotogramas = []
    for camara, (video, segundo) in videos_del_momento(carpeta, ts).items():
        for desfase in MOMENTOS:
            instante = max(0.0, segundo + desfase)
            salida = destino / f"{camara}_{int(desfase):+d}.jpg"
            res = subprocess.run(
                ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{instante:.1f}", "-i", str(video),
                 "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "5", str(salida)],
                capture_output=True, timeout=60,
            )
            if res.returncode == 0 and salida.exists():
                fotogramas.append(salida)
    return fotogramas


def incidente_cercano(incidentes: list[dict], ts: datetime, margen: timedelta = timedelta(minutes=3)) -> Optional[int]:
    """El incidente que cubre la hora del clip, si lo hay."""
    for inc in incidentes:
        inicio = datetime.fromisoformat(inc["inicio"]) - margen
        fin = datetime.fromisoformat(inc["fin"]) + margen if inc.get("fin") else datetime.max
        if inicio <= ts <= fin:
            return int(inc["id"])
    return None
