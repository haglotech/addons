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
    neu = fw.neue_prefs(alt, {"einspeisung": ["sensor.e"], "solar": "sensor.pv", "batterie_laden": "sensor.bl"}, flach=False)
    grid = neu["energy_sources"][0]
    assert grid["flow_from"][0]["number_energy_price"] == 0.32 and grid["cost_adjustment_day"] == 0.5 and grid["unbekannt"] == 1
    assert grid["flow_to"] == [{"stat_energy_to": "sensor.e", "stat_compensation": None,
                                "entity_energy_price": None, "number_energy_price": None}]
    assert {"type": "gas", "stat_energy_from": "sensor.gas"} in neu["energy_sources"]
    assert {"type": "solar", "stat_energy_from": "sensor.pv", "config_entry_solar_forecast": None} in neu["energy_sources"]
    assert not any(s["type"] == "battery" for s in neu["energy_sources"])     # nur Laden, ohne Entladen: nichts
    assert "device_consumption" not in neu                                     # Verbraucher werden nicht angefasst
    assert alt["energy_sources"][0]["flow_to"] == []                           # Original unverändert


def test_neue_prefs_altes_format_ohne_netz_legt_eine_netzquelle_an_und_nichts_doppelt():
    neu = fw.neue_prefs(None, {"netzbezug": ["sensor.a", "sensor.b"]}, flach=False)
    assert neu["energy_sources"][0]["type"] == "grid" and len(neu["energy_sources"][0]["flow_from"]) == 2
    nochmal = fw.neue_prefs(neu, {"netzbezug": ["sensor.a"]}, flach=False)
    assert len(nochmal["energy_sources"]) == 1 and len(nochmal["energy_sources"][0]["flow_from"]) == 2


def test_ersetzen_einer_falschen_rolle_behaelt_preis():
    alt = {"energy_sources": [{"type": "grid", "flow_from": [{"stat_energy_from": "sensor.falsch", "stat_cost": None,
                                                              "number_energy_price": 0.3, "entity_energy_price": None}],
                               "flow_to": [], "cost_adjustment_day": 0}]}
    neu = fw.ersetze_rolle(alt, "netzbezug", ["sensor.richtig"], flach=False)
    assert neu["energy_sources"][0]["flow_from"] == [{"stat_energy_from": "sensor.richtig", "stat_cost": None,
                                                     "number_energy_price": 0.3, "entity_energy_price": None}]


def test_belegte_rollen():
    prefs = {"energy_sources": [{"type": "grid", "flow_from": [{"stat_energy_from": "sensor.a"}], "flow_to": []},
                                {"type": "battery", "stat_energy_from": "sensor.ent", "stat_energy_to": "sensor.lad"}]}
    assert fw.belegte_rollen(prefs) == {"netzbezug": ["sensor.a"], "batterie_entladen": "sensor.ent", "batterie_laden": "sensor.lad"}


# So speichert Home Assistant 2026.11 das Energie-Dashboard (flach, je Netz-Verbindung ein Eintrag) – Aufbau wie auf
# Jonas' Hub am 04.12.2026, Namen geändert
FLACH = {"energy_sources": [
    {"type": "grid", "stat_energy_from": "sensor.netz_bezug", "stat_energy_to": "sensor.netz_einspeisung", "cost_adjustment_day": 0,
     "number_energy_price": None, "stat_compensation": None, "stat_cost": None, "entity_energy_price": None,
     "entity_energy_price_export": None, "number_energy_price_export": None},
    {"type": "solar", "stat_energy_from": "sensor.pv", "config_entry_solar_forecast": None},
    {"type": "battery", "stat_energy_from": "sensor.ent", "stat_energy_to": "sensor.lad",
     "power_config": {"stat_rate": "sensor.akku_w"}, "stat_soc": "sensor.akku_soc", "capacity": 2.56, "stat_rate": "sensor.akku_w"}],
    "device_consumption": [{"stat_consumption": "sensor.kaffee"}]}


def test_flaches_format_wird_erkannt_und_gelesen():
    assert fw.einheitlich(FLACH, "2026.11.3")
    assert not fw.einheitlich({"energy_sources": [{"type": "grid", "flow_from": [], "flow_to": []}]}, "2026.11.3")
    assert fw.einheitlich(None, "2026.11.3") and not fw.einheitlich(None, "2025.6.1")
    assert fw.belegte_rollen(FLACH) == {"netzbezug": ["sensor.netz_bezug"], "einspeisung": ["sensor.netz_einspeisung"],
                                        "solar": "sensor.pv", "batterie_entladen": "sensor.ent", "batterie_laden": "sensor.lad"}


