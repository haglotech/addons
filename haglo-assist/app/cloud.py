"""Assist PRO direkt in Haglo Assist: Fernzugriff (Tunnel zum Haglo-Relay) und Backup in der Haglo Cloud.

Beides ist nur aktiv, wenn der Haglo-Server es für diesen Hub freigibt (Assist PRO oder Testphase).
Fernzugriff: frpc baut einen ausgehenden Tunnel zum Relay; ein kleines nginx im Add-on entfernt
Weiterleitungs-Header (sonst lehnt Home Assistant mit 400 ab) und leitet an Home Assistant weiter.
Backup: die Integration „haglo_cloud“ wird nach custom_components gelegt; Home Assistant lädt seine
selbst verschlüsselten Backups dann über vorsignierte Links direkt in den Speicher (EU).
"""

from __future__ import annotations

import asyncio
import re
import json
import os
import secrets
import time
from pathlib import Path

DATA = Path(os.environ.get("HAGLO_DATA", "/data"))
STATE_FILE = DATA / "cloud.json"
FRPC_CONFIG = DATA / "frpc.toml"
NGINX_DIR = Path(os.environ.get("HAGLO_NGINX_DIR", "/tmp/haglo-nginx"))
LOCAL_PORT = 8098                 # 8099 ist die Oberfläche von Haglo Assist (Ingress)
INTEGRATION_SRC = Path(__file__).resolve().parent / "ha_integration" / "haglo_cloud"
HA_CONFIG = Path(os.environ.get("HAGLO_HA_CONFIG", "/homeassistant"))
AGENT_ID = "haglo_cloud.haglo_cloud"


# ------------------------------------------------------------------ reine Bausteine (getestet)
def toml_str(value: str) -> str:
    return json.dumps(str(value))


def local_target(core_info: dict) -> dict:
    return {"host": "homeassistant", "port": int(core_info.get("port") or 8123), "ssl": bool(core_info.get("ssl"))}


def frpc_config(relay: dict, hub_id: str, token: str, subdomain: str, local_port: int = LOCAL_PORT) -> str:
    return "\n".join([
        f"serverAddr = {toml_str(relay['host'])}",
        f"serverPort = {int(relay['port'])}",
        'auth.method = "token"',
        f"auth.token = {toml_str(relay['auth_token'])}",
        f"metadatas.hub_id = {toml_str(hub_id)}",
        f"metadatas.token = {toml_str(token)}",
        "loginFailExit = false",
        "transport.tls.enable = true",
        "transport.heartbeatInterval = 300",
        "transport.heartbeatTimeout = 900",
        "transport.poolCount = 2",
        'log.to = "console"',
        'log.level = "error"',
        "",
        "[[proxies]]",
        # Der Name muss am Relay über alle Hubs eindeutig sein: Bis 1.2.2 hießen alle "homeassistant",
        # dann bekam nur der erste verbundene Hub den Tunnel, alle anderen "proxy already exists".
        f"name = {toml_str('ha-' + subdomain)}",
        'type = "http"',
        f"subdomain = {toml_str(subdomain)}",
        'localIP = "127.0.0.1"',
        f"localPort = {int(local_port)}",
        "",
    ])


def nginx_config(local: dict, listen_port: int = LOCAL_PORT, tmp: Path = NGINX_DIR) -> str:
    scheme = "https" if local["ssl"] else "http"
    ssl = "      proxy_ssl_verify off;\n" if local["ssl"] else ""
    return f"""worker_processes 1;
pid {tmp}/nginx.pid;
error_log stderr warn;
events {{ worker_connections 256; }}
http {{
  access_log off;
  client_body_temp_path {tmp}/body;
  proxy_temp_path {tmp}/proxy;
  fastcgi_temp_path {tmp}/fastcgi;
  uwsgi_temp_path {tmp}/uwsgi;
  scgi_temp_path {tmp}/scgi;
  map $http_upgrade $connection_upgrade {{ default upgrade; '' close; }}
  server {{
    listen 127.0.0.1:{listen_port};
    client_max_body_size 0;
    location / {{
      proxy_pass {scheme}://{local['host']}:{local['port']};
{ssl}      proxy_http_version 1.1;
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
    }}
  }}
}}
"""


def files_of(folder: Path) -> dict:
    if not folder.is_dir():
        return {}
    return {f.relative_to(folder).as_posix(): f.read_bytes()
            for f in sorted(folder.rglob("*")) if f.is_file() and "__pycache__" not in f.parts}


