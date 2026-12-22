"""Wächter: Befunde aus dem Zustand von Home Assistant, nur lesen, einziger Eingriff = Integration neu laden."""

import asyncio
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import waechter  # noqa: E402

NOW = time.time()
OLD = datetime.fromtimestamp(NOW - 10 * 3600).astimezone().isoformat()
NEW = datetime.fromtimestamp(NOW - 600).astimezone().isoformat()


def st(eid, state, changed=OLD, **attrs):
    return {"entity_id": eid, "state": state, "last_changed": changed, "attributes": attrs}


def test_offline_counts_devices_once_and_skips_fresh_hidden_and_buttons():
    states = [st("sensor.flur_temp", "unavailable"), st("sensor.flur_feuchte", "unavailable"),
              st("sensor.neu", "unavailable", NEW), st("button.x", "unavailable"),
              st("sensor.versteckt", "unavailable"), st("light.kueche", "on")]
    reg = [{"entity_id": "sensor.flur_temp", "device_id": "d1"}, {"entity_id": "sensor.flur_feuchte", "device_id": "d1"},
           {"entity_id": "sensor.versteckt", "hidden_by": "user"}]
    r = waechter.analyse(states, reg, [{"id": "d1", "name": "Flur Sensor"}], [], [], NOW)
    off = [f for f in r["findings"] if f["kind"] == "offline"][0]
    assert off["items"] == ["Flur Sensor"] and off["title"].startswith("1 Gerät")


def test_low_batteries_sorted_and_threshold():
    states = [st("sensor.a_batterie", "15", device_class="battery", friendly_name="Fenster Batterie"),
              st("sensor.b", "80", device_class="battery"), st("sensor.c", "5", device_class="battery", friendly_name="Tür"),
              st("binary_sensor.d", "on", device_class="battery", friendly_name="Rauchmelder")]
    f = waechter.analyse(states, [], [], [], [], NOW)["findings"][0]
    assert f["kind"] == "battery" and f["items"] == ["Rauchmelder", "Tür · 5 %", "Fenster · 15 %"]


def test_broken_integrations_only_retry_and_error_get_reloaded():
    entries = [{"entry_id": "1", "title": "Shelly", "state": "setup_retry"},
               {"entry_id": "2", "title": "Alt", "state": "migration_error"},
               {"entry_id": "3", "title": "Aus", "state": "setup_error", "disabled_by": "user"},
               {"entry_id": "4", "title": "Gut", "state": "loaded"}]
    r = waechter.analyse([], [], [], entries, [], NOW)
    assert r["reload"] == [{"id": "1", "title": "Shelly"}]
    assert r["findings"][0]["items"] == ["Shelly", "Alt"]


def test_all_good_has_no_findings():
    assert waechter.analyse([st("light.a", "on", NEW)], [], [], [{"entry_id": "1", "state": "loaded"}], [], NOW)["findings"] == []


def test_run_never_calls_services_and_reports_fixed(tmp_path, monkeypatch):
    monkeypatch.setattr(waechter, "STATE_FILE", tmp_path / "w.json")
    calls, rest = [], []
    entries = [{"entry_id": "1", "title": "Shelly", "state": "setup_retry"}]

    async def ha(typ, **data):
        calls.append(typ)
        if typ == "config_entries/get":
            return entries
        return [] if typ != "repairs/list_issues" else {"issues": []}

    async def core(method, path):
        rest.append((method, path))
        entries[0]["state"] = "loaded"
        return 200, {}

    out = asyncio.run(waechter.run(ha, core, wait=0))
    assert out["fixed"] == ["Shelly"] and out["failed"] == [] and out["findings"] == []
    assert rest == [("POST", "/config/config_entries/entry/1/reload")]
    assert not any("call_service" in c or "execute" in c for c in calls)
    assert waechter.load_state()["last"]["fixed"] == ["Shelly"]


