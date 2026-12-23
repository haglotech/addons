#!/bin/bash
# Lädt die Modelldatei einmalig von Hugging Face nach /data und startet den Frija-Dienst auf Port 8099.
set -euo pipefail
OPTS=/data/options.json
MODEL=$(jq -r '.model' "$OPTS")
THREADS=$(jq -r '.threads' "$OPTS")
CTX=$(jq -r '.context' "$OPTS")
REPO="https://huggingface.co/haglotech/haglo-frija-1-0.6b/resolve/main"
FILE="/data/${MODEL}"

if [ ! -s "$FILE" ]; then
  echo "[Frija] Lade ${MODEL} …"
  curl -fL --retry 5 -o "${FILE}.part" "${REPO}/${MODEL}"
  mv "${FILE}.part" "$FILE"
fi

ARGS=(-m "$FILE" --alias haglo-frija-1-0.6b --host 0.0.0.0 --port 8099 -c "$CTX" -np 1 --jinja --no-webui --cache-reuse 32)
if [ "$THREADS" != "0" ]; then ARGS+=(-t "$THREADS"); fi
echo "[Frija] Starte Dienst"
exec /app/llama-server "${ARGS[@]}"
