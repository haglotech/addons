"""Vertragstest: Was die App an den Haglo-Server schickt, muss in dessen Grenzen bleiben.

Hintergrund: 1.1.0 schickte bis zu 7 Hinweise, der Server nimmt höchstens 3 → jede Cloud-Anfrage scheiterte mit
„Ungültige Anfrage“. Dieser Test baut die Anfrage über den echten Weg (build_dashboard) im ungünstigsten Fall
und prüft sie gegen backend_vertrag – OHNE die Sicherung in backend(), damit ein Fehler hier rot wird.
Aufruf: python -m pytest haglo-assist/tests"""
import asyncio
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parent.parent / "app"
sys.path.insert(0, str(APP))
import server  # noqa: E402
import backend_vertrag as vertrag  # noqa: E402


class Stop(Exception):
    pass


class HA:
    def __init__(self, session):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def call(self, t, **kw):
        if t == "lovelace/dashboards/list":
            return [{"url_path": "technik", "title": "Technik", "mode": "storage"}]
        if t == "get_panels":
            return {"lovelace": {"config": {"mode": "storage"}}}
        return {}


# Wünsche, die möglichst viele Hinweise auslösen: Energie/FENECON, Adressen im Heimnetz, Dashboard-Bau
WUENSCHE = [
    "Bau mir ein Energie-Dashboard mit PV, Speicher und Wallbox, FENECON unter 192.168.178.48 und Shelly 192.168.178.50",
    "Wie voll ist die Zisterne?",
    "ich habe die übersicht gelöscht, bitte neu bauen",
    "Richte HACS ein und installiere die power-flow-card-plus",
]


@pytest.fixture
def gesendet(monkeypatch, tmp_path):
    sent = []
    monkeypatch.setattr(server, "HAClient", HA)
    monkeypatch.setattr(server, "HA_CONFIG", tmp_path / "gibt-es-nicht")      # ungünstigster Fall: YAML-Hinweis kommt dazu
    monkeypatch.setattr(server, "load_prefs", lambda: {})
    monkeypatch.setattr(server, "allowed_dashboards", lambda: set())
    monkeypatch.setattr(server, "looks_like_haglo", lambda: True)
    monkeypatch.setattr(server, "recent_context", lambda: [])

    async def entities(ha):
        return [{"id": "sensor.pv", "name": "PV"}]

    async def config(ha, path=None):
        return {"views": [{"title": "Start", "cards": [{"type": "entities"}]}]}

    async def cards(ha, before=None):
        return {"installed": ["mangfall-cards", "power-flow-card-plus", "mini-graph-card", "apexcharts-card",
                              "bubble-card", "mushroom", "button-card", "auto-entities", "card-mod"],
                "hacs": True, "energy": True}

    async def states(session):
        return [{"entity_id": "sensor.pv", "state": "1", "attributes": {}}]

    async def version(app):
        return "2026.11.3"

    async def addresses(session, wish):
        return [f"Unter 192.168.178.{i} ist in Home Assistant noch kein Gerät eingerichtet (dort antwortet aber ein Gerät – "
                f"es lässt sich verbinden)." for i in (48, 50)]

    async def objects(session, raw=None):
        return []

    async def backend(session, method, path, body=None, timeout=30):
        sent.append((path, body))
        raise Stop()

    for name, fn in [("collect_entities", entities), ("current_config", config), ("dashboard_cards", cards),
                     ("all_states", states), ("ha_version", version), ("address_hints", addresses),
                     ("own_objects", objects), ("backend", backend)]:
        monkeypatch.setattr(server, name, fn)
    return sent


@pytest.mark.parametrize("wish", WUENSCHE)
@pytest.mark.parametrize("dashboard", [None, "", "technik"])
def test_anfrage_an_den_server_haelt_die_grenzen_ein(gesendet, wish, dashboard):
    with pytest.raises(Stop):
        asyncio.run(server.build_dashboard({"session": None}, wish, False, [], can_ask=True, dashboard=dashboard,
                                           can_automate=True))
    path, body = gesendet[-1]
    assert path == "/v1/generate"
    assert vertrag.pruefen(path, body) == [], body.get("hints")
    assert body["hints"], "Hinweise dürfen nicht leer sein"


def test_vertrag_erkennt_den_fehler_von_1_1_0():
    body = {"wish": "x", "hints": ["a"] * 4}
    assert vertrag.pruefen("/v1/generate", body)
    fixed = vertrag.einhalten("/v1/generate", body)
    assert vertrag.pruefen("/v1/generate", fixed) == [] and len(fixed["hints"]) <= vertrag.MAX_HINTS


def test_sicherung_in_backend_repariert_vor_dem_senden(monkeypatch):
    seen = []

    async def reg(session, base=None):
        return {"hub_id": "h", "secret": "s"}

    async def req(session, method, path, body, headers, timeout, base=None):
        seen.append(body)
        return {"ok": True}
    monkeypatch.setattr(server, "ensure_registered", reg)
    monkeypatch.setattr(server, "_backend_request", req)
    asyncio.run(server.backend(None, "POST", "/v1/generate", {"wish": "x", "hints": ["kurz"] * 7}))
    assert vertrag.pruefen("/v1/generate", seen[0]) == []
