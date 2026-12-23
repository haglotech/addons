#!/bin/bash
# Lädt die Modelldatei einmalig von Hugging Face nach /data und startet den Frija-Dienst auf Port 8099.
# Auf Prozessoren ohne AVX2 (viele Thin Clients, VMs mit Standard-CPU) wird daraus einmalig eine kleinere
# Q4_0-Fassung gerechnet: rechnet dort etwa doppelt so schnell, ist etwas ungenauer.
set -euo pipefail
OPTS=/data/options.json
MODEL=$(jq -r '.model' "$OPTS")
QUANT=$(jq -r '.quant // "auto"' "$OPTS")
THREADS=$(jq -r '.threads' "$OPTS")
CTX=$(jq -r '.context' "$OPTS")
REPO="https://huggingface.co/haglotech/haglo-frija-1-0.6b/resolve/main"
FILE="/data/${MODEL}"

if [ ! -s "$FILE" ]; then
  echo "[Frija] Lade ${MODEL} …"
  curl -fL --retry 5 -o "${FILE}.part" "${REPO}/${MODEL}"
  mv "${FILE}.part" "$FILE"
fi

if [ "$QUANT" = "auto" ]; then
  if grep -qw avx2 /proc/cpuinfo; then QUANT=Q8_0; else QUANT=Q4_0; fi
  echo "[Frija] Prozessor $(grep -qw avx2 /proc/cpuinfo && echo mit || echo ohne) AVX2 → ${QUANT}"
fi

RUNFILE="$FILE"
if [ "$QUANT" = "Q4_0" ]; then
  RUNFILE="/data/${MODEL%-Q8_0.gguf}-Q4_0.gguf"
  if [ ! -s "$RUNFILE" ]; then
    echo "[Frija] Rechne einmalig die Q4_0-Fassung …"
    /app/llama-quantize --allow-requantize "$FILE" "${RUNFILE}.part" Q4_0 "$(nproc)"
    mv "${RUNFILE}.part" "$RUNFILE"
  fi
fi

ARGS=(-m "$RUNFILE" --alias haglo-frija-1-0.6b --host 0.0.0.0 --port 8099 -c "$CTX" -np 1 --jinja --no-webui --cache-reuse 32)
if [ "$THREADS" != "0" ]; then ARGS+=(-t "$THREADS"); fi
echo "[Frija] Starte Dienst mit $(basename "$RUNFILE")"
exec /app/llama-server "${ARGS[@]}"
