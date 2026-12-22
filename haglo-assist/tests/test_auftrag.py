"""Updates einspielen ohne KI: ein Auftrag am Hub, Stand je Zeile (Jonas 21.12.2026: „wieso müssen Updates über Chat
laufen statt Commands?!“). Die Fälle hier stammen aus dem Lauf vom 22.12.2026, bei dem fast alles als „nicht
installiert“ dastand: Firmware per Funk, laufende Sicherung, Marketplace, Neustarts mittendrin."""
import asyncio
import json
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import server  # noqa: E402

CORE, OS = "update.home_assistant_core_update", "update.home_assistant_operating_system_update"


class Hub:
    """Home Assistant in klein: Update-Elemente, Herkunft, Sicherungs-Zustand und was update.install jeweils tut."""

    def __init__(self):
        self.states, self.registry, self.calls = {}, [], []
        self.backup, self.issues, self.on_install, self.down = [], [], {}, False

    def add(self, eid, platform="hassio", backup=True, **kw):
        a = {"title": eid.split(".")[1], "installed_version": "1.0", "latest_version": "1.1", "in_progress": False,
             "supported_features": 1 | (8 if backup else 0), **kw}
        self.states[eid] = {"entity_id": eid, "state": "on", "attributes": a}
        self.registry.append({"entity_id": eid, "platform": platform, "unique_id": eid})
        return eid

    def done(self, eid):
        x = self.states[eid]
        x["state"] = "off"
        x["attributes"].update(installed_version=x["attributes"]["latest_version"], in_progress=False, update_percentage=None)

    def firmware(self, eid, name, platform="matter", steps=(10, 60), **kw):
        """Wie Matter: der Aufruf kommt sofort zurück, übertragen wird danach."""
        self.add(eid, platform, backup=False, device_class="firmware", title="LILJEBAGGE", friendly_name=f"{name} Firmware", **kw)

        async def go():
            async def transfer():
                for p in steps:
                    self.states[eid]["attributes"].update(in_progress=True, update_percentage=p)
                    await asyncio.sleep(0.03)
                self.done(eid)
            asyncio.create_task(transfer())
        self.on_install[eid] = go
        return eid


@pytest.fixture
def hub(monkeypatch, tmp_path):
    h = Hub()
    server.JOB.clear()
    server.JOB_TASK.clear()
    for k, v in {"JOB_FILE": tmp_path / "job.json", "POLL": 0.01, "QUIET": 0.03, "FW_QUIET": 0.06, "USER_WAIT": 0.05, "SETTLE": 0}.items():
        monkeypatch.setattr(server, k, v)
    monkeypatch.setattr(server.waechter, "STATE_FILE", tmp_path / "w.json")
    h.history = []
    monkeypatch.setattr(server, "add_history", lambda *a, **k: h.history.append((a, k)) or "1")
    real = asyncio.sleep
    monkeypatch.setattr(server.asyncio, "sleep", lambda s: real(min(s, 0.01)))

    async def core(session, method, path, body=None, timeout=30):
        if h.down:
            raise asyncio.TimeoutError
        if path == "/states":
            return 200, list(h.states.values())
        x = h.states.get(path.rsplit("/", 1)[-1])
        return (200, x) if x else (404, {})
    monkeypatch.setattr(server, "core", core)

    async def plan(session):
        return "free"
    monkeypatch.setattr(server, "plan_key", plan)

    class HA:
        def __init__(self, session):
            pass

        async def __aenter__(self):
            if h.down:
                raise RuntimeError(server.HA_RESTARTING)
            return self

        async def __aexit__(self, *exc):
            pass

        async def call(self, t, **kw):
            if t == "get_config":
                return {"state": "RUNNING"}
            if t == "backup/info":
                return {"state": h.backup.pop(0) if h.backup else "idle"}
            if t == "config/entity_registry/list":
                return h.registry
            if t == "repairs/list_issues":
                return {"issues": h.issues}
            assert t == "call_service" and (kw["domain"], kw["service"]) == ("update", "install"), t
            eid = kw["service_data"]["entity_id"]
            h.calls.append(eid)
            go = h.on_install.get(eid)
            return await go() if go else h.done(eid)
    monkeypatch.setattr(server, "HAClient", HA)
    return h


