"""Backup-Agent „Haglo Cloud“. Die Datei geht per vorsigniertem Link direkt in den Speicher (S3/R2, EU);
der Haglo-Server führt nur Buch (3 Stände, 5 GB). Home Assistant verschlüsselt das Backup vorher selbst."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Callable, Coroutine
from pathlib import Path
from typing import Any

import aiohttp
from homeassistant.components.backup import AgentBackup, BackupAgent, BackupAgentError
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DATA_LISTENERS, DOMAIN

try:                                    # ab Home Assistant 2025.3
    from homeassistant.components.backup import BackupNotFound
except ImportError:                     # pragma: no cover
    BackupNotFound = None

CONNECTION = Path(__file__).parent / "connection.json"
CHUNK = 1024 * 1024
# Tagsüber gedrosselt, damit der Upload das Internet zu Hause nicht blockiert; nachts (0–6 Uhr) volle Geschwindigkeit.
DAY_LIMIT = 400 * 1024          # Bytes pro Sekunde, ~3 Mbit/s
# Ein Upload dauert tagsüber bis zu einer Stunde. Reißt die Leitung dabei kurz ab (Fund 22.12.2026), nach so vielen
# Sekunden noch einmal von vorn; Home Assistant erlaubt es, die Sicherung dafür mehrmals zu öffnen.
RETRY = (30, 180)
_LOGGER = logging.getLogger(__name__)


class _Interrupted(BackupAgentError):
    """Leitung, Server oder Speicher kurz weg: Ein neuer Versuch lohnt sich."""


def _limit() -> int | None:
    from homeassistant.util import dt as dt_util
    return None if dt_util.now().hour < 6 else DAY_LIMIT
PROGRESS = Path(__file__).parent / "progress.json"   # liest das Add-on für die Fortschrittsanzeige


def _connection() -> dict:
    try:
        return json.loads(CONNECTION.read_text())
    except Exception as e:
        raise BackupAgentError("Haglo Cloud ist nicht verbunden – bitte das Add-on „Haglo Cloud“ starten.") from e


class HagloCloudAgent(BackupAgent):
    domain = DOMAIN
    name = "Haglo Cloud"
    unique_id = "haglo_cloud"

    def __init__(self, hass: HomeAssistant) -> None:
        super().__init__()
        self.hass = hass

    def _session(self) -> aiohttp.ClientSession:
        return async_get_clientsession(self.hass)

    async def _progress(self, **data: Any) -> None:
        text = json.dumps({**data, "ts": time.time()})
        try:
            await self.hass.async_add_executor_job(PROGRESS.write_text, text)
        except OSError:
            pass

    async def _api(self, method: str, path: str, body: dict | None = None) -> dict:
        con = await self.hass.async_add_executor_job(_connection)   # Dateizugriff nicht im Event-Loop
        headers = {"X-Hub-Id": con["hub_id"], "X-Hub-Secret": con["secret"]}
        try:
            async with self._session().request(method, con["api"].rstrip("/") + path, json=body, headers=headers,
                                               timeout=aiohttp.ClientTimeout(total=60)) as r:
                data = await r.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as e:      # ValueError: Fehlerseite statt Antwort
            raise _Interrupted(f"Haglo Cloud nicht erreichbar: {e}") from e
        if r.status == 404 and data.get("error") == "backup_not_found":
            raise _not_found()
        if data.get("error") == "consent_required":
            # neue Fassung der Nutzungsbedingungen noch nicht angenommen: sagen, wo man zustimmt
            raise BackupAgentError("Haglo Cloud-Backup pausiert: Bitte öffne „Haglo Assist“ in der Seitenleiste und "
                                   "stimme den aktualisierten Nutzungsbedingungen zu.")
        if r.status != 200 or not data.get("ok"):
            raise (_Interrupted if r.status >= 500 else BackupAgentError)(data.get("message") or f"Haglo Cloud: Fehler {r.status}")
        return data

    async def async_upload_backup(self, *, open_stream: Callable[[], Coroutine[Any, Any, AsyncIterator[bytes]]],
                                  backup: AgentBackup, **kwargs: Any) -> None:
        total = backup.size
        try:
            await self._again(lambda: self._send(open_stream, backup), backup)
            await self._progress(backup_id=backup.backup_id, state="check", done=total, total=total)
            await self._again(lambda: self._api("POST", "/v1/backup/commit", {"backup_id": backup.backup_id}), backup)   # Server prüft die Größe
        except BackupAgentError:
            await self._progress(backup_id=backup.backup_id, state="error", done=0, total=total)
            raise
        await self._progress(backup_id=backup.backup_id, state="done", done=total, total=total)

    async def _again(self, step: Callable[[], Coroutine[Any, Any, Any]], backup: AgentBackup) -> None:
        for wait in (*RETRY, None):
            try:
                await step()
                return
            except _Interrupted as e:
                if wait is None:
                    raise
                _LOGGER.warning("%s – neuer Versuch in %s s", e, wait)
                await self._progress(backup_id=backup.backup_id, state="retry", done=0, total=backup.size)
                await asyncio.sleep(wait)

    async def _send(self, open_stream: Callable[[], Coroutine[Any, Any, AsyncIterator[bytes]]], backup: AgentBackup) -> None:
        up = await self._api("POST", "/v1/backup/upload",
                             {"backup_id": backup.backup_id, "size": backup.size, "meta": backup.as_dict()})
        raw = await open_stream()
        total, done, last = backup.size, 0, 0.0
        await self._progress(backup_id=backup.backup_id, state="upload", done=0, total=total)

        win = [time.monotonic(), 0]     # Drossel-Fenster: Start, Bytes seitdem

        async def counted() -> AsyncIterator[bytes]:
            nonlocal done, last
            async for chunk in raw:
                done += len(chunk)
                lim = _limit()
                if not lim:
                    win[:] = [time.monotonic(), 0]
                else:                   # nicht schneller als lim im Schnitt
                    win[1] += len(chunk)
                    ahead = win[1] / lim - (time.monotonic() - win[0])
                    if ahead > 0:
                        await asyncio.sleep(min(ahead, 5))
                if time.monotonic() - last > 2:
                    last = time.monotonic()
                    await self._progress(backup_id=backup.backup_id, state="upload", done=done, total=total)
                yield chunk
        try:
            async with self._session().put(up["url"], data=counted(), headers=up.get("headers") or {},
                                           timeout=aiohttp.ClientTimeout(total=None, sock_read=600)) as r:
                status = r.status
        except (aiohttp.ClientError, TimeoutError) as e:
            raise _Interrupted(f"Hochladen fehlgeschlagen: {str(e) or type(e).__name__}") from e
        if status not in (200, 201):
            raise (_Interrupted if status >= 500 else BackupAgentError)(f"Hochladen fehlgeschlagen ({status})")

    async def async_download_backup(self, backup_id: str, **kwargs: Any) -> AsyncIterator[bytes]:
        down = await self._api("GET", f"/v1/backup/{backup_id}/download")
        resp = await self._session().get(down["url"], timeout=aiohttp.ClientTimeout(total=None, sock_read=600))
        if resp.status != 200:
            resp.release()
            raise BackupAgentError(f"Herunterladen fehlgeschlagen ({resp.status})")

        async def chunks() -> AsyncIterator[bytes]:
            try:
                async for chunk in resp.content.iter_chunked(CHUNK):
                    yield chunk
            finally:
                resp.release()
        return chunks()

    async def async_list_backups(self, **kwargs: Any) -> list[AgentBackup]:
        data = await self._api("GET", "/v1/backup/list")
        out = []
        for meta in data.get("backups", []):
            try:
                out.append(AgentBackup.from_dict(meta))
            except Exception:           # unvollständige Angaben: lieber auslassen als die Liste kaputt machen
                continue
        return out

    async def async_get_backup(self, backup_id: str, **kwargs: Any) -> AgentBackup | None:
        for b in await self.async_list_backups():
            if b.backup_id == backup_id:
                return b
        if BackupNotFound:
            raise BackupNotFound(f"Backup {backup_id} nicht gefunden")
        return None

    async def async_delete_backup(self, backup_id: str, **kwargs: Any) -> None:
        await self._api("DELETE", f"/v1/backup/{backup_id}")


def _not_found():
    return BackupNotFound("Backup nicht gefunden") if BackupNotFound else BackupAgentError("Backup nicht gefunden")


async def async_get_backup_agents(hass: HomeAssistant, **kwargs: Any) -> list[BackupAgent]:
    if not hass.config_entries.async_entries(DOMAIN):
        return []
    return [HagloCloudAgent(hass)]


@callback
def async_register_backup_agents_listener(hass: HomeAssistant, *, listener: Callable[[], None],
                                          **kwargs: Any) -> Callable[[], None]:
    hass.data.setdefault(DATA_LISTENERS, []).append(listener)

    @callback
    def remove() -> None:
        hass.data[DATA_LISTENERS].remove(listener)
    return remove
