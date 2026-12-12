from datetime import datetime, timedelta

from alarvitesla import valores
from alarvitesla.incidentes import Agrupador, texto_aviso
from alarvitesla.reglas import (
    Valor,
    aviso_de_carga,
    centinela_deseado,
    dentro_de_horario,
    descuidos,
    distancia_m,
    respuestas_automaticas,
)

# Un sitio cualquiera, no es ninguna casa real.
CASA = (40.4168, -3.7038)
LEJOS = (40.4500, -3.6800)
T0 = datetime(2026, 12, 4, 23, 0)  # viernes


def t(minutos: float) -> datetime:
    return T0 + timedelta(minutes=minutos)


# ---------------------------------------------------------------- valores

def test_enums_pierden_el_prefijo():
    assert valores.normalizar("SentryMode", "SentryModeStateAware") == "Aware"
    assert valores.normalizar("Gear", "ShiftStateP") == "P"
    assert valores.normalizar("FdWindow", "WindowStateOpened") == "Opened"
    assert valores.normalizar("SentryMode", "Panic") == "Panic"


def test_numeros_y_booleanos_aguantan_texto():
    assert valores.normalizar("Soc", "81.5") == 81.5
    assert valores.normalizar("Locked", "true") is True
    assert valores.normalizar("Locked", False) is False
    assert valores.normalizar("Location", {"latitude": 1, "longitude": 2}) == (1.0, 2.0)
    assert valores.decodificar(b'"SentryModeStateArmed"') == "SentryModeStateArmed"
    assert valores.decodificar(b"no es json") == "no es json"


# ---------------------------------------------------------------- incidentes

def test_varios_aware_seguidos_son_un_incidente():
    a = Agrupador()
    a.procesar(t(0), "Armed")
    assert a.procesar(t(1), "Aware")[0] == "nuevo"
    a.procesar(t(1.5), "Armed")
    assert a.procesar(t(4), "Aware")[0] == "sigue"
    a.procesar(t(4.2), "Armed")
    tipo, inc = a.procesar(t(6), "Aware")
    assert tipo == "sigue"
    assert len(inc.eventos) == 3
    assert inc.severidad() == "media"
    assert inc.eventos[0].duracion == 30


def test_la_alarma_avisa_aunque_el_incidente_exista():
    a = Agrupador()
    a.procesar(t(0), "Armed")
    a.procesar(t(1), "Aware")
    a.procesar(t(1.2), "Armed")
    tipo, inc = a.procesar(t(2), "Panic")
    assert tipo == "alarma"
    assert inc.severidad() == "alta"
    assert texto_aviso(tipo, inc)[0] == "Alarma del coche"


def test_tras_la_ventana_empieza_otro_incidente():
    a = Agrupador(ventana=timedelta(minutes=10))
    a.procesar(t(0), "Armed")
    a.procesar(t(1), "Aware")
    a.procesar(t(1.5), "Armed")
    assert a.caducar(t(5)) is None
    tipo, _ = a.procesar(t(30), "Aware")
    assert tipo == "nuevo"
    cerrados = a.sacar_cerrados()
    assert len(cerrados) == 1
    assert cerrados[0].motivo_cierre == "sin actividad"
    assert cerrados[0].fin == t(11.5)


def test_caducar_cierra_si_no_hay_actividad():
    a = Agrupador(ventana=timedelta(minutes=10))
    a.procesar(t(0), "Aware")
    a.procesar(t(0.5), "Armed")
    cerrado = a.caducar(t(20))
    assert cerrado is not None and a.abierto is None


def test_apagar_el_centinela_cierra():
    a = Agrupador()
    a.procesar(t(0), "Aware")
    assert a.procesar(t(1), "Off")[0] == "cerrado"
    assert a.sacar_cerrados()[0].motivo_cierre == "centinela apagado"


# ---------------------------------------------------------------- horario