def run(ids=(), side=None):
    async def go():
        await server.job_start(None, list(ids))
        t = [server.JOB_TASK["t"]] + ([asyncio.create_task(side())] if side else [])
        await asyncio.wait_for(asyncio.gather(*t), 10)
        return server.job_public(server.JOB)
    return asyncio.run(go())


def plan(ids=()):
    return asyncio.run(server.job_plan_updates(None, list(ids)))


def row(job, key):
    return next(x for x in job["items"] if x["key"] == key)


# ------------------------------------------------------------ Was in den Auftrag kommt
def test_reihenfolge_und_auswahl(hub):
    hub.firmware("update.heizung_bad", "Heizung Bad")
    for eid in (CORE, OS, "update.home_assistant_supervisor_update", "update.zigbee2mqtt_update", "update.haglo_assist_update"):
        hub.add(eid)
    hub.add("update.mushroom", "marketplace")
    hub.done(hub.add("update.aktuell"))
    hub.add("update.alt", supported_features=0)
    items = plan()
    # Marketplace zuerst (Seite noch offen), was neu startet danach, Funk ganz zuletzt; Haglo Assist hat seinen eigenen Weg
    assert [x["key"] for x in items] == ["update.mushroom", "update.alt", "update.zigbee2mqtt_update",
                                         "update.home_assistant_supervisor_update", CORE, OS, "update.heizung_bad"]
    assert "von Hand" in next(x for x in items if x["key"] == "update.alt")["sub"]
    assert [x["key"] for x in plan(["update.zigbee2mqtt_update"])] == ["update.zigbee2mqtt_update"]


def test_namen_eindeutig_und_ohne_demo(hub):
    hub.firmware("update.a", "Heizung Bad")
    hub.firmware("update.b", "Heizung Büro")
    hub.add("update.c", "hue", title="Lampe", friendly_name="Lampe Flur")
    hub.add("update.d", "hue", title="Lampe", friendly_name="Lampe Bad")
    hub.add("update.demo", "demo", title="Philips Lamps Firmware")
    assert [x["title"] for x in plan()] == ["Lampe Bad 1.0 → 1.1", "Lampe Flur 1.0 → 1.1",
                                           "Heizung Bad Firmware 1.0 → 1.1", "Heizung Büro Firmware 1.0 → 1.1"]


def test_keine_obergrenze(hub):
    for i in range(25):
        hub.add(f"update.app{i}")
    assert len(plan()) == 25


# ------------------------------------------------------------ Durchlauf
def test_ein_fehler_haelt_den_rest_nicht_auf(hub):
    async def bad():
        raise server.HAError("home_assistant_error", "not enough free space (1.9GB left)")
    hub.on_install[hub.add("update.a")] = bad
    hub.add("update.b")
    hub.add(CORE)
    j = run()
    assert hub.calls == ["update.a", "update.b", CORE] and not j["running"] and (j["ok"], j["failed"]) == (2, 1)
    assert "zu wenig Speicher" in row(j, "update.a")["sub"] and "Version 1.1" in row(j, "update.b")["sub"]
    assert "2 von 3" in hub.history[0][0][2] and json.loads(server.JOB_FILE.read_text())["running"] is False


def test_nur_ein_auftrag_gleichzeitig(hub):
    hub.add("update.a")

    async def go():
        await server.job_start(None, [])
        with pytest.raises(RuntimeError, match="laufen schon"):
            await server.job_start(None, [])
        await server.JOB_TASK["t"]
    asyncio.run(go())


def test_firmware_per_funk_zaehlt_erst_nach_der_uebertragung(hub):
    seen = []
    for i, n in enumerate(("Bad", "Büro", "Küche")):
        hub.firmware(f"update.h{i}", f"Heizung {n}")

    async def side():
        while server.JOB.get("running"):
            seen.append([x.get("pct") for x in server.JOB["items"]])
            await asyncio.sleep(0.01)
    j = run(side=side)
    assert j["ok"] == 3 and [10, 10, 10] in seen and [60, 60, 60] in seen          # Matter: mehrere zugleich
    assert all(x["pct"] is None for x in j["items"])


