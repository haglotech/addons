"""1.2.5: Bedienung ohne Umweg über Home Assistant – Reparaturen ausblenden, Neustart mit Prüfung, Automationen
schalten, Backup-Einstellungen nicht überschreiben, Updates verständlich auflisten."""
import asyncio
import json
import re
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import server  # noqa: E402
import voice  # noqa: E402

INDEX = (APP / "static" / "index.html").read_text()


class Req:
    def __init__(self, body):
        self.app, self.headers, self.body = {"session": None}, {}, body

    async def json(self):
        return self.body


def call(handler, body):
    r = asyncio.run(handler(Req(body)))
    return r.status, json.loads(r.text)


@pytest.fixture
def prefs(monkeypatch):
    store = {}
    monkeypatch.setattr(server, "load_prefs", lambda: dict(store))
    monkeypatch.setattr(server, "write_prefs", lambda p: (store.clear(), store.update(p)))
    return store


@pytest.fixture
def core(monkeypatch):
    """Merkt sich alle Aufrufe an Home Assistant; Antworten je Pfad einstellbar."""
    calls, answers = [], {}

    async def fake(session, method, path, body=None, timeout=30):
        calls.append((method, path, body))
        a = answers.get(path, (200, {}))
        if isinstance(a, Exception):
            raise a
        return a
    monkeypatch.setattr(server, "core", fake)
    server.JOB.clear()
    return calls, answers


# ------------------------------------------------------------ Reparaturen ausblenden
def test_ausblenden_und_wieder_anzeigen(prefs):
    assert call(server.problems_hide, {"key": "offline:abc", "hide": True})[0] == 200
    call(server.problems_hide, {"key": "offline:abc", "hide": True})
    call(server.problems_hide, {"key": "battery:sensor.x_batterie"})
    assert prefs["problems_hidden"] == ["offline:abc", "battery:sensor.x_batterie"]
    call(server.problems_hide, {"key": "offline:abc", "hide": False})
    assert prefs["problems_hidden"] == ["battery:sensor.x_batterie"]


@pytest.mark.parametrize("key", ["integration:01JQJZQHQZVQA4MHSW8MDX5HGF", "issue:hassio/issue_system_free_space", "issue:backup/automatic backup: x"])
def test_integrationen_und_meldungen_ausblendbar(prefs, key):
    assert call(server.problems_hide, {"key": key})[0] == 200 and prefs["problems_hidden"] == [key]


@pytest.mark.parametrize("key", ["", "reload:1", "offline:", "offline:<script>", "issue:a\nb", None])
def test_nur_bekannte_punkte_ausblendbar(prefs, key):
    assert call(server.problems_hide, {"key": key})[0] == 400 and not prefs


# ------------------------------------------------------------ Home Assistant neu starten
RESTART, CHECK = "/services/homeassistant/restart", "/config/core/check_config"


def test_neustart_nur_mit_bestaetigung(core):
    assert call(server.ha_restart, {})[0] == 400 and not core[0]


def test_neustart_nie_waehrend_updates(core):
    server.JOB["running"] = True
    try:
        assert call(server.ha_restart, {"confirm": "neustart"})[0] == 409 and not core[0]
    finally:
        server.JOB.clear()


@pytest.mark.parametrize("answer,status", [((200, {"result": "invalid", "errors": "Integration kaputt"}), 409),
                                           ((500, {}), 503), ((200, "?"), 503), (asyncio.TimeoutError(), 503)])
def test_neustart_nur_mit_gueltiger_konfiguration(core, answer, status):
    core[1][CHECK] = answer
    st, body = call(server.ha_restart, {"confirm": "neustart"})
    assert st == status and body["error"].startswith("Nicht neu gestartet")
    assert not [c for c in core[0] if c[1] == RESTART]


@pytest.mark.parametrize("answer", [(200, []), (502, {}), asyncio.TimeoutError()])
def test_neustart_abgebrochene_verbindung_ist_normal(core, answer):
    core[1].update({CHECK: (200, {"result": "valid"}), RESTART: answer})
    assert call(server.ha_restart, {"confirm": "neustart"}) == (200, {"ok": True, "restarting": True})


def test_nach_dem_neustart_wird_die_cloud_gleich_eingerichtet(monkeypatch):
    seen = []

    class Cloud:
        async def backup_setup(self):
            return "bereit"

        def log_backup(self, x):
            seen.append(x)

    states = iter([True, True, False, True])       # läuft noch, läuft noch, fährt herunter, wieder da

    async def ready(session, limit=1800):
        return next(states)

    async def sleep(s):
        pass
    monkeypatch.setattr(server, "ha_ready", ready)
    monkeypatch.setattr(server.asyncio, "sleep", sleep)
    asyncio.run(server.after_restart({"session": None, "cloud": Cloud()}))
    assert seen == ["bereit"] and next(states, "leer") == "leer"


