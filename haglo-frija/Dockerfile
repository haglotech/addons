# llama.cpp-Server mit allen CPU-Varianten: wählt zur Laufzeit selbst, was der Prozessor kann (auch ohne AVX2).
# Feste Version, damit llama-quantize (aus dem "full"-Abbild) zu den Bibliotheken des Servers passt.
ARG LLAMA_BUILD=b13597
FROM ghcr.io/ggml-org/llama.cpp:full-${LLAMA_BUILD} AS tools
FROM ghcr.io/ggml-org/llama.cpp:server-${LLAMA_BUILD}

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates jq \
    && rm -rf /var/lib/apt/lists/*

COPY --from=tools /app/llama-quantize /app/llama-quantize
COPY run.sh /run.sh
RUN chmod +x /run.sh
ENTRYPOINT ["/run.sh"]
