"""Gespräche freigeben (Assist verbessern): Persönliches raus, nicht aufdringlich fragen, Widerruf löscht alles."""

import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import training  # noqa: E402


@pytest.fixture(autouse=True)
def tmp_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(training, "DIR", tmp_path)
    monkeypatch.setattr(training, "QUEUE", tmp_path / "freigaben.jsonl")


def test_namen_und_adressen_raus():
    t = training.anonymize(
        "Jonas Hagenlocher wohnt in der Hauptstraße 12, 83135 Schechen. Mail jonas@example.de, Tel. +49 170 1234567. "
        "Handy device_tracker.jonas_handy, Hub 192.168.68.50, MAC aa:bb:cc:dd:ee:ff, https://home.hagenlochers.de/lovelace, "
        "Ort 47.9112, 12.1234, token: abcdef123",
        names=["Jonas Hagenlocher", "jonas"], places=["home.hagenlochers.de"])
    for leak in ("Jonas", "jonas", "Hagenlocher", "Hauptstraße", "83135", "Schechen", "example.de", "1234567",
                 "192.168", "aa:bb", "hagenlochers", "47.9112", "abcdef123"):
        assert leak not in t, (leak, t)
    assert "[Name]" in t and "[Adresse]" in t and "[E-Mail]" in t and "[IP]" in t


def test_normale_wörter_bleiben():
    t = training.anonymize("Mach im Wohnzimmer das Licht aus und stell die Heizung auf 21 °C.", names=["Home", "Wohnzimmer"])
    assert t == "Mach im Wohnzimmer das Licht aus und stell die Heizung auf 21 °C."


def test_name_nicht_mitten_im_wort():
    assert training.anonymize("Tim schaltet Timer und Zeitschaltuhr", names=["Tim"]) == "[Name] schaltet Timer und Zeitschaltuhr"


def test_fragen_nicht_aufdringlich():
    p = {}
    assert training.should_ask(p)
    training.note_asked(p)
    assert not training.should_ask(p)                                   # heute schon gefragt
    assert training.should_ask(p, now=time.time() + 25 * 3600)
    for _ in range(3):
        training.note_asked(p, declined=True)
    assert not training.should_ask(p, now=time.time() + 30 * 86400)     # dreimal Nein: nicht mehr von selbst
    assert not training.should_ask(training.set_mode({}, "always"))
    assert not training.should_ask(training.set_mode({}, "off"))


def test_kennung_zufällig_und_ohne_hub():
    p = training.set_mode({}, "always")
    cid = training.contributor(p)
    assert len(cid) == 16 and cid == training.contributor(p)
    rec = training.record({"id": "1", "kind": "answer", "wish": "Hallo", "text": "Hi"}, cid, "up", "1.2.4")
    assert "hub_id" not in rec and "sn" not in rec and rec["cid"] == cid and rec["bewertung"] == "up"


def test_ablage_einmal_je_gespräch_und_löschen():
    e = {"id": "42", "kind": "answer", "wish": "Wie warm ist es bei Anna?", "text": "21 °C"}
    training.add(training.record(e, "c", None, "x", names=["Anna"]))
    training.add(training.record(e, "c", "up", "x", names=["Anna"]))
    items = training.items()
    assert len(items) == 1 and items[0]["bewertung"] == "up" and "Anna" not in items[0]["frage"]
    assert training.shared_ids() == {"42"}
    assert training.delete_one(items[0]["sid"]) and training.items() == []
    training.add(training.record(e, "c", None, "x"))
    assert training.delete_all() == 1 and training.items() == []


def test_nach_12_monaten_weg():
    rec = training.record({"id": "1", "kind": "answer", "wish": "a", "text": "b"}, "c", None, "x")
    rec["ts"] = time.time() - 366 * 86400
    training.add(rec)
    training.add(training.record({"id": "2", "kind": "answer", "wish": "a", "text": "b"}, "c", None, "x"))
    assert training.prune() == 1 and [i["src"] for i in training.items()] == ["2"]


def test_ablauf_über_die_app(tmp_path, monkeypatch):
    """Daumen hoch → Frage → Ja + immer erlauben → abgelegt; Widerruf → alles weg, nie mehr fragen."""
    import asyncio
    import json
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer
    import server

    monkeypatch.setattr(server, "PREFS_FILE", tmp_path / "prefs.json")
    monkeypatch.setattr(server, "HISTORY_FILE", tmp_path / "history.json")
    server.save_history([{"id": "7", "ts": int(time.time()), "kind": "answer", "wish": "Wo ist Lena?", "text": "Lena ist zuhause."}])

    async def states(_):
        return [{"entity_id": "person.lena", "state": "home", "attributes": {"friendly_name": "Lena"}}]

    async def core(_, m, path, body=None, timeout=30):
        return 200, {"location_name": "Zuhause", "external_url": "https://haus.example.de"}
    monkeypatch.setattr(server, "all_states", states)
    monkeypatch.setattr(server, "core", core)

    async def run():
        app = web.Application()
        app.add_routes([r for r in server.routes if r.path.startswith("/api/training")])
        app["session"] = None
        async with TestClient(TestServer(app)) as c:
            r = await (await c.post("/api/training/rate", json={"id": "7", "rating": "up"})).json()
            assert r["ask"] and not r["shared"] and training.items() == []          # ohne Ja wird nichts abgelegt
            r = await (await c.post("/api/training/share", json={"id": "7", "allow": True, "always": True})).json()
            assert r["mode"] == "always" and r["count"] == 1
            it = training.items()[0]
            assert "Lena" not in json.dumps(it) and it["bewertung"] == "up"
            r = await (await c.post("/api/training/revoke", json={})).json()
            assert r["deleted"] == 1 and r["mode"] == "off" and not r["ask"] and training.items() == []
            r = await (await c.post("/api/training/rate", json={"id": "7", "rating": "down"})).json()
            assert not r["ask"] and not r["shared"]
    asyncio.run(run())