@pytest.mark.parametrize("service,data,want", [
    ("set_temperature", {"temperature": 22}, "auf 22 °C gestellt"), ("set_temperature", {"temperature": 21.5}, "auf 21,5 °C gestellt"),
    ("set_temperature", {"target_temp_low": 19, "target_temp_high": 23}, "auf 19 bis 23 °C gestellt"), ("turn_on", {}, "eingeschaltet"),
    ("turn_on", {"brightness_pct": 40}, "eingeschaltet, Helligkeit 40 %"), ("turn_on", {"brightness": 255, "rgb_color": [1, 2, 3]}, "eingeschaltet, Helligkeit 100 %, Farbe geändert"),
    ("set_cover_position", {"position": 30}, "auf 30 % gefahren"), ("volume_set", {"volume_level": 0.35}, "Lautstärke 35 %"),
    ("set_hvac_mode", {"hvac_mode": "heat"}, "Modus: Heizen"), ("select_option", {"option": "Nacht"}, "auf Nacht gestellt"),
    ("set_value", {"value": 0}, "auf 0 gestellt"), ("irgendwas_neues", {"x": 1}, "ausgeführt"), ("set_temperature", {}, "Temperatur gestellt")])
def test_schaltvorgaenge_auf_deutsch(service, data, want):
    """Im Verlauf stand „set temperature (temperature: 22)“."""
    assert server.action_words(service, data)[1] == want


class AltesHA:
    """Home Assistant vor den gemeinsamen Startseiten-Einstellungen."""

    async def call(self, typ, **kw):
        raise server.HAError("unknown_command", "Unknown command.")


def test_aeltere_home_assistant_ohne_gemeinsame_startseite(prefs):
    assert asyncio.run(server.is_start_page(AltesHA(), "mein-zuhause")) is False
    assert asyncio.run(server.show_start_page(None, AltesHA(), "mein-zuhause")) is False
    assert "start_before" not in prefs

    class Kaputt:
        async def call(self, typ, **kw):
            raise server.HAError("unknown_error", "x")
    with pytest.raises(server.HAError):
        asyncio.run(server.is_start_page(Kaputt(), "x"))


# ------------------------------------------------------------ Automationen schalten
@pytest.fixture
def autos(monkeypatch):
    monkeypatch.setattr(server, "load_automations", lambda: {"a1": {"art": "automation"}, "alt": {}, "s1": {"art": "script"}})

    async def states(session):
        return [{"entity_id": "automation.flur", "state": "on", "attributes": {"id": "a1"}},
                {"entity_id": "automation.fremd", "state": "on", "attributes": {"id": "f1"}}]
    monkeypatch.setattr(server, "all_states", states)


def test_automation_aus_laesst_laufenden_ablauf_zu_ende(core, autos):
    assert call(server.switch_automation, {"id": "a1", "on": False}) == (200, {"ok": True, "on": False})
    assert core[0] == [("POST", "/services/automation/turn_off", {"entity_id": "automation.flur", "stop_actions": False})]


def test_automation_an(core, autos):
    call(server.switch_automation, {"id": "a1", "on": True})
    assert core[0] == [("POST", "/services/automation/turn_on", {"entity_id": "automation.flur"})]


@pytest.mark.parametrize("body", [{"id": "f1", "on": False}, {"id": "s1", "on": False}, {"id": "alt", "on": False},
                                  {"id": "a1"}, {"id": "a1", "on": "off"}, {"on": True}])
def test_nur_eigene_automationen_und_nur_an_oder_aus(core, autos, body):
    assert call(server.switch_automation, body)[0] == 404 and not core[0]


# ------------------------------------------------------------ Backup-Einstellungen
@pytest.fixture
def backup(monkeypatch):
    sent = []

    class HA:
        def __init__(self, session):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            pass

        async def call(self, t, **kw):
            sent.append((t, kw))
    monkeypatch.setattr(server, "HAClient", HA)
    return sent


def test_eigene_tage_bleiben_erhalten(backup):
    """In Home Assistant „Mo und Do, 21 Tage lang“ gewählt: Speichern hier darf das nicht auf täglich umstellen."""
    assert call(server.backup_settings, {"recurrence": "keep", "time": "04:45", "copies": None, "keep_days": 21})[0] == 200
    assert backup == [("backup/config/update", {"schedule": {"time": "04:45:00"}, "retention": {"copies": None, "days": 21}})]