def test_due_once_per_night_and_respects_off():
    night = datetime(2026, 12, 10, 4, 45)
    assert waechter.due({}, night) and not waechter.due({}, datetime(2026, 12, 10, 3, 0))
    assert not waechter.due({"enabled": False}, night)
    assert not waechter.due({"last": {"ts": datetime(2026, 12, 10, 4, 41).timestamp()}}, night)
    assert waechter.due({"last": {"ts": datetime(2026, 12, 9, 4, 41).timestamp()}}, night)


def test_only_pro_plans():
    assert waechter.allowed("pro") and waechter.allowed("max") and not waechter.allowed("lite") and not waechter.allowed(None)


def test_alerts_default_only_real_alarms():
    states = [st("binary_sensor.keller_wasser", "on", device_class="moisture", friendly_name="Keller Wasser"),
              st("binary_sensor.flur_rauch", "off", device_class="smoke"),
              st("sensor.gefrierschrank_temp", "-2", device_class="temperature", friendly_name="Gefrierschrank"),
              st("climate.wz", "heat", current_temperature=15, temperature=21)]
    mem = {}
    out = waechter.alerts(states, [], mem, NOW, 12)
    assert [a["title"] for a in out] == ["Wasser erkannt"] and mem == {}


def test_extra_alerts_need_time_and_respect_night():
    states = [st("sensor.gefrierschrank_temp", "-2", device_class="temperature", friendly_name="Gefrierschrank"),
              st("climate.wz", "heat", current_temperature=15, temperature=21, friendly_name="Wohnzimmer"),
              st("sun.sun", "above_horizon", elevation=35),
              st("sensor.pv_leistung", "0", device_class="power", friendly_name="PV Leistung", unit_of_measurement="W"),
              st("sensor.netz_leistung", "0", device_class="power", friendly_name="PV Netz", unit_of_measurement="W")]
    mem = {}
    assert waechter.alerts(states, [], mem, NOW, 12, extra=True) == []          # gerade erst
    out = waechter.alerts(states, [], mem, NOW + 4 * 3600, 12, extra=True)
    assert sorted(a["title"] for a in out) == ["Heizung wird nicht warm", "Kühlgerät zu warm", "PV liefert keinen Strom"]
    mem2 = {}
    waechter.alerts(states, [], mem2, NOW, 2, extra=True)
    assert not any(a["title"].startswith("Heizung") for a in waechter.alerts(states, [], mem2, NOW + 4 * 3600, 2, extra=True))


def test_due_alerts_cooldown():
    sent = {}
    a = [{"key": "x", "title": "t", "message": "m"}]
    assert waechter.due_alerts(a, sent, NOW) == a
    assert waechter.due_alerts(a, sent, NOW + 3600) == []
    assert waechter.due_alerts(a, sent, NOW + 13 * 3600) == a


def test_check_alerts_only_calls_notify(tmp_path, monkeypatch):
    monkeypatch.setattr(waechter, "STATE_FILE", tmp_path / "w.json")
    calls = []

    async def ha(typ, **data):
        calls.append((typ, data))
        if typ == "get_states":
            return [st("binary_sensor.rauch", "on", device_class="smoke", friendly_name="Rauchmelder")]
        if typ == "get_services":
            return {"notify": {"mobile_app_jonas": {}, "persistent_notification": {}}, "light": {"turn_on": {}}}
        return []
    sent = asyncio.run(waechter.check_alerts(ha))
    services = [d for t, d in calls if t == "call_service"]
    assert len(sent) == 1 and len(services) == 1
    assert services[0]["domain"] == "notify" and services[0]["service"] == "mobile_app_jonas"
    assert asyncio.run(waechter.check_alerts(ha)) == []          # nicht gleich nochmal


