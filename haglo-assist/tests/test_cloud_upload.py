"""Upload in die Haglo Cloud (läuft in Home Assistant): Reißt die Leitung kurz ab, noch einmal versuchen.
Fund 22.12.2026: „Connection reset by peer“ nach vier Minuten, die Sicherung blieb nur auf dem Hub."""
import asyncio
import importlib
import json
import sys
import types
from pathlib import Path

import aiohttp
import pytest

ROOT = Path(__file__).resolve().parents[1] / "app" / "ha_integration"


class AgentError(Exception):
    pass


class Backup:
    backup_id, size = "abc12345", 4

    def as_dict(self):
        return {"backup_id": self.backup_id}


class Answer:
    def __init__(self, status=200, body=None):
        self.status, self.body = status, body

    async def __aenter__(self):
        if isinstance(self.status, Exception):
            raise self.status
        return self

    async def __aexit__(self, *a):
        pass

    async def json(self, content_type=None):
        if self.body is None:
            raise json.JSONDecodeError("<html>", "", 0)
        return self.body


class Session:
    """puts/api: was die Aufrufe der Reihe nach antworten (danach immer gut)."""
    def __init__(self, puts=(), commits=()):
        self.puts, self.commits, self.log = list(puts), list(commits), []

    def put(self, url, data, headers, timeout):
        self.log.append("put")
        return Answer(self.puts.pop(0) if self.puts else 200)

    def request(self, method, url, json=None, headers=None, timeout=None):
        what = url.rsplit("/", 1)[1]
        self.log.append(what)
        if what == "commit" and self.commits:
            return self.commits.pop(0)
        return Answer(200, {"ok": True, "url": "https://speicher"})


@pytest.fixture
def agent(monkeypatch, tmp_path):
    def mod(name, **kw):
        m = types.ModuleType(name)
        m.__dict__.update(kw)
        monkeypatch.setitem(sys.modules, name, m)
    dt = types.SimpleNamespace(now=lambda: types.SimpleNamespace(hour=3))
    mod("homeassistant")
    mod("homeassistant.components")
    mod("homeassistant.components.backup", AgentBackup=Backup, BackupAgent=object, BackupAgentError=AgentError)
    mod("homeassistant.core", HomeAssistant=object, callback=lambda f: f)
    mod("homeassistant.helpers")
    mod("homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: None)
    mod("homeassistant.util", dt=dt)
    pkg = types.ModuleType("haglo_cloud")            # ohne __init__.py, das mehr von Home Assistant braucht
    pkg.__path__ = [str(ROOT / "haglo_cloud")]
    monkeypatch.setitem(sys.modules, "haglo_cloud", pkg)
    for n in ("haglo_cloud.backup", "haglo_cloud.const"):
        monkeypatch.delitem(sys.modules, n, raising=False)
    m = importlib.import_module("haglo_cloud.backup")
    (tmp_path / "connection.json").write_text('{"api": "https://server", "hub_id": "h", "secret": "s"}')
    waits, real = [], asyncio.sleep
    monkeypatch.setattr(m, "CONNECTION", tmp_path / "connection.json")
    monkeypatch.setattr(m, "PROGRESS", tmp_path / "progress.json")

    async def sleep(s):
        waits.append(s)
        assert json.loads(m.PROGRESS.read_text())["state"] == "retry"
        await real(0)
    monkeypatch.setattr(m.asyncio, "sleep", sleep)

    async def job(f, *a):
        return f(*a)

    def run(session):
        a = m.HagloCloudAgent(types.SimpleNamespace(async_add_executor_job=job))
        a._session = lambda: session

        async def stream():
            async def it():
                yield b"abcd"
            return it()
        error = None
        try:
            asyncio.run(a.async_upload_backup(open_stream=stream, backup=Backup()))
        except AgentError as e:
            error = str(e)
        return error, waits, json.loads(m.PROGRESS.read_text())["state"]
    yield run
    for n in ("haglo_cloud.backup", "haglo_cloud.const"):
        sys.modules.pop(n, None)


RESET = aiohttp.ClientOSError(104, "Connection reset by peer")


def test_ohne_stoerung(agent):
    s = Session()
    assert agent(s) == (None, [], "done") and s.log == ["upload", "put", "commit"]


def test_leitung_reisst_ab_neuer_versuch(agent):
    s = Session(puts=[RESET])
    assert agent(s) == (None, [30], "done") and s.log == ["upload", "put", "upload", "put", "commit"]


def test_bestaetigung_kommt_nicht_durch_nicht_neu_hochladen(agent):
    s = Session(commits=[Answer(502)])               # Fehlerseite statt Antwort
    assert agent(s) == (None, [30], "done") and s.log == ["upload", "put", "commit", "commit"]


def test_nach_drei_versuchen_ist_schluss(agent):
    error, waits, state = agent(Session(puts=[RESET, 503, RESET]))
    assert "Connection reset" in error and waits == [30, 180] and state == "error"


def test_abgelehnt_nicht_wiederholen(agent):
    assert agent(Session(puts=[403])) == ("Hochladen fehlgeschlagen (403)", [], "error")
    assert agent(Session(commits=[Answer(409, {"ok": False, "message": "Das Backup ist nicht vollständig angekommen."})]))[0].startswith("Das Backup ist nicht")