def test_backup_taeglich_wie_bisher(backup):
    call(server.backup_settings, {"recurrence": "daily", "time": None, "copies": 3})
    assert backup[0][1] == {"schedule": {"time": None, "recurrence": "daily", "days": []}, "retention": {"copies": 3, "days": None}}


@pytest.mark.parametrize("body", [{"recurrence": "monthly"}, {"recurrence": "keep", "keep_days": 0},
                                  {"recurrence": "keep", "keep_days": "21"}, {"recurrence": "daily", "time": "25:00"}])
def test_backup_ungueltig(backup, body):
    assert call(server.backup_settings, body)[0] == 400 and not backup


# ------------------------------------------------------------ Ganze Sicherungen und die kleinen vor App-Updates
def bak(name, date, ha=True, addons=("a", "b"), auto=False, meta=None, protected=True):
    return {"backup_id": name, "name": name, "date": date, "homeassistant_included": ha, "database_included": ha,
            "with_automatic_settings": auto, "extra_metadata": meta or {}, "addons": [{"slug": x, "name": x.upper()} for x in addons],
            "agents": {"hassio.local": {"size": 10, "protected": protected}}}


def test_sicherung_vor_app_update_ist_keine_ganze():
    """Aktualisiert der Supervisor eine App von selbst, heißt die Sicherung „addon_<slug>_<version>“. Sie zählte als
    ganze Sicherung: Die Übersicht zeigte „Heute gesichert“, obwohl nur die App gesichert war."""
    r = server.backup_row(bak("addon_734d5aed_haglo-assist_1.2.3", "2026-12-22", ha=False, addons=("haglo",)))
    assert r["part"] and r["app"] == "HAGLO"
    r = server.backup_row(bak("Cloudflared 7.0.23", "2026-12-21", ha=False, addons=("cf",), meta={"supervisor.addon_update": "x_cf"}))
    assert r["part"] and r["app"] == "CF"
    r = server.backup_row(bak("Home Assistant Core 2026.12.1", "2026-12-20", addons=()))
    assert not r["part"] and r["app"] == "Home Assistant"
    for name, auto in (("Haglo 10.12.2026 02:52", False), ("Automatic backup 2026.12.2", True), ("Vor Umbau 2", False)):
        r = server.backup_row(bak(name, "2026-12-10", auto=auto))
        assert not r["part"] and r["app"] is None


def test_viele_app_sicherungen_verdraengen_die_ganze_nicht():
    rows = server.backup_rows([bak(f"App 1.{i}", f"2026-12-{i:02d}", ha=False) for i in range(2, 32)] + [bak("ganz", "2026-12-01")])
    assert rows[-1]["id"] == "ganz" and len(rows) == 25 and rows[0]["date"] == "2026-12-31"


def test_wiederherstellen_ganz_oder_nur_die_app():
    a = server.restore_args(bak("x", "2026-12-10"), "geheim")
    assert a == {"backup_id": "x", "agent_id": "hassio.local", "restore_homeassistant": True, "restore_database": True, "password": "geheim"}
    a = server.restore_args(bak("addon_y_1", "2026-12-10", ha=False, addons=("y",), protected=False), "geheim")
    assert a == {"backup_id": "addon_y_1", "agent_id": "hassio.local", "restore_homeassistant": False, "restore_addons": ["y"]}
    # Sicherung ohne Verlauf: „Restore database must match backup“
    assert server.restore_args(bak("x", "2026-12-10") | {"database_included": False}, None)["restore_database"] is False
    with pytest.raises(RuntimeError):
        server.restore_args(bak("x", "2026-12-10", ha=False, addons=()), None)


# ------------------------------------------------------------ Updates, Sprachsteuerung, Haglo-Server
def test_update_zeile():
    x = {"entity_id": "update.thermostat", "state": "on", "attributes": {"friendly_name": "Thermostat Firmware", "supported_features": 0,
         "in_progress": True, "update_percentage": 12.6,
         "device_class": "firmware", "release_url": "javascript:alert(1)", "installed_version": "1", "latest_version": "2"}}
    r = server.update_row(*server.update_list([x], {})[0])
    assert r["name"] == "Thermostat" and r["firmware"] and not r["auto"] and r["url"] is None and r["busy"] and r["pct"] == 12
    r = server.update_row(*server.update_list([{"entity_id": "update.core", "state": "on", "attributes": {"title": "Home Assistant Core", "supported_features": 23,
                                                                      "release_url": "https://www.home-assistant.io/latest"}}], {})[0])
    assert r["auto"] and not r["firmware"] and r["url"].startswith("https://")


