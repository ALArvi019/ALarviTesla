#!/usr/bin/env bash
# Compila la release, comprueba la firma y la deja en el servidor para que el móvil se actualice solo.
# Uso: scripts/publicar.sh "Notas de la versión"
set -euo pipefail

cd "$(dirname "$0")/.."
NOTAS="${1:-}"
RPI="${ALARVITESLA_RPI:?Pon en ALARVITESLA_RPI el usuario@host de la Raspberry}"
DESTINO="${ALARVITESLA_DESTINO:-portainer-stacks/alarvitesla}/datos/app"
CONFIG="${ALARVITESLA_ANDROID_CONFIG:-$HOME/.config/alarvitesla/android}"

if [ -n "$(git status --porcelain -- .)" ]; then
    echo "Hay cambios sin commitear en android/. Commitea antes de publicar." >&2
    exit 1
fi

VERSION=$(grep -E '^val versionNombre' app/build.gradle.kts | cut -d'"' -f2)
IFS=. read -r MA MI PA <<< "$VERSION"
CODIGO=$((MA * 10000 + MI * 100 + PA))

compilar-ligero ./gradlew -q --console=plain lintDebug assembleRelease
APK=app/build/outputs/apk/release/app-release.apk

# La huella del certificado de firma tiene que ser siempre la misma o el móvil no podrá actualizar.
APKSIGNER=$(ls -d "${ANDROID_HOME:-$HOME/Android/Sdk}"/build-tools/*/apksigner | sort -V | tail -1)
HUELLA=$("$APKSIGNER" verify --print-certs "$APK" | grep -m1 'SHA-256 digest' | awk '{print $NF}')
ESPERADA=$(cat "$CONFIG/huella-firma.txt" 2>/dev/null || true)
if [ -z "$ESPERADA" ]; then
    echo "$HUELLA" > "$CONFIG/huella-firma.txt"
    echo "Primera publicación: huella de firma guardada en $CONFIG/huella-firma.txt"
elif [ "$HUELLA" != "$ESPERADA" ]; then
    echo "La firma no es la de siempre ($HUELLA, se esperaba $ESPERADA). No se publica." >&2
    exit 1
fi

SHA=$(sha256sum "$APK" | awk '{print $1}')
TAMANO=$(stat -c %s "$APK")
TMP=$(mktemp -d)
cp "$APK" "$TMP/alarvitesla.apk"
python3 - "$TMP/version.json" "$VERSION" "$CODIGO" "$SHA" "$TAMANO" "$NOTAS" <<'PY'
import json, sys
ruta, version, codigo, sha, tamano, notas = sys.argv[1:]
json.dump({"version": version, "version_code": int(codigo), "sha256": sha, "tamano": int(tamano),
           "notas": notas or None}, open(ruta, "w"), ensure_ascii=False)
PY

# Primero el APK y después version.json: el móvil nunca ve una versión cuyo APK no está aún.
ssh "$RPI" "mkdir -p $DESTINO"
scp -q "$TMP/alarvitesla.apk" "$RPI:$DESTINO/alarvitesla.apk.nuevo"
ssh "$RPI" "mv $DESTINO/alarvitesla.apk.nuevo $DESTINO/alarvitesla.apk"
scp -q "$TMP/version.json" "$RPI:$DESTINO/version.json"
rm -rf "$TMP"
echo "Publicada la $VERSION ($CODIGO)."
