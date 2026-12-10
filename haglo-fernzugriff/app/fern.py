"""Haglo Fernzugriff – baut mit frpc einen Tunnel zum Haglo-Relay auf.

Ablauf: Zustimmung prüfen → beim Haglo-Server anmelden (eigene zufällige Kennung) → Gerät melden
(Seriennummer/MAC, damit das Abo von Haglo Assist auf demselben Gerät zählt) → Fernzugriff anfordern
→ frpc starten → Adresse als Hinweis in Home Assistant zeigen. Endet der Tunnel (z. B. Abo vorbei),
wird mit wachsender Pause erneut angefragt.

Nur die Python-Standardbibliothek: wenig, das kaputtgehen kann.
"""

import json
import os
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

VERSION = "0.2.0"
DATA = Path(os.environ.get("FERN_DATA", "/data"))
OPTIONS_FILE = DATA / "options.json"
HUB_FILE = DATA / "hub.json"
FRPC_CONFIG = Path("/tmp/frpc.toml")
NGINX_DIR = Path("/tmp/fern-nginx")
LOCAL_PORT = 8099          # nginx im Add-on: entfernt Weiterleitungs-Header, dann weiter zu Home Assistant
SUPERVISOR = "http://supervisor"
NOTIFY_ID = "haglo_fernzugriff"
INTEGRATION_SRC = Path(__file__).resolve().parent / "ha_integration" / "haglo_cloud"
HA_CONFIG = Path(os.environ.get("FERN_HA_CONFIG", "/homeassistant"))


class BackendError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


# ------------------------------------------------------------------ reine Hilfen (getestet)
def toml_str(value: str) -> str:
    return json.dumps(str(value), ensure_ascii=False)     # TOML-Basisstrings entsprechen JSON-Strings


def local_target(core_info: dict) -> dict:
    """Wohin frpc lokal weiterleitet. Home Assistant läuft im Docker-Netz unter „homeassistant“."""
    port = int(core_info.get("port") or 8123)
    return {"host": "homeassistant", "port": port, "ssl": bool(core_info.get("ssl"))}


def frpc_config(relay: dict, hub_id: str, token: str, subdomain: str, local_port: int = LOCAL_PORT) -> str:
    lines = [
        f"serverAddr = {toml_str(relay['host'])}",
        f"serverPort = {int(relay['port'])}",
        f"user = {toml_str(hub_id)}",
        "loginFailExit = false",
        'auth.method = "token"',
        f"auth.token = {toml_str(relay.get('auth_token', ''))}",
        "transport.tls.enable = true",
        # Lebenszeichen alle 5 Minuten: dabei prüft der Haglo-Server, ob der Plan noch passt
        "transport.heartbeatInterval = 300",
        "transport.heartbeatTimeout = 900",
        'log.to = "console"',
        'log.level = "warn"',
        f"metadatas.hub_id = {toml_str(hub_id)}",
        f"metadatas.token = {toml_str(token)}",
        "",
        "[[proxies]]",
        'name = "homeassistant"',
        'type = "http"',
        f"subdomain = {toml_str(subdomain)}",
        'localIP = "127.0.0.1"',
        f"localPort = {int(local_port)}",
    ]
    return "\n".join(lines) + "\n"


