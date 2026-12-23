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
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import intent
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import ulid

from . import frija
from .const import (CONF_MODEL, CONF_TIMEOUT, CONF_URL, CONF_WARM, DEFAULT_MODEL, DEFAULT_TIMEOUT, DOMAIN,
                    HISTORY_TTL, HISTORY_TURNS)

_LOGGER = logging.getLogger(__name__)
_WARM_DELAY = 3.0


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddConfigEntryEntitiesCallback) -> None:
    async_add_entities([HagloStimmeAgent(hass, entry)])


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
        if self._warm_handle:
            self._warm_handle.cancel()
        await super().async_will_remove_from_hass()

    # -- Geräteliste ---------------------------------------------------------------------------------------
    def _house(self) -> tuple[list[dict], dict[str, str]]:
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
    def _schedule_warm(self) -> None:
        if self._warm_handle:
            self._warm_handle.cancel()
        self._warm_handle = self.hass.loop.call_later(_WARM_DELAY, self._start_warm)

    @callback
    def _start_warm(self) -> None:
        self._warm_handle = None
        if self._warm_task and not self._warm_task.done():
            self._schedule_warm()      # läuft noch, später noch einmal
            return
        self._warm_task = self.hass.async_create_background_task(self._warm(), "haglo_stimme_warm")

    async def _warm(self) -> None:
        lang = frija.lang_of(self.hass.config.language)
        states, areas = self._house()
        body = frija.request_body(self._opts.get(CONF_MODEL, DEFAULT_MODEL),
                                  [frija.system_message(lang, states, areas)], max_tokens=1)
        try:
            await self._post(body, timeout=600)
        except Exception as err:  # noqa: BLE001 – Vorwärmen darf nie stören
            _LOGGER.debug("Vorwärmen fehlgeschlagen: %s", err)

    # -- Anfrage ---------------------------------------------------------------------------------------------
    async def _post(self, body: dict, timeout: float) -> dict:
        url = self._opts.get(CONF_URL, "").rstrip("/") + "/chat/completions"
        session = async_get_clientsession(self.hass)
        async with session.post(url, json=body, timeout=aiohttp.ClientTimeout(total=timeout)) as resp:
            resp.raise_for_status()
            return await resp.json()

    async def async_process(self, user_input: conversation.ConversationInput) -> conversation.ConversationResult:
        lang = frija.lang_of(user_input.language)
        conv_id = user_input.conversation_id or ulid.ulid_now()
        now = time.monotonic()
        self._history = {k: v for k, v in self._history.items() if now - v[0] < HISTORY_TTL}
        past = self._history.get(conv_id, (now, []))[1]

        # Ein laufendes Vorwärmen hält den einzigen Platz des Frija-Dienstes belegt: abbrechen, der Satz geht vor.
        if self._warm_task and not self._warm_task.done():
            self._warm_task.cancel()
        if self._warm_handle:
            self._warm_handle.cancel()
            self._warm_handle = None

        states, areas = self._house()
        by_id = {s["entity_id"]: s for s in states}
        messages = [frija.system_message(lang, states, areas), *past,
                    {"role": "user", "content": user_input.text}]
        body = frija.request_body(self._opts.get(CONF_MODEL, DEFAULT_MODEL), messages,
                                  max_tokens=384 if len(states) < 100 else 2048)
        response = intent.IntentResponse(language=user_input.language)

        t0 = time.perf_counter()
        try:
            out = await self._post(body, timeout=self._opts.get(CONF_TIMEOUT, DEFAULT_TIMEOUT))
            msg = out["choices"][0]["message"]
        except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, IndexError, ValueError) as err:
            _LOGGER.warning("Frija nicht erreichbar: %s", err)
            response.async_set_error(intent.IntentResponseErrorCode.UNKNOWN,
                                     "Der lokale Sprachassistent ist gerade nicht erreichbar."
                                     if lang == "de" else "The local voice assistant is not reachable.")
            return conversation.ConversationResult(response=response, conversation_id=conv_id)
        ms = (time.perf_counter() - t0) * 1000

        speech, actions = frija.parse_message(msg)
        done: list[tuple[str, str]] = []
        blocked = failed = False
        for act in actions:
            domain, _, service = act["action"].partition(".")
            ok_ids = []
            for eid in act["entity_ids"]:
                eid = frija.repair_entity(eid, by_id) or eid
                reason = frija.check_action(act["action"], eid, by_id.get(eid))
                if reason == "safety":
                    blocked = True
                elif reason:
                    _LOGGER.info("Aufruf verworfen (%s): %s %s", reason, act["action"], eid)
                    failed = True
                else:
                    ok_ids.append(eid)
            if not ok_ids:
                continue
            data = {k: v for k, v in act["data"].items() if k not in ("entity_id", "device_id", "area_id")}
            try:
                await self.hass.services.async_call(domain, service, {**data, "entity_id": ok_ids},
                                                    blocking=True, context=user_input.context)
            except Exception as err:  # noqa: BLE001 – Fehler wird gesprochen, nicht geworfen
                _LOGGER.warning("Aufruf %s fehlgeschlagen: %s", act["action"], err)
                failed = True
                continue
            for eid in ok_ids:
                name = by_id[eid]["attributes"].get("friendly_name") or eid
                done.append((service, name))

        if blocked:
            speech = frija.safety_text(lang)
        elif failed and not done:
            speech = frija.error_text(lang)
        elif not speech:
            speech = frija.confirm_text(lang, done) or frija.unsure_text(lang)

        _LOGGER.debug("Frija %.0f ms, %d Aufrufe: %s", ms, len(done), speech)
        response.async_set_speech(speech)
        past = [*past, {"role": "user", "content": user_input.text},
                {"role": "assistant", "content": speech}][-HISTORY_TURNS * 2:]
        self._history[conv_id] = (now, past)
        return conversation.ConversationResult(response=response, conversation_id=conv_id,
                                               continue_conversation=speech.rstrip().endswith("?"))