def test_safe_update_helpers():
    before = {"a": "MQTT", "b": "Shelly", "c": "Weg"}
    assert waechter.newly_broken(before, [{"entry_id": "a", "state": "setup_retry"}, {"entry_id": "b", "state": "loaded"}]) == {"a": "MQTT"}
    reg = [{"entity_id": "update.z2m_update", "platform": "hassio", "unique_id": "45df7312_zigbee2mqtt_version"},
           {"entity_id": "update.home_assistant_core_update", "platform": "hassio", "unique_id": "home_assistant_core_version"},
           {"entity_id": "update.mushroom_update", "platform": "marketplace", "unique_id": "1"}]
    assert waechter.update_kind("update.z2m_update", reg) == ("app", "45df7312_zigbee2mqtt")
    assert waechter.update_kind("update.home_assistant_core_update", reg)[0] == "core"
    assert waechter.update_kind("update.mushroom_update", reg)[0] == "marketplace"
    iso = lambda t: datetime.fromtimestamp(t).astimezone().isoformat()
    bks = [{"backup_id": "full", "date": iso(NOW), "homeassistant_included": True, "addons": [{"slug": "x"}]},
           {"backup_id": "alt", "date": iso(NOW - 86400), "homeassistant_included": False, "addons": [{"slug": "x"}]},
           {"backup_id": "vor", "date": iso(NOW + 5), "homeassistant_included": False, "addons": [{"slug": "x"}]}]
    assert waechter.pre_update_backup(bks, "x", NOW)["backup_id"] == "vor"
    assert waechter.pre_update_backup(bks, "y", NOW) is None


def test_pi_leftovers_are_stale_only_on_non_pi_hub():
    bt = {"entry_id": "e1", "domain": "bluetooth", "title": "Raspberry Pi Foundation bcm43438-bt (B8:27:EB:E4:D9:37)"}
    pw = {"entry_id": "e2", "domain": "rpi_power", "title": "Raspberry Pi Power Supply Checker"}
    assert waechter.entry_info(bt, "generic-x86-64")["stale"] and waechter.entry_info(pw, "generic-x86-64")["stale"]
    assert waechter.entry_info(bt, "generic-x86-64")["label"] == "Bluetooth-Adapter (Raspberry Pi)"
    assert not waechter.entry_info(pw, "raspberrypi4-64")["stale"] and not waechter.entry_info(pw, None)["stale"]
    assert not waechter.entry_info({"entry_id": "e3", "domain": "mobile_app", "title": "x"}, "generic-x86-64")["stale"]


def test_run_reports_only_new_problems(tmp_path, monkeypatch):
    monkeypatch.setattr(waechter, "STATE_FILE", tmp_path / "w.json")
    entries = [{"entry_id": "1", "title": "Alt", "state": "setup_error", "domain": "x"}]

    async def ha(typ, **data):
        return entries if typ == "config_entries/get" else ({"issues": []} if typ == "repairs/list_issues" else [])

    async def core(m, p):
        return 200, {}
    assert asyncio.run(waechter.run(ha, core, wait=0))["new"] == []          # erste Prüfung: Ausgangslage
    entries.append({"entry_id": "2", "title": "Neu", "state": "setup_error", "domain": "y"})
    assert asyncio.run(waechter.run(ha, core, wait=0))["new"] == ["Neu"]


def test_home_storage_phone_and_inverter_batteries_are_not_device_batteries():
    states = [st("sensor.marstek_speicher_percentage", "7", device_class="battery", friendly_name="Marstek Speicher Percentage"),
              st("sensor.ladestand_speicher", "7", device_class="battery", friendly_name="Ladestand Speicher"),
              st("sensor.iphone_battery_level", "10", device_class="battery", friendly_name="iPhone Battery Level"),
              st("sensor.wr_akku", "5", device_class="battery", friendly_name="Akku"),
              st("sensor.wr_leistung", "300", device_class="power"),
              st("sensor.outside_temperature_battery", "12", device_class="battery", friendly_name="Outside Temperature"),
              st("sensor.fenster_batterie", "12", device_class="battery", friendly_name="Fenster Batterie"),
              st("sensor.fenster_batterie_2", "15", device_class="battery", friendly_name="Fenster Batterie 2")]
    reg = [{"entity_id": "sensor.wr_akku", "device_id": "wr"}, {"entity_id": "sensor.wr_leistung", "device_id": "wr"},
           {"entity_id": "sensor.iphone_battery_level", "platform": "mobile_app"},
           {"entity_id": "sensor.outside_temperature_battery", "platform": "demo"},      # Beispiel-Geräte von Home Assistant
           {"entity_id": "sensor.fenster_batterie", "device_id": "f"}, {"entity_id": "sensor.fenster_batterie_2", "device_id": "f"}]
    f = waechter.analyse(states, reg, [{"id": "f", "name": "Fensterkontakt Bad"}], [], [], NOW)["findings"]
    assert len(f) == 1 and f[0]["items"] == ["Fensterkontakt Bad · 12 %"]


