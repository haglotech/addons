# llama.cpp-Server mit allen CPU-Varianten: wählt zur Laufzeit selbst, was der Prozessor kann (auch ohne AVX2).
FROM ghcr.io/ggml-org/llama.cpp:server

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates jq \
    && rm -rf /var/lib/apt/lists/*

COPY run.sh /run.sh
RUN chmod +x /run.sh
ENTRYPOINT ["/run.sh"]
