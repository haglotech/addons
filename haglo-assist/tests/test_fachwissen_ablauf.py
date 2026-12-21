"""Abläufe des Fachwissens mit nachgebautem Home Assistant (ohne Netzwerk): FENECON, Energie-Dashboard, HACS.
Aufruf: python -m pytest haglo-assist/tests"""
import asyncio
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
import server  # noqa: E402
import fachwissen as fw  # noqa: E402


def zaehler(eid, name, wert="100"):
    return {"entity_id": eid, "state": wert, "attributes": {"friendly_name": name, "device_class": "energy",
                                                         "state_class": "total_increasing", "unit_of_measurement": "kWh"}}


class FakeHA:
    prefs = None
    saved = []
    registry = []

    def __init__(self, session):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def call(self, t, **kw):
        if t == "energy/get_prefs":
            if FakeHA.prefs is None:
                raise server.HAError("not_found", "No prefs")
            return FakeHA.prefs
        if t == "energy/save_prefs":
            FakeHA.saved.append(kw)
            FakeHA.prefs = {"energy_sources": kw["energy_sources"], "device_consumption": []}
            return FakeHA.prefs
        if t == "energy/validate":
            return {"energy_sources": [[] for _ in FakeHA.prefs["energy_sources"]], "device_consumption": []}
        if t == "config/entity_registry/list":
            return FakeHA.registry
        raise AssertionError(t)


class Req:
    def __init__(self, app, headers=None):
        self.app, self.headers = app, headers or {}


@pytest.fixture
def ha(monkeypatch, tmp_path):
    FakeHA.prefs, FakeHA.saved, FakeHA.registry = None, [], []
    states = [zaehler("sensor.zaehler_bezug", "Zähler Bezug", "1234.5"),
              zaehler("sensor.zaehler_einspeisung", "Zähler Einspeisung", "88"),
              zaehler("sensor.pv_ertrag_a", "PV Ertrag Dach"), zaehler("sensor.pv_ertrag_b", "PV Ertrag Garage")]
    monkeypatch.setattr(server, "HAClient", FakeHA)
    monkeypatch.setattr(server, "PREFS_FILE", tmp_path / "prefs.json", raising=False)
    store = {}
    monkeypatch.setattr(server, "load_prefs", lambda: dict(store))
    monkeypatch.setattr(server, "write_prefs", lambda p: (store.clear(), store.update(p)))
    monkeypatch.setattr(server, "add_history", lambda *a, **k: "")

    async def all_states(session):
        return states
    monkeypatch.setattr(server, "all_states", all_states)
    return {"app": {"session": None}, "states": states, "store": store}


def run(coro):
    return asyncio.run(coro)


def test_energie_fragt_bei_zwei_pv_zaehlern_und_traegt_dann_ein(ha):
    app = ha["app"]
    r = run(server.fach_energie(app, "Energie-Dashboard einrichten", []))
    # Netzbezug und Einspeisung sind eindeutig, bei Solar gibt es zwei: Rückfrage statt raten
    assert r["question"]["frage"] == fw.FRAGEN_ENERGIE["solar"]
    assert any("sensor.pv_ertrag_b" in o for o in r["question"]["optionen"]) and r["question"]["optionen"][-1] == fw.KEINER
    dialog = [{"frage": r["question"]["frage"], "antwort": r["question"]["optionen"][1]}]
    r = run(server.fach_energie(app, "Energie-Dashboard einrichten", dialog))
    step = r["confirm_repair"]["steps"][0]
    assert step["art"] == "energie_einstellen"
    assert step["rollen"] == {"netzbezug": ["sensor.zaehler_bezug"], "einspeisung": ["sensor.zaehler_einspeisung"],
                              "solar": "sensor.pv_ertrag_b"}
    show = r["confirm_repair"]["show"][0]["sub"]
    assert "Netzbezug: Zähler Bezug (1 234,5 kWh)" in show
    done = run(server.repair_apply(None, r["confirm_repair"]["steps"]))
    assert not done[0].get("failed"), done
    src = FakeHA.prefs["energy_sources"]
    assert src[0]["stat_energy_from"] == "sensor.zaehler_bezug" and src[0]["stat_energy_to"] == "sensor.zaehler_einspeisung"
    assert "flow_from" not in src[0]
    assert {"type": "solar", "stat_energy_from": "sensor.pv_ertrag_b", "config_entry_solar_forecast": None} in src
    # nochmal: alles schon eingetragen, nichts doppelt
    r = run(server.fach_energie(app, "Energie-Dashboard einrichten", []))
    assert "schon eingetragen" in r["answer"]