def test_horario_que_cruza_medianoche():
    noche_viernes = [{"dias": [4], "desde": "22:00", "hasta": "08:00"}]
    assert dentro_de_horario(datetime(2026, 12, 4, 23, 0), noche_viernes)
    assert dentro_de_horario(datetime(2026, 12, 5, 7, 59), noche_viernes)
    assert not dentro_de_horario(datetime(2026, 12, 5, 8, 0), noche_viernes)
    assert not dentro_de_horario(datetime(2026, 12, 3, 23, 0), noche_viernes)


def test_horario_de_dia():
    oficina = [{"dias": [0, 1, 2, 3, 4], "desde": "09:00", "hasta": "14:00"}]
    assert dentro_de_horario(datetime(2026, 12, 7, 10, 0), oficina)
    assert not dentro_de_horario(datetime(2026, 12, 6, 10, 0), oficina)


# ---------------------------------------------------------------- Centinela automático

def aparcado_en(pos, en_casa=None, minutos=0):
    estado = {"Gear": Valor("P", t(minutos)), "Location": Valor(pos, t(minutos)), "VehicleSpeed": Valor(0, t(minutos))}
    if en_casa is not None:
        estado["LocatedAtHome"] = Valor(en_casa, t(minutos))
    return estado


def test_ubicacion_enciende_fuera_y_apaga_en_casa():
    ajustes = {"centinela_ubicacion_activo": True}
    assert centinela_deseado(aparcado_en(LEJOS), t(0), ajustes, CASA, 150) is True
    assert centinela_deseado(aparcado_en(CASA), t(0), ajustes, CASA, 150) is False
    # El dato del coche manda sobre las coordenadas.
    assert centinela_deseado(aparcado_en(LEJOS, en_casa=True), t(0), ajustes, CASA, 150) is False


def test_horario_y_ubicacion_juntos():
    ajustes = {
        "centinela_ubicacion_activo": True,
        "centinela_horario_activo": True,
        "centinela_horario": [{"dias": [4], "desde": "22:00", "hasta": "08:00"}],
    }
    # Viernes 23:00 en casa: el horario pide vigilar también en casa.
    assert centinela_deseado(aparcado_en(CASA), t(0), ajustes, CASA, 150) is True
    # Sábado a mediodía en casa: fuera de horario, apagado.
    assert centinela_deseado(aparcado_en(CASA), datetime(2026, 12, 5, 12, 0), ajustes, CASA, 150) is False


def test_sin_reglas_no_decide():
    assert centinela_deseado(aparcado_en(LEJOS), t(0), {}, CASA, 150) is None


def test_respuestas_solo_si_se_activan():
    horario = [{"dias": [4], "desde": "22:00", "hasta": "08:00"}]
    assert respuestas_automaticas("alarma", "alta", t(0), {"centinela_horario": horario}) == []
    ajustes = {"centinela_horario": horario, "respuesta_auto": {"alarma": ["luces", "pitar"], "media": ["luces"]}}
    assert respuestas_automaticas("alarma", "alta", t(0), ajustes) == ["luces", "pitar"]
    assert respuestas_automaticas("sigue", "media", t(0), ajustes) == ["luces"]
    assert respuestas_automaticas("nuevo", "baja", t(0), ajustes) == []
    assert respuestas_automaticas("alarma", "alta", datetime(2026, 12, 5, 12, 0), ajustes) == []


# ---------------------------------------------------------------- descuidos

def test_coche_abierto_fuera_de_casa():
    estado = aparcado_en(LEJOS)
    estado["Locked"] = Valor(False, t(0))
    assert descuidos(estado, t(5), {}, CASA, 150) == []
    claves = [d.clave for d in descuidos(estado, t(11), {}, CASA, 150)]
    assert claves == ["abierto"]


def test_en_casa_no_molesta_salvo_que_se_pida():
    estado = aparcado_en(CASA)
    estado["Locked"] = Valor(False, t(0))
    assert descuidos(estado, t(30), {}, CASA, 150) == []
    assert descuidos(estado, t(30), {"descuidos": {"tambien_en_casa": True}}, CASA, 150)[0].accion == "cerrar"


