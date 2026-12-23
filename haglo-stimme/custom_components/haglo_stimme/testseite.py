"""Testseite „HAGLO Stimme“ in der HA-Seitenleiste: Sätze ausprobieren, bewerten, korrigieren.

Nur für Admins. Bewertungen liegen lokal in <config>/haglo_stimme/bewertungen.jsonl, nichts geht nach außen.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import conversation, panel_custom, websocket_api
from homeassistant.components.conversation.agent_manager import get_agent_manager
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.util import ulid

from .const import DOMAIN

PANEL_URL = "haglo-stimme"
STATIC_URL = "/haglo_stimme_static"
_FILE = "bewertungen.jsonl"


def _store(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(DOMAIN)) / _FILE


_LOG = "saetze.jsonl"


async def _log_sentence(hass: HomeAssistant, res: dict[str, Any]) -> None:
    """Jeden ausprobierten Satz lokal mitschreiben (auch ohne Bewertung), fürs Training. Bleibt auf dem Hub."""
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **{k: res.get(k) for k in (
        "text", "who", "intent", "dry_run", "actions", "raw_calls", "speech", "raw_speech", "error", "ms",
        "conversation_id", "history")}}
    if res.get("who") == "frija":
        row["house"] = res.get("house")

    def _write() -> None:
        path = Path(hass.config.path(DOMAIN)) / _LOG
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    try:
        await hass.async_add_executor_job(_write)
    except OSError:
        pass


async def async_setup_testseite(hass: HomeAssistant) -> None:
    data = hass.data.setdefault(DOMAIN, {})
    if data.get("panel"):
        return
    data["panel"] = True
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "www"), cache_headers=False)])
    await panel_custom.async_register_panel(
        hass, webcomponent_name="haglo-stimme-panel", frontend_url_path=PANEL_URL,
        module_url=f"{STATIC_URL}/panel.js?v={int(time.time())}", sidebar_title="HAGLO Stimme",
        sidebar_icon="mdi:account-voice", require_admin=True, config={})
    websocket_api.async_register_command(hass, ws_test)
    websocket_api.async_register_command(hass, ws_feedback)
    websocket_api.async_register_command(hass, ws_feedback_list)
    websocket_api.async_register_command(hass, ws_status)


@websocket_api.websocket_command({vol.Required("type"): "haglo_stimme/status"})
@websocket_api.require_admin
@callback
def ws_status(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    agent = hass.data.get(DOMAIN, {}).get("agent")
    if agent is None:
        connection.send_result(msg["id"], {"state": "missing"})
        return
    connection.send_result(msg["id"], {"state": agent.warm_state, "warm_ms": agent.warm_ms,
                                       "entities": agent.n_entities or len(agent.house()[0])})


def _ha_targets(hass: HomeAssistant, debug: dict) -> list[dict]:
    out = []
    targets = debug.get("targets") or {}
    intent_name = debug["intent"]["name"]
    for eid, t in targets.items():
        domain = eid.split(".")[0]
        # Nur echte Ziele: Sensoren schaltet HA nie, Heizungs-Befehle gehen nur an climate.
        if domain in ("sensor", "binary_sensor") and not intent_name.startswith("HassGet"):
            continue
        if intent_name.startswith("HassClimate") and domain != "climate":
            continue
        if not t.get("matched"):
            continue
        st = hass.states.get(eid)
        out.append({"action": debug["intent"]["name"], "entity_id": eid,
                    "name": st.attributes.get("friendly_name", eid) if st else eid,
                    "data": {k: v for k, v in (debug.get("slots") or {}).items() if k not in ("name", "area")},
                    "status": "would" if t.get("matched") else "rejected:not_matched"})
    if not out and debug.get("slots"):
        out.append({"action": debug["intent"]["name"], "entity_id": "", "name": ", ".join(
            f"{k}: {v}" for k, v in debug["slots"].items()), "data": {}, "status": "would"})
    return out


@websocket_api.websocket_command({
    vol.Required("type"): "haglo_stimme/test",
    vol.Required("text"): str,
    vol.Optional("dry_run", default=True): bool,
    vol.Optional("prefer_local", default=True): bool,
    vol.Optional("conversation_id"): vol.Any(str, None),
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_test(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    agent = hass.data.get(DOMAIN, {}).get("agent")
    if agent is None:
        connection.send_error(msg["id"], "not_ready", "HAGLO Stimme ist nicht eingerichtet")
        return
    text, dry_run = msg["text"].strip(), msg["dry_run"]
    conv_id = msg.get("conversation_id") or ulid.ulid_now()
    context = Context(user_id=connection.user.id)
    language = hass.config.language

    if msg["prefer_local"]:
        user_input = conversation.ConversationInput(
            text=text, context=context, conversation_id=conv_id, device_id=None, satellite_id=None,
            language=language, agent_id=conversation.HOME_ASSISTANT_AGENT)
        default = get_agent_manager(hass).default_agent
        t0 = time.perf_counter()
        if dry_run:
            debug = await default.async_debug_recognize(user_input) if default else None
            if debug and debug.get("match") and debug.get("source") != "trigger":
                res = {
                    "who": "ha", "dry_run": True, "conversation_id": conv_id, "text": text,
                    "intent": debug["intent"]["name"], "actions": _ha_targets(hass, debug),
                    "speech": "", "ms": round((time.perf_counter() - t0) * 1000)}
                await _log_sentence(hass, res)
                connection.send_result(msg["id"], res)
                return
        else:
            res = await conversation.async_converse(hass, text, None, context, language=language,
                                                    agent_id=conversation.HOME_ASSISTANT_AGENT)
            r = res.response
            if r.response_type != conversation.intent.IntentResponseType.ERROR or \
                    r.error_code not in (conversation.intent.IntentResponseErrorCode.NO_INTENT_MATCH,
                                         conversation.intent.IntentResponseErrorCode.NO_VALID_TARGETS):
                actions = [{"action": r.intent.intent_type if r.intent else "", "entity_id": s.entity_id,
                            "name": s.attributes.get("friendly_name", s.entity_id), "data": {}, "status": "done"}
                           for s in r.matched_states]
                res = {
                    "who": "ha", "dry_run": False, "conversation_id": conv_id, "text": text,
                    "intent": r.intent.intent_type if r.intent else None, "actions": actions,
                    "speech": (r.speech.get("plain") or {}).get("speech", ""),
                    "ms": round((time.perf_counter() - t0) * 1000)}
                await _log_sentence(hass, res)
                connection.send_result(msg["id"], res)
                return

    res = await agent.run(text, language, conv_id, context, dry_run=dry_run)
    res.update({"conversation_id": conv_id, "text": text})
    await _log_sentence(hass, res)
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command({
    vol.Required("type"): "haglo_stimme/feedback",
    vol.Required("entry"): dict,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_feedback(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "user": connection.user.name, **msg["entry"]}
    path = _store(hass)

    def _write() -> int:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return sum(1 for _ in path.open(encoding="utf-8"))

    count = await hass.async_add_executor_job(_write)
    connection.send_result(msg["id"], {"count": count})


@websocket_api.websocket_command({
    vol.Required("type"): "haglo_stimme/feedback_list",
    vol.Optional("all", default=False): bool,
})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_feedback_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection,
                           msg: dict[str, Any]) -> None:
    path = _store(hass)

    def _read() -> list[dict]:
        if not path.exists():
            return []
        rows = []
        for line in path.open(encoding="utf-8"):
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
        return rows

    rows = await hass.async_add_executor_job(_read)
    if not msg["all"]:
        rows = [{k: v for k, v in r.items() if k != "house"} for r in rows[-100:]]
    connection.send_result(msg["id"], {"rows": rows, "total": len(rows) if msg["all"] else None})