def test_andere_funknetze_nacheinander(hub):
    top = []
    for i in range(3):
        hub.firmware(f"update.z{i}", f"Lampe {i}", platform="zha")

    async def side():
        while server.JOB.get("running"):
            top.append(sum(bool(x["attributes"]["in_progress"]) for x in hub.states.values()))
            await asyncio.sleep(0.005)
    assert run(side=side)["ok"] == 3 and max(top) == 1


def test_firmware_die_schon_laeuft_wird_nur_beobachtet(hub):
    eid = hub.firmware("update.h", "Heizung", in_progress=True, update_percentage=40)

    async def side():
        await asyncio.sleep(0.05)
        hub.done(eid)
    assert run(side=side)["ok"] == 1 and hub.calls == []


def test_firmware_ohne_fortschritt_ist_ein_fehler(hub):
    async def nothing():
        pass
    hub.on_install[hub.firmware("update.h", "Heizung")] = nothing
    assert "weiter 1.0" in row(run(), "update.h")["sub"]


def test_wartet_auf_laufende_sicherung(hub):
    seen = set()
    hub.add("update.a")
    hub.add("update.b", backup=False)
    hub.backup = ["create_backup"] * 6

    async def side():
        while server.JOB.get("running"):
            seen.update(x["sub"] for x in server.JOB["items"])
            await asyncio.sleep(0.005)
    assert run(side=side)["ok"] == 2
    assert hub.calls == ["update.b", "update.a"]                       # was keine Sicherung braucht, zuerst
    assert any("laufende Sicherung" in x for x in seen)


def test_sicherung_kommt_dazwischen_wird_wiederholt(hub):
    n = []

    async def busy():
        n.append(1)
        if len(n) == 1:
            raise server.HAError("home_assistant_error", "Error creating backup: Backup manager busy: create_backup")
        hub.done("update.a")
    hub.on_install[hub.add("update.a")] = busy
    assert run()["ok"] == 1 and len(n) == 2


def test_neustart_wartet_auf_funkuebertragung(hub):
    zha = hub.firmware("update.z", "Lampe Flur", platform="zha", in_progress=True, update_percentage=50)
    hub.firmware("update.m", "Heizung", in_progress=True)
    hub.add(CORE)

    async def side():
        await asyncio.sleep(0.08)
        assert hub.calls == [] and "Lampe Flur" in server.JOB["items"][0]["sub"]
        hub.done(zha)                        # Matter läuft weiter, das stört ein Neustart von Home Assistant nicht
    assert run([CORE], side)["ok"] == 1 and hub.calls == [CORE]


# ------------------------------------------------------------ Neustarts mittendrin
def test_home_assistant_startet_neu_und_danach_geht_es_weiter(hub):
    async def restart():
        hub.down = True

        async def back():
            await asyncio.sleep(0.1)
            hub.done(CORE)
            hub.down = False
        asyncio.create_task(back())
        raise RuntimeError(server.HA_RESTARTING)
    hub.on_install[hub.add(CORE)] = restart
    hub.firmware("update.h", "Heizung")
    j = run()
    assert hub.calls == [CORE, "update.h"] and j["ok"] == 2


def test_home_assistant_lehnt_ab_steht_sofort_da(hub):
    async def no():
        raise server.HAError("x", "blocked from execution, not enough free space (1.5GB left)")
    hub.on_install[hub.add(CORE)] = no
    assert "zu wenig Speicher" in row(run(), CORE)["sub"]


def resume(items, **kw):
    server.JOB_FILE.write_text(json.dumps({"id": "1", "running": True, "started": int(server.time.time()), "items": items, **kw}))

    async def go():
        assert server.job_resume(None)
        await asyncio.wait_for(server.JOB_TASK["t"], 10)
        return server.job_public(server.JOB)
    return asyncio.run(go())


def item(key, state, how="", **kw):
    return {"key": key, "title": key, "state": state, "sub": "", "how": how, "backup": False, "platform": "matter" if how else "", **kw}


