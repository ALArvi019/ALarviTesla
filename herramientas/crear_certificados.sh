#!/usr/bin/env bash
# Crea todas las claves y certificados. Se guardan fuera del repo, en ~/.config/alarvitesla/certs.
# No pisa nada que ya exista: para regenerar algo, bórralo antes a mano.
#
#   fleet/        clave de la app ante Tesla (privada y pública, P-256). La pública va a GitHub Pages.
#   proxy/        TLS del tesla-http-proxy (solo dentro de Docker) y copia de la clave de la app.
#   telemetria/   CA propia y certificado del servidor que recibe al coche.
#   api/          CA propia, certificado del servidor de la API y certificado de cliente para la app.
#
# Uso: herramientas/crear_certificados.sh <host_telemetria> <host_api>
set -euo pipefail

HOST_TELEMETRIA="${1:?Falta el nombre público del servidor de telemetría}"
HOST_API="${2:?Falta el nombre público de la API}"
DIR="${ALARVITESLA_CONFIG:-$HOME/.config/alarvitesla}/certs"
umask 077
mkdir -p "$DIR"/{fleet,proxy,telemetria,api,fcm}
cd "$DIR"

crear_ca() {  # carpeta nombre
    [ -f "$1/ca.key" ] && return
    openssl ecparam -name prime256v1 -genkey -noout -out "$1/ca.key"
    openssl req -x509 -new -key "$1/ca.key" -sha256 -days 3650 -subj "/CN=$2" -out "$1/ca.crt" \
        -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"
}

crear_servidor() {  # carpeta host dias
    [ -f "$1/servidor.key" ] && return
    openssl ecparam -name prime256v1 -genkey -noout -out "$1/servidor.key"
    openssl req -new -key "$1/servidor.key" -subj "/CN=$2" -out "$1/servidor.csr"
    printf "subjectAltName=DNS:%s\nextendedKeyUsage=serverAuth\nkeyUsage=critical,digitalSignature,keyAgreement\n" "$2" > "$1/ext.cnf"
    openssl x509 -req -in "$1/servidor.csr" -CA "$1/ca.crt" -CAkey "$1/ca.key" -CAcreateserial \
        -days "$3" -sha256 -extfile "$1/ext.cnf" -out "$1/servidor.crt"
    rm -f "$1/servidor.csr" "$1/ext.cnf"
}

# Clave de la app ante Tesla: P-256 sin cifrar, como pide tesla-http-proxy.
if [ ! -f fleet/private-key.pem ]; then
    openssl ecparam -name prime256v1 -genkey -noout -out fleet/private-key.pem
    openssl ec -in fleet/private-key.pem -pubout -out fleet/public-key.pem 2>/dev/null
fi
cp fleet/private-key.pem proxy/fleet-key.pem

# TLS del proxy de comandos, solo se usa dentro de la red de Docker.
if [ ! -f proxy/tls-key.pem ]; then
    openssl req -x509 -nodes -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 \
        -subj "/CN=alarvitesla-proxy" -keyout proxy/tls-key.pem -out proxy/tls-cert.pem -sha256 -days 3650 \
        -addext "subjectAltName=DNS:alarvitesla-proxy" -addext "extendedKeyUsage=serverAuth"
fi

crear_ca telemetria "ALarviTesla telemetria CA"
crear_servidor telemetria "$HOST_TELEMETRIA" 3650

crear_ca api "ALarviTesla API CA"
crear_servidor api "$HOST_API" 3650
if [ ! -f api/cliente.p12 ]; then
    openssl ecparam -name prime256v1 -genkey -noout -out api/cliente.key
    openssl req -new -key api/cliente.key -subj "/CN=movil" -out api/cliente.csr
    printf "extendedKeyUsage=clientAuth\n" > api/ext.cnf
    openssl x509 -req -in api/cliente.csr -CA api/ca.crt -CAkey api/ca.key -CAcreateserial \
        -days 1825 -sha256 -extfile api/ext.cnf -out api/cliente.crt
    openssl rand -hex 16 > api/cliente.p12.pass
    openssl pkcs12 -export -inkey api/cliente.key -in api/cliente.crt -certfile api/ca.crt \
        -passout "file:api/cliente.p12.pass" -out api/cliente.p12
    rm -f api/cliente.csr api/ext.cnf
fi

chmod 644 fleet/public-key.pem proxy/tls-cert.pem telemetria/ca.crt telemetria/servidor.crt api/ca.crt api/servidor.crt
echo "Certificados en $DIR"
echo "Clave pública para Tesla: $DIR/fleet/public-key.pem"