# ---------------------------------------------------------------- 1.2.4: Funde vom 21.12.2026
def test_haengendes_neuladen_bricht_pruefung_nicht_ab(tmp_path, monkeypatch):
    import asyncio
    monkeypatch.setattr(waechter, "STATE_FILE", tmp_path / "w.json")
    entries = [{"entry_id": "e1", "domain": "fritz", "title": "Repeater", "state": "setup_retry"}]

    async def ha(typ, **kw):
        if typ == "config_entries/get":
            return entries
        return {"issues": []} if typ == "repairs/list_issues" else []

    async def core(method, path):
        raise TimeoutError()

    out = asyncio.run(waechter.run(ha, core, wait=0))
    assert out["failed"] == ["Repeater"] and out["ts"]


def test_fehlversuche_hoechstens_drei_je_nacht():
    from datetime import datetime
    now = datetime(2026, 12, 21, 5, 0)
    st = {}
    for _ in range(3):
        assert waechter.due(st, now)
        waechter.note_error(st, TimeoutError(), now)
    assert not waechter.due(st, now)
    assert waechter.due(st, datetime(2026, 12, 22, 4, 45))      # nächste Nacht wieder


def test_dienste_handys_und_kaputte_integrationen_nicht_als_offline():
    old = "2026-12-01T00:00:00+00:00"
    states = [
        {"entity_id": "sensor.gemeinde_warnstufe", "state": "unavailable", "last_changed": old, "attributes": {}},
        {"entity_id": "sensor.iphone_batterie_zustand", "state": "unavailable", "last_changed": old, "attributes": {}},
        {"entity_id": "switch.garage", "state": "unavailable", "last_changed": old, "attributes": {"friendly_name": "Garage"}},
    ]
    registry = [
        {"entity_id": "sensor.gemeinde_warnstufe", "device_id": "d1", "config_entry_id": "dwd"},
        {"entity_id": "sensor.iphone_batterie_zustand", "device_id": "d2", "platform": "mobile_app"},
        {"entity_id": "switch.garage", "device_id": "d3", "config_entry_id": "tasmota"},
    ]
    devices = [{"id": "d1", "name": "Gemeinde Schechen", "entry_type": "service"}, {"id": "d2", "name": "iPhone"},
               {"id": "d3", "name": "Garage-Steckdose"}]
    entries = [{"entry_id": "dwd", "domain": "dwd_weather_warnings", "title": "jonas_handy", "state": "setup_retry"}]
    res = waechter.analyse(states, registry, devices, entries, [])
    off = [f for f in res["findings"] if f["kind"] == "offline"]
    assert off and off[0]["items"] == ["Garage-Steckdose"]


def test_meldungen_in_klartext():
    issues = [{"domain": "backup", "issue_id": "automatic_backup_failed", "translation_key": "automatic_backup_failed_upload_agents"},
              {"domain": "hassio", "issue_id": "x", "translation_key": "issue_system_free_space"}]
    res = waechter.analyse([], [], [], [], issues)
    rep = [f for f in res["findings"] if f["kind"] == "repairs"][0]
    assert rep["items"] == ["Automatische Sicherung kam nicht an allen Speicherorten an",
                            "Wenig freier Speicherplatz auf dem Hub"]