def upload_progress(ha_config: Path | None = None) -> dict:
    """Fortschritt des laufenden Cloud-Uploads (schreibt die Integration), höchstens 10 Min. alt."""
    f = (ha_config or HA_CONFIG) / "custom_components" / "haglo_cloud" / "progress.json"
    try:
        d = json.loads(f.read_text())
    except (OSError, ValueError):
        return {}
    return d if time.time() - float(d.get("ts", 0)) < 600 else {}


def install_integration(api: str, hub: dict, src: Path | None = None, ha_config: Path | None = None) -> bool:
    """Legt haglo_cloud in custom_components ab. True = neu/geändert (Home Assistant muss neu starten)."""
    src = src or INTEGRATION_SRC
    dest = (ha_config or HA_CONFIG) / "custom_components" / "haglo_cloud"
    wanted = files_of(src)
    have = {k: v for k, v in files_of(dest).items() if k not in ("connection.json", "progress.json")}
    new = have != wanted
    if new:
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


def foreign_connection(hub: dict, ha_config: Path | None = None) -> bool:
    """True = die Integration gehört schon einem anderen Haglo-Add-on auf diesem Hub (andere Hub-ID)."""
    con = (ha_config or HA_CONFIG) / "custom_components" / "haglo_cloud" / "connection.json"
    try:
        other = json.loads(con.read_text()).get("hub_id")
    except (OSError, ValueError, AttributeError):
        return False
    return bool(other) and other != hub["hub_id"]


def new_backup_key() -> str:
    """Schlüssel im Format von Home Assistant: 7 Gruppen à 4 Zeichen (A–Z, 0–9)."""
    abc = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    return "-".join("".join(secrets.choice(abc) for _ in range(4)) for _ in range(7))


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def save_state(state: dict):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))


NOTE_PLAN = "Der Fernzugriff ist in Assist PRO enthalten."
NOTE_NOT_YET = "Der Fernzugriff ist noch nicht freigeschaltet."


# Harmlos: Beim Laden der Oberfläche öffnet der Browser viele Verbindungen auf einmal, der Relay bekommt mehr
# vorbereitete Tunnel-Verbindungen, als er braucht, und wirft die übrigen weg. frpc meldet das als Fehler (rot),
# Kunden lesen es im Log als Störung. Alles andere von frpc bleibt sichtbar.
FRPC_HARMLESS = ("work connection pool is full",)
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def frpc_line(raw: bytes) -> str | None:
    """Zeile aus der Ausgabe von frpc fürs Log – None, wenn sie harmlos ist. Farbcodes werden entfernt."""
    line = ANSI.sub("", raw.decode(errors="replace")).strip()
    if not line or any(h in line for h in FRPC_HARMLESS):
        return None
    return line


async def forward_frpc_log(stream):
    if stream is None:
        return
    async for raw in stream:
        line = frpc_line(raw)
        if line:
            print(f"[Fernzugriff] {line}", flush=True)


