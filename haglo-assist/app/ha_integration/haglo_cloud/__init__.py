"""Haglo Cloud: Backup-Speicherort für Home Assistant (Server in Deutschland/EU, verschlüsselt durch HA selbst).

Wird vom Add-on „Haglo Cloud“ angelegt und aktuell gehalten. Unter Einstellungen → System → Backups erscheint
„Haglo Cloud“ als Speicherort."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DATA_LISTENERS


def _notify(hass: HomeAssistant):
    for listener in list(hass.data.get(DATA_LISTENERS, [])):
        listener()


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    entry.async_on_unload(lambda: _notify(hass))
    _notify(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return True
