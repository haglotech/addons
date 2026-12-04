"""Tests des Fachwissens ohne KI: FENECON ohne HACS, Energie-Dashboard, HACS/Marketplace, Regeln für die KI.
Aufruf: python -m pytest haglo-assist/tests"""
import sys
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
import fachwissen as fw  # noqa: E402


def zaehler(eid, name, wert="100", unit="kWh", dc="energy", sc="total_increasing"):
    return {"entity_id": eid, "state": wert,
            "attributes": {"friendly_name": name, "device_class": dc, "state_class": sc, "unit_of_measurement": unit}}


# ---------------------------------------------------------------- Erkennen
def test_fenecon_ueber_hacs_geht_an_das_fenecon_modul():
    assert fw.welches("ich will das fenecon in hacs herunterladen") == "fenecon"
    assert fw.welches("FENECON verbinden 192.168.178.48") == "fenecon"


def test_nackte_adresse_nach_der_frage_nach_der_ip():
    assert fw.welches("192.168.178.48/24", wartet="fenecon") == "fenecon"
    assert fw.welches("http://192.168.178.48/device/0/live", wartet="fenecon") == "fenecon"
    assert fw.welches("192.168.178.48/24") is None
    assert fw.adresse("192.168.178.48/24") == "192.168.178.48"


def test_hacs_und_marketplace():
    assert fw.welches("das steht nirgends marketplace") == "hacs"
    assert fw.welches("wie installiere ich HACS") == "hacs"


def test_energie_dashboard_einrichten_aber_keine_wertfrage():
    assert fw.welches("Richte das Energie-Dashboard ein") == "energie"
    assert fw.welches("Einspeisung im Energiedashboard ist falsch") == "energie"
    assert fw.welches("Wie viel Netzbezug hatte ich heute?") is None
    assert fw.welches("Wie viel zeigt der fenecon gerade?") is None


def test_rueckfragen_der_ki_bleiben_bei_der_ki():
    assert fw.welches("Dashboard bauen", [{"frage": "Welche Räume?", "antwort": "fenecon"}]) is None
    assert fw.welches("x", [{"frage": fw.FRAGE_FENECON_PASSWORT, "antwort": "owner"}]) == "fenecon"
    assert fw.welches("x", [{"frage": fw.FRAGEN_ENERGIE["solar"], "antwort": "Keiner davon"}]) == "energie"


def test_startseite():
    assert fw.welches("Mein Zuhause als Startseite festlegen") == "startseite"
    assert fw.welches("Meine Räume sind weg, bitte die alte Startseite zurück") == "startseite_zurueck"


# ---------------------------------------------------------------- HACS / Marketplace
def test_marketplace_ab_2026_11():
    assert fw.hat_marketplace("2026.11.0") and fw.hat_marketplace("2027.1.2")
    assert not fw.hat_marketplace("2026.10.3") and not fw.hat_marketplace(None)


def test_hacs_text_ist_deutsch_ehrlich_und_ohne_englischen_link():
    t = fw.hacs_text("2026.11.2", "fenecon in hacs herunterladen", admin=False)
    assert "Einstellungen → Marketplace" in t and "Administrator" in t and "FENECON verbinden" in t
    assert "hacs.xyz" not in t and "Terminal" in t
    alt = fw.hacs_text("2026.9.1", "hacs", admin=True)
    assert "aktualisieren" in alt and "Einstellungen → Marketplace" in alt


# ---------------------------------------------------------------- FENECON
def test_fenecon_wert():
    assert fw.fenecon_wert({"address": "_sum/EssSoc", "unit": "%", "value": 99}) == 99.0
    assert fw.fenecon_wert({"address": "_sum/EssSoc", "value": None}) is None
    assert fw.fenecon_wert("<html>") is None


def test_fenecon_paket_nur_vorhandene_kanaele_und_eingebaute_integration():
    body = fw.fenecon_paket("192.168.178.48", ["GridBuyActiveEnergy", "EssSoc"])
    assert body.startswith("# Angelegt von Haglo Assist")
    assert "http://192.168.178.48/rest/channel/_sum/GridBuyActiveEnergy" in body
    assert "http://192.168.178.48/rest/channel/_sum/EssSoc" in body
    assert "ProductionActiveEnergy" not in body
    assert "unique_id: haglo_fenecon_netzbezug" in body and "state_class: total_increasing" in body
    assert "\t" not in body and "custom_components" not in body
    assert 'password: "user"' in body


def test_fenecon_paket_ist_gueltiges_yaml():
    yaml = __import__("pytest").importorskip("yaml")
    data = yaml.safe_load(fw.fenecon_paket("10.0.0.5", [k for k, *_ in fw.FENECON_KANAELE], 'a"b'))
    assert len(data["rest"]) == len(fw.FENECON_KANAELE)
    assert data["rest"][0]["password"] == 'a"b'
    assert data["rest"][0]["sensor"][0]["value_template"] == "{{ value_json.value }}"


def test_fenecon_rollen_batterie_nur_paarweise():
    r = fw.fenecon_rollen(["GridBuyActiveEnergy", "GridSellActiveEnergy", "ProductionActiveEnergy", "EssDcChargeEnergy"])
    assert r == {"netzbezug": "uid:haglo_fenecon_netzbezug", "einspeisung": "uid:haglo_fenecon_einspeisung",
                 "solar": "uid:haglo_fenecon_pv_erzeugung"}