def test_flaches_format_neue_verbindung_je_zaehler_und_bestehendes_bleibt():
    neu = fw.neue_prefs(FLACH, {"netzbezug": ["sensor.phase_a", "sensor.netz_bezug"]})
    grids = [s for s in neu["energy_sources"] if s["type"] == "grid"]
    assert len(grids) == 2 and grids[0] == FLACH["energy_sources"][0]
    assert grids[1]["stat_energy_from"] == "sensor.phase_a" and grids[1]["stat_energy_to"] is None
    assert "flow_from" not in grids[1] and grids[1]["cost_adjustment_day"] == 0.0
    assert neu["energy_sources"][3]["power_config"] == {"stat_rate": "sensor.akku_w"}       # Batterie unverändert
    assert neu["energy_sources"][2] == FLACH["energy_sources"][1]


def test_flaches_format_fuellt_freien_platz():
    nur_bezug = {"energy_sources": [dict(FLACH["energy_sources"][0], stat_energy_to=None)]}
    neu = fw.neue_prefs(nur_bezug, {"einspeisung": ["sensor.e"]})
    assert len(neu["energy_sources"]) == 1 and neu["energy_sources"][0]["stat_energy_to"] == "sensor.e"


def test_flaches_format_ersetzen_drei_phasen_durch_gesamtzaehler():
    drei = {"energy_sources": [dict(FLACH["energy_sources"][0], stat_energy_from=f"sensor.p{i}", stat_energy_to=None,
                                    number_energy_price=0.3 if i == 0 else None) for i in range(3)]}
    neu = fw.ersetze_rolle(drei, "netzbezug", ["sensor.gesamt"])
    assert len(neu["energy_sources"]) == 1
    assert neu["energy_sources"][0]["stat_energy_from"] == "sensor.gesamt" and neu["energy_sources"][0]["number_energy_price"] == 0.3


# ---------------------------------------------------------------- Regeln für die KI
def test_regeln_deutsch_marketplace_kein_8123():
    r = " ".join(fw.regeln("2026.11.1", True, "fenecon einbinden"))
    assert "ausschließlich auf Deutsch" in r and "Einstellungen → Marketplace" in r
    assert "http://homeassistant.local" in r and "niemals :8123" in r
    assert "FENECON verbinden" in r and "Startseite" in r
    kurz = " ".join(fw.regeln("2026.10.0", False, "Licht an"))
    assert "homeassistant.local" not in kurz and "FENECON" not in kurz and "erst mit 2026.11" in kurz


# ---------------------------------------------------------------- Hinweise: der Server nimmt höchstens 3 mit je 400 Zeichen
def test_hinweise_passen_immer_zum_server():
    karten = ("Zusatzkarten: installiert sind mangfall-cards, power-flow-card-plus, mini-graph-card, apexcharts-card, "
              "bubble-card, mushroom, button-card. HACS: ja. Energie-Dashboard eingerichtet: ja.")
    yaml = "Die App hat noch keinen Zugriff auf die Konfigurationsdateien. " * 6
    for version, haglo, wish in [("2026.11.3", True, "FENECON verbinden 192.168.178.48 und Energie-Dashboard"),
                                 ("2026.10.0", False, "Licht an"), (None, True, "pv speicher")]:
        alle = [karten, "Unter 192.168.178.48 ist noch kein Gerät eingerichtet.", yaml] + fw.regeln(version, haglo, wish)
        h = fw.hinweise_packen(alle)
        assert 1 <= len(h) <= fw.MAX_HINWEISE and all(len(x) <= fw.MAX_HINWEIS_LAENGE for x in h)
        assert h[0].startswith("Zusatzkarten")                      # Wichtigstes zuerst
        assert "ausschließlich auf Deutsch" in " ".join(h)


def test_regeln_passen_ohne_ausnahmefaelle_vollstaendig():
    karten = "Zusatzkarten: installiert sind mangfall-cards. HACS: nein. Energie-Dashboard eingerichtet: nein."
    regeln = fw.regeln("2026.11.3", True, "Zeig mir den Speicher im Dashboard")
    h = " ".join(fw.hinweise_packen([karten] + regeln))
    assert all(" ".join(r.split()) in h for r in regeln)


