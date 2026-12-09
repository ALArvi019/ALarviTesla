#!/usr/bin/env bash
# Sube el servidor a la Raspberry y lo arranca.
#
# Copia el código, los certificados de ~/.config/alarvitesla/certs y, si existe, el refresh
# token de Tesla (que después se borra del ordenador). El .env del servidor vive solo en la
# Raspberry: la primera vez hay que crearlo a partir de servidor/.env.ejemplo.
#
# Variables: ALARVITESLA_RPI (usuario@host), ALARVITESLA_DESTINO (carpeta en la Raspberry).
set -euo pipefail

cd "$(dirname "$0")/.."
RPI="${ALARVITESLA_RPI:?Pon en ALARVITESLA_RPI el usuario@host de la Raspberry}"
DESTINO="${ALARVITESLA_DESTINO:-portainer-stacks/alarvitesla}"
CONFIG="${ALARVITESLA_CONFIG:-$HOME/.config/alarvitesla}"
CERTS="$CONFIG/certs"

ssh "$RPI" "mkdir -p $DESTINO/{certs/proxy,certs/telemetria,certs/fcm,datos,clips,claude,telemetria}"
if ! ssh "$RPI" "test -f $DESTINO/.env"; then
    echo "Falta $DESTINO/.env en la Raspberry. Créalo a partir de servidor/.env.ejemplo." >&2
    exit 1
fi
if ! ssh "$RPI" "test -f $DESTINO/.env.claude"; then
    echo "Falta $DESTINO/.env.claude con CLAUDE_CODE_OAUTH_TOKEN (sale de 'claude setup-token')." >&2
    exit 1
fi

rsync -a --delete --exclude __pycache__ servidor/alarvitesla/ "$RPI:$DESTINO/alarvitesla/"
rsync -a servidor/Dockerfile servidor/docker-compose.yml "$RPI:$DESTINO/"
rsync -a servidor/telemetria/config.plantilla.json "$RPI:$DESTINO/telemetria/"

rsync -a --chmod=F600 "$CERTS/proxy/" "$RPI:$DESTINO/certs/proxy/"
rsync -a --chmod=F600 "$CERTS/telemetria/ca.crt" "$CERTS/telemetria/servidor.crt" "$CERTS/telemetria/servidor.key" \
    "$RPI:$DESTINO/certs/telemetria/"
if [ -f "$CERTS/fcm/cuenta-servicio.json" ]; then
    rsync -a --chmod=F600 "$CERTS/fcm/cuenta-servicio.json" "$RPI:$DESTINO/certs/fcm/"
fi
# Los contenedores de Tesla no corren como el usuario de la Raspberry: necesitan leer sus ficheros.
ssh "$RPI" "chmod 755 $DESTINO/certs $DESTINO/certs/proxy $DESTINO/certs/telemetria; chmod 644 $DESTINO/certs/proxy/* $DESTINO/certs/telemetria/*; chmod 600 $DESTINO/.env $DESTINO/.env.claude"

# La configuración del servidor de telemetría sale de la plantilla con los valores del .env.
ssh "$RPI" "cd $DESTINO && python3 - <<'PY'
import re
from pathlib import Path
env = {}
for linea in Path('.env').read_text().splitlines():
    if '=' in linea and not linea.lstrip().startswith('#'):
        k, v = linea.split('=', 1)
        env[k.strip()] = v.strip()
env.setdefault('MQTT_PUERTO', '1883')
env.setdefault('MQTT_BASE', 'alarvitesla')
plantilla = Path('telemetria/config.plantilla.json').read_text()
Path('telemetria/config.json').write_text(re.sub(r'\\$\\{(\\w+)\\}', lambda m: env[m.group(1)], plantilla))
PY"

ssh "$RPI" "cd $DESTINO && docker compose up -d --build"

if [ -f "$CONFIG/tesla_refresh.txt" ]; then
    echo "Subiendo el refresh token de Tesla..."
    sleep 5
    ssh "$RPI" "docker exec -i alarvitesla python3 -m alarvitesla.tesla importar" < "$CONFIG/tesla_refresh.txt"
    rm -f "$CONFIG/tesla_refresh.txt"
fi

ssh "$RPI" "docker ps --filter name=alarvitesla --format '{{.Names}}\t{{.Status}}'"