# ---------------------------------------------------------------- Energie-Dashboard
STATES = [
    zaehler("sensor.shellypro3em_total_active_energy", "Stromzähler Bezug"),
    zaehler("sensor.shellypro3em_total_active_returned_energy", "Stromzähler Einspeisung"),
    zaehler("sensor.wechselrichter_ertrag", "PV Ertrag gesamt"),
    zaehler("sensor.waschmaschine_energy", "Waschmaschine Energie"),
    zaehler("sensor.netz_leistung", "Netz Leistung", unit="W", dc="power", sc="measurement"),
]


def test_kandidaten_verwechseln_bezug_und_einspeisung_nicht():
    assert [s["entity_id"] for s in fw.kandidaten(STATES, "netzbezug")] == ["sensor.shellypro3em_total_active_energy"]
    assert [s["entity_id"] for s in fw.kandidaten(STATES, "einspeisung")] == ["sensor.shellypro3em_total_active_returned_energy"]
    assert [s["entity_id"] for s in fw.kandidaten(STATES, "solar")] == ["sensor.wechselrichter_ertrag"]
    assert fw.kandidaten(STATES, "batterie_laden") == []


def test_leistung_ist_kein_energiezaehler():
    assert not fw.ist_energiezaehler(STATES[-1])


def test_antwort_auf_rueckfrage_mit_mehreren_phasen():
    phasen = [zaehler(f"sensor.shellyem3_kanal_{x}_energy", "Energy") for x in "abc"]
    frage = fw.FRAGEN_ENERGIE["netzbezug"]
    antwort = ", ".join(fw.zaehler_text(p) for p in phasen[:2])
    assert fw.gewaehlt([{"frage": frage, "antwort": antwort}], "netzbezug", phasen) == \
        ["sensor.shellyem3_kanal_a_energy", "sensor.shellyem3_kanal_b_energy"]
    assert fw.gewaehlt([{"frage": frage, "antwort": fw.KEINER}], "netzbezug", phasen) == []
    assert fw.gewaehlt([], "netzbezug", phasen) is None


def test_neue_prefs_behalten_bestehendes():
    alt = {"energy_sources": [
        {"type": "grid", "flow_from": [{"stat_energy_from": "sensor.alt", "stat_cost": None, "number_energy_price": 0.32}],
         "flow_to": [], "cost_adjustment_day": 0.5, "unbekannt": 1},
        {"type": "gas", "stat_energy_from": "sensor.gas"}], "device_consumption": [{"stat_consumption": "sensor.wm"}]}
    neu = fw.neue_prefs(alt, {"einspeisung": ["sensor.e"], "solar": "sensor.pv", "batterie_laden": "sensor.bl"})
    grid = neu["energy_sources"][0]
    assert grid["flow_from"][0]["number_energy_price"] == 0.32 and grid["cost_adjustment_day"] == 0.5 and grid["unbekannt"] == 1
    assert grid["flow_to"] == [{"stat_energy_to": "sensor.e", "stat_compensation": None,
                                "entity_energy_price": None, "number_energy_price": None}]
    assert {"type": "gas", "stat_energy_from": "sensor.gas"} in neu["energy_sources"]
    assert {"type": "solar", "stat_energy_from": "sensor.pv", "config_entry_solar_forecast": None} in neu["energy_sources"]
    assert not any(s["type"] == "battery" for s in neu["energy_sources"])     # nur Laden, ohne Entladen: nichts
    assert "device_consumption" not in neu                                     # Verbraucher werden nicht angefasst
    assert alt["energy_sources"][0]["flow_to"] == []                           # Original unverändert


def test_neue_prefs_ohne_netz_legt_eine_netzquelle_an_und_nichts_doppelt():
    neu = fw.neue_prefs(None, {"netzbezug": ["sensor.a", "sensor.b"]})
    assert neu["energy_sources"][0]["type"] == "grid" and len(neu["energy_sources"][0]["flow_from"]) == 2
    nochmal = fw.neue_prefs(neu, {"netzbezug": ["sensor.a"]})
    assert len(nochmal["energy_sources"]) == 1 and len(nochmal["energy_sources"][0]["flow_from"]) == 2


def test_ersetzen_einer_falschen_rolle_behaelt_preis():
    alt = {"energy_sources": [{"type": "grid", "flow_from": [{"stat_energy_from": "sensor.falsch", "stat_cost": None,
                                                              "number_energy_price": 0.3, "entity_energy_price": None}],
                               "flow_to": [], "cost_adjustment_day": 0}]}
    neu = fw.ersetze_rolle(alt, "netzbezug", ["sensor.richtig"])
    assert neu["energy_sources"][0]["flow_from"] == [{"stat_energy_from": "sensor.richtig", "stat_cost": None,
                                                     "number_energy_price": 0.3, "entity_energy_price": None}]


def test_belegte_rollen():
    prefs = {"energy_sources": [{"type": "grid", "flow_from": [{"stat_energy_from": "sensor.a"}], "flow_to": []},
                                {"type": "battery", "stat_energy_from": "sensor.ent", "stat_energy_to": "sensor.lad"}]}
    assert fw.belegte_rollen(prefs) == {"netzbezug": "sensor.a", "batterie_entladen": "sensor.ent", "batterie_laden": "sensor.lad"}


# ---------------------------------------------------------------- Regeln für die KI
def test_regeln_deutsch_marketplace_kein_8123():
    r = " ".join(fw.regeln("2026.11.1", True, "fenecon einbinden"))
    assert "ausschließlich auf Deutsch" in r and "Einstellungen → Marketplace" in r
    assert "http://homeassistant.local" in r and "niemals :8123" in r
    assert "FENECON verbinden" in r and "Startseite" in r
    kurz = " ".join(fw.regeln("2026.10.0", False, "Licht an"))
    assert "homeassistant.local" not in kurz and "FENECON" not in kurz and "erst mit 2026.11" in kurz