def test_nach_hub_neustart_geht_es_weiter(hub):
    hub.done(hub.add(OS))
    hub.done(hub.add("update.a"))
    hub.add("update.b", backup=False)
    hub.firmware("update.h1", "Bad")
    hub.firmware("update.h2", "Büro", in_progress=True)

    hub.on_install["update.b"] = lambda: finish(hub, "update.b", "update.h2")
    j = resume([item("update.a", "läuft", called=True), item(OS, "neustart", called=True), item("update.b", "wartet"),
                item("update.h1", "wartet", "firmware"), item("update.h2", "läuft", "firmware", called=True)])
    assert j["ok"] == 5 and hub.calls == ["update.b", "update.h1"]      # Laufendes wird nicht noch einmal angestoßen


async def finish(hub, *ids):
    for i in ids:
        hub.done(i)


def test_keine_endlosschleife_nach_neustarts(hub):
    hub.add("update.a")
    j = resume([item("update.a", "wartet")], resumed=server.JOB_RESUMES)
    assert hub.calls == [] and j["failed"] == 1 and not j["running"]


def test_beenden_der_app_laesst_den_auftrag_offen(hub):
    async def forever():
        await asyncio.Event().wait()
    hub.on_install[hub.add("update.a", backup=False)] = forever

    async def go():
        await server.job_start(None, [])
        await asyncio.sleep(0.05)
        server.JOB_TASK["t"].cancel()
        await asyncio.wait({server.JOB_TASK["t"]})
    asyncio.run(go())
    j = json.loads(server.JOB_FILE.read_text())
    assert j["running"] and j["items"][0]["state"] == "läuft" and j["items"][0]["called"]


def test_auftrag_aus_1_2_4_wird_verworfen(hub):
    server.JOB_FILE.write_text(json.dumps({"id": "1", "kind": "updates", "running": True, "items": [{"kind": "update", "key": "update.a", "state": "neustart"}]}))
    assert server.job_resume(None) is False and not server.JOB and not server.JOB_FILE.exists()


# ------------------------------------------------------------ Marketplace: unter dem angemeldeten Benutzer
class Req:
    def __init__(self, body):
        self.body, self.app = body, {"session": None}

    async def json(self):
        return self.body


async def user(**body):
    return json.loads((await server.job_user_route(Req(body))).text)


def page(hub, eid, error=None):
    async def go():
        while (server.JOB["items"][0]).get("user") != "offen":
            await asyncio.sleep(0.002)
        assert (await user(key=eid, claim=True))["go"] and not (await user(key=eid, claim=True))["go"]     # nur ein Fenster
        if not error:
            hub.done(eid)
        await user(key=eid, error=error)
    return go


def test_marketplace_laeuft_ueber_die_offene_seite(hub):
    eid = hub.add("update.mushroom", "marketplace", backup=False)
    hub.issues = [{"domain": "marketplace", "issue_id": "restart_required_1_v2", "translation_key": "restart_required"}]
    j = run(side=page(hub, eid))
    assert j["ok"] == 1 and j["restart"] and hub.calls == []            # nie als Benutzer „Supervisor“


def test_marketplace_hinweis_fehlt(hub):
    eid = hub.add("update.mushroom", "marketplace", backup=False)
    j = run(side=page(hub, eid, "marketplace warning"))
    assert "Hinweis im Marketplace" in row(j, eid)["sub"] and not j["restart"]


def test_marketplace_ohne_offene_seite_haelt_den_rest_nicht_auf(hub):
    eid = hub.add("update.mushroom", "marketplace", backup=False)
    hub.add("update.a")
    j = run()
    assert "geöffnet" in row(j, eid)["sub"] and row(j, "update.a")["state"] == "ok"


def test_fremde_schluessel_aendern_nichts(hub):
    assert asyncio.run(user(key="update.x", claim=True)) == {"ok": True, "go": False}
    assert asyncio.run(user(key="update.x", error="kaputt")) == {"ok": True}


@pytest.mark.parametrize("msg,want", [
    ("Error creating backup: Backup manager busy: create_backup", "läuft gerade eine Sicherung"),
    ("Open the Marketplace and read the warning first, then try again", "Marketplace"),
    ("GitHub rate limit exceeded", "In einer Stunde"), ("Target node did not respond", "Strom oder Batterie"),
    ("Can't connect to ghcr.io", "Internetverbindung"), ("", "keinen Grund"), ("Something odd", "meldet: Something odd")])
def test_fehler_in_klartext(msg, want):
    assert want in server.update_error(msg)