def test_alte_meldungs_kennungen_gelten_nicht_als_neu(tmp_path, monkeypatch):
    import asyncio
    monkeypatch.setattr(waechter, "STATE_FILE", tmp_path / "w.json")
    waechter.save_state({"known": ["repairs:issue_system_free_space"]})
    issues = [{"domain": "hassio", "issue_id": "x", "translation_key": "issue_system_free_space"}]

    async def ha(typ, **kw):
        return {"issues": issues} if typ == "repairs/list_issues" else []

    out = asyncio.run(waechter.run(ha, None, fix=False))
    assert out["new"] == []


def test_ausgeblendetes_zaehlt_nicht_und_bleibt_wiederfindbar():
    states = [st("light.kette", "unavailable"), st("light.kueche", "unavailable"),
              st("sensor.tuer_batterie", "5", device_class="battery", friendly_name="Tür Batterie")]
    reg = [{"entity_id": "light.kette", "device_id": "d1"}, {"entity_id": "light.kueche", "device_id": "d2"}]
    devs = [{"id": "d1", "name": "Lichterkette"}, {"id": "d2", "name": "Küche"}]
    alles = waechter.analyse(states, reg, devs, [], [], NOW)
    off = next(f for f in alles["findings"] if f["kind"] == "offline")
    assert [r["key"] for r in off["refs"]] == ["offline:d2", "offline:d1"] and alles["hidden"] == []
    assert off["refs"][1]["url"] == "/config/devices/device/d1"
    bat = next(f for f in alles["findings"] if f["kind"] == "battery")["refs"][0]["key"]
    r = waechter.analyse(states, reg, devs, [], [], NOW, hidden=["offline:d1", bat])
    assert [f["kind"] for f in r["findings"]] == ["offline"] and r["findings"][0]["items"] == ["Küche"]
    assert {h["key"] for h in r["hidden"]} == {"offline:d1", bat}


def test_weggeklickte_meldungen_zaehlen_nicht():
    assert waechter.open_issues([{"ignored": True}, {"dismissed_version": "2026.12.1"}, {"issue_id": "x"}]) == [{"issue_id": "x"}]
    assert waechter.open_issues(None) == []


# ------------------------------------------------------------ 22.12.2026: „bekomm ich nicht behoben, ignorieren geht auch nicht“
FRITZ = {"entry_id": "f1", "domain": "fritz", "title": "FRITZ!WLAN Repeater 310", "state": "setup_retry",
         "reason": "Error connecting to the FRITZ!Box: HTTPConnectionPool(host='192.168.0.124', port=49000): Max retries exceeded "
                   "with url: /igddesc.xml (Caused by ConnectTimeoutError('Connection to 192.168.0.124 timed out.'))"}
DWD = {"entry_id": "d1", "domain": "dwd_weather_warnings", "title": "handy", "state": "setup_retry", "error_reason_translation_key": "position_error",
       "reason": "An error occurred while fetching the position of cf06f235c826f4960d150b71b4102c14",
       "error_reason_translation_placeholders": {"entity_id": "cf06f235c826f4960d150b71b4102c14"}}
VOLL = {"domain": "hassio", "issue_id": "afdd0c2a", "translation_key": "issue_system_free_space", "translation_placeholders": {"free_space": "2.1"}}


def test_jeder_punkt_laesst_sich_ausblenden():
    devs, reg = [{"id": "x", "name": "Repeater"}], [{"entity_id": "switch.r", "device_id": "x", "config_entry_id": "f1"}]
    states = [st("switch.r", "unavailable")]
    alles = waechter.analyse(states, reg, devs, [FRITZ, DWD], [VOLL], NOW)
    keys = [x["key"] for f in alles["findings"] for x in f.get("refs") or f["entries"]]
    assert keys == ["integration:f1", "integration:d1", "issue:hassio/issue_system_free_space"]
    r = waechter.analyse(states, reg, devs, [FRITZ, DWD], [VOLL], NOW, hidden=keys)
    # ausgeblendet heißt: zählt nicht, wird nachts nicht neu geladen, und sein Gerät taucht nicht stattdessen auf
    assert r["findings"] == [] and r["reload"] == [] and [h["key"] for h in r["hidden"]] == keys


