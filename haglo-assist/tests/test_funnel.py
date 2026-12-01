"""Tests für den Weg zum Abo: Zählpunkte (/api/event) und die einmalige Erinnerung an die Aktivierung.
Aufruf: python -m pytest haglo-assist/tests"""
import asyncio
import json
import sys
import time
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
import server  # noqa: E402


class FakeRequest:
    def __init__(self, body, accepted=True):
        self._body = body
        self.app = {"session": object(), "accepted": accepted}

    async def json(self):
        return self._body


def run_event(monkeypatch, body, accepted=True):
    sent = []

    async def fake_backend(session, method, path, data=None, timeout=30):
        sent.append((method, path, data))
        return {"ok": True}

    monkeypatch.setattr(server, "backend", fake_backend)

    async def go():
        resp = await server.funnel_event(FakeRequest(body, accepted))
        for _ in range(3):              # die Meldung läuft als eigene Aufgabe
            await asyncio.sleep(0)
        return json.loads(resp.body)

    return asyncio.run(go()), sent


def test_event_wird_gemeldet_nur_mit_erlaubten_feldern(monkeypatch):
    res, sent = run_event(monkeypatch, {"event": "plans_opened", "source": "oben", "wish": "Licht an",
                                        "plan": "Pro <script>"})
    assert res == {"ok": True, "sent": True}
    assert sent == [("POST", "/v1/events", {"event": "plans_opened", "addon_version": server.ADDON_VERSION,
                                            "source": "oben"})]


def test_unbekanntes_event_wird_nicht_gemeldet(monkeypatch):
    res, sent = run_event(monkeypatch, {"event": "irgendwas"})
    assert res["sent"] is False and sent == []


def test_ohne_zustimmung_wird_nichts_gemeldet(monkeypatch):
    res, sent = run_event(monkeypatch, {"event": "checkout_started", "plan": "pro"}, accepted=False)
    assert res["sent"] is False and sent == []


def test_backend_fehler_stoert_nicht(monkeypatch):
    async def broken(*a, **k):
        raise server.BackendError("not_found", "Unbekannter Pfad", 404)

    monkeypatch.setattr(server, "backend", broken)

    async def go():
        resp = await server.funnel_event(FakeRequest({"event": "limit_shown", "reason": "woche"}))
        await asyncio.sleep(0)
        return json.loads(resp.body)

    assert asyncio.run(go())["ok"] is True


# ---------------------------------------------------------------- Erinnerung an die Aktivierung

def setup_reminder(monkeypatch, prefs, accepted=False, marker=None):
    store = {"prefs": dict(prefs)}
    calls = []
    monkeypatch.setattr(server, "load_prefs", lambda: dict(store["prefs"]))
    monkeypatch.setattr(server, "write_prefs", lambda p: store.__setitem__("prefs", dict(p)))
    monkeypatch.setattr(server, "load_marker", lambda: marker or {})

    async def fake_backend(session, method, path, data=None, timeout=30):
        return {"status": {"accepted": accepted}}

    async def fake_supervisor(session, path):
        return {"slug": "abc_haglo_assist"}

    async def fake_core(session, method, path, body=None, timeout=30):
        calls.append((path, body))
        return 200, {}

    async def no_sleep(_):
        raise asyncio.CancelledError

    monkeypatch.setattr(server, "backend", fake_backend)
    monkeypatch.setattr(server, "supervisor_get", fake_supervisor)
    monkeypatch.setattr(server, "core", fake_core)
    monkeypatch.setattr(server.asyncio, "sleep", no_sleep)
    return store, calls


def remind():
    try:
        asyncio.run(server.activation_reminder({"session": object()}))
    except asyncio.CancelledError:
        pass


def test_erinnert_einmal_nach_zehn_tagen(monkeypatch):
    old = int(time.time()) - 11 * 86400
    store, calls = setup_reminder(monkeypatch, {"preinstalled": True, "first_seen": old})
    remind()
    assert len(calls) == 1
    path, body = calls[0]
    assert path == "/services/persistent_notification/create"
    assert body["notification_id"] == server.ACTIVATE_ID and "/abc_haglo_assist" in body["message"]
    assert store["prefs"]["activate_reminded"] is True
    remind()                                    # kein zweites Mal
    assert len(calls) == 1


def test_keine_erinnerung_wenn_schon_aktiviert(monkeypatch):
    store, calls = setup_reminder(monkeypatch, {"preinstalled": True, "first_seen": 0}, accepted=True)
    remind()
    assert calls == [] and store["prefs"]["activate_reminded"] is True


def test_keine_erinnerung_vor_zehn_tagen(monkeypatch):
    store, calls = setup_reminder(monkeypatch, {"preinstalled": True})
    remind()
    assert calls == [] and "first_seen" in store["prefs"] and "activate_reminded" not in store["prefs"]


def test_keine_erinnerung_auf_fremder_hardware(monkeypatch):
    store, calls = setup_reminder(monkeypatch, {"preinstalled": False, "first_seen": 0})
    remind()
    assert calls == [] and "activate_reminded" not in store["prefs"]


def test_geraete_zettel_reicht(monkeypatch):
    store, calls = setup_reminder(monkeypatch, {"first_seen": 0}, marker={"sn": "X"})
    remind()
    assert len(calls) == 1