def test_ventanilla_con_lluvia():
    estado = aparcado_en(LEJOS)
    estado["FdWindow"] = Valor("PartiallyOpen", t(0))
    estado["FpWindow"] = Valor("Closed", t(0))
    d = descuidos(estado, t(15), {}, CASA, 150, lluvia_prevista=True)
    assert d[0].clave == "ventanilla" and "lluvia" in d[0].texto


def test_presion_baja_en_cualquier_sitio():
    estado = {"TpmsPressureFl": Valor(2.1, t(0)), "TpmsPressureFr": Valor(2.9, t(0))}
    d = descuidos(estado, t(0), {}, CASA, 150)
    assert d[0].clave == "presion" and "delantera izquierda" in d[0].texto


def test_carga():
    assert aviso_de_carga("Charging", "Disconnected", {}).clave == "carga_cortada"
    assert aviso_de_carga("Charging", "Complete", {}).clave == "carga_completa"
    assert aviso_de_carga("Charging", "Complete", {"descuidos": {"avisar_carga_completa": False}}) is None
    assert aviso_de_carga("Stopped", "Disconnected", {}) is None


def test_distancia():
    assert 3500 < distancia_m(CASA, LEJOS) < 4500


# ---------------------------------------------------------------- alta desde la app

def test_login_lleva_la_vuelta_y_el_estado():
    from urllib.parse import parse_qs, urlparse

    from alarvitesla import alta

    url = alta.url_login("cliente-001", "https://ejemplo.es/vuelta/", "estado-001")
    q = parse_qs(urlparse(url).query)
    assert url.startswith(alta.URL_AUTORIZAR)
    assert q["redirect_uri"] == ["https://ejemplo.es/vuelta/"]
    assert q["state"] == ["estado-001"]
    assert "offline_access" in q["scope"][0]


def test_estado_del_login_caduca_y_no_se_confunde():
    from alarvitesla import alta

    e = alta.nuevo_estado(1000.0)
    assert alta.estado_valido(e, e["valor"], 1000.0 + 60)
    assert not alta.estado_valido(e, e["valor"], 1000.0 + alta.MINUTOS_ESTADO * 60 + 1)
    assert not alta.estado_valido(e, "otro", 1001.0)
    assert not alta.estado_valido(None, e["valor"], 1001.0)
    assert not alta.estado_valido(e, "", 1001.0)


def test_coches_y_vin():
    from alarvitesla import alta

    coches = alta.resumir_coches([
        {"vin": "PRUEBAVIN00000001", "display_name": "Rayo", "state": "asleep"},
        {"vin": "PRUEBAVIN00000002", "display_name": None, "state": "online"},
        {"display_name": "sin vin"},
    ])
    assert [c["nombre"] for c in coches] == ["Rayo", "Tesla …0002"]
    assert coches[0]["estado"] == "asleep"
    assert alta.resumir_coches(None) == []
    assert alta.vin_valido("PRUEBAVIN00000001")
    assert not alta.vin_valido("PRUEBAVIN0000000")
    assert not alta.vin_valido("PRUEBAVIN0000000/")
    assert alta.enlace_llave("ejemplo.es") == "https://tesla.com/_ak/ejemplo.es"
    assert alta.enlace_llave("") == ""


def test_redireccion_sale_del_dominio(monkeypatch):
    from alarvitesla.config import Config

    monkeypatch.setenv("TESLA_DOMINIO", "ejemplo.es")
    monkeypatch.delenv("TESLA_REDIRECCION_APP", raising=False)
    assert Config().redireccion == "https://ejemplo.es/vuelta/"
    monkeypatch.setenv("TESLA_REDIRECCION_APP", "https://otro.es/v/")
    assert Config().redireccion == "https://otro.es/v/"
    monkeypatch.delenv("TESLA_DOMINIO")
    monkeypatch.delenv("TESLA_REDIRECCION_APP")
    assert Config().redireccion == ""
