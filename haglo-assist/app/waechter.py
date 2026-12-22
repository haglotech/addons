"""Wächter (ab Assist PRO): prüft Home Assistant jede Nacht von selbst.

Er liest nur: Geräte, die seit Stunden nicht erreichbar sind, schwache Batterien, Integrationen mit
Startfehler, offene Meldungen und Updates. Der einzige Eingriff ist, eine Integration mit Startfehler
einmal neu zu laden. Er schaltet nie Geräte, Skripte, Szenen oder Automationen.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import time
from datetime import datetime
from pathlib import Path

STATE_FILE = Path("/data/waechter.json")
PLANS = ("pro", "max", "trial")      # Wächter gehört zu Assist PRO (auch im Pro-Test)
RUN_AT = (4, 40)                     # nachts, nach der Sicherung
BATTERY_LOW = 20                     # Prozent
OFFLINE_HOURS = 6                    # erst melden, wenn ein Gerät so lange weg ist
BROKEN = ("setup_error", "setup_retry", "migration_error", "failed_unload")
RELOADABLE = ("setup_error", "setup_retry")
MIN_FREE_GB = 2             # ab hier meldet der Supervisor „wenig Speicher“
BETWEEN = ("setup_in_progress", "not_loaded", "unload_in_progress")
SKIP_DOMAINS = ("button", "scene", "event", "update", "automation", "script", "persistent_notification", "zone",
                "conversation", "tts", "stt", "wake_word", "image", "notify")


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def save_state(st: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1))


def allowed(plan: str | None) -> bool:
    return (plan or "") in PLANS


def _age_h(iso: str | None, now: float) -> float:
    try:
        return (now - datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()) / 3600
    except Exception:
        return 0.0


DOMAIN_NAMES = {"dwd_weather_warnings": "Unwetterwarnungen (DWD)", "mobile_app": "Handy-App", "shelly": "Shelly",
                "mqtt": "MQTT", "zha": "Zigbee", "matter": "Matter", "thread": "Thread", "met": "Wetter",
                "fritz": "FRITZ!Box", "tplink_deco": "Deco-WLAN", "ping": "Erreichbarkeit (Ping)", "esphome": "ESPHome",
                "tuya": "Tuya", "hue": "Philips Hue", "sonos": "Sonos", "cast": "Chromecast", "openems": "FENECON"}
NOT_DEVICE_BATTERY = (r"speicher|storage|marstek|wechselrichter|inverter|\bess\b|\bsoc\b|state of charge|hausbatterie|"
                      r"powerwall|ladestand|fahrzeug|\bauto\b|\bcar\b|\bev\b|handy|iphone|phone|ipad|tablet|laptop|macbook|watch|uhr\b")
NOT_DEVICE_BATTERY_PLATFORMS = {"demo", "mobile_app", "icloud", "tesla", "tesla_fleet", "teslemetry", "bmw_connected_drive", "mercedes_me",
                                "renault", "volkswagen_we_connect_id", "skoda_connect", "kia_uvo", "hyundai", "openems", "marstek",
                                "victron", "solaredge", "fronius", "huawei_solar", "sma", "growatt", "goodwe", "enphase_envoy",
                                "powerwall", "sonnen", "e3dc", "senec", "ecoflow", "anker_solix", "zendure"}
PI_OUI = ("B8:27:EB", "DC:A6:32", "E4:5F:01", "D8:3A:DD", "2C:CF:67", "28:CD:C1")


def entry_info(e: dict, machine: str | None = None) -> dict:
    """Integration in Klartext. stale = gehört zu einem früheren Gerät (z. B. Raspberry Pi), nicht zu diesem Hub."""
    title, dom = e.get("title") or e.get("domain") or "", e.get("domain")
    on_pi = bool(machine) and machine.startswith("raspberrypi")
    stale = None
    label = title
    if dom == "rpi_power":
        label = "Stromversorgungs-Prüfung (Raspberry Pi)"
        stale = None if on_pi or not machine else "Gehört zu einem Raspberry Pi. Dieser Hub ist keiner, sie kann weg."
    elif dom == "bluetooth" and any(o in title.upper() for o in PI_OUI):
        label = "Bluetooth-Adapter (Raspberry Pi)"
        stale = None if on_pi or not machine else "Adapter eines Raspberry Pi, den es an diesem Hub nicht gibt. Er kann weg."
    elif dom == "bluetooth":
        label = "Bluetooth-Adapter"
    elif dom in DOMAIN_NAMES and DOMAIN_NAMES[dom].lower() not in title.lower():
        label = f"{DOMAIN_NAMES[dom]}: {title}" if title and title != dom else DOMAIN_NAMES[dom]
    return {"id": e.get("entry_id"), "domain": dom, "title": title, "label": label, "stale": stale}


# Dienste ohne Gerät im Haus: „Ist es eingeschaltet?“ wäre hier Unsinn
INTERNET = {"met", "met_eireann", "radio_browser", "google_translate", "openweathermap", "accuweather", "dwd_weather_warnings", "spotify",
            "tibber", "nordpool", "awattar", "epex_spot", "energyzero", "easyenergy", "forecast_solar", "waqi", "nina", "tankerkoenig", "google",
            "github", "co2signal", "electricity_maps", "openai_conversation", "google_generative_ai_conversation", "anthropic"}


def entry_why(e: dict, networks: list | None = None, names: dict | None = None) -> str:
    """Warum eine Integration nicht startet und was man tun kann, aus der Meldung von Home Assistant.
    networks: Netze des Hubs („192.168.68.67/24“), names: Entitäts-ID oder interne ID → Name."""
    dom, reason = e.get("domain") or "", str(e.get("reason") or "")
    ph = e.get("error_reason_translation_placeholders") or {}
    low = reason.lower()
    if dom == "dwd_weather_warnings" and "position" in f"{low} {e.get('error_reason_translation_key')}":
        who = (names or {}).get(ph.get("entity_id"))
        return (f"{f'„{who}“' if who else 'Das eingetragene Handy'} meldet keinen Standort. Erlaube ihn dort in der Home-Assistant-App auf „Immer“. "
                "Gibt es das Handy nicht mehr, entferne die Integration und lege sie für das neue Handy wieder an.")
    if re.search(r"auth|credential|password|unauthori[sz]ed|forbidden|\b40[13]\b|login", low):
        return "Die Anmeldung wird abgelehnt. Öffne die Integration und gib die Zugangsdaten neu ein."
    ip = re.search(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])", reason)
    if ip:
        try:
            addr = ipaddress.ip_address(ip.group())
            nets = [ipaddress.ip_interface(n) for n in networks or []]
        except ValueError:
            addr, nets = None, []
        if addr and addr.is_private:
            text = f"Unter {addr} antwortet kein Gerät."
            if nets and not any(addr in n.network for n in nets):
                return (text[:-1] + f", und der Hub ist in einem anderen Netz ({nets[0].ip}). Trage die neue Adresse in der Integration ein. "
                        "Gibt es das Gerät nicht mehr, entferne sie.")
            return text + " Ist es eingeschaltet? Hat es eine neue Adresse, trage sie in der Integration ein."
    host = re.search(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", low)
    if re.search(r"connect|time(d)? ?out|unreachable|resolve|dns|network|getaddrinfo|web ?site failed", low):
        if host and not re.search(r"\.(local|lan|box|home|fritz)$|\.(py|xml|json)$", host.group()):
            return f"{host.group()} ist gerade nicht erreichbar. Meist liegt das am Anbieter oder an der Internetverbindung und gibt sich von selbst."
        if dom in INTERNET:
            return "Der Dienst im Internet antwortet gerade nicht. Das gibt sich meist von selbst. Bleibt es so, prüfe die Internetverbindung des Hubs."
        return "Das Gerät antwortet nicht. Ist es eingeschaltet und im Netz? Hat es eine neue Adresse, trage sie in der Integration ein."
    if reason:
        reason = re.sub(r"\b[0-9a-f]{32}\b", "dein Gerät", reason)          # interne IDs sagen niemandem etwas
        return f"Home Assistant meldet: {reason[:160].rstrip(' .:')}."
    return "Home Assistant nennt keinen Grund. Mehr dazu steht im Protokoll von Home Assistant."


# Häufige Meldungen von Home Assistant in Klartext (sonst steht nur eine interne Kennung da)
ISSUE_TEXT = {
    "automatic_backup_failed_upload_agents": "Automatische Sicherung kam nicht an allen Speicherorten an",
    "automatic_backup_failed_create": "Automatische Sicherung konnte nicht erstellt werden",
    "automatic_backup_failed_addons": "Automatische Sicherung: einige Apps fehlen darin",
    "automatic_backup_failed_folders": "Automatische Sicherung: einige Ordner fehlen darin",
    "issue_system_free_space": "Wenig freier Speicherplatz auf dem Hub",
    "integration_not_found": "Eine Integration fehlt (wurde entfernt oder umbenannt)",
    "deprecated_yaml": "Veraltete Einstellung in der Konfiguration",
    "restart_required": "Neue Fassung aus dem Marketplace: gilt erst nach einem Neustart von Home Assistant",
}


# Hier nennt Home Assistant selbst, worum es geht („Integration hacs nicht gefunden“) – unser Text nur als Rückfall
ISSUE_OWN_TITLE = {"integration_not_found", "deprecated_yaml"}


def issue_text(i: dict) -> str:
    key = i.get("translation_key") or i.get("issue_id") or ""
    where = str((i.get("translation_placeholders") or {}).get("failed_agents") or "")[:80]
    if key == "automatic_backup_failed_upload_agents" and where:
        return f"Automatische Sicherung kam nicht an: {where}"
    own = ISSUE_TEXT.get(key) or ISSUE_TEXT.get(i.get("issue_id") or "")
    if own and not (key in ISSUE_OWN_TITLE and i.get("title")):
        return own
    return i.get("title") or (f"Meldung von {i.get('domain')}: {key.replace('_', ' ')}" if key else "Meldung")


_TITLES: dict = {}          # Übersetzungen von Home Assistant, je Integration einmal gelesen


async def issue_titles(ha, issues: list) -> list[dict]:
    """Ergänzt jede Meldung um den deutschen Titel, den Home Assistant selbst anzeigt. Ohne ihn stand bei allem, was
    wir nicht kennen, die interne Kennung da („deprecated_method“)."""
    new = sorted({i.get("domain") for i in issues or [] if i.get("domain")} - set(_TITLES))
    if new:
        try:
            res = (await ha("frontend/get_translations", language="de", category="issues", integration=new) or {}).get("resources") or {}
            for d in new:
                pre = f"component.{d}.issues."
                _TITLES[d] = {k[len(pre):-6]: v for k, v in res.items() if k.startswith(pre) and k.endswith(".title")}
        except Exception:
            pass            # ohne Übersetzungen geht es mit den eigenen Texten weiter, nächstes Mal neuer Versuch
    out = []
    for i in issues or []:
        t = (_TITLES.get(i.get("domain")) or {}).get(i.get("translation_key") or i.get("issue_id") or "")
        for k, v in (i.get("translation_placeholders") or {}).items():
            t = t and t.replace("{" + k + "}", str(v))
        out.append({**i, "title": t[:160]} if t and "{" not in t else i)
    return out


def issue_key(i: dict) -> str:
    """Schlüssel zum Ausblenden. Der Supervisor vergibt bei jeder Prüfung neue Kennungen, dort zählt die Art der Meldung.
    Wird der Speicher wirklich knapp (unter 1 GB), gilt das als neue Meldung und erscheint trotz Ausblenden wieder."""
    kind = i.get("translation_key") if i.get("domain") == "hassio" else None
    free = _num((i.get("translation_placeholders") or {}).get("free_space"))
    return f"issue:{i.get('domain')}/{kind or i.get('issue_id')}" + (":voll" if free is not None and free < 1 else "")


def issue_ref(i: dict) -> dict:
    free = _num((i.get("translation_placeholders") or {}).get("free_space")) if i.get("translation_key") == "issue_system_free_space" else None
    return {"key": issue_key(i), "name": issue_text(i), "url": "/config/repairs",
            # eine neue Sicherung, die klappt, räumt die Meldung in Home Assistant von selbst weg
            **({"backup": True} if i.get("domain") == "backup" and str(i.get("issue_id")).startswith("automatic_backup_failed") else {}),
            **({"space": free} if free is not None else {}), **({"restart": True} if i.get("translation_key") == "restart_required" else {})}


def fresh_space(issues: list, free: float | None) -> list[dict]:
    """„Wenig Speicher“ mit dem Stand von jetzt. Home Assistant prüft nur ab und zu nach und merkt sich die alte Zahl:
    Wer aufgeräumt hat, sah die Meldung sonst noch stundenlang (22.12.2026: „Noch 2,1 GB frei“ bei 6,8 GB)."""
    if free is None:
        return issues or []
    out = []
    for i in issues or []:
        if i.get("translation_key") == "issue_system_free_space":
            if free > MIN_FREE_GB:
                continue
            i = {**i, "translation_placeholders": {**(i.get("translation_placeholders") or {}), "free_space": str(free)}}
        out.append(i)
    return out


def open_issues(issues: list) -> list[dict]:
    """Meldungen von Home Assistant, die noch offen sind (nicht ignoriert, nicht weggeklickt)."""
    return [i for i in issues or [] if not i.get("ignored") and not i.get("dismissed_version")]


def device_refs(kind: str, found: list[tuple[str, str, str | None]], hidden: set, hidden_out: list) -> list[dict]:
    """[(Schlüssel, Name, Geräte-ID)] → Zeilen für die Oberfläche; was der Nutzer ausgeblendet hat, landet in hidden_out."""
    out = []
    for key, name, did in found:
        row = {"key": f"{kind}:{key}", "name": name, "url": f"/config/devices/device/{did}" if did else None}
        if row["key"] in hidden:
            hidden_out.append({**row, "kind": kind})
        else:
            out.append(row)
    return out


def analyse(states: list, registry: list, devices: list, entries: list, issues: list, now: float | None = None,
            machine: str | None = None, hidden: list | set | None = None, networks: list | None = None,
            known: dict | None = None) -> dict:
    """Befunde aus dem, was Home Assistant meldet. Reine Funktion, damit sie testbar ist.
    hidden: Schlüssel („offline:<Gerät>“), die der Nutzer unter Reparaturen ausgeblendet hat.
    known: „broken“ der letzten Prüfung. Home Assistant versucht es bei gescheiterten Integrationen alle paar Minuten
    neu und wartet dabei oft eine Minute auf das Gerät. So lange bleibt der Punkt stehen, statt kurz als behoben zu gelten."""
    now, known = now or time.time(), known or {}

    def is_broken(e: dict) -> bool:
        return e.get("state") in BROKEN or (e.get("state") in BETWEEN and e.get("entry_id") in known)
    hidden, hidden_out = set(hidden or ()), []
    reg = {e.get("entity_id"): e for e in registry or []}
    dev_name = {d.get("id"): d.get("name_by_user") or d.get("name") or "" for d in devices or []}
    findings: list[dict] = []

    # Geräte, die seit Stunden nicht erreichbar sind (je Gerät einmal). Nicht doppelt zählen, was unten schon als
    # „Integration startet nicht“ steht (z. B. „Gemeinde Schechen“ der DWD-Warnungen), keine Dienste ohne Gerät
    # und keine Handys (die Begleit-App meldet sich nur, wenn das Handy es zulässt)
    broken_ids = {e.get("entry_id") for e in entries or [] if is_broken(e)}
    service_devs = {d.get("id") for d in devices or [] if d.get("entry_type") == "service"}
    offline: dict[str, str] = {}
    for s in states or []:
        eid = s.get("entity_id", "")
        if s.get("state") != "unavailable" or eid.split(".")[0] in SKIP_DOMAINS:
            continue
        r = reg.get(eid) or {}
        if r.get("disabled_by") or r.get("hidden_by") or r.get("entity_category") or r.get("platform") in ("demo", "mobile_app"):
            continue
        if r.get("config_entry_id") in broken_ids or (r.get("device_id") and r.get("device_id") in service_devs):
            continue
        if _age_h(s.get("last_changed"), now) < OFFLINE_HOURS:
            continue
        key = r.get("device_id") or eid
        offline.setdefault(key, dev_name.get(r.get("device_id")) or (s.get("attributes") or {}).get("friendly_name") or eid)
    dev_ids = {d.get("id") for d in devices or []}
    rows, seen = [], set()
    for key, name in sorted(offline.items(), key=lambda x: x[1].lower()):
        if name not in seen:             # zwei Einträge mit gleichem Namen (z. B. Mehrfachsteckdose) nur einmal nennen
            seen.add(name)
            rows.append((key, name, key if key in dev_ids else None))
    refs = device_refs("offline", rows, hidden, hidden_out)
    if refs:
        findings.append({"kind": "offline", "title": f"{len(refs)} {'Gerät ist' if len(refs) == 1 else 'Geräte sind'} nicht erreichbar",
                         "items": [r["name"] for r in refs[:12]], "refs": refs[:12], "more": max(0, len(refs) - 12),
                         "hint": "Seit mehr als 6 Stunden ohne Verbindung. Meist hilft Batterie prüfen oder Stecker kurz ziehen."})

    # Schwache Batterien – nur tauschbare Gerätebatterien (Sensoren, Taster, Thermostate). Heimspeicher,
    # Wechselrichter, Handys und Autos zählen nicht: deren Ladestand ist kein Grund zum Tauschen.
    dev_classes: dict[str, set] = {}
    for s in states or []:
        did = (reg.get(s.get("entity_id")) or {}).get("device_id")
        if did:
            dev_classes.setdefault(did, set()).add((s.get("attributes") or {}).get("device_class"))
    low: dict[str, tuple[str, int | None]] = {}
    for s in states or []:
        a, eid = s.get("attributes") or {}, s.get("entity_id", "")
        r = reg.get(eid) or {}
        if a.get("device_class") != "battery" or r.get("disabled_by") or r.get("platform") in NOT_DEVICE_BATTERY_PLATFORMS:
            continue
        did = r.get("device_id")
        dname = dev_name.get(did) or ""
        text = f"{a.get('friendly_name', '')} {eid} {dname}"
        if re.search(NOT_DEVICE_BATTERY, text, re.I) or (did and dev_classes.get(did, set()) & {"power", "energy"}):
            continue
        name = (dname or a.get("friendly_name") or eid)
        for cut in (" Batterie", " Battery", " battery"):
            name = name.replace(cut, "")
        val: int | None = None
        if eid.startswith("sensor."):
            v = _num(s.get("state"))
            if v is None or v >= BATTERY_LOW:
                continue
            val = round(v)
        elif not (eid.startswith("binary_sensor.") and s.get("state") == "on"):
            continue
        key = did or eid
        if key not in low or (val is not None and (low[key][1] is None or val < low[key][1])):
            low[key] = (name, val)
    lows = sorted(low.items(), key=lambda x: x[1][1] if x[1][1] is not None else -1)
    refs = device_refs("battery", [(k, f"{n} · {v} %" if v is not None else n, k if k in dev_ids else None) for k, (n, v) in lows],
                       hidden, hidden_out)
    if refs:
        findings.append({"kind": "battery", "title": f"{len(refs)} {'Batterie ist' if len(refs) == 1 else 'Batterien sind'} fast leer",
                         "items": [r["name"] for r in refs[:12]], "refs": refs[:12], "more": max(0, len(refs) - 12),
                         "hint": "Bald tauschen, sonst fallen die Geräte aus."})

    # Integrationen mit Startfehler
    broken = []
    names = {}
    for x in states or []:
        r = reg.get(x.get("entity_id")) or {}
        names[x.get("entity_id")] = names[r.get("id")] = (x.get("attributes") or {}).get("friendly_name")
    seen_broken: dict[str, str] = {}
    for e in entries or []:
        if not is_broken(e) or e.get("disabled_by"):
            continue
        info = entry_info(e, machine)
        info.update(key=f"integration:{info['id']}", url=f"/config/integrations/integration/{info['domain']}",
                    why=info["stale"] or (known.get(info["id"]) if e.get("state") in BETWEEN else "") or entry_why(e, networks, names))
        if e.get("state") in BETWEEN:
            info["busy"] = True             # startet gerade noch
        seen_broken[info["id"]] = info["why"]
        if info["key"] in hidden:
            hidden_out.append({"key": info["key"], "name": info["label"], "url": info["url"], "kind": "integration"})
        else:
            broken.append((e, info))
    if broken:
        findings.append({"kind": "integration", "title": f"{len(broken)} {'Integration startet' if len(broken) == 1 else 'Integrationen starten'} nicht",
                         "items": [i["label"] for _, i in broken], "entries": [i for _, i in broken], "more": 0, "hint": ""})

    refs = []
    for i in open_issues(issues):
        x = issue_ref(i)
        if x["key"] in hidden:
            hidden_out.append({"key": x["key"], "name": x["name"], "url": x["url"], "kind": "repairs"})
        elif x["key"] not in [y["key"] for y in refs]:
            refs.append(x)
    if refs:
        findings.append({"kind": "repairs", "title": f"{len(refs)} {'Meldung' if len(refs) == 1 else 'Meldungen'} in Home Assistant",
                         "items": [x["name"] for x in refs[:12]], "refs": refs[:12], "more": max(0, len(refs) - 12), "hint": ""})

    ups = [s for s in states or [] if s.get("entity_id", "").startswith("update.") and s.get("state") == "on"
           and (reg.get(s["entity_id"]) or {}).get("platform") != "demo"]
    if ups:
        findings.append({"kind": "updates", "title": f"{len(ups)} {'Update ist' if len(ups) == 1 else 'Updates sind'} bereit",
                         "items": [(u.get("attributes") or {}).get("title") or (u.get("attributes") or {}).get("friendly_name") or u["entity_id"] for u in ups[:6]],
                         "more": max(0, len(ups) - 6), "hint": "Unter Updates spiele ich sie mit Sicherung davor ein."})

    return {"findings": findings, "hidden": hidden_out, "broken": seen_broken, "reload": [{"id": e["entry_id"], "title": e.get("title") or e.get("domain")}
                                              for e, _ in broken if e.get("state") in RELOADABLE and e.get("entry_id")]}


def known_broken() -> dict:
    """Zuletzt nicht gestartete Integrationen: Eintrag → Ursache (übersteht auch einen Neustart der App)."""
    return load_state().get("broken") or {}


def remember(res: dict) -> dict:
    """Merkt sich, was gerade nicht startet (für „known“ der nächsten Prüfung)."""
    st = load_state()
    if (st.get("broken") or {}) != res["broken"]:
        st["broken"] = res["broken"]
        save_state(st)
    return res


def item_keys(findings: list) -> set:
    return {f"{f['kind']}:{i}" for f in findings for i in f.get("items", []) if f["kind"] not in ("updates",)}


async def hub_networks(ha) -> list[str]:
    """Netze des Hubs, z. B. ["192.168.68.67/24"]."""
    try:
        res = await ha("network") or {}
        return [f"{a['address']}/{a['network_prefix']}" for x in res.get("adapters", []) if x.get("enabled") for a in x.get("ipv4") or []]
    except Exception:
        return []


async def run(ha, core, fix: bool = True, wait: float = 20, machine: str | None = None, hidden: list | None = None,
              free: float | None = None) -> dict:
    """Eine Prüfung. ha(typ, **daten) = WebSocket-Aufruf, core(method, path) = REST (Status, Antwort)."""
    async def read():
        states = await ha("get_states") or []
        registry = await ha("config/entity_registry/list") or []
        devices = await ha("config/device_registry/list") or []
        entries = await ha("config_entries/get") or []
        try:
            issues = (await ha("repairs/list_issues") or {}).get("issues", [])
        except Exception:
            issues = []
        return states, registry, devices, entries, await issue_titles(ha, fresh_space(issues, free))

    data = await read()
    networks = await hub_networks(ha)
    res = remember(analyse(*data, machine=machine, hidden=hidden, networks=networks, known=known_broken()))
    fixed, failed = [], []
    if fix and res["reload"]:
        for e in res["reload"]:
            try:
                status, _ = await core("POST", f"/config/config_entries/entry/{e['id']}/reload")
            except Exception:           # z. B. Gerät antwortet nicht und das Neuladen hängt: nur dieser Punkt scheitert
                status = 599
            if status >= 400:
                failed.append(e["title"])
        await asyncio.sleep(wait)
        entries = await ha("config_entries/get") or []
        state = {x.get("entry_id"): x.get("state") for x in entries}
        for e in res["reload"]:
            if e["title"] in failed:
                continue
            (fixed if state.get(e["id"]) == "loaded" else failed).append(e["title"])
        res = remember(analyse(data[0], data[1], data[2], entries, data[4], machine=machine, hidden=hidden, networks=networks, known=known_broken()))
    st = load_state()
    keys = item_keys(res["findings"])
    # bis 1.2.3 standen Meldungen als interne Kennung in der Liste: auf Klartext umschreiben, sonst gälten sie
    # nach dem Update einmal als „neu entdeckt“
    known = {("repairs:" + ISSUE_TEXT.get(k[8:], k[8:])) if k.startswith("repairs:") else k for k in st.get("known") or []}
    new = sorted(k.split(":", 1)[1] for k in keys - known) if "known" in st else []
    st["known"] = sorted(keys)
    out = {"ts": time.time(), "findings": res["findings"], "fixed": fixed, "failed": failed, "new": new,
           "count": len(keys)}
    st["last"] = out
    st.pop("error", None)
    save_state(st)
    return out


def due(st: dict, now: datetime | None = None) -> bool:
    """Heute schon geprüft? Läuft einmal pro Nacht ab RUN_AT (Ortszeit des Add-ons)."""
    now = now or datetime.now()
    if st.get("enabled") is False or (now.hour, now.minute) < RUN_AT:
        return False
    last = (st.get("last") or {}).get("ts")
    if last and datetime.fromtimestamp(last).date() >= now.date():
        return False
    # Schlug die Prüfung fehl, höchstens MAX_TRIES Versuche je Nacht – sonst lief sie alle 10 Minuten wieder an
    # (und lud jedes Mal dieselben Integrationen neu), und die Karte blieb für immer auf „ab heute Nacht“.
    err = st.get("error") or {}
    return not (err.get("day") == now.date().isoformat() and err.get("tries", 0) >= MAX_TRIES)


MAX_TRIES = 3


def note_error(st: dict, e: BaseException, now: datetime | None = None) -> dict:
    """Merkt sich eine fehlgeschlagene Prüfung (für due() und die Karte)."""
    now = now or datetime.now()
    day = now.date().isoformat()
    old = st.get("error") or {}
    st["error"] = {"day": day, "tries": (old.get("tries", 0) if old.get("day") == day else 0) + 1,
                   "ts": time.time(), "msg": f"{type(e).__name__}: {e}"[:200]}
    return st


# ---------------------------------------------------------------- Mitteilungen aufs Handy
# Alle 10 Minuten, nur lesen. Eine Mitteilung je Anlass höchstens alle 12 Stunden.
COOLDOWN_H = 12
COLD = r"gefrier|tiefk[uü]hl|freezer|k[uü]hlschrank|fridge|k[uü]hltruhe"
SOLAR = r"\bpv\b|solar|photovoltaik|erzeugung|production|_sum_productionactivepower|wechselrichter|inverter"
ALARM_CLASSES = {"moisture": "Wasser erkannt", "smoke": "Rauch erkannt", "gas": "Gas erkannt", "carbon_monoxide": "Kohlenmonoxid erkannt"}


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def alerts(states: list, registry: list, mem: dict, now: float | None = None, hour: int | None = None,
           extra: bool = False) -> list[dict]:
    """Anlässe für eine Mitteilung. mem merkt sich, seit wann ein Zustand anhält ({key: seit}) und wird
    hier aktualisiert. Gibt [{key, title, message}] zurück – noch ohne Abkühlzeit (macht due_alerts)."""
    import re
    now = now or time.time()
    hour = datetime.fromtimestamp(now).hour if hour is None else hour
    reg = {e.get("entity_id"): e for e in registry or []}
    by_id = {s.get("entity_id"): s for s in states or []}
    seen, out = set(), []

    def held(key: str, cond: bool, minutes: float) -> bool:
        if not cond:
            mem.pop(key, None)
            return False
        seen.add(key)
        mem.setdefault(key, now)
        return now - mem[key] >= minutes * 60

    for s in states or []:
        eid, a = s.get("entity_id", ""), s.get("attributes") or {}
        r = reg.get(eid) or {}
        if r.get("disabled_by") or r.get("platform") == "demo":
            continue
        name = a.get("friendly_name") or eid
        dc = a.get("device_class")
        # Wasser, Rauch, Gas: sofort
        if eid.startswith("binary_sensor.") and dc in ALARM_CLASSES and s.get("state") == "on":
            out.append({"key": f"alarm:{eid}", "title": ALARM_CLASSES[dc], "message": f"{name} meldet Alarm."})
        if not extra:
            continue      # ohne Zusatz-Mitteilungen nur echte Alarme der Melder (keine Schätzungen)
        # Gefrier-/Kühlschrank: offline oder zu warm
        if re.search(COLD, f"{name} {eid}", re.I) and eid.split(".")[0] in ("sensor", "binary_sensor"):
            if held(f"cold_off:{eid}", s.get("state") == "unavailable", 30):
                out.append({"key": f"cold_off:{eid}", "title": "Kühlgerät ohne Verbindung", "message": f"{name} meldet sich seit 30 Minuten nicht."})
            t = _num(s.get("state")) if dc == "temperature" else None
            limit = -12 if re.search(r"gefrier|tiefk|freezer|truhe", f"{name} {eid}", re.I) else 10
            if held(f"cold_warm:{eid}", t is not None and t > limit, 30):
                out.append({"key": f"cold_warm:{eid}", "title": "Kühlgerät zu warm", "message": f"{name}: {t:g} °C seit 30 Minuten."})
        # Heizung erreicht ihr Soll nicht (nur tagsüber, damit die Nachtabsenkung nicht stört)
        if eid.startswith("climate.") and s.get("state") == "heat":
            cur, soll = _num(a.get("current_temperature")), _num(a.get("temperature"))
            if held(f"heat:{eid}", 6 <= hour < 23 and cur is not None and soll is not None and soll - cur > 2, 180):
                out.append({"key": f"heat:{eid}", "title": "Heizung wird nicht warm", "message": f"{name}: {cur:g} °C statt {soll:g} °C seit 3 Stunden."})
    # PV liefert bei Sonne nichts (Sonne mind. 20° hoch, 90 Minuten lang ≤ 5 W)
    sun = by_id.get("sun.sun") or {}
    sunny = (_num((sun.get("attributes") or {}).get("elevation")) or 0) >= 20
    for s in states if extra else []:
        eid, a = s.get("entity_id", ""), s.get("attributes") or {}
        if not eid.startswith("sensor.") or a.get("device_class") != "power" or (reg.get(eid) or {}).get("disabled_by"):
            continue
        if not re.search(SOLAR, f"{a.get('friendly_name', '')} {eid}", re.I) or re.search(r"verbrauch|consumption|netz|grid|batter", f"{a.get('friendly_name', '')} {eid}", re.I):
            continue
        w = _num(s.get("state"))
        if w is not None and str(a.get("unit_of_measurement", "")).lower() == "kw":
            w *= 1000
        if held(f"pv:{eid}", sunny and w is not None and w <= 5, 90):
            out.append({"key": f"pv:{eid}", "title": "PV liefert keinen Strom", "message": f"{a.get('friendly_name') or eid}: seit 90 Minuten fast 0 W, obwohl die Sonne scheint."})
    for k in [k for k in mem if k not in seen]:
        mem.pop(k, None)
    return out


def due_alerts(found: list[dict], sent: dict, now: float | None = None) -> list[dict]:
    """Nur, was in den letzten 12 Stunden noch nicht gemeldet wurde. sent = {key: zeit} wird aktualisiert."""
    now = now or time.time()
    out = [a for a in found if now - sent.get(a["key"], 0) >= COOLDOWN_H * 3600]
    for a in out:
        sent[a["key"]] = now
    for k in [k for k, t in sent.items() if now - t > 7 * 86400]:
        sent.pop(k)
    return out


async def push_targets(ha) -> list[str]:
    svc = await ha("get_services") or {}
    return sorted(k for k in (svc.get("notify") or {}) if k.startswith("mobile_app_"))


async def check_alerts(ha) -> list[dict]:
    """Ein Durchlauf: Anlässe finden, fällige Mitteilungen an alle Handys mit der Home-Assistant-App schicken.
    Ruft nur den Dienst notify.mobile_app_* auf – keine Geräte, Skripte oder Automationen."""
    st = load_state()
    if st.get("push") is False:
        return []
    states = await ha("get_states") or []
    registry = await ha("config/entity_registry/list") or []
    mem, sent = st.setdefault("held", {}), st.setdefault("sent", {})
    send = due_alerts(alerts(states, registry, mem, extra=bool(st.get("push_extra"))), sent)
    targets = await push_targets(ha) if send else []
    for a in send:
        for t in targets:
            await ha("call_service", domain="notify", service=t,
                     service_data={"title": a["title"], "message": a["message"], "data": {"tag": a["key"], "group": "haglo-waechter"}})
    if send:
        st["pushed"] = ([{"ts": time.time(), "title": a["title"], "message": a["message"], "to": len(targets)} for a in send]
                        + st.get("pushed", []))[:10]
    save_state(st)
    return send


# ---------------------------------------------------------------- Sichere Updates
def loaded_entries(entries: list) -> dict:
    return {e["entry_id"]: e.get("title") or e.get("domain") for e in entries or [] if e.get("state") == "loaded" and e.get("entry_id")}


def newly_broken(before: dict, entries: list) -> dict:
    """Integrationen, die vor dem Update liefen und jetzt nicht (gelöschte zählen nicht)."""
    now = {e.get("entry_id"): e.get("state") for e in entries or []}
    return {k: t for k, t in before.items() if k in now and now[k] != "loaded"}


def update_kind(entity_id: str, registry: list) -> tuple[str, str | None]:
    """('app', slug) | ('core', None) | ('marketplace', None) | ('other', None)"""
    r = next((e for e in registry or [] if e.get("entity_id") == entity_id), {})
    uid, plat = str(r.get("unique_id") or ""), r.get("platform")
    if plat == "hassio":
        if uid.startswith("home_assistant_"):
            return "core", None
        if uid.endswith("_version"):
            return "app", uid[: -len("_version")]
    if plat in ("marketplace", "hacs"):
        return "marketplace", None
    return "other", None


def pre_update_backup(backups: list, slug: str, since: float) -> dict | None:
    """Die Sicherung, die Home Assistant direkt vor dem Update der App angelegt hat."""
    def ts(b):
        try:
            return datetime.fromisoformat(str(b.get("date")).replace("Z", "+00:00")).timestamp()
        except Exception:
            return 0
    hits = [b for b in backups or [] if ts(b) >= since - 120 and not b.get("homeassistant_included")
            and any((a.get("slug") if isinstance(a, dict) else a) == slug for a in b.get("addons") or [])]
    return max(hits, key=ts) if hits else None