def test_energie_korrigieren_fragt_nach_dem_richtigen_zaehler(ha):
    FakeHA.prefs = {"energy_sources": [{"type": "grid", "stat_energy_from": "sensor.zaehler_einspeisung", "stat_energy_to": None,
                                        "number_energy_price": 0.3, "cost_adjustment_day": 0}]}
    r = run(server.fach_energie(ha["app"], "Netzbezug im Energie-Dashboard ist falsch", []))
    assert r["question"]["frage"] == fw.FRAGEN_ENERGIE["netzbezug"]
    assert not any("sensor.zaehler_einspeisung" in o for o in r["question"]["optionen"])
    dialog = [{"frage": r["question"]["frage"], "antwort": next(o for o in r["question"]["optionen"] if "zaehler_bezug" in o)}]
    r = run(server.fach_energie(ha["app"], "Netzbezug im Energie-Dashboard ist falsch", dialog))
    run(server.repair_apply(None, r["confirm_repair"]["steps"]))
    assert FakeHA.prefs["energy_sources"] == [{"type": "grid", "stat_energy_from": "sensor.zaehler_bezug", "stat_energy_to": None,
                                               "number_energy_price": 0.3, "cost_adjustment_day": 0}]


def test_energie_lehnt_fremde_entitaet_ab(ha):
    with pytest.raises(RuntimeError):
        run(server.repair_plan(None, [{"art": "energie_einstellen", "rollen": {"netzbezug": ["light.kueche"]}}]))


def test_fenecon_ohne_hacs(ha, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "HA_CONFIG", tmp_path)
    (tmp_path / "configuration.yaml").write_text("default_config:\n")
    werte = {"State": 0, "EssSoc": 87, "GridBuyActiveEnergy": 1_000_000, "GridSellActiveEnergy": 50_000,
             "ProductionActiveEnergy": 900_000, "EssDcChargeEnergy": 10, "EssDcDischargeEnergy": 9, "GridActivePower": -1200,
             "ProductionActivePower": 3400}

    async def fenecon_get(session, host, kanal, pw):
        assert host == "192.168.178.48"
        if pw != "user":
            return 401, None
        return (200, {"address": f"_sum/{kanal}", "value": werte[kanal]}) if kanal in werte else (200, {"address": f"_sum/{kanal}", "value": None})

    async def already_there(session, host, skip=frozenset()):
        return ""
    monkeypatch.setattr(server, "fenecon_get", fenecon_get)
    monkeypatch.setattr(server, "already_there", already_there)
    app = ha["app"]
    # 1. „ich will das fenecon in hacs herunterladen“: keine Anleitung, sondern die Frage nach der IP
    r = run(server.fach_antwort(Req(app), "ich will das fenecon in hacs herunterladen", []))
    assert "IP-Adresse" in r["answer"] and "ohne HACS" in r["answer"]
    # 2. nackte Adresse als nächste Nachricht
    r = run(server.fach_antwort(Req(app), "192.168.178.48/24", []))
    plan = r["confirm_repair"]
    assert [s["art"] for s in plan["steps"]] == ["yaml_datei", "home_assistant_neu_starten", "energie_einstellen"]
    assert "Batterie 87 %" in r["erklaerung"]
    assert plan["steps"][0]["datei"] == "packages/haglo_fenecon.yaml"
    assert "GridBuyActiveEnergy" in plan["steps"][0]["inhalt"] and "ConsumptionActiveEnergy" not in plan["steps"][0]["inhalt"]
    assert plan["steps"][2]["rollen"]["netzbezug"] == "uid:haglo_fenecon_netzbezug"
    assert "batterie_laden" in plan["steps"][2]["rollen"]
    assert ha["store"]["fenecon_host"] == "192.168.178.48"
    # nach dem Neustart: Sensoren über unique_id finden und eintragen
    FakeHA.registry = [{"platform": "rest", "unique_id": uid, "entity_id": "sensor." + uid.replace("haglo_", "")}
                       for _, _, uid, _, _ in fw.FENECON_KANAELE]
    text = run(server.energie_speichern(None, plan["steps"][2]))
    assert text == "eingetragen"
    src = FakeHA.prefs["energy_sources"]
    assert src[0]["stat_energy_from"] == "sensor.fenecon_netzbezug" and src[0]["stat_energy_to"] == "sensor.fenecon_einspeisung"
    assert {"type": "battery", "stat_energy_from": "sensor.fenecon_batterie_entladen",
            "stat_energy_to": "sensor.fenecon_batterie_geladen"} in src


