"""Backup-Agent gegen das echte Home-Assistant-Paket (läuft nur, wenn homeassistant installiert ist)."""

import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("homeassistant.components.backup")
aiohttp = pytest.importorskip("aiohttp")
from aiohttp import web  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "ha_integration"))
from homeassistant.components.backup import AgentBackup, BackupNotFound  # noqa: E402

from haglo_cloud import backup as hb  # noqa: E402

META = {"backup_id": "abc123", "name": "Automatisch", "date": "2026-12-09T03:00:00+00:00", "size": 10,
        "protected": True, "addons": [], "database_included": True, "extra_metadata": {}, "folders": [],
        "homeassistant_included": True, "homeassistant_version": "2026.11.3"}


def run(tmp_path, monkeypatch, scenario):
    store, calls = {}, []

    async def api(request):
        calls.append((request.method, request.path, request.headers.get("X-Hub-Secret")))
        p = request.path
        if p == "/v1/backup/upload":
            body = await request.json()
            store["meta"] = body["meta"]
            return web.json_response({"ok": True, "url": str(request.url.with_path("/s3/obj")), "method": "PUT",
                                      "headers": {"Content-Type": "application/octet-stream",
                                                  "Content-Length": str(body["size"])}})
        if p == "/v1/backup/commit":
            return web.json_response({"ok": True})
        if p == "/v1/backup/list":
            return web.json_response({"ok": True, "backups": [store["meta"]] if "meta" in store else []})
        if p.endswith("/download"):
            return web.json_response({"ok": True, "url": str(request.url.with_path("/s3/obj"))})
        if request.method == "DELETE":
            store.clear()
            return web.json_response({"ok": True})
        return web.json_response({"ok": False, "error": "backup_not_found"}, status=404)

    async def s3(request):
        if request.method == "PUT":
            store["chunked"] = "Transfer-Encoding" in request.headers   # S3/R2 lehnen chunked ab
            store["data"] = await request.read()
            return web.Response()
        return web.Response(body=store["data"])

    async def main():
        app = web.Application()
        app.router.add_route("*", "/v1/{tail:.*}", api)
        app.router.add_route("*", "/s3/obj", s3)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        con = tmp_path / "connection.json"
        con.write_text(f'{{"api": "http://127.0.0.1:{port}", "hub_id": "h", "secret": "geheim"}}')
        monkeypatch.setattr(hb, "CONNECTION", con)
        async with aiohttp.ClientSession() as session:
            agent = hb.HagloCloudAgent.__new__(hb.HagloCloudAgent)
            agent._session = lambda: session
            try:
                await scenario(agent, store)
            finally:
                await runner.cleanup()
        return calls

    return asyncio.run(main())


def test_upload_list_download_delete(tmp_path, monkeypatch):
    async def scenario(agent, store):
        async def open_stream():
            async def gen():
                yield b"hallo "
                yield b"welt"
            return gen()
        await agent.async_upload_backup(open_stream=open_stream, backup=AgentBackup.from_dict(META))
        assert store["data"] == b"hallo welt" and store["chunked"] is False
        [b] = await agent.async_list_backups()
        assert b.backup_id == "abc123" and b.protected
        assert (await agent.async_get_backup("abc123")).name == "Automatisch"
        data = b"".join([c async for c in await agent.async_download_backup("abc123")])
        assert data == b"hallo welt"
        await agent.async_delete_backup("abc123")
        with pytest.raises(BackupNotFound):
            await agent.async_get_backup("abc123")

    calls = run(tmp_path, monkeypatch, scenario)
    assert all(secret == "geheim" for _, path, secret in calls)
