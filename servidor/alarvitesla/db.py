"""Base de datos SQLite. Un fichero en /datos, un solo proceso, un cerrojo."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

ESQUEMA = """
CREATE TABLE IF NOT EXISTS estado (
    campo TEXT PRIMARY KEY,
    valor TEXT,
    desde TEXT NOT NULL,
    recibido TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS muestras (
    ts TEXT NOT NULL,
    campo TEXT NOT NULL,
    valor TEXT
);
CREATE INDEX IF NOT EXISTS muestras_campo_ts ON muestras (campo, ts);
CREATE TABLE IF NOT EXISTS incidentes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inicio TEXT NOT NULL,
    fin TEXT,
    motivo_cierre TEXT,
    severidad TEXT NOT NULL DEFAULT 'baja',
    eventos INTEGER NOT NULL DEFAULT 0,
    alarma INTEGER NOT NULL DEFAULT 0,
    en_casa INTEGER,
    lat REAL,
    lon REAL,
    resumen TEXT
);
CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    incidente_id INTEGER REFERENCES incidentes(id),
    ts TEXT NOT NULL,
    tipo TEXT NOT NULL,
    detalle TEXT
);
CREATE INDEX IF NOT EXISTS eventos_incidente ON eventos (incidente_id);
CREATE TABLE IF NOT EXISTS avisos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    tipo TEXT NOT NULL,
    titulo TEXT NOT NULL,
    texto TEXT NOT NULL,
    incidente_id INTEGER
);
CREATE TABLE IF NOT EXISTS dispositivos (
    token TEXT PRIMARY KEY,
    alta TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ajustes (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS informes (
    fecha TEXT PRIMARY KEY,
    texto TEXT NOT NULL,
    datos TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clips (
    carpeta TEXT PRIMARY KEY,
    ts TEXT NOT NULL,
    motivo TEXT,
    incidente_id INTEGER,
    estado TEXT NOT NULL DEFAULT 'pendiente',
    descripcion TEXT
);
CREATE TABLE IF NOT EXISTS comandos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    nombre TEXT NOT NULL,
    origen TEXT NOT NULL,
    ok INTEGER NOT NULL,
    detalle TEXT
);
"""

# Lo que la app puede cambiar y su valor de partida. Las respuestas automáticas
# empiezan apagadas: el coche solo pita o da luces solo si se activa a mano.
AJUSTES_INICIALES: dict[str, Any] = {
    "centinela_horario_activo": False,
    "centinela_horario": [{"dias": [0, 1, 2, 3, 4, 5, 6], "desde": "23:00", "hasta": "07:30"}],
    "centinela_ubicacion_activo": False,
    "respuesta_auto": {"alarma": [], "media": [], "solo_en_horario": True},
    "descuidos": {
        "activo": True,
        "tambien_en_casa": False,
        "minutos_abierto": 10,
        "minutos_puerta": 5,
        "minutos_ventanilla": 10,
        "presion_minima_bar": 2.6,
        "avisar_carga_completa": True,
    },
    "informe_diario": {"activo": True, "hora": "08:30"},
    "resumen_ia": True,
}


def ahora() -> datetime:
    return datetime.now().replace(microsecond=0)


def iso(ts: Optional[datetime]) -> Optional[str]:
    return ts.isoformat() if ts else None


def de_iso(texto: Optional[str]) -> Optional[datetime]:
    return datetime.fromisoformat(texto) if texto else None


class BaseDatos:
    def __init__(self, ruta: Path):
        ruta.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
        self._con.row_factory = sqlite3.Row
        self._cerrojo = threading.RLock()
        with self._cerrojo:
            self._con.execute("PRAGMA journal_mode=WAL")
            self._con.executescript(ESQUEMA)

    def ejecutar(self, sql: str, params: tuple = ()) -> sqlite3.Cursor:
        with self._cerrojo:
            return self._con.execute(sql, params)

    def filas(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._cerrojo:
            return [dict(f) for f in self._con.execute(sql, params).fetchall()]

    def fila(self, sql: str, params: tuple = ()) -> Optional[dict]:
        resultado = self.filas(sql, params)
        return resultado[0] if resultado else None

    # ------------------------------------------------------------ ajustes

    def ajustes(self) -> dict[str, Any]:
        guardados = {f["clave"]: json.loads(f["valor"]) for f in self.filas("SELECT clave, valor FROM ajustes")}
        resultado = dict(AJUSTES_INICIALES)
        for clave, valor in guardados.items():
            if isinstance(resultado.get(clave), dict) and isinstance(valor, dict):
                resultado[clave] = {**resultado[clave], **valor}
            else:
                resultado[clave] = valor
        return resultado

    def guardar_ajustes(self, cambios: dict[str, Any]) -> dict[str, Any]:
        for clave, valor in cambios.items():
            if clave not in AJUSTES_INICIALES and not clave.startswith("_"):
                raise KeyError(clave)
            self.ejecutar("INSERT INTO ajustes (clave, valor) VALUES (?, ?) "
                          "ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor", (clave, json.dumps(valor)))
        return self.ajustes()

    def interno(self, clave: str, defecto: Any = None) -> Any:
        """Valores internos (empiezan por _), como la sesión del chat."""
        fila = self.fila("SELECT valor FROM ajustes WHERE clave = ?", (clave,))
        return json.loads(fila["valor"]) if fila else defecto

    def guardar_interno(self, clave: str, valor: Any) -> None:
        self.guardar_ajustes({clave: valor})

    # ------------------------------------------------------------ estado del coche

    def guardar_campo(self, campo: str, valor: Any, ts: datetime) -> bool:
        """Guarda el valor de un campo. Devuelve True si ha cambiado."""
        actual = self.fila("SELECT valor FROM estado WHERE campo = ?", (campo,))
        nuevo = json.dumps(valor)
        if actual and actual["valor"] == nuevo:
            self.ejecutar("UPDATE estado SET recibido = ? WHERE campo = ?", (iso(ts), campo))
            return False
        self.ejecutar(
            "INSERT INTO estado (campo, valor, desde, recibido) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(campo) DO UPDATE SET valor = excluded.valor, desde = excluded.desde, recibido = excluded.recibido",
            (campo, nuevo, iso(ts), iso(ts)),
        )
        return True

    def estado(self) -> dict[str, dict]:
        return {
            f["campo"]: {"valor": json.loads(f["valor"]) if f["valor"] else None, "desde": f["desde"], "recibido": f["recibido"]}
            for f in self.filas("SELECT * FROM estado")
        }

    def muestra(self, campo: str, valor: Any, ts: datetime) -> None:
        self.ejecutar("INSERT INTO muestras (ts, campo, valor) VALUES (?, ?, ?)", (iso(ts), campo, json.dumps(valor)))

    def muestras(self, campo: str, desde: datetime, hasta: Optional[datetime] = None) -> list[tuple[datetime, Any]]:
        filas = self.filas(
            "SELECT ts, valor FROM muestras WHERE campo = ? AND ts >= ? AND ts <= ? ORDER BY ts",
            (campo, iso(desde), iso(hasta or ahora())),
        )
        return [(de_iso(f["ts"]), json.loads(f["valor"])) for f in filas]  # type: ignore[misc]

    def podar(self, dias: int = 60) -> None:
        self.ejecutar("DELETE FROM muestras WHERE ts < ?", (iso(ahora() - timedelta(days=dias)),))

    # ------------------------------------------------------------ avisos

    def apuntar_aviso(self, tipo: str, titulo: str, texto: str, incidente_id: Optional[int] = None) -> int:
        cur = self.ejecutar(
            "INSERT INTO avisos (ts, tipo, titulo, texto, incidente_id) VALUES (?, ?, ?, ?, ?)",
            (iso(ahora()), tipo, titulo, texto, incidente_id),
        )
        return int(cur.lastrowid or 0)

    def apuntar_comando(self, nombre: str, origen: str, ok: bool, detalle: str = "") -> None:
        self.ejecutar(
            "INSERT INTO comandos (ts, nombre, origen, ok, detalle) VALUES (?, ?, ?, ?, ?)",
            (iso(ahora()), nombre, origen, int(ok), detalle[:500]),
        )
