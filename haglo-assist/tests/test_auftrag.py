"""Direkt ausführen ohne KI (1.2.4): „Einspielen“ spielt Updates nacheinander am Hub ein, „Neu laden“ lädt
Integrationen neu – ohne Chat, ohne Obergrenze, mit Stand je Zeile (Jonas 21.12.2026: „wieso müssen Updates
über Chat laufen statt Commands?!“)."""
import asyncio
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import server  # noqa: E402


def upd(eid, inst="1.0", latest="1.1", feats=1 | 8, **kw):
    return {"entity_id": eid, "state": "on", "attributes": {"title": eid.split(".")[1], "installed_version": inst,
                                                            "latest_version": latest, "supported_features": feats, **kw}}


STATES = []


def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "JOB_FILE", tmp_path / "job.json")
    server.JOB.clear()
    server.JOB_TASK.clear()
    hist = []
    monkeypatch.setattr(server, "add_history", lambda *a, **k: hist.append((a, k)) or "1")

    async def core(session, method, path, body=None, timeout=30):
        if path == "/states":
            return 200, STATES
        eid = path.rsplit("/", 1)[-1]
        return 200, next((x for x in STATES if x["entity_id"] == eid), {})
    monkeypatch.setattr(server, "core", core)
    return hist


def test_reihenfolge_und_auswahl(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    STATES[:] = [upd("update.home_assistant_core_update"), upd("update.zigbee2mqtt_update"),
                 upd("update.haglo_assist_update"), upd("update.home_assistant_operating_system_update"),
                 upd("update.alt_update", feats=0), upd("update.aktuell_update") | {"state": "off"}]
    items = asyncio.run(server.job_plan_updates(None, []))
    keys = [x["key"] for x in items]
    # Haglo Assist hat seinen eigenen Weg, „aktuell“ ist nichts zu tun
    assert "update.haglo_assist_update" not in keys and "update.aktuell_update" not in keys
    # normale zuerst, Home Assistant und Betriebssystem zuletzt
    assert keys[-2:] == ["update.home_assistant_core_update", "update.home_assistant_operating_system_update"]
    alt = next(x for x in items if x["key"] == "update.alt_update")
    assert alt["state"] == "fehler" and "nicht automatisch" in alt["sub"]
    # nur Ausgewählte
    only = asyncio.run(server.job_plan_updates(None, ["update.zigbee2mqtt_update"]))
    assert [x["key"] for x in only] == ["update.zigbee2mqtt_update"]


def test_keine_obergrenze(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    STATES[:] = [upd(f"update.app{i}_update") for i in range(25)]
    assert len(asyncio.run(server.job_plan_updates(None, []))) == 25


def test_auftrag_laeuft_durch_und_meldet_je_zeile(monkeypatch, tmp_path):
    hist = setup(monkeypatch, tmp_path)
    STATES[:] = [upd("update.a_update"), upd("update.b_update"), upd("update.home_assistant_core_update")]
    seen = []

    async def install_update(session, st, wait=900):
        seen.append(st["entity_id"])
        if st["entity_id"] == "update.b_update":
            return False, "nicht installiert: Fehler"
        return True, "installiert, jetzt Version 1.1"

    async def install_raw(session, st, wait=900):
        seen.append(st["entity_id"])
        # Home Assistant ist danach neu: Version stimmt
        x = next(s for s in STATES if s["entity_id"] == st["entity_id"])
        x["state"], x["attributes"]["installed_version"] = "off", "1.1"
        return True, ""
    monkeypatch.setattr(server, "install_update", install_update)
    monkeypatch.setattr(server, "install_update_raw", install_raw)

    async def go():
        job = await server.job_start(None, "updates", [])
        assert job["running"] and len(job["items"]) == 3
        await server.JOB_TASK["t"]
        return server.job_public(server.JOB)
    j = asyncio.run(go())
    assert seen == ["update.a_update", "update.b_update", "update.home_assistant_core_update"]   # ein Fehler hält den Rest nicht auf
    assert not j["running"] and j["ok"] == 2 and j["failed"] == 1
    assert [x["state"] for x in j["items"]] == ["ok", "fehler", "ok"]
    assert hist and "2 von 3" in hist[0][0][2]
    assert (tmp_path / "job.json").exists()


def test_nur_ein_auftrag_gleichzeitig(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    STATES[:] = [upd("update.a_update")]

    async def slow(session, st, wait=900):
        await asyncio.sleep(0.2)
        return True, "ok"
    monkeypatch.setattr(server, "install_update", slow)

    async def go():
        await server.job_start(None, "updates", [])
        try:
            await server.job_start(None, "updates", [])
            raise AssertionError("zweiter Auftrag hätte abgelehnt werden müssen")
        except RuntimeError as e:
            assert "läuft schon" in str(e)
        await server.JOB_TASK["t"]
    asyncio.run(go())


def test_neu_laden_direkt(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)

    async def entry(session, i):
        return {"entry_id": i, "domain": "fritz", "title": "FRITZ!Box", "state": "setup_retry"} if i != "weg" else None
    monkeypatch.setattr(server, "entry_by_id", entry)
    calls = []

    async def reload(session, i, d):
        calls.append(i)
        return (i == "e1"), "läuft wieder" if i == "e1" else "startet weiterhin nicht"
    monkeypatch.setattr(server, "reload_verified", reload)

    async def go():
        await server.job_start(None, "reloads", ["e1", "weg", "e2"])
        await server.JOB_TASK["t"]
        return server.job_public(server.JOB)
    j = asyncio.run(go())
    assert calls == ["e1", "e2"] and j["ok"] == 1 and j["failed"] == 1


def test_nach_neustart_der_app_wird_nachgeprueft(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path)
    STATES[:] = [upd("update.home_assistant_operating_system_update") | {"state": "off"}]
    STATES[0]["attributes"]["installed_version"] = "1.1"
    (tmp_path / "job.json").write_text(server.json.dumps({"id": "1", "kind": "updates", "running": True, "items": [
        {"kind": "update", "key": "update.home_assistant_operating_system_update", "title": "OS", "state": "neustart", "sub": ""}]}))
    server.job_load()
    assert server.JOB["running"] is False and server.JOB.get("recheck")
    asyncio.run(server.job_recheck(None))
    assert server.JOB["items"][0]["state"] == "ok" and not server.JOB.get("recheck")