def test_ausgeblendeter_speicher_kommt_erst_wieder_wenn_es_ernst_wird():
    neu = {**VOLL, "issue_id": "andere-kennung"}             # der Supervisor vergibt jedes Mal eine neue
    key = ["issue:hassio/issue_system_free_space"]
    assert waechter.analyse([], [], [], [], [neu], NOW, hidden=key)["findings"] == []
    ernst = {**VOLL, "translation_placeholders": {"free_space": "0.6"}}
    assert waechter.analyse([], [], [], [], [ernst], NOW, hidden=key)["findings"][0]["refs"][0]["space"] == 0.6


def test_meldungen_haben_den_titel_von_home_assistant():
    """Unbekannte Meldungen standen mit ihrer internen Kennung da („deprecated_method“)."""
    waechter._TITLES.clear()
    calls = []

    async def ha(typ, **kw):
        calls.append((typ, kw["integration"]))
        return {"resources": {"component.homeassistant.issues.deprecated_method.title": "Nicht unterstützte Installationsmethode",
                              "component.homeassistant.issues.integration_not_found.title": "Integration {domain} nicht gefunden"}}
    issues = [{"domain": "homeassistant", "issue_id": "deprecated_method", "translation_key": "deprecated_method"},
              {"domain": "homeassistant", "issue_id": "integration_not_found.hacs", "translation_key": "integration_not_found",
               "translation_placeholders": {"domain": "hacs"}},
              {"domain": "homeassistant", "issue_id": "a.b", "translation_key": "integration_not_found"},
              {"domain": "abc", "issue_id": "neue_art"}, VOLL]
    got = [waechter.issue_text(i) for i in asyncio.run(waechter.issue_titles(ha, issues))]
    assert got == ["Nicht unterstützte Installationsmethode", "Integration hacs nicht gefunden",
                   "Eine Integration fehlt (wurde entfernt oder umbenannt)", "Meldung von abc: neue art", "Wenig freier Speicherplatz auf dem Hub"]
    asyncio.run(waechter.issue_titles(ha, issues))
    assert len(calls) == 1                                                                          # nur einmal nachgeschlagen
    assert "title" not in issues[0]


def test_nach_dem_aufraeumen_ist_die_speichermeldung_weg():
    """22.12.2026 am Hub: fünf Sicherungen gelöscht, 6,8 GB frei, und es stand weiter „Noch 2,1 GB frei“ da."""
    andere = {"domain": "x", "issue_id": "y"}
    assert waechter.fresh_space([VOLL, andere], 6.8) == [andere]
    knapp = waechter.fresh_space([VOLL], 0.7)
    assert waechter.analyse([], [], [], [], knapp, NOW)["findings"][0]["refs"][0]["space"] == 0.7
    assert VOLL["translation_placeholders"]["free_space"] == "2.1"                                  # Original bleibt unberührt
    assert waechter.fresh_space([VOLL], None) == [VOLL] and waechter.fresh_space(None, 5) == []     # nicht messbar: wie gemeldet


def test_ursache_und_naechster_schritt_statt_englischer_meldung():
    states = [st("device_tracker.alt", "unknown", friendly_name="Altes Handy")]
    reg = [{"entity_id": "device_tracker.alt", "id": "cf06f235c826f4960d150b71b4102c14"}]
    f, d = waechter.analyse(states, reg, [], [FRITZ, DWD], [], NOW, networks=["192.168.68.67/24"])["findings"][0]["entries"]
    assert "Unter 192.168.0.124 antwortet kein Gerät" in f["why"] and "anderen Netz (192.168.68.67)" in f["why"] and "neue Adresse" in f["why"]
    assert "„Altes Handy“ meldet keinen Standort" in d["why"] and "cf06" not in d["why"]
    assert f["url"] == "/config/integrations/integration/fritz"


