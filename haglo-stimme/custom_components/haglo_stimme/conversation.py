"""Konversations-Agent HAGLO Stimme: Sätze gehen lokal an Frija, Schalten geschieht in Home Assistant."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Literal

import aiohttp

from homeassistant.components import conversation
from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import MATCH_ALL
from homeassistant.core import Context, Event, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import intent
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import ulid

from . import energie, frija
from .const import (CONF_MODEL, CONF_TIMEOUT, CONF_URL, CONF_WARM, DEFAULT_MODEL, DEFAULT_TIMEOUT, DOMAIN,
                    HISTORY_TTL, HISTORY_TURNS)

_LOGGER = logging.getLogger(__name__)
_WARM_DELAY = 3.0
_WARM_RETRY = 30.0
_COLD_TIMEOUT = 600


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    agent = HagloStimmeAgent(hass, entry)
    hass.data.setdefault(DOMAIN, {})["agent"] = agent
    async_add_entities([agent])


class HagloStimmeAgent(conversation.ConversationEntity):
    """Lokaler Sprachassistent mit Haglo Frija."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_features = conversation.ConversationEntityFeature.CONTROL

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = dr.DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name="HAGLO Stimme",
                                               manufacturer="HAGLO", model="Haglo Frija")
        self._history: dict[str, tuple[float, list[dict]]] = {}
        self._warm_handle: asyncio.TimerHandle | None = None
        self._warm_task: asyncio.Task | None = None
        self._unsub_state = None
        # Zustand für die Testseite: cold (noch nie vorgerechnet), warming, ready, error
        self.warm_state = "cold"
        self.warm_ms: int | None = None
        self.n_entities = 0

    # -- Einstellungen -------------------------------------------------------------------------------------
    @property
    def _opts(self) -> dict[str, Any]:
        return {**self.entry.data, **self.entry.options}

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        return MATCH_ALL

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        conversation.async_set_agent(self.hass, self.entry, self)
        if self._opts.get(CONF_WARM, True):
            self._unsub_state = async_track_state_change_event(self.hass, MATCH_ALL, self._on_state)
            self._schedule_warm()

    async def async_will_remove_from_hass(self) -> None:
        conversation.async_unset_agent(self.hass, self.entry)
        if self._unsub_state:
            self._unsub_state()
        self._stop_warm()
        await super().async_will_remove_from_hass()

    # -- Geräteliste ---------------------------------------------------------------------------------------
    def house(self) -> tuple[list[dict], dict[str, str]]:
        ents = er.async_get(self.hass)
        devs = dr.async_get(self.hass)
        areas = ar.async_get(self.hass)
        states, area_of = [], {}
        for st in self.hass.states.async_all():
            eid = st.entity_id
            if not async_should_expose(self.hass, conversation.DOMAIN, eid):
                continue
            states.append({"entity_id": eid, "state": st.state, "attributes": dict(st.attributes)})
            entry = ents.async_get(eid)
            area_id = None
            if entry:
                area_id = entry.area_id
                if not area_id and entry.device_id and (dev := devs.async_get(entry.device_id)):
                    area_id = dev.area_id
            if area_id and (area := areas.async_get_area(area_id)):
                area_of[eid] = area.name
        return states, area_of

    # -- Vorwärmen: Geräteliste schon vorrechnen, damit ein Satz nur noch sich selbst rechnen muss ----------
    @callback
    def _on_state(self, event: Event) -> None:
        eid = event.data.get("entity_id", "")
        if async_should_expose(self.hass, conversation.DOMAIN, eid):
            self._schedule_warm()

    @callback
    def _schedule_warm(self, delay: float = _WARM_DELAY) -> None:
        # Nicht neu stellen, wenn schon geplant: sonst kommt es bei Sensoren, die sich alle paar Sekunden
        # ändern, nie zum Vorrechnen.
        if self._warm_handle:
            return
        self._warm_handle = self.hass.loop.call_later(delay, self._start_warm)

    @callback
    def _start_warm(self) -> None:
        self._warm_handle = None
        if self._warm_task and not self._warm_task.done():
            self._schedule_warm()      # läuft noch, später noch einmal
            return
        self._warm_task = self.hass.async_create_background_task(self._warm(), "haglo_stimme_warm")

    async def _warm(self) -> None:
        lang = frija.lang_of(self.hass.config.language)
        states, areas = self.house()
        self.n_entities = len(states)
        body = frija.request_body(self._opts.get(CONF_MODEL, DEFAULT_MODEL),
                                  [frija.system_message(lang, states, areas)], max_tokens=1)
        if self.warm_state != "ready":
            self.warm_state = "warming"
        t0 = time.perf_counter()
        try:
            await self._post(body, timeout=_COLD_TIMEOUT)
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001 – Vorwärmen darf nie stören
            _LOGGER.debug("Vorwärmen fehlgeschlagen: %s", err)
            if self.warm_state != "ready":
                self.warm_state = "error"
            self._schedule_warm(_WARM_RETRY)   # Dienst startet evtl. noch
            return
        self.warm_ms = round((time.perf_counter() - t0) * 1000)
        self.warm_state = "ready"

    async def _wait_warm(self) -> None:
        """Ein laufendes Vorrechnen nicht abbrechen (das wäre verlorene Arbeit), sondern abwarten:
        der Satz rechnet danach nur noch sich selbst."""
        if self._warm_handle:
            self._warm_handle.cancel()
            self._warm_handle = None
        if self._warm_task and not self._warm_task.done():
            await asyncio.wait({self._warm_task}, timeout=_COLD_TIMEOUT)

    @callback
    def _stop_warm(self) -> None:
        if self._warm_task and not self._warm_task.done():
            self._warm_task.cancel()
        if self._warm_handle:
            self._warm_handle.cancel()
            self._warm_handle = None

    # -- Anfrage ---------------------------------------------------------------------------------------------
    async def _post(self, body: dict, timeout: float) -> dict:
        url = self._opts.get(CONF_URL, "").rstrip("/") + "/chat/completions"
        session = async_get_clientsession(self.hass)
        async with session.post(url, json=body, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            resp.raise_for_status()
            return await resp.json()

    async def run(self, text: str, language: str | None, conv_id: str, context: Context,
                  dry_run: bool = False) -> dict[str, Any]:
        """Einen Satz mit Frija verarbeiten. dry_run: nichts schalten, nur zeigen, was geschaltet würde."""
        lang = frija.lang_of(language)
        now = time.monotonic()
        self._history = {k: v for k, v in self._history.items() if now - v[0] < HISTORY_TTL}
        past = self._history.get(conv_id, (now, []))[1]
        # Fakten (Energie) kommen aus Home Assistant, nicht vom Modell.
        t_e = time.perf_counter()
        fact = await energie.answer(self.hass, text, lang)
        if fact is not None:
            return {"who": "ha_energie", "dry_run": dry_run, "actions": [], "speech": fact["speech"],
                    "raw_speech": "", "raw_calls": [], "error": None, "facts": fact["facts"],
                    "history": past, "ms": round((time.perf_counter() - t_e) * 1000)}
        t_wait = time.perf_counter()
        await self._wait_warm()
        waited = round((time.perf_counter() - t_wait) * 1000)
        cold = self.warm_state != "ready"

        states, areas = self.house()
        by_id = {s["entity_id"]: s for s in states}
        system = frija.system_message(lang, states, areas)
        messages = [system, *past, {"role": "user", "content": text}]
        body = frija.request_body(self._opts.get(CONF_MODEL, DEFAULT_MODEL), messages,
                                  max_tokens=384 if len(states) < 100 else 2048)
        result: dict[str, Any] = {"who": "frija", "dry_run": dry_run, "actions": [], "speech": "",
                                  "raw_speech": "", "raw_calls": [], "error": None,
                                  "house": system["content"], "history": past}
        t0 = time.perf_counter()
        try:
            timeout = self._opts.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)
            out = await self._post(body, timeout=_COLD_TIMEOUT if cold else timeout)
            msg = out["choices"][0]["message"]
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, IndexError, ValueError) as err:
            _LOGGER.warning("Frija nicht erreichbar: %s", err)
            result["error"] = "unreachable"
            result["speech"] = ("Der lokale Sprachassistent ist gerade nicht erreichbar." if lang == "de"
                                else "The local voice assistant is not reachable.")
            result["ms"] = round((time.perf_counter() - t0) * 1000)
            return result
        result["ms"] = round((time.perf_counter() - t0) * 1000)
        result["cold"] = cold
        result["waited_ms"] = waited
        self.warm_state = "ready"
        self._schedule_warm()

        speech, actions = frija.parse_message(msg)
        result["raw_speech"] = speech
        result["raw_calls"] = actions
        done: list[tuple[str, str]] = []
        blocked = failed = False
        for act in actions:
            domain, _, service = act["action"].partition(".")
            data = {k: v for k, v in act["data"].items() if k not in ("entity_id", "device_id", "area_id")}
            ok_ids, entries = [], []
            for asked in act["entity_ids"]:
                eid = frija.repair_entity(asked, by_id) or asked
                reason = frija.check_action(act["action"], eid, by_id.get(eid))
                entry = {"action": act["action"], "entity_id": eid, "asked": asked, "data": data,
                         "name": (by_id.get(eid) or {}).get("attributes", {}).get("friendly_name", eid)}
                if reason == "safety":
                    blocked = True
                    entry["status"] = "blocked"
                elif reason:
                    _LOGGER.info("Aufruf verworfen (%s): %s %s", reason, act["action"], eid)
                    failed = True
                    entry["status"] = f"rejected:{reason}"
                else:
                    ok_ids.append(eid)
                    entry["status"] = "would" if dry_run else "done"
                entries.append(entry)
            result["actions"].extend(entries)
            if not ok_ids:
                continue
            if not dry_run:
                try:
                    await self.hass.services.async_call(domain, service, {**data, "entity_id": ok_ids},
                                                        blocking=True, context=context)
                except Exception as err:  # noqa: BLE001 – Fehler wird gesprochen, nicht geworfen
                    _LOGGER.warning("Aufruf %s fehlgeschlagen: %s", act["action"], err)
                    failed = True
                    for e in entries:
                        if e["status"] == "done":
                            e["status"] = f"failed:{err}"
                    continue
            for eid in ok_ids:
                done.append((service, by_id[eid]["attributes"].get("friendly_name") or eid, data))

        if blocked:
            speech = frija.safety_text(lang)
        elif failed and not done:
            speech = frija.error_text(lang)
        elif not speech:
            speech = frija.confirm_text(lang, done) or frija.unsure_text(lang)
        result["speech"] = speech

        _LOGGER.debug("Frija %d ms, %d Aufrufe: %s", result["ms"], len(done), speech)
        past = [*past, {"role": "user", "content": text},
                {"role": "assistant", "content": speech}][-HISTORY_TURNS * 2:]
        self._history[conv_id] = (now, past)
        return result

    async def async_process(self, user_input: conversation.ConversationInput) -> conversation.ConversationResult:
        conv_id = user_input.conversation_id or ulid.ulid_now()
        res = await self.run(user_input.text, user_input.language, conv_id, user_input.context)
        response = intent.IntentResponse(language=user_input.language)
        if res["error"]:
            response.async_set_error(intent.IntentResponseErrorCode.UNKNOWN, res["speech"])
        else:
            response.async_set_speech(res["speech"])
        return conversation.ConversationResult(response=response, conversation_id=conv_id,
                                               continue_conversation=res["speech"].rstrip().endswith("?"))
