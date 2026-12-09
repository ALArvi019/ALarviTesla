"""La parte de IA: Claude Code sin pantalla (`claude -p`) con la suscripción del dueño.

El token sale de `claude setup-token` y llega en CLAUDE_CODE_OAUTH_TOKEN. Claude se
lanza con un entorno limpio, sin los secretos de Tesla ni de Firebase, y solo con las
herramientas que hace falta en cada caso:

* Resumir un incidente o escribir el informe diario: sin herramientas.
* Describir un clip del Centinela: solo leer los fotogramas sacados del vídeo.
* Chat: consultas de solo lectura a TeslaMate (psql con un usuario de lectura) y a una
  copia de la base de datos de ALarviTesla.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path
from typing import Optional

from .config import Config

log = logging.getLogger(__name__)

ESTILO = (
    "Escribe en español de España, claro y breve, sin tecnicismos, tuteando al dueño. "
    "No uses guiones ni punto y coma en el texto, separa con comas o con frases. "
    "No inventes nada que no esté en los datos."
)

GUIA_CHAT = """Eres el asistente del coche de tu dueño, un Tesla. Respondes en el chat de su app.

Datos que puedes consultar, siempre en solo lectura:

1. TeslaMate (PostgreSQL), con `psql -At -c "..."`. La conexión ya está en el entorno.
   Tablas útiles: cars, drives (start_date, end_date, distance, duration_min,
   start_rated_range_km, end_rated_range_km, consumption_kwh si existe),
   charging_processes (start_date, end_date, charge_energy_added, cost, geofence_id,
   start_battery_level, end_battery_level), positions, geofences, states, updates.
   Las fechas están en UTC. Pásalas a hora de España al contestar.

2. ALarviTesla (SQLite), con `sqlite3 -readonly {db} "..."`.
   Tablas: incidentes (inicio, fin, severidad, eventos, alarma, en_casa, resumen),
   eventos (incidente_id, ts, tipo), avisos (ts, tipo, titulo, texto),
   muestras (ts, campo, valor) con el historial de Soc y SentryMode,
   estado (campo, valor, desde) con lo último que ha mandado el coche,
   informes (fecha, texto), clips (carpeta, ts, motivo, descripcion).
   Las fechas están en hora de España.

