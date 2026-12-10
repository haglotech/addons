"""Wächter (ab Assist PRO): prüft Home Assistant jede Nacht von selbst.

Er liest nur: Geräte, die seit Stunden nicht erreichbar sind, schwache Batterien, Integrationen mit
Startfehler, offene Meldungen und Updates. Der einzige Eingriff ist, eine Integration mit Startfehler
einmal neu zu laden. Er schaltet nie Geräte, Skripte, Szenen oder Automationen.
"""
from __future__ import annotations

import asyncio
import json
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


def analyse(states: list, registry: list, devices: list, entries: list, issues: list, now: float | None = None) -> dict:
    """Befunde aus dem, was Home Assistant meldet. Reine Funktion, damit sie testbar ist."""
    now = now or time.time()
    reg = {e.get("entity_id"): e for e in registry or []}
    dev_name = {d.get("id"): d.get("name_by_user") or d.get("name") or "" for d in devices or []}
    findings: list[dict] = []

    # Geräte, die seit Stunden nicht erreichbar sind (je Gerät einmal)
    offline: dict[str, str] = {}
    for s in states or []:
        eid = s.get("entity_id", "")
        if s.get("state") != "unavailable" or eid.split(".")[0] in SKIP_DOMAINS:
            continue
        r = reg.get(eid) or {}
        if r.get("disabled_by") or r.get("hidden_by") or r.get("entity_category") or r.get("platform") == "demo":
            continue
        if _age_h(s.get("last_changed"), now) < OFFLINE_HOURS:
            continue
        key = r.get("device_id") or eid
        offline.setdefault(key, dev_name.get(r.get("device_id")) or (s.get("attributes") or {}).get("friendly_name") or eid)
    if offline:
        names = sorted(set(offline.values()))
        findings.append({"kind": "offline", "title": f"{len(names)} {'Gerät ist' if len(names) == 1 else 'Geräte sind'} nicht erreichbar",
                         "items": names[:12], "more": max(0, len(names) - 12),
                         "hint": "Seit mehr als 6 Stunden ohne Verbindung. Meist hilft Batterie prüfen oder Stecker kurz ziehen."})

    # Schwache Batterien
    low: list[tuple[str, int | None]] = []
    for s in states or []:
        a = s.get("attributes") or {}
        if a.get("device_class") != "battery" or (reg.get(s.get("entity_id")) or {}).get("disabled_by"):
            continue
        name = (a.get("friendly_name") or s["entity_id"]).replace(" Batterie", "").replace(" Battery", "")
        if s["entity_id"].startswith("sensor."):
            try:
                v = float(s.get("state"))
            except (TypeError, ValueError):
                continue
            if v < BATTERY_LOW:
                low.append((name, round(v)))
        elif s["entity_id"].startswith("binary_sensor.") and s.get("state") == "on":
            low.append((name, None))
    if low:
        low.sort(key=lambda x: x[1] if x[1] is not None else -1)
        findings.append({"kind": "battery", "title": f"{len(low)} {'Batterie ist' if len(low) == 1 else 'Batterien sind'} fast leer",
                         "items": [f"{n} · {v} %" if v is not None else n for n, v in low[:12]], "more": max(0, len(low) - 12),
                         "hint": "Bald tauschen, sonst fallen die Geräte aus."})

    # Integrationen mit Startfehler
    broken = [e for e in entries or [] if e.get("state") in BROKEN and not e.get("disabled_by")]
    if broken:
        findings.append({"kind": "integration", "title": f"{len(broken)} {'Integration startet' if len(broken) == 1 else 'Integrationen starten'} nicht",
                         "items": [e.get("title") or e.get("domain") for e in broken], "more": 0,
                         "hint": "Ich lade sie einmal neu. Hilft das nicht, ist meist die Verbindung zum Gerät oder Konto weg."})

    open_issues = [i for i in issues or [] if not i.get("ignored") and not i.get("dismissed_version")]
    if open_issues:
        findings.append({"kind": "repairs", "title": f"{len(open_issues)} {'Meldung' if len(open_issues) == 1 else 'Meldungen'} in Home Assistant",
                         "items": [i.get("translation_key") or i.get("issue_id") for i in open_issues[:6]], "more": max(0, len(open_issues) - 6),
                         "hint": "Unter Reparaturen kann ich sie mir ansehen."})

    ups = [s for s in states or [] if s.get("entity_id", "").startswith("update.") and s.get("state") == "on"]
    if ups:
        findings.append({"kind": "updates", "title": f"{len(ups)} {'Update ist' if len(ups) == 1 else 'Updates sind'} bereit",
                         "items": [(u.get("attributes") or {}).get("title") or (u.get("attributes") or {}).get("friendly_name") or u["entity_id"] for u in ups[:6]],
                         "more": max(0, len(ups) - 6), "hint": "Unter Updates spiele ich sie mit Sicherung davor ein."})

    return {"findings": findings, "reload": [{"id": e["entry_id"], "title": e.get("title") or e.get("domain")}
                                              for e in broken if e.get("state") in RELOADABLE and e.get("entry_id")]}


async def run(ha, core, fix: bool = True, wait: float = 20) -> dict:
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
        return states, registry, devices, entries, issues

    data = await read()
    res = analyse(*data)
    fixed, failed = [], []
    if fix and res["reload"]:
        for e in res["reload"]:
            status, _ = await core("POST", f"/config/config_entries/entry/{e['id']}/reload")
            if status >= 400:
                failed.append(e["title"])
        await asyncio.sleep(wait)
        entries = await ha("config_entries/get") or []
        state = {x.get("entry_id"): x.get("state") for x in entries}
        for e in res["reload"]:
            if e["title"] in failed:
                continue
            (fixed if state.get(e["id"]) == "loaded" else failed).append(e["title"])
        res = analyse(data[0], data[1], data[2], entries, data[4])
    out = {"ts": time.time(), "findings": res["findings"], "fixed": fixed, "failed": failed}
    st = load_state()
    st["last"] = out
    save_state(st)
    return out


def due(st: dict, now: datetime | None = None) -> bool:
    """Heute schon geprüft? Läuft einmal pro Nacht ab RUN_AT (Ortszeit des Add-ons)."""
    now = now or datetime.now()
    if st.get("enabled") is False or (now.hour, now.minute) < RUN_AT:
        return False
    last = (st.get("last") or {}).get("ts")
    return not last or datetime.fromtimestamp(last).date() < now.date()
