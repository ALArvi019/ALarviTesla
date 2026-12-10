#!/usr/bin/env python3
"""Pasos con Tesla que se hacen una sola vez, desde el ordenador.

Lee el client_id y el client_secret de ~/.config/alarvitesla/tesla.env:
    TESLA_CLIENT_ID=...
    TESLA_CLIENT_SECRET=...
    TESLA_AUDIENCIA=https://fleet-api.prd.eu.vn.cloud.tesla.com

Órdenes:
    registrar <dominio>   Registra la app en la región con el dominio que publica la clave pública.
    login                 Abre el navegador para autorizar el coche y guarda el refresh token.
    vincular              Abre el enlace para añadir la llave virtual de la app al coche.

Solo usa la biblioteca estándar, para no instalar nada.
"""
from __future__ import annotations

import http.server
import json
import os
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

CONFIG = Path(os.environ.get("ALARVITESLA_CONFIG", Path.home() / ".config" / "alarvitesla"))
URL_AUTORIZAR = "https://auth.tesla.com/oauth2/v3/authorize"
URL_TOKEN = "https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token"
PUERTO = 8766
REDIRECCION = f"http://localhost:{PUERTO}/callback"
ALCANCES = "openid offline_access vehicle_device_data vehicle_location vehicle_cmds"


def entorno() -> dict[str, str]:
    ruta = CONFIG / "tesla.env"
    if not ruta.exists():
        sys.exit(f"Falta {ruta} con TESLA_CLIENT_ID y TESLA_CLIENT_SECRET")
    datos = {}
    for linea in ruta.read_text().splitlines():
        if "=" in linea and not linea.lstrip().startswith("#"):
            k, v = linea.split("=", 1)
            datos[k.strip()] = v.strip()
    datos.setdefault("TESLA_AUDIENCIA", "https://fleet-api.prd.eu.vn.cloud.tesla.com")
    return datos


def post(url: str, datos: dict, token: str | None = None, como_json: bool = False) -> dict:
    cuerpo = json.dumps(datos).encode() if como_json else urllib.parse.urlencode(datos).encode()
    cabeceras = {"Content-Type": "application/json" if como_json else "application/x-www-form-urlencoded"}
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    peticion = urllib.request.Request(url, data=cuerpo, headers=cabeceras, method="POST")
    try:
        with urllib.request.urlopen(peticion, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        sys.exit(f"Tesla respondió {e.code}: {e.read().decode()[:500]}")


def get(url: str, token: str) -> dict:
    peticion = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(peticion, timeout=30) as r:
        return json.loads(r.read())


def registrar(dominio: str) -> None:
    e = entorno()
    partner = post(URL_TOKEN, {
        "grant_type": "client_credentials",
        "client_id": e["TESLA_CLIENT_ID"],
        "client_secret": e["TESLA_CLIENT_SECRET"],
        "scope": "openid vehicle_device_data vehicle_cmds vehicle_location",
        "audience": e["TESLA_AUDIENCIA"],
    })["access_token"]
    post(f"{e['TESLA_AUDIENCIA']}/api/1/partner_accounts", {"domain": dominio}, token=partner, como_json=True)
    comprobacion = get(f"{e['TESLA_AUDIENCIA']}/api/1/partner_accounts/public_key?domain={dominio}", partner)
    print("Registrada. Tesla tiene esta clave pública para el dominio:")
    print(json.dumps(comprobacion.get("response"), indent=2))


def login() -> None:
    e = entorno()
    estado = secrets.token_urlsafe(24)
    url = URL_AUTORIZAR + "?" + urllib.parse.urlencode({
        "response_type": "code",
        "client_id": e["TESLA_CLIENT_ID"],
        "redirect_uri": REDIRECCION,
        "scope": ALCANCES,
        "state": estado,
        "locale": "es-ES",
        "prompt_missing_scopes": "true",
    })
    resultado: dict[str, str] = {}

    class Manejador(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            consulta = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            resultado.update({k: v[0] for k, v in consulta.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>Listo, ya puedes cerrar esta pestaña.</h2>".encode())

        def log_message(self, format, *args):  # noqa: A002
            pass

    print("Abriendo el navegador para entrar con tu cuenta de Tesla...")
    print(f"Si no se abre, entra aquí:\n{url}\n")
    webbrowser.open(url)
    servidor = http.server.HTTPServer(("127.0.0.1", PUERTO), Manejador)
    while "code" not in resultado and "error" not in resultado:
        servidor.handle_request()
    if resultado.get("state") != estado:
        sys.exit("El estado no coincide, se cancela por seguridad.")
    if "error" in resultado:
        sys.exit(f"Tesla devolvió un error: {resultado}")

    tokens = post(URL_TOKEN, {
        "grant_type": "authorization_code",
        "client_id": e["TESLA_CLIENT_ID"],
        "client_secret": e["TESLA_CLIENT_SECRET"],
        "code": resultado["code"],
        "audience": e["TESLA_AUDIENCIA"],
        "redirect_uri": REDIRECCION,
    })
    ruta = CONFIG / "tesla_refresh.txt"
    ruta.write_text(tokens["refresh_token"])
    ruta.chmod(0o600)
    vehiculos = get(f"{e['TESLA_AUDIENCIA']}/api/1/vehicles", tokens["access_token"]).get("response", [])
    print(f"Refresh token guardado en {ruta}. Se sube al servidor con herramientas/desplegar.sh y se borra de aquí.")
    for v in vehiculos:
        print(f"Coche encontrado: {v.get('display_name')}, VIN acabado en {str(v.get('vin'))[-4:]}. "
              "Pon el VIN completo en TESLA_VIN del .env del servidor.")
        (CONFIG / "vin.txt").write_text(str(v.get("vin")))


def vincular() -> None:
    dominio = (CONFIG / "dominio.txt").read_text().strip() if (CONFIG / "dominio.txt").exists() else ""
    if not dominio:
        sys.exit(f"Guarda el dominio en {CONFIG / 'dominio.txt'}")
    url = f"https://tesla.com/_ak/{dominio}"
    print("Abre este enlace EN EL MÓVIL, con la app de Tesla instalada y cerca del coche:")
    print(url)


if __name__ == "__main__":
    orden = sys.argv[1] if len(sys.argv) > 1 else ""
    if orden == "registrar" and len(sys.argv) > 2:
        registrar(sys.argv[2])
    elif orden == "login":
        login()
    elif orden == "vincular":
        vincular()
    else:
        print(__doc__)
        sys.exit(1)