Antes de contestar con cifras, consulta los datos. Si algo no está, dilo.
Nunca muestres el VIN, tokens ni coordenadas exactas: habla de "en casa" o "fuera".
"""


class Claude:
    def __init__(self, config: Config):
        self.config = config
        self.dir_chat = config.datos / "chat"

    @property
    def disponible(self) -> bool:
        return bool(os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")) and shutil.which(self.config.claude_bin) is not None

    def _entorno(self) -> dict[str, str]:
        permitidas = ("CLAUDE_CODE_OAUTH_TOKEN", "HOME", "PATH", "TZ", "LANG",
                      "PGHOST", "PGPORT", "PGUSER", "PGPASSWORD", "PGDATABASE")
        entorno = {k: v for k, v in os.environ.items() if k in permitidas}
        entorno["DISABLE_AUTOUPDATER"] = "1"
        return entorno

    def _lanzar(self, prompt: str, herramientas: list[str], cwd: Path,
                sesion: Optional[str] = None, timeout: int = 180) -> tuple[str, Optional[str]]:
        orden = [self.config.claude_bin, "-p", prompt, "--output-format", "json"]
        if herramientas:
            orden += ["--allowedTools", *herramientas]
        orden += ["--disallowedTools", "Write", "Edit", "NotebookEdit", "WebFetch", "WebSearch", "Task"]
        if self.config.claude_modelo:
            orden += ["--model", self.config.claude_modelo]
        if sesion:
            orden += ["--resume", sesion]
        cwd.mkdir(parents=True, exist_ok=True)
        res = subprocess.run(orden, cwd=cwd, env=self._entorno(), capture_output=True, text=True, timeout=timeout)
        if res.returncode != 0:
            raise RuntimeError(f"claude terminó con {res.returncode}: {(res.stderr or res.stdout)[-300:]}")
        datos = json.loads(res.stdout)
        if datos.get("is_error"):
            raise RuntimeError(f"claude devolvió un error: {str(datos.get('result'))[:300]}")
        return str(datos.get("result", "")).strip(), datos.get("session_id")

    # ------------------------------------------------------------ incidentes e informes

    def resumir_incidente(self, incidente: dict, eventos: list[dict], clips: list[dict]) -> str:
        prompt = (
            f"{ESTILO}\n\nResume en dos frases como mucho este incidente del Modo Centinela de un Tesla. "
            "Aware significa que el coche vio a alguien cerca, Panic que saltó la alarma. "
            "Di si parece algo de lo que preocuparse y por qué.\n\n"
            f"Incidente: {json.dumps(incidente, ensure_ascii=False)}\n"
            f"Eventos: {json.dumps(eventos, ensure_ascii=False)}\n"
            f"Clips revisados: {json.dumps(clips, ensure_ascii=False)}"
        )
        texto, _ = self._lanzar(prompt, [], self.config.datos / "ia")
        return texto

    def informe_diario(self, datos: dict) -> str:
        prompt = (
            f"{ESTILO}\n\nEscribe el parte de la mañana del Modo Centinela de un Tesla para su dueño, "
            "en tres o cuatro frases. Empieza por lo importante: si no pasó nada, dilo en la primera frase. "
            "Incluye cuánta batería gastó el Centinela y su coste en euros.\n\n"
            f"Datos de las últimas 24 horas: {json.dumps(datos, ensure_ascii=False)}"
        )
        texto, _ = self._lanzar(prompt, [], self.config.datos / "ia")
        return texto

    def describir_fotogramas(self, fotogramas: list[Path], contexto: dict) -> str:
        lista = "\n".join(str(f) for f in fotogramas)
        prompt = (
            f"{ESTILO}\n\nSon fotogramas de las cámaras de un Tesla grabados por el Modo Centinela. "
            "Míralos todos con la herramienta Read y describe en dos o tres frases qué pasa: "
            "cuántas personas o vehículos, qué hacen, si alguien toca o golpea el coche. "
            "Si no se ve nada relevante, dilo. No describas a nadie por rasgos físicos, solo acciones.\n\n"
            f"Contexto: {json.dumps(contexto, ensure_ascii=False)}\n\nFotogramas:\n{lista}"
        )
        texto, _ = self._lanzar(prompt, ["Read"], fotogramas[0].parent, timeout=300)
        return texto

    # ------------------------------------------------------------ chat

    def _preparar_chat(self, db_origen: Path) -> Path:
        """Copia consistente de la base de datos para que el chat no pueda tocar la real."""
        self.dir_chat.mkdir(parents=True, exist_ok=True)
        copia = self.dir_chat / "alarvitesla.db"
        origen = sqlite3.connect(f"file:{db_origen}?mode=ro", uri=True)
        destino = sqlite3.connect(copia)
        with destino:
            origen.backup(destino)
        origen.close()
        destino.close()
        (self.dir_chat / "CLAUDE.md").write_text(f"{GUIA_CHAT.format(db=copia)}\n\n{ESTILO}\n")
        return copia

    def chat(self, mensaje: str, sesion: Optional[str], db_origen: Path) -> tuple[str, Optional[str]]:
        self._preparar_chat(db_origen)
        herramientas = ["Bash(psql:*)", "Bash(sqlite3 -readonly:*)"]
        try:
            return self._lanzar(mensaje, herramientas, self.dir_chat, sesion=sesion, timeout=240)
        except RuntimeError:
            if not sesion:
                raise
            # La sesión puede haber caducado o perdido: se empieza otra.
            log.warning("No se pudo seguir la sesión %s, se abre una nueva", sesion)
            return self._lanzar(mensaje, herramientas, self.dir_chat, timeout=240)
