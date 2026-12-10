# frpc aus dem Quellcode einer festen Version bauen (geprüfter Tag + Commit), kein fremdes Binär-Archiv
FROM golang:1.26-alpine AS frp
ARG FRP_VERSION=v0.72.0
ARG FRP_COMMIT=bafec21abce5f91ae4a05b4bd19c55543c263128
RUN apk add --no-cache git \
 && git clone --depth 1 --branch "${FRP_VERSION}" https://github.com/fatedier/frp /src \
 && cd /src && test "$(git rev-parse HEAD)" = "${FRP_COMMIT}" \
 && CGO_ENABLED=0 go build -trimpath -tags "frpc,noweb" -ldflags "-s -w" -o /frpc ./cmd/frpc

FROM python:3.12-alpine
RUN apk add --no-cache nginx
COPY --from=frp /frpc /usr/local/bin/frpc
COPY app /app
WORKDIR /app
CMD ["python", "-u", "fern.py"]
