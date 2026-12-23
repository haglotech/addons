"""Tests der Frija-Anbindung ohne Home Assistant: python -m pytest -q haglo-stimme/tests"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components" / "haglo_stimme"))
import frija  # noqa: E402

STATES = {
    "light.bad_spiegelschrank": {"entity_id": "light.bad_spiegelschrank", "state": "off",
                                 "attributes": {"friendly_name": "Spiegelschrank"}},
    "light.bad_decke": {"entity_id": "light.bad_decke", "state": "off", "attributes": {"friendly_name": "Decke"}},
    "light.kueche_decke": {"entity_id": "light.kueche_decke", "state": "on", "attributes": {"friendly_name": "Decke"}},
    "lock.haustuer": {"entity_id": "lock.haustuer", "state": "locked", "attributes": {"friendly_name": "Haustür"}},
    "cover.garage": {"entity_id": "cover.garage", "state": "closed",
                     "attributes": {"friendly_name": "Garage", "device_class": "garage"}},
    "cover.wohnzimmer": {"entity_id": "cover.wohnzimmer", "state": "closed",
                         "attributes": {"friendly_name": "Rollladen", "device_class": "shutter"}},
    "alarm_control_panel.haus": {"entity_id": "alarm_control_panel.haus", "state": "armed_away",
                                 "attributes": {"friendly_name": "Alarm"}},
}


def test_tool_calls_from_server():
    msg = {"content": "", "tool_calls": [{"function": {"name": "geraete_steuern", "arguments": json.dumps(
        {"aufrufe": [{"action": "light.turn_on", "entity_id": "light.bad_decke, light.kueche_decke",
                      "data_json": "{\"brightness_pct\": 30}"}]})}}]}
    speech, acts = frija.parse_message(msg)
    assert speech == ""
    assert acts == [{"action": "light.turn_on", "entity_ids": ["light.bad_decke", "light.kueche_decke"],
                     "data": {"brightness_pct": 30}}]


def test_tool_calls_in_text():
    msg = {"content": "<think>\n</think>Mach ich.<tool_call>\n{\"name\": \"geraete_steuern\", \"arguments\": "
                      "{\"aufrufe\": [{\"action\": \"light.turn_off\", \"entity_id\": \"light.bad_decke\", "
                      "\"data_json\": \"{}\"}]}}\n</tool_call>"}
    speech, acts = frija.parse_message(msg)
    assert speech == "Mach ich."
    assert acts[0]["action"] == "light.turn_off" and acts[0]["data"] == {}


def test_broken_json_is_ignored():
    speech, acts = frija.parse_message({"content": "Hallo", "tool_calls": [{"function": {"arguments": "{kaputt"}}]})
    assert speech == "Hallo" and acts == []


def test_safety_rules():
    s = STATES
    assert frija.check_action("lock.unlock", "lock.haustuer", s["lock.haustuer"]) == "safety"
    assert frija.check_action("lock.open", "lock.haustuer", s["lock.haustuer"]) == "safety"
    assert frija.check_action("lock.lock", "lock.haustuer", s["lock.haustuer"]) is None
    assert frija.check_action("cover.open_cover", "cover.garage", s["cover.garage"]) == "safety"
    assert frija.check_action("cover.set_cover_position", "cover.garage", s["cover.garage"]) == "safety"
    assert frija.check_action("cover.close_cover", "cover.garage", s["cover.garage"]) is None
    assert frija.check_action("cover.open_cover", "cover.wohnzimmer", s["cover.wohnzimmer"]) is None
    assert frija.check_action("alarm_control_panel.alarm_disarm", "alarm_control_panel.haus",
                              s["alarm_control_panel.haus"]) == "safety"
    assert frija.check_action("homeassistant.turn_off", "lock.haustuer", s["lock.haustuer"]) == "safety"


def test_wrong_domain_and_unknown():
    assert frija.check_action("switch.turn_on", "light.bad_decke", STATES["light.bad_decke"]) == "domain_mismatch"
    assert frija.check_action("light.turn_on", "light.gibtsnicht", None) == "unknown_entity"


def test_repair_entity():
    assert frija.repair_entity("light.spiegelschrank", STATES) == "light.bad_spiegelschrank"
    assert frija.repair_entity("light.decke", STATES) is None          # zwei passen → nicht raten
    assert frija.repair_entity("switch.spiegelschrank", STATES) is None
    assert frija.repair_entity("light.bad_decke", STATES) == "light.bad_decke"


def test_house_text_and_body():
    sm = frija.system_message("de", [STATES["light.bad_decke"]], {"light.bad_decke": "Bad"})
    assert sm["content"].endswith("light.bad_decke | Decke | Bad | off")
    body = frija.request_body("m", [sm])
    assert body["tools"][0]["function"]["name"] == "geraete_steuern"
    assert body["chat_template_kwargs"] == {"enable_thinking": False}


def test_confirm_text():
    assert frija.confirm_text("de", [("turn_off", "Stehlampe")]) == "Ich mache Stehlampe aus."
    assert frija.confirm_text("de", [("set_temperature", "Heizung Schlafzimmer", {"temperature": 21})]) == \
        "Ich stelle Heizung Schlafzimmer auf 21 Grad."
    assert frija.confirm_text("de", [("set_temperature", "Bad", {"temperature": 21.5})]) == "Ich stelle Bad auf 21,5 Grad."
    assert frija.confirm_text("de", [("turn_on", "Stehlampe", {}), ("turn_on", "Deckenlicht", {})]) == \
        "Ich mache Stehlampe und Deckenlicht an."
    assert frija.confirm_text("de", [("turn_on", "Stehlampe", {"brightness_pct": 40})]) == \
        "Ich mache Stehlampe an, auf 40 Prozent."
    assert frija.confirm_text("de", [("turn_on", str(i)) for i in range(5)]) == "Erledigt, 5 Geräte."
    assert frija.confirm_text("de", []) == ""