def test_anzahl_sprachgeraete():
    class HA:
        async def call(self, t, **kw):
            return [{"name": voice.LABEL, "label_id": "l1"}] if t == "config/label_registry/list" else []
    reg = [{"entity_id": "light.a", "labels": ["l1"]}, {"entity_id": "light.b", "labels": []},
           {"entity_id": "sensor.c", "labels": ["l1"]}]
    assert asyncio.run(voice.selected_count(HA(), reg)) == 1


def test_haglo_server_weg_ist_nicht_unbekannter_kunde():
    """Server kurz nicht erreichbar: Oberfläche darf Bestandskunden nicht wieder „Kostenlos starten“ zeigen."""
    assert server.trial_info(None)["unknown"] is True
    keys = ("accepted", "days_left", "requests_left", "expired", "plan", "plan_name", "limit", "subscription",
            "terms_url", "privacy_url", "booking_url")
    assert not server.trial_info({k: None for k in keys}).get("unknown")


# ------------------------------------------------------------ Oberfläche
def test_keine_browser_dialoge():
    """alert/confirm/prompt sind in der Home-Assistant-App teils gesperrt: der Knopf täte dort einfach nichts."""
    assert not re.search(r"(?<![\w.])(?:window\.)?(?:alert|confirm|prompt)\(", INDEX)


def test_kopieren_geht_auch_ohne_https():
    """http://homeassistant.local ist kein sicherer Kontext, dort gibt es navigator.clipboard nicht."""
    assert INDEX.count("navigator.clipboard") <= 2 and 'execCommand("copy")' in INDEX


def test_jede_id_nur_einmal():
    html = re.sub(r"<script.*?</script>", "", INDEX, flags=re.S)
    ids = re.findall(r'\sid="([^"$]+)"', html)
    assert len(ids) == len(set(ids)), sorted({i for i in ids if ids.count(i) > 1})


# ------------------------------------------------------------ Integrationen neu laden, auch während Updates laufen
def test_neu_laden_laeuft_neben_updates(monkeypatch):
    hist = []
    server.RELOADS.clear()
    monkeypatch.setitem(server.JOB, "running", True)
    monkeypatch.setattr(server, "add_history", lambda *a, **k: hist.append((a, k)))

    async def entry(session, i):
        return {"entry_id": i, "domain": "shelly", "title": "Shelly"} if i != "weg" else None

    async def reload(session, i, patient=0):
        return i == "e1", "läuft wieder" if i == "e1" else "läuft noch nicht. Das Gerät antwortet nicht."
    monkeypatch.setattr(server, "entry_by_id", entry)
    monkeypatch.setattr(server, "reload_verified", reload)

    class Req:
        app = {"session": None}

        async def json(self):
            return {"ids": ["e1", "e2", "weg"]}

    async def go():
        r = json.loads((await server.integration_reload(Req())).text)
        await asyncio.gather(*server.RELOAD_TASKS)
        return r
    first = asyncio.run(go())["reloads"]
    assert {k: v["state"] for k, v in first.items()} == {"e1": "läuft", "e2": "läuft"}
    assert {k: v["state"] for k, v in server.RELOADS.items()} == {"e1": "ok", "e2": "fehler"}
    assert len(hist) == 2 and hist[1][1]["steps"][0]["failed"]


def test_neustart_nicht_waehrend_funk_uebertragung(core, monkeypatch):
    async def busy(session, core_only, reg):
        return [("update.z", {"device_class": "firmware", "friendly_name": "Lampe Flur Firmware"})]
    monkeypatch.setattr(server, "radio_transfers", busy)
    code, r = call(server.ha_restart, {"confirm": "neustart"})
    assert code == 409 and "Lampe Flur" in r["error"] and RESTART not in [c[1] for c in core[0]]


@pytest.mark.parametrize("code,msg,want", [
    ("home_assistant_error", "Backup manager busy: create_backup", "Gerade läuft schon eine Sicherung"),
    ("unknown_error", "There is not enough free space on the disk", "zu wenig Speicher frei"),
    ("home_assistant_error", "Addons and folders are not supported by core backup", "Home Assistant meldet: Addons"),
    ("password_incorrect", "Incorrect password", "Der Schlüssel passt nicht"),
    ("unauthorized", "Unauthorized", "erlaubt das der App nicht"),
    ("unknown_error", "", "keinen Grund genannt")])
def test_fehler_von_home_assistant_im_klartext(code, msg, want):
    text = server.err_text(server.HAError(code, msg))
    assert want in text and code + ":" not in text