def nginx_config(local: dict, listen_port: int = LOCAL_PORT, tmp: Path = NGINX_DIR) -> str:
    """Kleiner Proxy im Add-on vor Home Assistant. frps setzt X-Forwarded-For; Home Assistant lehnt solche
    Anfragen ohne eingetragenen Proxy mit 400 ab. Hier fliegen diese Header raus – der Kunde muss an seiner
    configuration.yaml nichts ändern."""
    scheme = "https" if local["ssl"] else "http"
    ssl = "            proxy_ssl_verify off;\n" if local["ssl"] else ""
    return f"""worker_processes 1;
pid {tmp}/nginx.pid;
error_log stderr warn;
events {{ worker_connections 512; }}
http {{
    access_log off;
    client_body_temp_path {tmp}/body;
    proxy_temp_path {tmp}/proxy;
    fastcgi_temp_path {tmp}/fastcgi;
    uwsgi_temp_path {tmp}/uwsgi;
    scgi_temp_path {tmp}/scgi;
    client_max_body_size 0;
    map $http_upgrade $connection_upgrade {{ default upgrade; '' close; }}
    server {{
        listen 127.0.0.1:{int(listen_port)};
        location / {{
            proxy_pass {scheme}://{local['host']}:{int(local['port'])};
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection $connection_upgrade;
            proxy_set_header X-Forwarded-For "";
            proxy_set_header X-Forwarded-Host "";
            proxy_set_header X-Forwarded-Proto "";
            proxy_set_header X-Real-IP "";
            proxy_set_header Forwarded "";
            proxy_buffering off;
            proxy_read_timeout 1h;
            proxy_send_timeout 1h;
{ssl}        }}
    }}
}}
"""


def backoff(attempt: int) -> int:
    """30 s, 1 min, 2 min … höchstens 1 h."""
    return min(3600, 30 * 2 ** max(0, attempt))


def notification_text(url: str) -> str:
    return (f"Dein Home Assistant ist von unterwegs erreichbar unter:\n\n**{url}**\n\n"
            "Trag die Adresse in der Home-Assistant-App am Handy als „Externe URL“ ein. "
            "Tipp: Schalte in deinem Profil die Zwei-Faktor-Anmeldung ein.")


# ------------------------------------------------------------------ Ein-/Ausgabe
def load_options() -> dict:
    try:
        return json.loads(OPTIONS_FILE.read_text())
    except Exception:
        return {}


def load_hub() -> dict:
    try:
        hub = json.loads(HUB_FILE.read_text())
        if hub.get("hub_id") and hub.get("secret"):
            return hub
    except Exception:
        pass
    hub = {"hub_id": secrets.token_hex(16), "secret": secrets.token_urlsafe(32), "registered": False}
    save_hub(hub)
    return hub


def save_hub(hub: dict):
    HUB_FILE.parent.mkdir(parents=True, exist_ok=True)
    HUB_FILE.write_text(json.dumps(hub, indent=2))
    try:
        HUB_FILE.chmod(0o600)
    except OSError:
        pass


def http(method: str, url: str, body=None, headers: dict | None = None, timeout: int = 30) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}


class Backend:
    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.hub = load_hub()

    def call(self, method: str, path: str, body=None, auth: bool = True) -> dict:
        if auth and not self.hub.get("registered"):
            self.register()
        headers = {"X-Hub-Id": self.hub["hub_id"], "X-Hub-Secret": self.hub["secret"]} if auth else {}
        try:
            status, data = http(method, self.base + path, body, headers)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise BackendError(0, "backend_unreachable", f"Haglo-Server nicht erreichbar ({e}).")
        if status == 401 and auth:
            self.hub["registered"] = False
            save_hub(self.hub)
            self.register()
            return self.call(method, path, body, auth)
        if status != 200 or not data.get("ok", False):
            raise BackendError(status, data.get("error", "backend_error"), data.get("message", f"Fehler {status}"))
        return data

    def register(self):
        self.call("POST", "/v1/hubs/register", {"hub_id": self.hub["hub_id"], "secret": self.hub["secret"],
                                                "addon_version": "fern-" + VERSION}, auth=False)
        self.hub["registered"] = True
        save_hub(self.hub)


def supervisor(method: str, path: str, body=None) -> dict:
    token = os.environ.get("SUPERVISOR_TOKEN", "")
    status, data = http(method, SUPERVISOR + path, body, {"Authorization": f"Bearer {token}"}, timeout=15)
    if status != 200:
        raise RuntimeError(f"Supervisor {path}: {status}")
    return data.get("data", data) if isinstance(data, dict) else {"result": data}   # Core-API liefert teils Listen