def test_fenecon_nimmt_belegten_netzbezug_nicht_doppelt(ha, monkeypatch):
    FakeHA.prefs = {"energy_sources": [{"type": "grid", "stat_energy_from": "sensor.zaehler_bezug", "stat_energy_to": None,
                                        "cost_adjustment_day": 0}]}
    rollen, text = run(server.fenecon_rollen_frei(None, ["GridBuyActiveEnergy", "GridSellActiveEnergy"]))
    assert rollen == {"einspeisung": "uid:haglo_fenecon_einspeisung"} and "Netzbezug" in text


def test_fenecon_falsches_passwort_fragt_nach(ha, monkeypatch):
    async def fenecon_get(session, host, kanal, pw):
        return 401, None
    monkeypatch.setattr(server, "fenecon_get", fenecon_get)
    r = run(server.fach_fenecon(ha["app"], "FENECON verbinden 192.168.178.48", []))
    assert r["question"]["frage"] == fw.FRAGE_FENECON_PASSWORT
    r = run(server.fach_fenecon(ha["app"], "FENECON verbinden 192.168.178.48",
                                [{"frage": fw.FRAGE_FENECON_PASSWORT, "antwort": "geheim"}]))
    assert "Passwort passt leider nicht" in r["answer"]


def test_fenecon_ohne_rest_schnittstelle(ha, monkeypatch):
    async def fenecon_get(session, host, kanal, pw):
        return 404, None
    monkeypatch.setattr(server, "fenecon_get", fenecon_get)
    r = run(server.fach_fenecon(ha["app"], "FENECON verbinden 192.168.178.48", []))
    assert "REST/JSON-Lesezugriff" in r["answer"]


def test_hacs_antwort(ha, monkeypatch):
    async def ver(app):
        return "2026.11.3"

    async def admin(request):
        return True
    monkeypatch.setattr(server, "ha_version", ver)
    monkeypatch.setattr(server, "is_admin", admin)
    r = run(server.fach_antwort(Req(ha["app"]), "das steht nirgends marketplace", []))
    assert "Einstellungen → Marketplace" in r["answer"] and "2026.11.3" in r["answer"]


# ---------------------------------------------------------------- Gelöschtes Dashboard wieder hinzufügen
class DashHA:
    configs: dict = {}
    dashboards: list = []
    classic = None              # ab HA 2026.2: ohne eigene Übersicht keine klassische Startseite mehr
    core: dict = {}

    def __init__(self, session):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def call(self, t, **kw):
        if t == "lovelace/dashboards/list":
            return DashHA.dashboards
        if t == "lovelace/config":
            if kw.get("url_path") not in DashHA.configs:
                raise server.HAError("config_not_found", "No config found.")
            return DashHA.configs[kw.get("url_path")]
        if t == "lovelace/config/save":
            DashHA.configs[kw.get("url_path")] = kw["config"]
            return None
        if t == "lovelace/config/delete":
            DashHA.configs.pop(kw.get("url_path"), None)
            return None
        if t == "lovelace/dashboards/create":
            DashHA.dashboards.append({"url_path": kw["url_path"], "title": kw["title"]})
            return {"id": kw["url_path"]}
        if t == "get_panels":
            return {"lovelace": {"config": DashHA.classic}}
        if t == "frontend/get_system_data":
            return {"value": dict(DashHA.core)}
        if t == "frontend/set_system_data":
            DashHA.core = kw["value"]
            return None
        raise AssertionError(t)


UEBERSICHT = {"views": [{"title": "Zuhause & Räume", "path": "home", "sections": [{"cards": [{"type": "custom:mangfall-home-card"}]}]},
                        {"title": "Zisterne", "path": "zisterne", "cards": [{"type": "custom:mangfall-level-card"}]}]}


@pytest.fixture
def dash(monkeypatch, tmp_path):
    DashHA.configs, DashHA.dashboards, DashHA.classic, DashHA.core = {}, [], None, {"default_panel": "lovelace"}
    monkeypatch.setattr(server, "HAClient", DashHA)
    store = {}
    monkeypatch.setattr(server, "load_prefs", lambda: dict(store))
    monkeypatch.setattr(server, "write_prefs", lambda p: (store.clear(), store.update(p)))
    monkeypatch.setattr(server, "BACKUP_DIR", tmp_path / "backups")
    monkeypatch.setattr(server, "LATEST_DIR", tmp_path / "latest")
    hist = []
    monkeypatch.setattr(server, "add_history", lambda *a, **k: hist.append((a, k)) or "")
    return {"app": {"session": None}, "hist": hist}


WISH = "ich habe die übersicht aus haglo assist mit den mangfall karten geööscjht wbiett ewieder hinzufügen"


