FROM python:3.12-alpine

ARG BUILD_ARCH=amd64
# Fernzugriff (Assist PRO): frpc aus dem offiziellen Release, Prüfsumme fest hinterlegt; nginx als lokaler Proxy
ARG FRP_VERSION=0.72.0
RUN apk add --no-cache nginx \
 && case "${BUILD_ARCH}" in \
      amd64) A=amd64; S=daf719b32ca2778770bb92955e231a07414d754378b9af328aa2642862479804 ;; \
      aarch64) A=arm64; S=02180b857480302fd934e9ddbd50fe2f73229f99062f88756abc6de9df5e95cf ;; \
      *) echo "Architektur ${BUILD_ARCH} nicht unterstützt" && exit 1 ;; \
    esac \
 && wget -qO /tmp/frp.tgz "https://github.com/fatedier/frp/releases/download/v${FRP_VERSION}/frp_${FRP_VERSION}_linux_${A}.tar.gz" \
 && echo "${S}  /tmp/frp.tgz" | sha256sum -c - \
 && tar xzf /tmp/frp.tgz -C /tmp \
 && install -m 755 "/tmp/frp_${FRP_VERSION}_linux_${A}/frpc" /usr/local/bin/frpc \
 && rm -rf /tmp/frp*

RUN pip install --no-cache-dir "aiohttp>=3.9,<4"

COPY app /app
# Versionsnummer für Server und ⋯-Menü (server.addon_version liest sie hier)
COPY config.yaml /app/addon-config.yaml
WORKDIR /app

CMD ["python", "-u", "server.py"]