def test_dashboard_wiederherstellen_erkennen():
    for w in ["ich habe die übersicht aus haglo assist mit den mangfall karten geööscjht wbiett ewieder hinzufügen",
              "Ich habe mein Dashboard gelöscht, bitte wiederherstellen", "Der Reiter Zisterne fehlt, bitte wieder einfügen"]:
        assert fw.welches(w) == "wiederherstellen", w
    for w in ["Licht wieder an", "Füge im Dashboard einen Lichtschalter hinzu", "lösche den Reiter Zisterne"]:
        assert fw.welches(w) != "wiederherstellen", w
    assert fw.welches("Meine Räume sind weg, bitte die alte Startseite zurück") == "startseite_zurueck"


# ---------------------------------------------------------------- Persona-Test 10.12.2026: Fragen zu Haglo Assist selbst
import fachwissen as _fw  # noqa: E402


def test_produkt_erkennt_eigene_themen():
    p = _fw.produkt
    assert p("Wie bekomme ich meine Lampen in Alexa?") == "sprache"
    assert p("Geht das auch mit Apple Home und Google Home?") is None or p("Geht das auch mit Apple Home und Google Home?") == "sprache"
    assert p("Kann ich Haglo mit Google Home verbinden?") == "sprache"
    assert p("Wie kann ich von unterwegs auf mein Zuhause zugreifen?") == "fern"
    assert p("Was kostet Assist PRO und wie kann ich kündigen?") == "abo"
    assert p("Was passiert mit meinen Backups wenn ich kündige?") == "backup"
    assert p("Welche Daten schickst du an euren Server?") == "daten"
    assert p("Was ist der Wächter?") == "waechter"
    assert p("Was kannst du?") == "koennen"
    assert p("Mein Gerät blinkt gelb und weiß, ist das kaputt?") == "hub"


def test_produkt_laesst_befehle_und_fremdes_in_ruhe():
    p = _fw.produkt
    assert p("Schalte die Alexa-Steckdose aus") is None
    assert p("Licht im Wohnzimmer an") is None
    assert p("Die Lampe im Bad blinkt rot, warum?") is None
    assert p("Mach ein Backup") is None
    assert p("Wie warm ist es im Bad?") is None


def test_produkt_text_nennt_nie_home_assistant_cloud():
    m = {"plan": {"plan_name": "Lite", "level": "lite", "subscription": {}}, "remote": {"allowed": False},
         "voice": {"enabled": False}, "backup": {"settings": {"cloud_target": False}}}
    for t in ("sprache", "fern", "abo", "backup", "daten", "waechter", "koennen", "hub"):
        text = _fw.produkt_text(t, m)
        assert "Home Assistant Cloud" not in text and "Nabu" not in text and text
    assert "#karte:remote" in _fw.produkt_text("fern", m) and "PRO" in _fw.produkt_text("fern", m)
    assert "1 GB" in _fw.produkt_text("backup", m) and "nie von allein" in _fw.produkt_text("backup", m)
    assert "kuendigen" in _fw.produkt_text("abo", m)


def test_produkt_text_zeigt_echte_adresse():
    m = {"plan": {"plan_name": "Pro"}, "remote": {"allowed": True, "connected": True, "url": "https://abc.home.haglotech.com"}}
    assert "https://abc.home.haglotech.com" in _fw.produkt_text("fern", m)


def test_regeln_verbieten_home_assistant_cloud():
    hints = _fw.hinweise_packen(_fw.regeln("2026.12.1", True, "wie komme ich von unterwegs drauf"))
    assert any("Nie Home Assistant Cloud" in h for h in hints)


def test_speicher_ladestand_lokal():
    import local_ai
    st = [{"entity_id": "sensor.marstek_speicher_battery_soc", "state": "7", "attributes": {"unit_of_measurement": "%",
           "device_class": "battery", "friendly_name": "Marstek Speicher Ladestand"}},
          {"entity_id": "sensor.marstek_speicher_power", "state": "0", "attributes": {"unit_of_measurement": "W", "device_class": "power"}},
          {"entity_id": "sensor.handy_battery_level", "state": "80", "attributes": {"unit_of_measurement": "%", "device_class": "battery",
           "friendly_name": "Handy Akku"}}]
    assert local_ai.soc_answer("Wie voll ist mein Speicher?", st) == "Marstek Speicher Ladestand: 7 %."
    assert local_ai.soc_answer("Wie voll ist mein Speicher und reicht er bis morgen früh?", st) == ""
    assert local_ai.soc_answer("Wie warm ist es im Bad?", st) is None