# ------------------------------------------------------------------ Laufzeit
class Cloud:
    """backend(method, path, body=None) → dict (wirft bei Fehler), supervisor(method, path, body=None) → dict,
    hub() → {"hub_id", "secret"}, api() → Basis-URL des Haglo-Servers."""

    def __init__(self, backend, supervisor, hub, api, ha=None):
        self.backend, self.supervisor, self.hub, self.api = backend, supervisor, hub, api
        self.ha = ha                            # async (typ, **daten) → Ergebnis über die HA-WebSocket-API
        self.frpc: asyncio.subprocess.Process | None = None
        self.nginx: asyncio.subprocess.Process | None = None
        self.nginx_conf = ""
        self.url = ""
        self.since = 0.0
        self.note = ""                          # letzte Meldung für die Karte
        self.backup_note = ""
        self.backup_restart = False
        self.slug: str | None = None            # eigene Add-on-Kennung (einmal nachgefragt)
        self.backup_last = ""                   # letzter Stand fürs Log: nur Änderungen schreiben
        self.lock = asyncio.Lock()
        self.task: asyncio.Task | None = None

    # ---- Fernzugriff
    def connected(self) -> bool:
        return bool(self.frpc and self.frpc.returncode is None and time.time() - self.since > 3)

    async def remote_info(self) -> dict:
        try:
            r = (await self.backend("GET", "/v1/remote/status"))["remote"]
        except Exception as e:
            return {"available": False, "allowed": False, "on": bool(load_state().get("remote_on")),
                    "connected": False, "url": self.url, "error": str(e)}
        st = load_state()
        url = self.url or r.get("url") or ""
        if r.get("available") and r.get("allowed"):
            if self.note in (NOTE_PLAN, NOTE_NOT_YET):
                self.note = ""                  # Plan erlaubt ihn wieder: alte Sperr-Meldung gilt nicht mehr
            # gewünscht, erlaubt, aber nicht verbunden (z. B. gerade auf PRO gewechselt): sofort starten,
            # nicht erst beim nächsten Durchlauf in bis zu 5 Minuten
            if st.get("remote_on") and not (self.frpc and self.frpc.returncode is None) and not self.lock.locked():
                self._kick = asyncio.create_task(self._start_locked())
        return {**r, "on": bool(st.get("remote_on")), "connected": self.connected(),
                "url": url, "note": self.note, "ha_url": bool(url) and st.get("external_set") == url,
                "own_url": st.get("external_own") or "", "own_keep": bool(st.get("external_keep"))}

    async def _start_locked(self):
        async with self.lock:
            if not (self.frpc and self.frpc.returncode is None):
                try:
                    await self._start()
                except Exception as e:
                    self.note = str(e)

    async def remote_set(self, on: bool) -> dict:
        save_state({**load_state(), "remote_on": bool(on)})
        async with self.lock:
            if on:
                await self._start()
            else:
                await self._stop()
                try:
                    await self.backend("POST", "/v1/remote/disable")
                except Exception:
                    pass
                await self.restore_external_url()
                self.note = "Fernzugriff ausgeschaltet."
        return await self.remote_info()

    async def _start(self):
        r = (await self.backend("GET", "/v1/remote/status"))["remote"]
        if not r.get("available"):
            self.note = NOTE_NOT_YET
            return
        if not r.get("allowed"):
            self.note = NOTE_PLAN
            return
        d = await self.backend("POST", "/v1/remote/enable")
        try:
            local = local_target(await self.supervisor("GET", "/core/info"))
        except Exception:
            local = local_target({})
        await self._ensure_nginx(local)
        FRPC_CONFIG.write_text(frpc_config(d["relay"], self.hub()["hub_id"], d["token"], d["subdomain"]))
        FRPC_CONFIG.chmod(0o600)
        if self.frpc and self.frpc.returncode is None:
            self.frpc.terminate()
            await self.frpc.wait()
        self.frpc = await asyncio.create_subprocess_exec("frpc", "-c", str(FRPC_CONFIG), stdout=asyncio.subprocess.PIPE,
                                                         stderr=asyncio.subprocess.STDOUT)
        self._frpc_log = asyncio.create_task(forward_frpc_log(self.frpc.stdout))
        self.since = time.time()
        self.url = d["remote"]["url"]
        self.note = ""
        print(f"[Fernzugriff] aktiv: {self.url}", flush=True)
        await self.set_external_url(self.url)

    # ---- Adresse im Internet in Home Assistant eintragen (Begleit-App erkennt sie beim Einrichten)
    async def set_external_url(self, url: str, replace: bool = False) -> bool:
        """Trägt die Fernzugriffs-Adresse als external_url in Home Assistant ein und merkt sich den alten Wert.
        Nur echte https-Adressen – die Test-Adresse (localhost) würde Links aufs Handy kaputt machen.
        Eine eigene Adresse des Kunden (z. B. eigene Domain) wird nur ersetzt, wenn er es in der Karte
        ausdrücklich wählt (replace=True); sie wird dann gemerkt und beim Ausschalten zurückgesetzt."""
        host = url.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]
        if not self.ha or not url.startswith("https://") or host == "localhost" or host.endswith(".localhost"):
            return False
        st = load_state()
        if st.get("external_set") == url:
            return True
        try:
            cur = (await self.ha("get_config") or {}).get("external_url")
            if cur and cur != url and cur != st.get("external_set"):
                if not replace:
                    st["external_own"] = cur        # eigene Adresse: bleibt, die Karte fragt nach
                    save_state(st)
                    return False
                st["external_prev"] = cur           # beim Ausschalten wiederherstellen
            await self.ha("config/core/update", external_url=url)
        except Exception as e:
            print(f"[Fernzugriff] Adresse nicht in Home Assistant eingetragen: {e}", flush=True)
            return False
        st["external_set"] = url
        st.pop("external_own", None)
        st.pop("external_keep", None)
        save_state(st)
        return True

    async def keep_own_url(self):
        """Kunde behält seine eigene Adresse: nicht mehr nachfragen."""
        save_state({**load_state(), "external_keep": True})

    async def restore_external_url(self) -> bool:
        """Setzt beim Ausschalten den alten Wert zurück – aber nur, wenn noch unsere Adresse eingetragen ist."""
        st = load_state()
        ours = st.get("external_set")
        if not self.ha or not ours:
            return False
        try:
            cur = (await self.ha("get_config") or {}).get("external_url")
            if cur == ours:
                await self.ha("config/core/update", external_url=st.get("external_prev"))
        except Exception as e:
            print(f"[Fernzugriff] alte Adresse nicht zurückgesetzt: {e}", flush=True)
            return False
        st.pop("external_set", None)
        st.pop("external_prev", None)
        save_state(st)
        return True

    async def _stop(self):
        for p in (self.frpc, self.nginx):
            if p and p.returncode is None:
                p.terminate()
                try:
                    await asyncio.wait_for(p.wait(), 10)
                except asyncio.TimeoutError:
                    p.kill()
        self.frpc = self.nginx = None
        self.nginx_conf = ""

    async def _ensure_nginx(self, local: dict):
        conf = nginx_config(local)
        if self.nginx and self.nginx.returncode is None and conf == self.nginx_conf:
            return
        if self.nginx and self.nginx.returncode is None:
            self.nginx.terminate()
            await self.nginx.wait()
        NGINX_DIR.mkdir(parents=True, exist_ok=True)
        (NGINX_DIR / "nginx.conf").write_text(conf)
        self.nginx = await asyncio.create_subprocess_exec("nginx", "-c", str(NGINX_DIR / "nginx.conf"), "-g", "daemon off;")
        self.nginx_conf = conf
        await asyncio.sleep(0.5)
        if self.nginx.returncode is not None:
            raise RuntimeError("lokaler Proxy (nginx) startet nicht")

    # ---- Backup
    async def is_local(self) -> bool:
        """Lokal eingespieltes Add-on (Testfassung, Kennung local_…), nicht aus dem Haglo-Verzeichnis."""
        if self.slug is None:
            try:
                self.slug = (await self.supervisor("GET", "/addons/self/info")).get("slug") or ""
            except Exception:
                return False
        return self.slug.startswith("local_")

    async def backup_setup(self) -> str:
        """'aus', 'gesperrt', 'neustart', 'bereit', 'nebenbei' (Integration gehört dem normalen Add-on) oder 'fehler'."""
        try:
            b = (await self.backend("GET", "/v1/backup/status"))["backup"]
        except Exception as e:
            self.backup_note = f"Backup-Status nicht lesbar: {e}"
            return "fehler"
        if not b.get("available"):
            return "aus"
        if not b.get("allowed"):
            return "gesperrt"
        if foreign_connection(self.hub()) and await self.is_local():
            # Testfassung neben dem normalen Add-on: beide schrieben abwechselnd ihre Hub-ID in die Integration.
            # Der Upload begann dann mit der einen und endete mit der anderen: „Backup nicht gefunden“.
            self.backup_restart = False
            return "nebenbei"
        try:
            new = install_integration(self.api(), self.hub())
        except OSError as e:
            self.backup_note = f"Integration nicht installierbar: {e}"
            return "fehler"
        if new:
            self.backup_restart = True
            return "neustart"
        try:
            r = await self.supervisor("POST", "/core/api/config/config_entries/flow", {"handler": "haglo_cloud"})
        except Exception:
            self.backup_restart = True
            return "neustart"
        if r.get("type") == "create_entry" or r.get("reason") == "already_configured":
            self.backup_restart = False
            return "bereit"
        self.backup_note = f"Einrichtung in Home Assistant abgelehnt: {r.get('reason') or r.get('type') or 'ohne Angabe'}"
        return "fehler"

    async def set_cloud_backup(self, on: bool) -> bool:
        """Cloud-Sicherung nur auf Wunsch des Kunden (nie automatisch, auch nicht mit Assist PRO).
        an: Haglo Cloud als Ziel eintragen. Fehlt ein Schlüssel, wird einer angelegt (ohne Schlüssel ginge
        die Sicherung unverschlüsselt außer Haus) und dem Kunden einmal gezeigt. Ist noch gar keine
        automatische Sicherung eingestellt, wird die nächtliche eingeschaltet – sonst bleibt sein Zeitplan.
        aus: Haglo Cloud als Ziel entfernen, Zeitplan und lokale Sicherungen bleiben."""
        if not self.ha:
            return False
        st = load_state()
        cfg = (await self.ha("backup/config/info") or {}).get("config") or {}
        cb = cfg.get("create_backup") or {}
        agents = list(cb.get("agent_ids") or [])
        create: dict = {}
        upd: dict = {}
        if not on:
            if AGENT_ID in agents:
                create["agent_ids"] = [a for a in agents if a != AGENT_ID] or ["hassio.local"]
        else:
            if AGENT_ID not in agents:
                create["agent_ids"] = (agents or ["hassio.local"]) + [AGENT_ID]
            if not cb.get("password"):
                key = new_backup_key()
                create["password"] = key
                st["backup_key_new"] = key
            if (cfg.get("schedule") or {}).get("recurrence") in (None, "never"):
                upd["schedule"] = {"recurrence": "daily", "time": None}
                create.setdefault("include_database", True)
                create.setdefault("include_all_addons", True)
        if create:
            upd["create_backup"] = create
        if upd:
            await self.ha("backup/config/update", **upd)
        save_state(st)
        print(f"[Backup] Cloud-Sicherung {'an' if on else 'aus'} ({', '.join(upd) or 'unverändert'})", flush=True)
        return True

    def backup_key_saved(self):
        """Kunde hat den Schlüssel gesichert: aus Assist löschen (Home Assistant behält ihn)."""
        st = load_state()
        if st.pop("backup_key_new", None):
            save_state(st)

    async def recheck(self):
        """Nach einem Planwechsel: Tunnel stoppen, wenn der Plan ihn nicht mehr enthält (der Wunsch
        „an“ bleibt gemerkt), oder wieder starten, wenn er erlaubt ist."""
        async with self.lock:
            try:
                r = (await self.backend("GET", "/v1/remote/status"))["remote"]
            except Exception as e:
                self.note = str(e)
                return
            running = bool(self.frpc and self.frpc.returncode is None)
            if running and not (r.get("available") and r.get("allowed")):
                await self._stop()
                await self.restore_external_url()
                self.note = NOTE_PLAN
            elif load_state().get("remote_on") and not running and r.get("allowed"):
                await self._start()
        # Plan oder Server gewechselt: Backup-Integration sofort auf den aktuellen Stand bringen
        # (connection.json zeigt sonst bis zu 30 Min. auf den alten Server)
        self.log_backup(await self.backup_setup())

    def log_backup(self, state: str):
        """Nur bei Änderung ins Log (bis 1.2.3 alle 30 Minuten „[Backup] bereit“ – Hunderte Zeilen), bei Fehlern mit Grund."""
        line = state + (f": {self.backup_note}" if state == "fehler" and self.backup_note else "")
        if line != self.backup_last:
            print(f"[Backup] {line}", flush=True)
            self.backup_last = line

    # ---- Hintergrund
    async def run(self, every: int = 300):
        await asyncio.sleep(20)
        backup_due = 0.0
        while True:
            try:
                if load_state().get("remote_on") and not (self.frpc and self.frpc.returncode is None):
                    async with self.lock:
                        await self._start()
                if time.time() >= backup_due:
                    state = await self.backup_setup()
                    self.log_backup(state)
                    # Fehlt nur noch der Neustart, jede Minute nachsehen: „Einmal neu starten“ blieb sonst danach bis zu
                    # eine halbe Stunde stehen, und wer es ein zweites Mal antippte, startete umsonst neu
                    # War der Haglo-Server oder Home Assistant kurz weg, in ein paar Minuten noch einmal
                    backup_due = time.time() + (0 if self.backup_restart or state == "fehler" else 1800)
            except Exception as e:
                self.note = str(e)
                print(f"[Fernzugriff] {e}", flush=True)
            await asyncio.sleep(min(every, 60) if self.backup_restart else every)

    def start(self):
        self.task = asyncio.create_task(self.run())

    async def stop(self):
        if self.task:
            self.task.cancel()
        await self._stop()