def test_geloeschte_uebersicht_kommt_mit_neuestem_stand_zurueck(dash):
    # alte Sicherung (Stand davor) und der gemerkte Stand danach: der neuere gewinnt
    server.write_backup({"views": [{"title": "Alt", "cards": [{"type": "entities"}]}]}, "vor: nur echte Geräte", "")
    server.save_latest("", None, UEBERSICHT, "nach: nur echte Geräte")
    r = run(server.fach_wiederherstellen(dash["app"], WISH))
    assert "wiederhergestellt" in r["done"] and "Zisterne" in r["done"] and "noch nicht enthalten" not in r["done"]
    assert DashHA.configs[None] == UEBERSICHT                 # der gemerkte Ort: die klassische Übersicht
    # Rückgängig: zurück zur automatischen Übersicht
    undo = dash["hist"][-1][1]["undo"]
    run(server.restore_version(dash["app"], server.BACKUP_DIR / undo["id"], keep=False, log=False))
    assert None not in DashHA.configs


def test_alte_sicherung_ab_ha_2026_kommt_nach_mein_zuhause_und_wird_startseite(dash):
    server.write_backup(UEBERSICHT, "vor: ja nur echte geräte überall", "")
    r = run(server.fach_wiederherstellen(dash["app"], WISH))
    assert DashHA.configs[server.START_PATH] == UEBERSICHT
    assert DashHA.core["default_panel"] == server.START_PATH and "Startseite" in r["done"]
    assert "nur echte geräte" in r["done"] and "noch nicht enthalten" in r["done"]


def test_alte_sicherung_mit_klassischer_uebersicht(dash):
    DashHA.classic = {"mode": "storage"}
    server.write_backup(UEBERSICHT, "vor: Licht", "")
    run(server.fach_wiederherstellen(dash["app"], WISH))
    assert DashHA.configs[None] == UEBERSICHT and not DashHA.dashboards


def test_fehlender_reiter_wird_eingefuegt(dash):
    server.save_latest("", None, UEBERSICHT)
    DashHA.configs[None] = {"views": [UEBERSICHT["views"][0], {"title": "Neu", "cards": []}]}
    r = run(server.fach_wiederherstellen(dash["app"], "Der Reiter Zisterne ist weg, bitte wieder hinzufügen"))
    assert [v["title"] for v in DashHA.configs[None]["views"]] == ["Zuhause & Räume", "Zisterne", "Neu"]
    assert "Reiter „Zisterne“" in r["done"]


def test_nichts_zu_holen_geht_an_die_ki(dash):
    assert run(server.fach_wiederherstellen(dash["app"], WISH)) is None
    server.save_latest("", None, UEBERSICHT)
    DashHA.configs[None] = UEBERSICHT
    assert run(server.fach_wiederherstellen(dash["app"], WISH)) is None


def test_vorhandenes_dashboard_bekommt_keine_ungefragten_reiter(dash):
    server.save_latest("", None, UEBERSICHT)
    DashHA.configs[None] = {"views": [UEBERSICHT["views"][0]]}
    assert run(server.fach_wiederherstellen(dash["app"], WISH)) is None       # nennt keinen Reiter → an die KI
    assert len(DashHA.configs[None]["views"]) == 1


def test_geloeschtes_haglo_dashboard_kommt_zurueck(dash):
    server.write_backup({"views": [{"title": "Energie", "cards": [{"type": "custom:mangfall-energy-card"}]}]},
                        "vor: Energie", server.DASHBOARD_PATH)
    r = run(server.fach_wiederherstellen(dash["app"], "ich habe das haglo dashboard geööscjht bitte ewieder hinzufügen"))
    assert "„Haglo Dashboard“ wiederhergestellt" in r["done"]
    assert DashHA.dashboards == [{"url_path": server.DASHBOARD_PATH, "title": "Haglo Dashboard"}]
    assert DashHA.configs[server.DASHBOARD_PATH]["views"][0]["title"] == "Energie"


def test_messwert_auch_ohne_lokales_modell():
    """1.2.4: „Wie warm ist es im Wohnzimmer?“ ging bei ausgeschaltetem Modell in die Cloud."""
    import asyncio
    import local_ai
    states = [{"entity_id": "sensor.wohnzimmer_temperatur", "state": "21.4",
               "attributes": {"friendly_name": "Wohnzimmer Temperatur", "device_class": "temperature", "unit_of_measurement": "°C"}}]
    loc = local_ai.LocalAI.__new__(local_ai.LocalAI)
    loc.status, loc.last_ms = "aus", 0
    res = asyncio.run(loc.understand("Wie warm ist es gerade im Wohnzimmer?", states,
                                     {"sensor.wohnzimmer_temperatur": "Wohnzimmer"}, use_model=False))
    assert res and res["kind"] == "answer" and "21,4" in res["text"]