def read_hardware() -> dict:
    serial = ""
    for name in ("product_serial", "board_serial", "chassis_serial"):
        try:
            serial = Path(f"/sys/class/dmi/id/{name}").read_text().strip()
        except OSError:
            continue
        if serial:
            break
    macs = set()
    try:
        for i in supervisor("GET", "/network/info").get("interfaces", []):
            if i.get("mac"):
                macs.add(i["mac"])
    except Exception as e:
        print(f"Netzwerk-Info nicht lesbar: {e}")
    return {"serial": serial, "macs": sorted(macs), "note": ""}


def notify(url: str):
    try:
        supervisor("POST", "/core/api/services/persistent_notification/create",
                   {"notification_id": NOTIFY_ID, "title": "Haglo Fernzugriff", "message": notification_text(url)})
    except Exception as e:
        print(f"Hinweis in Home Assistant nicht möglich: {e}")


_nginx = {"proc": None, "conf": ""}


def ensure_nginx(local: dict):
    """Startet den lokalen Proxy (neu), wenn er nicht läuft oder sich das Ziel geändert hat."""
    conf = nginx_config(local, tmp=NGINX_DIR)
    proc = _nginx["proc"]
    if proc and proc.poll() is None and conf == _nginx["conf"]:
        return
    if proc and proc.poll() is None:
        proc.terminate()
        proc.wait(10)
    NGINX_DIR.mkdir(parents=True, exist_ok=True)
    (NGINX_DIR / "nginx.conf").write_text(conf)
    _nginx["proc"] = subprocess.Popen(["nginx", "-c", str(NGINX_DIR / "nginx.conf"), "-g", "daemon off;"])
    _nginx["conf"] = conf
    time.sleep(0.5)
    if _nginx["proc"].poll() is not None:
        raise RuntimeError("lokaler Proxy (nginx) startet nicht")


def log(msg: str):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


# ------------------------------------------------------------------ Backup in der Haglo Cloud
def files_of(folder: Path) -> dict:
    return {f.relative_to(folder).as_posix(): f.read_bytes()
            for f in sorted(folder.rglob("*")) if f.is_file() and "__pycache__" not in f.parts}


def install_integration(api: str, hub: dict, src: Path = None, ha_config: Path = None) -> bool:
    """Legt die Integration haglo_cloud in custom_components ab. True = neu/geändert (HA-Neustart nötig)."""
    src = src or INTEGRATION_SRC
    dest = (ha_config or HA_CONFIG) / "custom_components" / "haglo_cloud"
    wanted = files_of(src)
    changed = files_of(dest) if dest.is_dir() else {}
    changed = {k: v for k, v in changed.items() if k != "connection.json"}
    new = changed != wanted
    if new:
        dest.mkdir(parents=True, exist_ok=True)
        for name, data in wanted.items():
            (dest / name).parent.mkdir(parents=True, exist_ok=True)
            (dest / name).write_bytes(data)
    con = dest / "connection.json"
    text = json.dumps({"api": api, "hub_id": hub["hub_id"], "secret": hub["secret"]}, indent=2)
    if not con.exists() or con.read_text() != text:
        con.write_text(text)
    try:
        con.chmod(0o600)
    except OSError:
        pass
    return new


def ensure_entry() -> str:
    """Richtet die Integration in Home Assistant ein (ohne Eingaben). Gibt 'ok', 'neustart' oder 'fehler' zurück."""
    try:
        r = supervisor("POST", "/core/api/config/config_entries/flow", {"handler": "haglo_cloud"})
    except Exception as e:
        return "neustart" if "400" in str(e) or "404" in str(e) else "fehler"
    if r.get("type") == "create_entry" or r.get("reason") == "already_configured":
        return "ok"
    return "fehler"


