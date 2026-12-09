"""Manda avisos al móvil por Firebase Cloud Messaging (API HTTP v1).

Se mandan mensajes de datos, no de notificación: así la app construye ella misma la
notificación con los botones de pitar, luces o cerrar, y puede agrupar los avisos del
mismo incidente en una sola notificación que se va actualizando.
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Optional

import httpx

from .db import BaseDatos

log = logging.getLogger(__name__)

URL_FCM = "https://fcm.googleapis.com/v1/projects/{proyecto}/messages:send"
ALCANCE = "https://www.googleapis.com/auth/firebase.messaging"


class Avisador:
    def __init__(self, db: BaseDatos, ruta_cuenta: str):
        self.db = db
        self._ruta = Path(ruta_cuenta)
        self._credenciales = None
        self._proyecto: Optional[str] = None
        self._cerrojo = threading.Lock()

    @property
    def disponible(self) -> bool:
        return self._ruta.exists()

    def _token(self) -> str:
        from google.auth.transport.requests import Request
        from google.oauth2 import service_account

        with self._cerrojo:
            if self._credenciales is None:
                info = json.loads(self._ruta.read_text())
                self._proyecto = info["project_id"]
                self._credenciales = service_account.Credentials.from_service_account_info(info, scopes=[ALCANCE])
            if not self._credenciales.valid:
                self._credenciales.refresh(Request())
            return self._credenciales.token

    def enviar(
        self,
        tipo: str,
        titulo: str,
        texto: str,
        incidente_id: Optional[int] = None,
        acciones: Optional[list[str]] = None,
        urgente: bool = False,
        etiqueta: Optional[str] = None,
    ) -> int:
        """Guarda el aviso y lo manda a todos los móviles dados de alta. Devuelve su id."""
        aviso_id = self.db.apuntar_aviso(tipo, titulo, texto, incidente_id)
        if not self.disponible:
            log.warning("Sin cuenta de servicio de FCM, el aviso %s solo queda guardado", aviso_id)
            return aviso_id
        datos = {
            "aviso_id": str(aviso_id),
            "tipo": tipo,
            "titulo": titulo,
            "texto": texto,
            "incidente_id": str(incidente_id or ""),
            "acciones": ",".join(acciones or []),
            "urgente": "1" if urgente else "0",
            # Los avisos con la misma etiqueta sustituyen a la notificación anterior.
            "etiqueta": etiqueta or (f"incidente-{incidente_id}" if incidente_id else f"{tipo}-{aviso_id}"),
        }
        try:
            token = self._token()
        except Exception:
            log.exception("No se pudo obtener el token de FCM")
            return aviso_id
        for disp in self.db.filas("SELECT token FROM dispositivos"):
            cuerpo = {"message": {"token": disp["token"], "data": datos, "android": {"priority": "HIGH", "ttl": "3600s"}}}
            try:
                r = httpx.post(URL_FCM.format(proyecto=self._proyecto), json=cuerpo, timeout=15,
                               headers={"Authorization": f"Bearer {token}"})
                if r.status_code == 404 or "UNREGISTERED" in r.text:
                    # El móvil ha borrado la app o ha cambiado de token.
                    self.db.ejecutar("DELETE FROM dispositivos WHERE token = ?", (disp["token"],))
                elif r.status_code >= 400:
                    log.warning("FCM respondió %s: %s", r.status_code, r.text[:200])
            except httpx.HTTPError:
                log.exception("Fallo mandando el aviso %s", aviso_id)
        return aviso_id
