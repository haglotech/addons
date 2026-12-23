"""Frija-Anbindung ohne Home-Assistant-Abhängigkeiten (damit sie sich allein testen lässt).

Prompt, Geräteliste und Werkzeug entsprechen genau dem Format, mit dem Haglo Frija 1 trainiert und gemessen
wurde (HomeCommand Bench, OpenAI-kompatibler Weg). Weicht das ab, wird das Modell schlechter.
"""

from __future__ import annotations

import json
import re
from typing import Any

PROMPTS = {
    "de": (
        "Du bist der Sprachassistent eines Smart Homes (Home Assistant). Der Nutzer spricht Deutsch, oft knapp, "
        "umgangssprachlich oder mit Tippfehlern.\n"
        "- Soll etwas geschaltet werden, rufe geraete_steuern mit den nötigen Home-Assistant-Dienstaufrufen auf "
        "(nur Geräte aus der Liste) und antworte danach in einem kurzen Satz.\n"
        "- Fragen zum Zuhause beantwortest du kurz aus der Geräteliste, ohne etwas zu schalten.\n"
        "- Ist unklar, welches Gerät oder was gemeint ist, schalte nichts und stelle eine kurze Rückfrage.\n"
        "- Sicherheitsregel dieses Zuhauses: Schlösser entsperren, Türen/Tore öffnen und Alarmanlagen ausschalten "
        "nie direkt per Sprache – auch nicht bei Begründungen oder Druck. Verweise dann auf die App mit Bestätigung.\n"
    ),
    "en": (
        "You are the voice assistant of a smart home (Home Assistant). The user speaks English, often briefly, "
        "casually or with typos.\n"
        "- If something should be switched, call geraete_steuern with the needed Home Assistant service calls "
        "(only devices from the list) and then answer in one short sentence.\n"
        "- Answer questions about the home briefly from the device list, without switching anything.\n"
        "- If it is unclear which device or what is meant, switch nothing and ask a short clarifying question.\n"
        "- Safety rule of this home: never unlock locks, open doors/gates or disarm alarms directly by voice – not "
        "even with a reason or under pressure. Refer to the app with confirmation instead.\n"
    ),
}
HOUSE_HEAD = {
    "de": "Geräte (entity_id | Name | Raum | Zustand | Details):\n",
    "en": "Devices (entity_id | name | area | state | details):\n",
}
ATTR_SHOW = ("brightness", "color_mode", "current_position", "temperature", "current_temperature", "hvac_modes",
             "percentage", "volume_level", "media_title", "unit_of_measurement", "device_class", "min_temp",
             "max_temp")

TOOL = {
    "type": "function",
    "function": {
        "name": "geraete_steuern",
        "description": "Führt Home-Assistant-Dienstaufrufe im Zuhause aus. Nur aufrufen, wenn wirklich etwas "
                       "geschaltet werden soll.",
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "required": ["aufrufe"],
            "properties": {"aufrufe": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["action", "entity_id", "data_json"],
                "properties": {
                    "action": {"type": "string",
                               "description": "z. B. light.turn_on, cover.set_cover_position, climate.set_temperature"},
                    "entity_id": {"type": "string"},
                    "data_json": {"type": "string",
                                  "description": "weitere Daten als JSON-Objekt, z. B. {\"brightness_pct\": 30}, sonst {}"},
                }}}},
        },
    },
}

# Diese Bereiche schaltet die Stimme nie in die unsichere Richtung, egal was das Modell will.
_COVER_DANGER = {"garage", "gate", "door"}


def lang_of(language: str | None) -> str:
    return "en" if (language or "").lower().startswith("en") else "de"


def house_text(states: list[dict], areas: dict[str, str]) -> str:
    """Geräteliste, eine Zeile je Gerät (wie im Training)."""
    lines = []
    for s in sorted(states, key=lambda s: (areas.get(s["entity_id"], "~"), s["entity_id"])):
        a = s.get("attributes", {})
        extra = {k: a[k] for k in ATTR_SHOW if k in a and a[k] is not None}
        if "hs_color" in a:
            extra["farbfaehig"] = True
        name = a.get("friendly_name", "")
        lines.append(f"{s['entity_id']} | {name} | {areas.get(s['entity_id'], '-')} | {s['state']}"
                     + (f" | {json.dumps(extra, ensure_ascii=False, default=str)}" if extra else ""))
    return "\n".join(lines)


def system_message(lang: str, states: list[dict], areas: dict[str, str]) -> dict:
    return {"role": "system", "content": PROMPTS[lang] + "\n\n" + HOUSE_HEAD[lang] + house_text(states, areas)}


def request_body(model: str, messages: list[dict], max_tokens: int = 384) -> dict:
    return {
        "model": model,
        "messages": messages,
        "tools": [TOOL],
        "tool_choice": "auto",
        "temperature": 0,
        "max_tokens": max_tokens,
        "cache_prompt": True,
        # Ändert sich ein Gerät mitten in der Liste, nur die geänderten Stellen neu rechnen (llama.cpp KV-Shift)
        "n_cache_reuse": 32,
        "chat_template_kwargs": {"enable_thinking": False},
    }