def setup_backup(be: Backend):
    """Nur wenn der Haglo-Server das Backup freigibt (Assist PRO). Fehler stören den Fernzugriff nie."""
    try:
        b = be.call("GET", "/v1/backup/status")["backup"]
    except BackendError as e:
        if e.code != "not_found":
            log(f"Backup-Status nicht lesbar: {e.message}")
        return
    if not (b.get("available") and b.get("allowed")):
        return
    try:
        new = install_integration(be.base, be.hub)
    except OSError as e:
        log(f"Backup-Integration nicht installierbar ({e}).")
        return
    state = "neustart" if new else ensure_entry()
    if state == "ok":
        log("Backup in der Haglo Cloud bereit (Einstellungen → System → Backups).")
    elif state == "neustart":
        log("Backup in der Haglo Cloud installiert. Nach dem nächsten Neustart von Home Assistant ist es aktiv.")
        try:
            supervisor("POST", "/core/api/services/persistent_notification/create",
                       {"notification_id": "haglo_cloud_backup", "title": "Haglo Cloud Backup",
                        "message": "Das Backup in der Haglo Cloud ist installiert. Bitte Home Assistant einmal "
                                   "neu starten, danach erscheint „Haglo Cloud“ unter Einstellungen → System → Backups."})
        except Exception:
            pass


def backup_loop(be: Backend, every: int = 1800):
    time.sleep(60)                                   # erst Anmeldung/Einverständnis im Hauptteil abwarten
    while True:
        try:
            setup_backup(be)
        except Exception as e:
            log(f"Backup-Einrichtung: {e}")
        time.sleep(every)


# ------------------------------------------------------------------ Hauptschleife
def connect_once(be: Backend) -> int:
    """Ein Durchlauf bis frpc endet. Gibt die Wartezeit bis zum nächsten Versuch zurück (0 = sofort)."""
    st = be.call("GET", "/v1/status")["status"]
    if not st.get("accepted"):
        be.call("POST", "/v1/consent", {"version": st["terms_version"]})
    be.call("POST", "/v1/hubs/identify", read_hardware())
    remote = be.call("GET", "/v1/remote/status")["remote"]
    if not remote["available"]:
        log("Der Fernzugriff ist noch nicht freigeschaltet. Neuer Versuch in 6 Stunden.")
        return 6 * 3600
    if not remote["allowed"]:
        log("Der Fernzugriff ist in Assist PRO enthalten. Neuer Versuch in 1 Stunde.")
        return 3600
    d = be.call("POST", "/v1/remote/enable")
    try:
        local = local_target(supervisor("GET", "/core/info"))
    except Exception as e:
        log(f"Port von Home Assistant nicht lesbar ({e}) – nehme 8123.")
        local = local_target({})
    ensure_nginx(local)
    FRPC_CONFIG.write_text(frpc_config(d["relay"], be.hub["hub_id"], d["token"], d["subdomain"]))
    FRPC_CONFIG.chmod(0o600)
    url = d["remote"]["url"]
    log(f"Fernzugriff aktiv: {url}")
    notify(url)
    started = time.time()
    code = subprocess.call(["frpc", "-c", str(FRPC_CONFIG)])
    log(f"Tunnel beendet (Code {code}).")
    return 0 if time.time() - started > 600 else -1      # lief er lange, sofort neu; sonst mit Pause


def main():
    opts = load_options()
    if not opts.get("einverstanden"):
        log("Bitte unter Konfiguration „einverstanden“ einschalten (Nutzungsbedingungen und Datenschutz) "
            "und die App neu starten. Bis dahin wird nichts übertragen.")
        while True:
            time.sleep(3600)
    be = Backend(opts.get("backend_url") or "https://api.haglotech.com")
    threading.Thread(target=backup_loop, args=(be,), daemon=True).start()
    attempt = 0
    while True:
        try:
            wait = connect_once(be)
        except BackendError as e:
            log(f"Haglo-Server: {e.message}")
            wait = -1
        except Exception as e:                                    # nie abstürzen, sondern später neu
            log(f"Fehler: {e}")
            wait = -1
        if wait == 0:
            attempt = 0
            continue
        if wait < 0:
            wait = backoff(attempt)
            attempt += 1
        else:
            attempt = 0
        time.sleep(wait)


if __name__ == "__main__":
    sys.exit(main())