def test_ursachen_erkennen():
    why = lambda reason, **kw: waechter.entry_why({"domain": "x", "reason": reason, **kw}, ["192.168.68.67/24"])
    for dom, reason in (("met", "Update of data from the web site failed: "), ("radio_browser", "Could not connect to Radio Browser")):
        assert why(reason, domain=dom).startswith("Der Dienst im Internet antwortet gerade nicht")
    assert "eingeschaltet" in why("Timeout connecting to 192.168.68.20") and "anderen Netz" not in why("Timeout connecting to 192.168.68.20")
    assert "Anmeldung wird abgelehnt" in why("401 Unauthorized") and "Zugangsdaten" in why("Invalid credentials")
    assert "api.example.com ist gerade nicht erreichbar" in why("Cannot connect to host api.example.com:443")
    assert why("Connection failed").startswith("Das Gerät antwortet nicht") and "Protokoll" in why("")
    assert why("Unknown model 5").startswith("Home Assistant meldet: Unknown model 5")


def test_punkt_bleibt_stehen_waehrend_home_assistant_es_neu_versucht():
    """22.12.2026 am Hub: „Neu laden“ beim Repeater, und der Punkt war 90 Sekunden weg, als wäre er behoben."""
    erst = waechter.analyse([], [], [], [FRITZ], [], NOW, networks=["192.168.68.67/24"])
    for zustand in ("setup_in_progress", "not_loaded"):
        lauf = {**FRITZ, "state": zustand, "reason": None}
        r = waechter.analyse([], [], [], [lauf], [], NOW, known=erst["broken"])
        assert r["findings"][0]["entries"][0]["why"] == erst["findings"][0]["entries"][0]["why"] and r["reload"] == []
        h = waechter.analyse([], [], [], [lauf], [], NOW, known=erst["broken"], hidden=["integration:f1"])
        assert h["findings"] == [] and len(h["hidden"]) == 1 and "f1" in h["broken"]
        assert waechter.analyse([], [], [], [lauf], [], NOW)["findings"] == []          # nie gescheitert: nur ein normaler Start
    assert waechter.analyse([], [], [], [{**FRITZ, "state": "loaded"}], [], NOW, known=erst["broken"])["findings"] == []


def test_nicht_gestartete_integrationen_ueberstehen_den_neustart_der_app(tmp_path, monkeypatch):
    """Der Repeater ist über die Hälfte der Zeit „setup_in_progress“: Nach einem Neustart fehlte er sonst in der Liste."""
    monkeypatch.setattr(waechter, "STATE_FILE", tmp_path / "w.json")
    waechter.save_state({"last": {"ts": 1}})
    waechter.remember(waechter.analyse([], [], [], [FRITZ], [], NOW))
    assert list(waechter.known_broken()) == ["f1"] and waechter.load_state()["last"] == {"ts": 1}
    waechter.remember(waechter.analyse([], [], [], [{**FRITZ, "state": "loaded"}], [], NOW, known=waechter.known_broken()))
    assert waechter.known_broken() == {}


def test_netze_des_hubs():
    async def ha(typ):
        return {"adapters": [{"enabled": True, "ipv4": [{"address": "192.168.68.67", "network_prefix": 24}]},
                             {"enabled": False, "ipv4": [{"address": "172.30.32.1", "network_prefix": 23}]}]}

    async def kaputt(typ):
        raise RuntimeError
    assert asyncio.run(waechter.hub_networks(ha)) == ["192.168.68.67/24"] and asyncio.run(waechter.hub_networks(kaputt)) == []


def test_gescheiterte_sicherung_direkt_neu_starten():
    """Fund 22.12.2026: Leitung beim Hochladen abgerissen. Unter Reparaturen stand nur „Öffnen“, ohne dass sich dort etwas tun ließ."""
    i = {"domain": "backup", "issue_id": "automatic_backup_failed", "translation_key": "automatic_backup_failed_upload_agents",
         "translation_placeholders": {"failed_agents": "Haglo Cloud"}}
    r = waechter.issue_ref(i)
    assert r["backup"] is True and r["name"] == "Automatische Sicherung kam nicht an: Haglo Cloud"
    assert "backup" not in waechter.issue_ref({"domain": "hue", "issue_id": "x", "title": "Y"})
