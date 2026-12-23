"""Einrichtung von HAGLO Stimme."""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (CONF_MODEL, CONF_TIMEOUT, CONF_URL, CONF_WARM, DEFAULT_MODEL, DEFAULT_TIMEOUT, DEFAULT_URL,
                    DOMAIN)


def _schema(d: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        vol.Required(CONF_URL, default=d.get(CONF_URL, DEFAULT_URL)): str,
        vol.Required(CONF_MODEL, default=d.get(CONF_MODEL, DEFAULT_MODEL)): str,
        vol.Required(CONF_WARM, default=d.get(CONF_WARM, True)): bool,
        vol.Required(CONF_TIMEOUT, default=d.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)): vol.All(int, vol.Range(5, 600)),
    })


async def _reachable(flow, url: str) -> bool:
    try:
        session = async_get_clientsession(flow.hass)
        async with session.get(url.rstrip("/") + "/models", timeout=aiohttp.ClientTimeout(total=10)) as r:
            return r.status == 200
    except (aiohttp.ClientError, TimeoutError):
        return False


class HagloStimmeConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            if await _reachable(self, user_input[CONF_URL]):
                return self.async_create_entry(title="HAGLO Stimme", data=user_input)
            errors["base"] = "cannot_connect"
        return self.async_show_form(step_id="user", data_schema=_schema(user_input or {}), errors=errors)

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        return self.async_create_entry(title="HAGLO Stimme", data={
            CONF_URL: import_data.get(CONF_URL, DEFAULT_URL), CONF_MODEL: DEFAULT_MODEL, CONF_WARM: True,
            CONF_TIMEOUT: DEFAULT_TIMEOUT})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return HagloStimmeOptionsFlow()


class HagloStimmeOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(step_id="init",
                                    data_schema=_schema({**self.config_entry.data, **self.config_entry.options}))
