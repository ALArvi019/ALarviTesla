"""El motor: recibe la telemetría del coche y decide qué hacer con ella.

* Cada mensaje de MQTT actualiza el estado del coche en la base de datos.
* Los cambios del Centinela pasan por el agrupador de incidentes y generan avisos.
* Un bucle cada 30 segundos cierra incidentes, revisa descuidos, aplica el horario y la
  ubicación del Centinela, escribe el informe diario y revisa clips nuevos.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime, timedelta
from typing import Any, Optional

import paho.mqtt.client as mqtt

from . import clips as clips_mod
from . import reglas, tiempo, valores
from .avisos import Avisador
from .config import Config
from .db import BaseDatos, ahora, de_iso, iso
from .ia import Claude
from .incidentes import Agrupador, Incidente, texto_aviso
from .tesla import ErrorTesla, Tesla

log = logging.getLogger(__name__)

ACCIONES_INCIDENTE = ["pitar", "luces", "cerrar"]
# Campos de los que se guarda historial para el informe y el chat.
# Estados en los que el Centinela está vigilando de verdad. Idle es encendido pero en marcha.
VIGILANDO = ("Armed", "Aware", "Panic", "Quiet")
CON_HISTORIAL = {"SentryMode", "Soc", "Locked", "Gear", "DetailedChargeState", "LocatedAtHome"}


class Motor:
    def __init__(self, config: Config):
        self.config = config
        self.db = BaseDatos(config.db)
        # El coche elegido desde la app manda sobre TESLA_VIN.
        config.vin = self.db.interno("_vin") or config.vin
        self.tesla = Tesla(config)
        self.avisador = Avisador(self.db, config.fcm_cuenta_servicio)
        self.claude = Claude(config)
        self.agrupador = Agrupador()
        self._cerrojo = threading.RLock()
        self._parar = threading.Event()
        self._descuidos_activos: set[str] = set(self.db.interno("_descuidos_activos", []))
        self._ultimo_deseo: Optional[bool] = self.db.interno("_centinela_deseado")
        self._mqtt: Optional[mqtt.Client] = None
        self._cerrar_incidentes_huerfanos()

    # ------------------------------------------------------------ arranque

    def _cerrar_incidentes_huerfanos(self) -> None:
        """Tras un reinicio no se sabe si el incidente abierto siguió: se cierra."""
        self.db.ejecutar("UPDATE incidentes SET fin = inicio, motivo_cierre = 'reinicio del servidor' WHERE fin IS NULL")

    def arrancar(self) -> None:
        threading.Thread(target=self._bucle, name="bucle", daemon=True).start()
        self._conectar_mqtt()

    def parar(self) -> None:
        self._parar.set()
        if self._mqtt:
            self._mqtt.loop_stop()
            self._mqtt.disconnect()

    # ------------------------------------------------------------ MQTT

    def _conectar_mqtt(self) -> None:
        try:
            cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="alarvitesla")  # paho 2.x
        except AttributeError:
            cliente = mqtt.Client(client_id="alarvitesla")  # paho 1.x, el de Debian bookworm
        base = self.config.mqtt_base

        def al_conectar(c, *_):
            c.subscribe([(f"{base}/+/v/#", 1), (f"{base}/+/alerts/+/current", 1), (f"{base}/+/connectivity", 1)])
            log.info("Conectado a MQTT, escuchando %s/#", base)

        def al_mensaje(_c, _u, msg):
            try:
                self.procesar_mensaje(msg.topic, msg.payload)
            except Exception:
                log.exception("Fallo procesando %s", msg.topic)

        cliente.on_connect = al_conectar
        cliente.on_message = al_mensaje
        cliente.reconnect_delay_set(min_delay=2, max_delay=60)
        cliente.connect_async(self.config.mqtt_host, self.config.mqtt_puerto, keepalive=60)
        cliente.loop_start()
        self._mqtt = cliente

    def procesar_mensaje(self, tema: str, carga: bytes) -> None:
        partes = tema.split("/")
        if len(partes) < 3:
            return
        vin = partes[1]
        if self.config.vin and vin != self.config.vin:
            return  # Solo se acepta el coche propio.
        tipo = partes[2]
        datos = valores.decodificar(carga)
        ts = ahora()
        if tipo == "v" and len(partes) >= 4:
            self.procesar_campo(partes[3], datos, ts)
        elif tipo == "connectivity" and isinstance(datos, dict):
            self.db.guardar_campo("_conexion", datos.get("Status"), ts)
        elif tipo == "alerts" and isinstance(datos, dict):
            self.db.ejecutar("INSERT INTO eventos (incidente_id, ts, tipo, detalle) VALUES (NULL, ?, 'alerta', ?)",
                             (iso(ts), json.dumps(datos)[:500]))

    def procesar_campo(self, campo: str, crudo: Any, ts: datetime) -> None:
        valor = valores.normalizar(campo, crudo)
        with self._cerrojo:
            anterior = (self.db.estado().get(campo) or {}).get("valor")
            cambiado = self.db.guardar_campo(campo, valor, ts)
            if not cambiado:
                return
            if campo in CON_HISTORIAL:
                self.db.muestra(campo, valor, ts)
            if campo == "SentryMode":
                self._centinela(valor, ts)
            elif campo == "Gear" and valor in ("D", "R"):
                if self.agrupador.cerrar_por_marcha(ts):
                    self._guardar_cerrados()
            elif campo == "DetailedChargeState":
                aviso = reglas.aviso_de_carga(anterior, valor, self.db.ajustes())
                if aviso:
                    self.avisador.enviar(aviso.clave, aviso.titulo, aviso.texto,
                                         urgente=aviso.clave == "carga_cortada", etiqueta=aviso.clave)

    # ------------------------------------------------------------ incidentes

    def _centinela(self, estado: Optional[str], ts: datetime) -> None:
        tipo, incidente = self.agrupador.procesar(ts, estado)
        self._guardar_cerrados()
        if not incidente or tipo not in ("nuevo", "sigue", "alarma"):
            return
        self._guardar_incidente(incidente)
        self.db.ejecutar("INSERT INTO eventos (incidente_id, ts, tipo) VALUES (?, ?, ?)", (incidente.id, iso(ts), estado))
        titulo, texto = texto_aviso(tipo, incidente)
        self.avisador.enviar("alarma" if tipo == "alarma" else "incidente", titulo, texto, incidente_id=incidente.id,
                             acciones=ACCIONES_INCIDENTE, urgente=tipo != "sigue")
        ajustes = self.db.ajustes()
        for nombre in reglas.respuestas_automaticas(tipo, incidente.severidad(), ts, ajustes):
            self._comando_en_segundo_plano(nombre, "automático")

    def _guardar_incidente(self, inc: Incidente) -> None:
        estado = self._estado_reglas()
        pos = estado.get("Location")
        casa = reglas.en_casa(estado, self.config.casa, self.config.casa_radio_m)
        datos = (iso(inc.inicio), iso(inc.fin), inc.motivo_cierre, inc.severidad(), len(inc.eventos),
                 int(inc.hubo_alarma), None if casa is None else int(casa))
        if inc.id is None:
            cur = self.db.ejecutar(
                "INSERT INTO incidentes (inicio, fin, motivo_cierre, severidad, eventos, alarma, en_casa, lat, lon) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                datos + ((pos.valor[0], pos.valor[1]) if pos and pos.valor else (None, None)),
            )
            inc.id = int(cur.lastrowid or 0)
        else:
            self.db.ejecutar(
                "UPDATE incidentes SET inicio = ?, fin = ?, motivo_cierre = ?, severidad = ?, eventos = ?, alarma = ?, "
                "en_casa = COALESCE(?, en_casa) WHERE id = ?", datos + (inc.id,))

    def _guardar_cerrados(self) -> None:
        for inc in self.agrupador.sacar_cerrados():
            self._guardar_incidente(inc)
            if self.db.ajustes().get("resumen_ia"):
                threading.Thread(target=self._resumir, args=(inc.id,), daemon=True).start()

    def _resumir(self, incidente_id: Optional[int]) -> None:
        if not incidente_id or not self.claude.disponible:
            return
        try:
            inc = self.db.fila("SELECT inicio, fin, severidad, eventos, alarma, en_casa, motivo_cierre FROM incidentes WHERE id = ?",
                               (incidente_id,))
            eventos = self.db.filas("SELECT ts, tipo FROM eventos WHERE incidente_id = ? ORDER BY ts", (incidente_id,))
            vistos = self.db.filas("SELECT ts, descripcion FROM clips WHERE incidente_id = ? AND descripcion IS NOT NULL",
                                   (incidente_id,))
            resumen = self.claude.resumir_incidente(inc or {}, eventos, vistos)
            self.db.ejecutar("UPDATE incidentes SET resumen = ? WHERE id = ?", (resumen, incidente_id))
        except Exception:
            log.exception("No se pudo resumir el incidente %s", incidente_id)

    # ------------------------------------------------------------ comandos

    def comando(self, nombre: str, origen: str) -> dict:
        try:
            respuesta = self.tesla.comando(nombre)
            ok = bool((respuesta.get("response") or {}).get("result", True))
            self.db.apuntar_comando(nombre, origen, ok, json.dumps(respuesta)[:300])
            return {"ok": ok, "respuesta": respuesta.get("response")}
        except ErrorTesla as e:
            self.db.apuntar_comando(nombre, origen, False, str(e))
            return {"ok": False, "error": str(e)}

    def _comando_en_segundo_plano(self, nombre: str, origen: str) -> None:
        threading.Thread(target=self.comando, args=(nombre, origen), daemon=True).start()

    # ------------------------------------------------------------ bucle

    def _estado_reglas(self) -> reglas.Estado:
        estado = {}
        for campo, info in self.db.estado().items():
            valor = info["valor"]
            if campo == "Location" and isinstance(valor, list):
                valor = tuple(valor)
            estado[campo] = reglas.Valor(valor, de_iso(info["desde"]) or ahora())
        return estado

    def _bucle(self) -> None:
        tareas = [
            ("caducar", 30, self._caducar),
            ("descuidos", 60, self._revisar_descuidos),
            ("centinela", 60, self._aplicar_centinela),
            ("informe", 60, self._informe_si_toca),
            ("clips", 300, self._revisar_clips),
            ("telemetría", 3600, self._renovar_telemetria),
            ("poda", 86400, self.db.podar),
        ]
        ultimo = {n: 0.0 for n, _, _ in tareas}
        while not self._parar.is_set():
            for nombre, cada, funcion in tareas:
                if time.time() - ultimo[nombre] >= cada:
                    ultimo[nombre] = time.time()
                    try:
                        funcion()
                    except Exception:
                        log.exception("Fallo en la tarea %s", nombre)
            self._parar.wait(10)

    def _caducar(self) -> None:
        with self._cerrojo:
            self.agrupador.caducar(ahora())
            self._guardar_cerrados()

    def _revisar_descuidos(self) -> None:
        estado = self._estado_reglas()
        pos = estado.get("Location")
        ajustes = self.db.ajustes()
        hay_ventanilla = any(estado.get(c) and estado[c].valor not in (None, "Closed", "Unknown") for c in reglas.VENTANILLAS)
        lluvia = hay_ventanilla and tiempo.lluvia_prevista(pos.valor if pos else None)
        actuales = reglas.descuidos(estado, ahora(), ajustes, self.config.casa, self.config.casa_radio_m, lluvia)
        claves = {d.clave for d in actuales}
        for d in actuales:
            if d.clave not in self._descuidos_activos:
                self.avisador.enviar(d.clave, d.titulo, d.texto, acciones=[d.accion] if d.accion else [], etiqueta=d.clave)
        if claves != self._descuidos_activos:
            self._descuidos_activos = claves
            self.db.guardar_interno("_descuidos_activos", sorted(claves))

    def _aplicar_centinela(self) -> None:
        estado = self._estado_reglas()
        deseo = reglas.centinela_deseado(estado, ahora(), self.db.ajustes(), self.config.casa, self.config.casa_radio_m)
        if deseo is None or deseo == self._ultimo_deseo:
            return
        actual = estado.get("SentryMode")
        encendido = actual is not None and actual.valor not in ("Off", "Unknown", None)
        if deseo != encendido:
            resultado = self.comando("centinela_on" if deseo else "centinela_off", "regla")
            if not resultado.get("ok"):
                log.warning("No se pudo cambiar el Centinela: %s", resultado)
                return  # Se reintenta en la siguiente vuelta.
        self._ultimo_deseo = deseo
        self.db.guardar_interno("_centinela_deseado", deseo)

    # ------------------------------------------------------------ informe diario

    def datos_informe(self, fin: Optional[datetime] = None) -> dict:
        fin = fin or ahora()
        inicio = fin - timedelta(hours=24)
        incidentes = self.db.filas(
            "SELECT inicio, fin, severidad, eventos, alarma, en_casa, resumen FROM incidentes WHERE inicio >= ? ORDER BY inicio",
            (iso(inicio),))
        # Batería gastada mientras el Centinela estaba encendido y el coche no cargaba.
        sentry = self.db.muestras("SentryMode", inicio - timedelta(days=2), fin)
        soc = self.db.muestras("Soc", inicio, fin)
        carga = self.db.muestras("DetailedChargeState", inicio - timedelta(days=2), fin)
        gastado, horas = gasto_centinela(sentry, soc, carga, inicio, fin)
        kwh = gastado / 100 * self.config.bateria_kwh
        return {
            "desde": iso(inicio), "hasta": iso(fin),
            "incidentes": incidentes,
            "horas_centinela": round(horas, 1),
            "bateria_gastada_pct": round(gastado, 1),
            "kwh": round(kwh, 2),
            "coste_eur": round(kwh * self.config.precio_kwh, 2),
            "avisos": self.db.filas("SELECT ts, tipo, titulo FROM avisos WHERE ts >= ? AND tipo NOT IN ('incidente', 'alarma')", (iso(inicio),)),
        }

    def generar_informe(self, avisar: bool = True) -> dict:
        datos = self.datos_informe()
        if self.claude.disponible:
            try:
                texto = self.claude.informe_diario(datos)
            except Exception:
                log.exception("Claude no pudo escribir el informe, se usa el automático")
                texto = informe_sin_ia(datos)
        else:
            texto = informe_sin_ia(datos)
        fecha = ahora().date().isoformat()
        self.db.ejecutar("INSERT INTO informes (fecha, texto, datos) VALUES (?, ?, ?) "
                         "ON CONFLICT(fecha) DO UPDATE SET texto = excluded.texto, datos = excluded.datos",
                         (fecha, texto, json.dumps(datos, ensure_ascii=False)))
        if avisar:
            self.avisador.enviar("informe", "Parte del Centinela", texto, etiqueta="informe")
        return {"fecha": fecha, "texto": texto, "datos": datos}

    def _informe_si_toca(self) -> None:
        conf = self.db.ajustes().get("informe_diario") or {}
        if not conf.get("activo"):
            return
        momento = ahora()
        hora, minuto = (int(x) for x in conf.get("hora", "08:30").split(":"))
        if (momento.hour, momento.minute) < (hora, minuto):
            return
        if self.db.fila("SELECT 1 FROM informes WHERE fecha = ?", (momento.date().isoformat(),)):
            return
        self.generar_informe()

    # ------------------------------------------------------------ clips

    def _revisar_clips(self) -> None:
        if not self.config.clips.is_dir():
            return
        conocidas = {f["carpeta"] for f in self.db.filas("SELECT carpeta FROM clips")}
        for carpeta in clips_mod.carpetas_nuevas(self.config.clips, conocidas)[:5]:
            evento = clips_mod.leer_evento(carpeta)
            if not evento:
                continue
            incidentes = self.db.filas("SELECT id, inicio, fin FROM incidentes WHERE inicio >= ?",
                                       (iso(evento["ts"] - timedelta(days=1)),))
            inc_id = clips_mod.incidente_cercano(incidentes, evento["ts"])
            self.db.ejecutar("INSERT INTO clips (carpeta, ts, motivo, incidente_id, estado) VALUES (?, ?, ?, ?, 'procesando')",
                             (carpeta.name, iso(evento["ts"]), evento["motivo"], inc_id))
            descripcion, estado = None, "sin fotogramas"
            fotogramas = clips_mod.sacar_fotogramas(carpeta, evento["ts"], self.config.datos / "fotogramas" / carpeta.name)
            if fotogramas and self.claude.disponible:
                try:
                    descripcion = self.claude.describir_fotogramas(
                        fotogramas, {"hora": iso(evento["ts"]), "motivo": evento["motivo"]})
                    estado = "revisado"
                except Exception:
                    log.exception("Claude no pudo revisar %s", carpeta.name)
                    estado = "error"
            elif fotogramas:
                estado = "fotogramas"
            self.db.ejecutar("UPDATE clips SET estado = ?, descripcion = ? WHERE carpeta = ?", (estado, descripcion, carpeta.name))
            if descripcion:
                self.avisador.enviar("clip", "Clip del Centinela revisado", descripcion, incidente_id=inc_id,
                                     etiqueta=f"clip-{carpeta.name}")
                if inc_id:
                    self._resumir(inc_id)

    # ------------------------------------------------------------ telemetría

    def elegir_coche(self, vin: str) -> None:
        """Cambia el coche vigilado. La telemetría se le manda en cuanto se pide o en la próxima hora."""
        with self._cerrojo:
            self.config.vin = vin
            self.db.guardar_interno("_vin", vin)
            self.db.guardar_interno("_telemetria_configurada", None)

    def _renovar_telemetria(self) -> None:
        """Manda la configuración al coche al arrancar y luego cada 30 días."""
        if not self.tesla.tiene_tokens() or not self.config.telemetria_host or not self.config.vin:
            return
        ultima = self.db.interno("_telemetria_configurada")
        if ultima and ahora() - datetime.fromisoformat(ultima) < timedelta(days=30):
            return
        try:
            self.tesla.configurar_telemetria()
            self.db.guardar_interno("_telemetria_configurada", iso(ahora()))
            log.info("Configuración de telemetría enviada al coche")
        except ErrorTesla as e:
            log.warning("No se pudo configurar la telemetría: %s", e)


def gasto_centinela(sentry, soc, carga, inicio: datetime, fin: datetime) -> tuple[float, float]:
    """Puntos de batería perdidos con el Centinela encendido y horas encendido.

    Recorre las muestras de SoC en orden y suma cada bajada que ocurre con el Centinela
    encendido y sin cargar. Las subidas (carga) no restan.
    """
    def estado_en(muestras, ts):
        valor = None
        for t, v in muestras:
            if t > ts:
                break
            valor = v
        return valor

    def vigilando(ts):
        return estado_en(sentry, ts) in VIGILANDO and estado_en(carga, ts) != "Charging"

    gastado = 0.0
    for (t1, v1), (t2, v2) in zip(soc, soc[1:]):
        if v1 is not None and v2 is not None and v2 < v1 and vigilando(t1):
            gastado += v1 - v2

    horas = 0.0
    puntos = sorted({inicio, fin, *(t for t, _ in sentry if inicio <= t <= fin)})
    for a, b in zip(puntos, puntos[1:]):
        if estado_en(sentry, a) in VIGILANDO:
            horas += (b - a).total_seconds() / 3600
    return gastado, horas


def informe_sin_ia(datos: dict) -> str:
    n = len(datos["incidentes"])
    alarmas = sum(1 for i in datos["incidentes"] if i.get("alarma"))
    if n == 0:
        inicio = "Noche tranquila, el Centinela no detectó a nadie."
    else:
        inicio = f"El Centinela registró {n} incidente(s)" + (f", con {alarmas} alarma(s)." if alarmas else ", sin alarmas.")
    return (f"{inicio} Estuvo encendido {datos['horas_centinela']} h y gastó un {datos['bateria_gastada_pct']} % "
            f"de batería, unos {datos['coste_eur']} €.")