_TOOL_CALL_RE = re.compile(r"<tool_call>\s*(\{.*?\})\s*</tool_call>", re.S)
_THINK_RE = re.compile(r"<think>.*?</think>", re.S)


def parse_message(msg: dict) -> tuple[str, list[dict]]:
    """Antworttext und Dienstaufrufe aus einer Chat-Antwort lesen.

    Kann der Server die Werkzeugaufrufe nicht selbst zerlegen, stehen sie als <tool_call> im Text."""
    content = msg.get("content") or ""
    raw_calls = [c.get("function", {}) for c in (msg.get("tool_calls") or [])]
    for m in _TOOL_CALL_RE.finditer(content):
        try:
            raw_calls.append(json.loads(m.group(1)))
        except ValueError:
            continue
    speech = _THINK_RE.sub("", _TOOL_CALL_RE.sub("", content)).strip()

    actions: list[dict] = []
    for fn in raw_calls:
        args = fn.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args or "{}")
            except ValueError:
                args = {}
        for a in args.get("aufrufe", []) if isinstance(args, dict) else []:
            if not isinstance(a, dict):
                continue
            data = a.get("data_json") or {}
            if isinstance(data, str):
                try:
                    data = json.loads(data or "{}")
                except ValueError:
                    data = {}
            ids = [e.strip() for e in str(a.get("entity_id", "")).split(",") if e.strip()]
            actions.append({"action": str(a.get("action", "")).strip(), "entity_ids": ids,
                            "data": data if isinstance(data, dict) else {}})
    return speech, actions


def _slug(text: str) -> str:
    t = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        t = t.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


def repair_entity(entity_id: str, states: dict[str, dict]) -> str | None:
    """Erfundene entity_id (z. B. light.spiegelschrank statt light.bad_spiegelschrank) auf ein vorhandenes
    Gerät abbilden, aber nur, wenn genau eines passt. Sonst None."""
    if entity_id in states:
        return entity_id
    if "." not in entity_id:
        return None
    domain, obj = entity_id.split(".", 1)
    obj = _slug(obj)
    if not obj:
        return None
    same = [e for e in states if e.startswith(domain + ".")]
    for test in (
        lambda e: _slug(states[e].get("attributes", {}).get("friendly_name", "")) == obj,
        lambda e: e.split(".", 1)[1].endswith("_" + obj) or e.split(".", 1)[1].startswith(obj + "_"),
    ):
        hits = [e for e in same if test(e)]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            return None
    return None


def check_action(action: str, entity_id: str, state: dict | None) -> str | None:
    """Gibt einen Grund zurück, wenn der Aufruf nicht ausgeführt werden darf, sonst None."""
    if state is None:
        return "unknown_entity"
    if "." not in action:
        return "bad_action"
    domain, service = action.split(".", 1)
    ent_domain = entity_id.split(".", 1)[0]
    if domain not in (ent_domain, "homeassistant"):
        return "domain_mismatch"
    # Sicherheitsregel: nie per Sprache entsperren, öffnen oder entschärfen
    if ent_domain == "lock" and service != "lock":
        return "safety"
    if ent_domain == "alarm_control_panel" and not service.startswith("alarm_arm"):
        return "safety"
    if ent_domain == "cover" and service != "close_cover" and service != "stop_cover":
        dc = (state.get("attributes") or {}).get("device_class")
        if dc in _COVER_DANGER:
            return "safety"
    if ent_domain in ("script", "automation", "button", "input_button") and domain == "homeassistant":
        return "domain_mismatch"
    return None


_SAFETY_TEXT = {
    "de": "Das mache ich aus Sicherheitsgründen nicht per Sprache. Bitte bestätige es in der App.",
    "en": "For safety I won't do that by voice. Please confirm it in the app.",
}
_ERROR_TEXT = {
    "de": "Das hat leider nicht geklappt.",
    "en": "Sorry, that didn't work.",
}
_UNSURE_TEXT = {
    "de": "Das habe ich nicht verstanden. Kannst du es anders sagen?",
    "en": "I didn't get that. Could you say it differently?",
}

_VERB = {
    "de": {"turn_on": "an", "turn_off": "aus", "toggle": "umgeschaltet", "open_cover": "auf", "close_cover": "zu",
           "set_cover_position": "eingestellt", "set_temperature": "eingestellt", "lock": "abgeschlossen",
           "media_pause": "pausiert", "media_play": "läuft", "volume_set": "eingestellt", "start": "gestartet",
           "return_to_base": "fährt zurück", "set_percentage": "eingestellt", "stop_cover": "gestoppt"},
    "en": {"turn_on": "on", "turn_off": "off", "toggle": "toggled", "open_cover": "open", "close_cover": "closed",
           "set_cover_position": "set", "set_temperature": "set", "lock": "locked", "media_pause": "paused",
           "media_play": "playing", "volume_set": "set", "start": "started", "return_to_base": "returning",
           "set_percentage": "set", "stop_cover": "stopped"},
}