def test_speicher_zwei_werte_und_thermostate():
    """Jonas' Hub 10.12.: Marstek meldet „Battery Percentage“ und „Ladestand Speicher“, dazu Heizungs-Batterien."""
    import local_ai
    bat = {"unit_of_measurement": "%", "device_class": "battery"}
    st = [{"entity_id": "sensor.heizung_bad_batterie", "state": "95", "attributes": {**bat, "friendly_name": "Heizung Bad Batterie"}},
          {"entity_id": "sensor.hame_energy_hmj_2_x_battery_percentage", "state": "18",
           "attributes": {**bat, "friendly_name": "Marstek Speicher Battery Percentage"}},
          {"entity_id": "sensor.hame_energy_hmj_2_x_host_battery_soc", "state": "18", "attributes": {**bat, "friendly_name": "Ladestand Speicher"}}]
    assert local_ai.soc_answer("Wie voll ist mein Speicher?", st) == "Ladestand Speicher: 18 %."


def _preis_sensor(**attrs):
    return [{"entity_id": "sensor.strompreis_dynamisch", "state": "0.24",
             "attributes": {"unit_of_measurement": "€/kWh", "friendly_name": "Strompreis", **attrs}}]


def test_strompreis_guenstigste_stunde():
    import time
    import local_ai
    today = [0.24, 0.23, 0.22, 0.22, 0.23, 0.25, 0.29, 0.34, 0.36, 0.33, 0.29, 0.26, 0.24, 0.22, 0.21, 0.23, 0.27, 0.33, 0.38, 0.37, 0.33, 0.3, 0.27, 0.25]
    tomorrow = [0.25] * 13 + [0.14] + [0.25] * 10
    st = _preis_sensor(today=today, tomorrow=tomorrow)
    zehn = time.mktime((2026, 12, 10, 10, 0, 0, 0, 0, -1))
    a = local_ai.price_answer("Wann ist Strom heute am günstigsten?", st, now=zehn)
    assert a.startswith("Heute ist Strom am günstigsten um 14 Uhr mit 0,21 €/kWh") and "Gerade kostet er 0,24 €/kWh" in a
    b = local_ai.price_answer("Wann ist der Strom morgen am billigsten?", st, now=zehn)
    assert b.startswith("Morgen am günstigsten: 13 Uhr mit 0,14 €/kWh")
    abends = time.mktime((2026, 12, 10, 21, 0, 0, 0, 0, -1))
    c = local_ai.price_answer("Wann ist Strom heute am günstigsten?", st, now=abends)
    assert "Morgen am günstigsten: 13 Uhr" in c          # spät am Tag gleich den nächsten Tag dazu
    assert local_ai.price_answer("Wie warm ist es im Bad?", st) is None
    assert local_ai.price_answer("Wann ist Strom heute am günstigsten?", _preis_sensor()) is None   # ohne Stundenpreise → Cloud


def test_strompreis_nordpool_rohdaten():
    import time
    import local_ai
    raw = [{"start": f"2026-12-10T{h:02d}:00:00+01:00", "end": "", "value": 30.0 - (h == 3) * 10} for h in range(24)]
    st = [{"entity_id": "sensor.nordpool", "state": "30.0", "attributes": {"unit_of_measurement": "ct/kWh", "raw_today": raw}}]
    a = local_ai.price_answer("Wann ist Strom heute am günstigsten?", st, now=time.mktime((2026, 12, 10, 1, 0, 0, 0, 0, -1)))
    assert a.startswith("Heute ist Strom am günstigsten um 3 Uhr mit 20,0 ct/kWh")


def test_nabu_casa_frage_lokal():
    for w in ("Brauche ich Nabu Casa?", "Ist Home Assistant Cloud besser?", "Brauche ich die HA Cloud noch?"):
        assert _fw.produkt(w) == "nabu", w
    t = _fw.produkt_text("nabu", {"plan": {"plan_name": "Lite"}, "remote": {"allowed": False}})
    assert t.startswith("Nein") and "ab PRO (du hast gerade Lite)" in t and "#karte:plan" in t


def test_speicher_mit_anderer_frage_geht_weiter():
    """Live-Check 10.12.: „PV gerade und wie voll ist der Speicher?“ wurde lokal nur zur Hälfte beantwortet."""
    import local_ai
    st = [{"entity_id": "sensor.speicher_soc", "state": "18", "attributes": {"unit_of_measurement": "%", "device_class": "battery",
           "friendly_name": "Ladestand Speicher"}}]
    assert local_ai.soc_answer("Wie viel Strom liefert die PV-Anlage gerade und wie voll ist der Speicher?", st) is None
    assert local_ai.soc_answer("Wie voll ist mein Speicher?", st) == "Ladestand Speicher: 18 %."
