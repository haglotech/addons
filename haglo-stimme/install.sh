#!/bin/bash
# HAGLO Stimme (Prototyp) auf diesem Hub einspielen. Aufruf im Terminal-Add-on:
#   curl -sL https://raw.githubusercontent.com/haglotech/addons/stimme-prototyp/haglo-stimme/install.sh | bash
set -e
B=stimme-prototyp
T=$(mktemp -d)
cd "$T"
echo "[1/5] Lade Dateien …"
curl -sL "https://codeload.github.com/haglotech/addons/tar.gz/refs/heads/$B" | tar xz
S="addons-$B"
echo "[2/5] Kopiere App und Baustein …"
mkdir -p /addons/haglo_frija /homeassistant/custom_components
cp -r "$S/haglo-frija/." /addons/haglo_frija/
rm -rf /homeassistant/custom_components/haglo_stimme
cp -r "$S/haglo-stimme/custom_components/haglo_stimme" /homeassistant/custom_components/
if ! grep -q "^haglo_stimme:" /homeassistant/configuration.yaml; then
  cp /homeassistant/configuration.yaml /homeassistant/configuration.yaml.vor-stimme
  printf '\nhaglo_stimme:\n' >> /homeassistant/configuration.yaml
fi
echo "[3/5] Prozessor: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2) | AVX2: $(grep -q avx2 /proc/cpuinfo && echo ja || echo nein) | Kerne: $(nproc)"
echo "[4/5] Installiere App Haglo Frija (baut einmalig, dauert ein paar Minuten) …"
ha store reload >/dev/null
if ha apps info local_haglo_frija 2>/dev/null | grep -q "^version: "; then
  ha apps rebuild local_haglo_frija || true
else
  ha apps install local_haglo_frija
fi
ha apps start local_haglo_frija || true
echo "[5/5] Prüfe Konfiguration und starte Home Assistant neu …"
ha core check && ha core restart
echo "Fertig. In der Seitenleiste erscheint 'HAGLO Stimme'. Frija lädt beim ersten Start ca. 800 MB."
