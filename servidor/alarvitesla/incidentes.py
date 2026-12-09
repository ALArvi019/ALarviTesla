"""Agrupa los eventos del Centinela en incidentes.

El coche pasa a `Aware` cada vez que ve a alguien cerca y a `Panic` cuando salta la
alarma. Una persona rondando el coche produce varios `Aware` seguidos. En vez de un
aviso por cada uno, se juntan en un incidente que se cierra cuando pasan unos minutos
sin novedades, cuando se apaga el Centinela o cuando el coche se pone en marcha.

Todo es lógica pura, sin base de datos ni red, para poder probarla.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

# Estados del Centinela que cuentan como evento.
ESTADOS_EVENTO = ("Aware", "Panic")
# Estados que indican que el Centinela ya no vigila.
ESTADOS_FIN = ("Off", "Unknown", None)

SEVERIDADES = ("baja", "media", "alta")


@dataclass
class Evento:
    ts: datetime
    estado: str
    # Segundos que duró en ese estado, si se sabe al salir de él.
    duracion: Optional[float] = None


@dataclass
class Incidente:
    inicio: datetime
    eventos: list[Evento] = field(default_factory=list)
    fin: Optional[datetime] = None
    motivo_cierre: Optional[str] = None
    # Id en la base de datos, lo pone quien lo guarda.
    id: Optional[int] = None

    @property
    def ultimo(self) -> datetime:
        """Momento de la última actividad: el final de la última detección, si se sabe."""
        if not self.eventos:
            return self.inicio
        e = self.eventos[-1]
        return e.ts + timedelta(seconds=e.duracion or 0)

    @property
    def abierto(self) -> bool:
        return self.fin is None

    @property
    def hubo_alarma(self) -> bool:
        return any(e.estado == "Panic" for e in self.eventos)

    def duracion_total(self) -> float:
        """Segundos de vigilancia activa sumando los eventos que se sabe cuánto duraron."""
        return sum(e.duracion or 0 for e in self.eventos)

    def severidad(self) -> str:
        """Alta si saltó la alarma. Media si alguien volvió varias veces o se quedó un rato."""
        if self.hubo_alarma:
            return "alta"
        if len(self.eventos) >= 3 or self.duracion_total() >= 120:
            return "media"
        return "baja"


@dataclass
class Agrupador:
    """Recibe los cambios de estado del Centinela y mantiene el incidente abierto.

    `procesar` devuelve lo que ha pasado para que el llamante decida si avisar:
    `nuevo` (empieza un incidente), `sigue` (otro evento en el mismo), `alarma`
    (ha saltado la alarma, aunque el incidente ya existiera) o `None`.
    """

    ventana: timedelta = timedelta(minutes=10)
    abierto: Optional[Incidente] = None
    # Incidentes cerrados que el llamante aún no ha guardado. Se vacía con `sacar_cerrados`.
    cerrados: list[Incidente] = field(default_factory=list)
    _estado: Optional[str] = None
    _desde: Optional[datetime] = None

    def procesar(self, ts: datetime, estado: Optional[str]) -> tuple[Optional[str], Optional[Incidente]]:
        anterior, desde = self._estado, self._desde
        if estado == anterior:
            return None, self.abierto
        self._estado, self._desde = estado, ts

        # Al salir de un estado de evento se apunta cuánto duró.
        if anterior in ESTADOS_EVENTO and self.abierto and self.abierto.eventos and desde is not None:
            ultimo = self.abierto.eventos[-1]
            if ultimo.duracion is None and ultimo.estado == anterior:
                ultimo.duracion = (ts - desde).total_seconds()

        if estado in ESTADOS_FIN and self.abierto:
            self._cerrar(ts, "centinela apagado")
            return "cerrado", None

        if estado not in ESTADOS_EVENTO:
            return None, self.abierto

        if self.abierto and ts - self.abierto.ultimo > self.ventana:
            self._cerrar(self.abierto.ultimo + self.ventana, "sin actividad")
        evento = Evento(ts=ts, estado=estado)
        if self.abierto is None:
            self.abierto = Incidente(inicio=ts, eventos=[evento])
            return ("alarma" if estado == "Panic" else "nuevo"), self.abierto
        ya_habia_alarma = self.abierto.hubo_alarma
        self.abierto.eventos.append(evento)
        if estado == "Panic" and not ya_habia_alarma:
            return "alarma", self.abierto
        return "sigue", self.abierto

    def caducar(self, ahora: datetime) -> Optional[Incidente]:
        """Cierra el incidente si lleva más de la ventana sin eventos. Devuelve el cerrado."""
        if self.abierto and self._estado not in ESTADOS_EVENTO and ahora - self.abierto.ultimo > self.ventana:
            return self._cerrar(self.abierto.ultimo + self.ventana, "sin actividad")
        return None

    def cerrar_por_marcha(self, ts: datetime) -> Optional[Incidente]:
        """El coche se ha puesto en marcha: quien está dentro es el dueño."""
        if self.abierto:
            return self._cerrar(ts, "coche en marcha")
        return None

    def _cerrar(self, ts: datetime, motivo: str) -> Incidente:
        incidente = self.abierto
        assert incidente is not None
        incidente.fin = ts
        incidente.motivo_cierre = motivo
        self.abierto = None
        self.cerrados.append(incidente)
        return incidente

    def sacar_cerrados(self) -> list[Incidente]:
        cerrados, self.cerrados = self.cerrados, []
        return cerrados


def texto_aviso(tipo: str, incidente: Incidente) -> tuple[str, str]:
    """Título y cuerpo de la notificación de un incidente."""
    n = len(incidente.eventos)
    hora = incidente.inicio.strftime("%H:%M")
    if tipo == "alarma":
        return "Alarma del coche", f"Ha saltado la alarma del Centinela ({hora})."
    if tipo == "nuevo":
        return "Alguien junto al coche", f"El Centinela ha detectado a alguien a las {hora}."
    veces = "vez" if n == 1 else "veces"
    return "Sigue habiendo movimiento", f"{n} {veces} desde las {hora}. Severidad {incidente.severidad()}."
