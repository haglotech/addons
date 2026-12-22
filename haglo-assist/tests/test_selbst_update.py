"""1.2.5: Haglo Assist sucht und installiert neue Versionen über sein Update-Element in Home Assistant.
Bis 1.2.4 lief das über „supervisor/api“. Das lehnt der Supervisor von Apps aus ab („Unauthorized“):
„Nach Updates suchen“ sah nie nach, „Jetzt aktualisieren“ tat nichts und wartete 15 Minuten."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import server  # noqa: E402

EID = "update.haglo_assist_update"


class Req:
    app = {"session": None}


@pytest.fixture
def hub(monkeypatch):
    """store = Version im App-Store, bekannt = was der Supervisor gerade weiß, bis der Store neu gelesen wurde."""
    h = {"calls": [], "store": "1.2.6", "bekannt": "1.2.5", "entity": True, "fehler": None, "history": []}

    class HA:
        def __init__(self, session):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            pass

        async def call(self, t, **kw):
            assert not t.startswith(("supervisor/", "hassio/")), "lehnt der Supervisor von Apps aus ab"
            if t == "config/entity_registry/list":
                return [{"entity_id": "update.fremd", "platform": "hassio", "unique_id": "core_mosquitto_version_latest"},
                        *([{"entity_id": EID, "platform": "hassio", "unique_id": "abc_haglo-assist_version_latest"}] if h["entity"] else [])]
            h["calls"].append((kw["domain"], kw["service"], kw["service_data"]))
            if kw["service"] == "update_entity":
                h["bekannt"] = h["store"]
            elif h["fehler"]:
                raise h["fehler"]
    monkeypatch.setattr(server, "HAClient", HA)

    async def supervisor_get(session, path):
        return {"slug": "abc_haglo-assist", "version": "1.2.5"}

    async def update_info(session):
        return {"version": h["bekannt"], "current": "1.2.5", "notes": []} if h["bekannt"] != "1.2.5" else None

    async def core(session, method, path, body=None, timeout=30):
        return 200, {"state": "on" if h["bekannt"] != "1.2.5" else "off"}
    echt = asyncio.sleep
    monkeypatch.setattr(server.asyncio, "sleep", lambda s: echt(0))
    monkeypatch.setattr(server, "SELF_WAIT", 0.05)
    for k, v in {"supervisor_get": supervisor_get, "update_info": update_info, "core": core,
                 "add_history": lambda *a, **k: h["history"].append(a)}.items():
        monkeypatch.setattr(server, k, v)
    server.SELF_UPDATE.clear()
    yield h
    server.SELF_UPDATE.clear()


def body(r):
    return r.status, json.loads(r.text)


def test_suche_liest_den_store_neu(hub):
    st, b = body(asyncio.run(server.self_check_route(Req())))
    assert st == 200 and b["update"]["version"] == "1.2.6"
    assert hub["calls"] == [("homeassistant", "update_entity", {"entity_id": [EID]})]


def test_suche_ohne_neue_version(hub):
    hub["store"] = "1.2.5"
    st, b = body(asyncio.run(server.self_check_route(Req())))
    assert st == 200 and b["update"] is None and b["current"] == "1.2.5"


def update(hub):
    async def go():
        r = await server.self_update_route(Req())
        if server.SELF_UPDATE.get("task"):
            await server.SELF_UPDATE["task"]
        return r
    return body(asyncio.run(go()))


def test_aktualisieren_mit_sicherung(hub):
    hub["bekannt"] = "1.2.6"
    assert update(hub) == (200, {"ok": True, "version": "1.2.6", "current": "1.2.5"})
    assert hub["calls"] == [("update", "install", {"entity_id": EID, "backup": True})]
    assert not server.SELF_UPDATE.get("error") and len(hub["history"]) == 1


def test_fehler_wird_gezeigt_statt_15_minuten_zu_warten(hub):
    hub.update(bekannt="1.2.6", fehler=server.HAError("home_assistant_error", "Error updating Haglo Assist: disk full"))
    update(hub)
    r = json.loads(asyncio.run(server.job_route(Req())).text)
    assert "disk full" in r["self_error"] and "Einstellungen" in r["self_error"]


def test_abgebrochene_verbindung_ist_kein_fehler(hub):
    """Die App wird beim Update beendet, dabei reißt die Verbindung ab."""
    hub.update(bekannt="1.2.6", fehler=RuntimeError("Verbindung getrennt"))
    update(hub)
    assert not server.SELF_UPDATE.get("error")


def test_ohne_update_element_klare_ansage(hub):
    hub.update(bekannt="1.2.6", entity=False)
    st, b = update(hub)
    assert st == 409 and "Einstellungen" in b["error"] and not hub["history"]


def test_schon_aktuell(hub):
    assert update(hub)[0] == 409 and not hub["calls"]
