# Haglo Fernzugriff (Entwicklerversion, noch nicht freigegeben)

Eigenes Add-on neben Haglo Assist: Tunnel (frpc) zum Haglo-Relay in Deutschland, feste Adresse
`https://<10 Zeichen>.home.haglotech.com` je Gerät. Haglo Assist selbst bleibt unverändert.

- `app/fern.py` – Anmeldung beim Haglo-Server, Gerät melden, Fernzugriff anfordern, nginx + frpc starten
- nginx im Add-on entfernt X-Forwarded-For & Co., damit Home Assistant ohne `trusted_proxies` funktioniert
- Server-Teil und Relay: privates Repo `iamhagen/haglo-backend` (`app/remote.py`, `relay/`, `tools/fern_e2e.py`)

Freigabe nur nach Test an Jonas' Hub und seinem OK.
