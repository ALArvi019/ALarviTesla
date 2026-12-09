# ALarviTesla: API para la app, motor de reglas y Claude Code sin pantalla.
# Python y sus librerías salen de Debian (bookworm) para no compilar nada en la Raspberry.
FROM node:22-bookworm-slim

ARG CON_FFMPEG=1
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3 python3-fastapi python3-uvicorn python3-httpx python3-cryptography \
        python3-paho-mqtt python3-google-auth python3-requests \
        sqlite3 postgresql-client curl ca-certificates tzdata \
    && if [ "$CON_FFMPEG" = "1" ]; then apt-get install -y --no-install-recommends ffmpeg; fi \
    && rm -rf /var/lib/apt/lists/*

RUN npm install -g @anthropic-ai/claude-code && npm cache clean --force

# El usuario node tiene el uid 1000, así los volúmenes se pueden escribir sin tocar permisos.
USER node
WORKDIR /app
COPY --chown=node:node alarvitesla ./alarvitesla

ENV TZ=Europe/Madrid PYTHONUNBUFFERED=1 ALARVITESLA_DATOS=/datos
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=10s --retries=3 CMD curl -fs http://localhost:8000/salud || exit 1
CMD ["python3", "-m", "uvicorn", "alarvitesla.api:app", "--host", "0.0.0.0", "--port", "8000", "--log-level", "warning"]
