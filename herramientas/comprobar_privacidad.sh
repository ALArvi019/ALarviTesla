#!/usr/bin/env bash
# Para el commit si algo de lo que se va a subir lleva datos privados.
#
# Busca dos cosas en los ficheros preparados para el commit (o en todo el repo con --todo):
#   1. Las cadenas de ~/.config/alarvitesla/privado.txt, una por línea: VIN, coordenadas
#      de casa, dominio, IPs, correos. Ese fichero vive fuera del repo y nunca se sube.
#   2. Patrones que no deberían estar nunca en un repo público: claves privadas, tokens
#      JWT, certificados de cliente, VIN de Tesla y ficheros .env con valores.
#
# Uso: herramientas/comprobar_privacidad.sh [--todo]
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"
PRIVADO="${ALARVITESLA_PRIVADO:-$HOME/.config/alarvitesla/privado.txt}"

if [ "${1:-}" = "--todo" ]; then
    mapfile -t FICHEROS < <(git ls-files --cached --others --exclude-standard)
else
    mapfile -t FICHEROS < <(git diff --cached --name-only --diff-filter=ACMR)
fi

[ "${#FICHEROS[@]}" -eq 0 ] && exit 0

# Ni este script ni los binarios de Gradle entran en la búsqueda.
TEXTO=()
for f in "${FICHEROS[@]}"; do
    [ -f "$f" ] || continue
    case "$f" in
        herramientas/comprobar_privacidad.sh|*.jar|*.png|*.webp|*.ttf) continue ;;
    esac
    TEXTO+=("$f")
done
[ "${#TEXTO[@]}" -eq 0 ] && exit 0

FALLO=0
avisar() { echo "PRIVACIDAD: $1" >&2; FALLO=1; }

# Ficheros que no deben subirse nunca, por nombre.
for f in "${TEXTO[@]}"; do
    case "$f" in
        *.env|.env.*|*/.env|*/.env.claude|*.pem|*.key|*.p12|*.jks|*.keystore|*google-services.json|*cuenta-servicio*.json)
            [[ "$f" == *.ejemplo ]] || avisar "$f no debe estar en el repo" ;;
    esac
done

if [ -f "$PRIVADO" ]; then
    while IFS= read -r cadena; do
        [ -z "$cadena" ] && continue
        if grep -lF -- "$cadena" "${TEXTO[@]}" >/dev/null 2>&1; then
            for f in $(grep -lF -- "$cadena" "${TEXTO[@]}"); do
                avisar "$f contiene una cadena de privado.txt (${cadena:0:3}...)"
            done
        fi
    done < "$PRIVADO"
else
    echo "Aviso: no existe $PRIVADO, solo se miran los patrones genéricos." >&2
fi

PATRONES=(
    'BEGIN [A-Z ]*PRIVATE KEY'
    'eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.'
    '\b(5YJ|7SA|LRW|XP7|7G2|SFZ|LRV)[A-HJ-NPR-Z0-9]{14}\b'
    'sk-ant-[A-Za-z0-9_-]{10,}'
    'AIza[0-9A-Za-z_-]{30,}'
    '"private_key_id"'
)
for p in "${PATRONES[@]}"; do
    for f in $(grep -lE -- "$p" "${TEXTO[@]}" 2>/dev/null || true); do
        avisar "$f coincide con el patrón $p"
    done
done

if [ "$FALLO" -ne 0 ]; then
    echo "Commit parado. Quita esos datos o muévelos a la configuración fuera del repo." >&2
    exit 1
fi
