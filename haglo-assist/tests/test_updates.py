"""Updates: „erledigt“ nur, wenn die neue Version wirklich drauf ist (Fund 10.12.2026: Marketplace-Updates
scheiterten still mit „Open the Marketplace and read the warning first“, Assist meldete trotzdem ✓)."""
import asyncio
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import server  # noqa: E402


class FakeHA:
    error = None

    def __init__(self, session):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def call(self, t, **kw):
        assert t == "call_service" and kw["domain"] == "update"
        if FakeHA.error:
            raise server.HAError("home_assistant_error", FakeHA.error)
        STATE["state"], STATE["attributes"]["installed_version"] = "off", STATE["attributes"]["latest_version"]


STATE = {}


def setup(monkeypatch, state="on"):
    STATE.clear()
    STATE.update({"entity_id": "update.mushroom_update", "state": state,
                  "attributes": {"installed_version": "v5.2.3", "latest_version": "v5.4.0"}})
    monkeypatch.setattr(server, "HAClient", FakeHA)

    async def core(session, method, path, body=None, timeout=30):
        return 200, STATE
    monkeypatch.setattr(server, "core", core)


def test_marketplace_not_acknowledged_is_reported(monkeypatch):
    setup(monkeypatch)
    FakeHA.error = "Open the Marketplace and read the warning first, then try again"
    ok, sub = asyncio.run(server.install_update(None, {"entity_id": "update.mushroom_update"}))
    assert not ok and "Marketplace" in sub and "bestätige" in sub


def test_success_only_when_version_changed(monkeypatch):
    setup(monkeypatch)
    FakeHA.error = None
    ok, sub = asyncio.run(server.install_update(None, {"entity_id": "update.mushroom_update"}))
    assert ok and "v5.4.0" in sub


def test_call_ok_but_version_unchanged_is_failure(monkeypatch):
    setup(monkeypatch)
    FakeHA.error = None

    async def noop(self, t, **kw):
        return None
    monkeypatch.setattr(FakeHA, "call", noop)
    ok, sub = asyncio.run(server.install_update(None, {"entity_id": "update.mushroom_update"}))
    assert not ok and "v5.2.3" in sub
