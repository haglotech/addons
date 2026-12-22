"""Übersicht (/api/modules): Während Home Assistant startet oder weg ist, wird nichts behauptet."""
import asyncio
import json
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server  # noqa: E402


class HA:
    """Antwortet wie Home Assistant; state und kaputt je Test."""
    state, broken, down, backup = "RUNNING", (), False, "idle"

    def __init__(self, session):
        pass

    async def __aenter__(self):
        if self.down:
            raise RuntimeError(server.HA_RESTARTING)
        return self

    async def __aexit__(self, *a):
        pass

    async def call(self, t, **kw):
        if t in self.broken:
            raise server.HAError("home_assistant_error", "geht nicht")
        return {"get_config": {"version": "2026.12.3", "state": self.state}, "backup/info": {"state": self.backup, "backups": []},
                "backup/agents/info": {"agents": []}, "repairs/list_issues": {"issues": []}}.get(t, [] if "list" in t or t in ("get_states", "config_entries/get") else {})


class Cloud:
    backup_restart = True

    async def remote_info(self):
        return {"available": True}


@pytest.fixture
def modules(monkeypatch, tmp_path):
    async def none(*a, **k):
        return None

    async def backend(*a, **k):
        raise server.BackendError("offline", "weg")
    for n in ("update_info", "free_space", "machine"):
        monkeypatch.setattr(server, n, none)
    monkeypatch.setattr(server, "backend", backend)
    monkeypatch.setattr(server, "JOB_FILE", tmp_path / "job.json")
    monkeypatch.setattr(server.waechter, "STATE_FILE", tmp_path / "waechter.json")

    async def run(task=None, **kw):
        monkeypatch.setattr(server, "HAClient", type("Fake", (HA,), kw))
        monkeypatch.setattr(server, "RESTART", {"task": asyncio.ensure_future(asyncio.sleep(9))} if task else {})
        r = await server.modules(types.SimpleNamespace(app={"session": None, "cloud": Cloud()}, headers={}))
        return json.loads(r.text)
    return lambda **kw: asyncio.run(run(**kw))


def test_laeuft(modules):
    d = modules()
    assert d["starting"] is False and d["ha"]["version"] == "2026.12.3" and d["problems"] == [] and d["backup"]["restart"]


def test_startet_noch(modules):
    d = modules(state="STARTING", backup="blocked")
    assert d["starting"] is True and d["backup"]["busy"] is False       # stand als „Sicherung wird erstellt“ da
    assert modules(backup="create_backup")["backup"]["busy"] is True


def test_nicht_erreichbar(modules):
    d = modules(down=True)
    assert d["starting"] is True and "ha" not in d and d["repairs"]["open"] is None and "error" in d["backup"]


def test_backups_ausgefallen_rest_bleibt_lesbar(modules):
    d = modules(broken=("backup/info",))
    assert "error" in d["backup"] and d["starting"] is False and d["updates"] == [] and d["problems"] == []


def test_nach_neustart_nicht_noch_einmal_bitten(modules):
    assert modules(task=True)["backup"]["restart"] is False