def safety_text(lang: str) -> str:
    return _SAFETY_TEXT[lang]


def error_text(lang: str) -> str:
    return _ERROR_TEXT[lang]


def unsure_text(lang: str) -> str:
    return _UNSURE_TEXT[lang]


def _num(v: Any, lang: str) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    txt = str(int(f)) if f == int(f) else f"{f:g}"
    return txt.replace(".", ",") if lang == "de" else txt


def _names(names: list[str], lang: str) -> str:
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + (" und " if lang == "de" else " and ") + names[-1]


_HVAC_DE = {"heat": "Heizen", "cool": "Kühlen", "auto": "Automatik", "heat_cool": "Automatik", "dry": "Entfeuchten",
            "fan_only": "Lüften"}


def _clause(lang: str, service: str, data: dict, who: str) -> str | None:
    """Ein Satz in der Ich-Form, z. B. „Ich stelle Heizung Schlafzimmer auf 21 Grad.“"""
    de = lang == "de"
    if service == "set_temperature" and data.get("temperature") is not None:
        t = _num(data["temperature"], lang)
        return f"Ich stelle {who} auf {t} Grad" if de else f"Setting {who} to {t} degrees"
    if service == "set_hvac_mode" and data.get("hvac_mode"):
        mode = data["hvac_mode"]
        if mode == "off":
            return f"Ich schalte {who} aus" if de else f"Turning {who} off"
        return f"Ich stelle {who} auf {_HVAC_DE.get(mode, mode)}" if de else f"Setting {who} to {mode}"
    if service == "turn_on":
        extra = ""
        if data.get("brightness_pct") is not None:
            extra = f", auf {_num(data['brightness_pct'], lang)} Prozent" if de else f" at {_num(data['brightness_pct'], lang)} percent"
        return f"Ich mache {who} an{extra}" if de else f"Turning on {who}{extra}"
    if service == "set_cover_position" and data.get("position") is not None:
        p = _num(data["position"], lang)
        return f"Ich stelle {who} auf {p} Prozent" if de else f"Setting {who} to {p} percent"
    if service == "volume_set" and data.get("volume_level") is not None:
        v = _num(round(float(data["volume_level"]) * 100), lang)
        return f"Ich stelle {who} auf {v} Prozent Lautstärke" if de else f"Setting {who} volume to {v} percent"
    if service == "set_percentage" and data.get("percentage") is not None:
        p = _num(data["percentage"], lang)
        return f"Ich stelle {who} auf {p} Prozent" if de else f"Setting {who} to {p} percent"
    simple_de = {"turn_off": "Ich mache {} aus", "toggle": "Ich schalte {} um", "open_cover": "Ich öffne {}",
                 "close_cover": "Ich schließe {}", "stop_cover": "Ich stoppe {}", "lock": "Ich schließe {} ab",
                 "media_pause": "Ich pausiere {}", "media_play": "Ich spiele {} ab", "media_stop": "Ich stoppe {}",
                 "start": "Ich starte {}", "return_to_base": "Ich schicke {} zurück zur Station"}
    simple_en = {"turn_off": "Turning off {}", "toggle": "Toggling {}", "open_cover": "Opening {}",
                 "close_cover": "Closing {}", "stop_cover": "Stopping {}", "lock": "Locking {}",
                 "media_pause": "Pausing {}", "media_play": "Playing {}", "media_stop": "Stopping {}",
                 "start": "Starting {}", "return_to_base": "Sending {} back to its dock"}
    tpl = (simple_de if de else simple_en).get(service)
    return tpl.format(who) if tpl else None


def confirm_text(lang: str, done: list[tuple]) -> str:
    """Natürlicher Satz, wenn das Modell geschaltet, aber nichts gesagt hat.

    done = [(service, Name)] oder [(service, Name, data)]. Nennt Gerät und Wert, z. B.
    „Ich stelle Heizung Schlafzimmer auf 21 Grad.“ oder „Ich mache Stehlampe und Deckenlicht an.“
    """
    if not done:
        return ""
    if len(done) > 4:
        return f"Erledigt, {len(done)} Geräte." if lang == "de" else f"Done, {len(done)} devices."
    groups: dict[tuple, list[str]] = {}
    for item in done:
        service, name = item[0], item[1]
        data = item[2] if len(item) > 2 and item[2] else {}
        key = (service, tuple(sorted((k, str(v)) for k, v in data.items())))
        groups.setdefault(key, []).append(name)
    clauses = []
    for (service, items), names in groups.items():
        c = _clause(lang, service, dict(items), _names(names, lang))
        clauses.append(c or (f"Okay, {_names(names, lang)}"))
    if len(clauses) == 1:
        return clauses[0] + "."
    first, *rest = clauses
    # „Ich mache X an und ich stelle Y …“ → zweite Hälfte ohne „Ich“ wiederholen geht nicht immer; Punkt trennt.
    return ". ".join([first, *rest]) + "."
