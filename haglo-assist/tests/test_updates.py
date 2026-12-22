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
    monkeypatch.setattr(server, "POLL", 0.01)
    monkeypatch.setattr(server, "QUIET", 0.03)

    async def core(session, method, path, body=None, timeout=30):
        return 200, STATE
    monkeypatch.setattr(server, "core", core)


def test_marketplace_not_acknowledged_is_reported(monkeypatch):
    setup(monkeypatch)
    FakeHA.error = "Open the Marketplace and read the warning first, then try again"
    ok, sub = asyncio.run(server.install_update(None, {"entity_id": "update.mushroom_update"}))
    assert not ok and "Hinweis im Marketplace" in sub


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


def test_forecast_text_tomorrow_and_weekend():
    from datetime import date
    import server
    fc = [{"datetime": "2026-12-10T11:00:00+00:00", "condition": "cloudy", "temperature": 5, "templow": 1},
          {"datetime": "2026-12-11T11:00:00+00:00", "condition": "rainy", "temperature": 6.5, "templow": 2, "precipitation_probability": 80, "precipitation": 4.2},
          {"datetime": "2026-12-12T11:00:00+00:00", "condition": "sunny", "temperature": 3, "templow": -2},
          {"datetime": "2026-12-13T11:00:00+00:00", "condition": "snowy", "temperature": 0, "templow": -4}]
    t = server.forecast_text("wie wird das wetter morgen??", fc, date(2026, 12, 10))
    assert t == "Morgen (Freitag): Regen, 2 bis 6,5 °C, Regen zu 80 % (4,2 mm)."
    w = server.forecast_text("wetter am wochenende", fc, date(2026, 12, 10))
    assert w.startswith("Samstag: sonnig") and "Sonntag: Schnee" in w
    assert server.WETTER.search("wie wird das wetter morgen") and server.WETTER_ZEIT.search("wie wird das wetter morgen")


def test_err_text_never_empty():
    import asyncio as aio
    import server
    assert "zu lange" in server.err_text(aio.TimeoutError())
    assert "KeyError" not in server.err_text(RuntimeError("x")) and server.err_text(ValueError()).startswith("Es ist ein interner Fehler")


# Fund 10.12.2026: „Integration neu laden“ meldete „Erledigt“, obwohl DWD danach weiter nicht lief,
# und FRITZ brach nach 30 s mit „Das hat zu lange gedauert“ ab, obwohl Home Assistant noch lud.
def reload_setup(monkeypatch, states, slow=False):
    seq = list(states)
    monkeypatch.setattr(server, "RELOAD_WAIT", 0.01)

    async def core(session, method, path, body=None, timeout=30):
        if method == "POST":
            assert path.endswith("/reload") and timeout >= 60
            if slow:
                raise asyncio.TimeoutError
            return 200, {"require_restart": False}
        st = seq.pop(0) if len(seq) > 1 else seq[0]
        return 200, [{"entry_id": "e1", "domain": "dwd_weather_warnings", "state": st, "reason": "position of cf06f235c826f4960d150b71b4102c14"}]

    async def nosleep(s):
        pass
    monkeypatch.setattr(server, "core", core)
    monkeypatch.setattr(server.asyncio, "sleep", nosleep)


def test_reload_ok_only_when_loaded(monkeypatch):
    reload_setup(monkeypatch, ["setup_in_progress", "loaded"])
    monkeypatch.setattr(server, "RELOAD_WAIT", 5)
    assert asyncio.run(server.reload_verified(None, "e1")) == (True, "läuft wieder")


def test_reload_wartet_im_hintergrund_bis_der_start_entschieden_ist(monkeypatch):
    """Der FRITZ-Repeater braucht über zwei Minuten: nicht vorher „Schau in ein paar Minuten noch einmal nach“."""
    reload_setup(monkeypatch, ["setup_in_progress"] * 50 + ["setup_retry"], slow=True)
    monkeypatch.setattr(server, "RELOAD_WAIT", -1)
    assert "startet noch" in asyncio.run(server.reload_verified(None, "e1"))[1]
    ok, sub = asyncio.run(server.reload_verified(None, "e1", patient=60))
    assert not ok and sub.startswith("läuft noch nicht")


def test_reload_still_broken_is_honest(monkeypatch):
    reload_setup(monkeypatch, ["setup_retry"])
    ok, sub = asyncio.run(server.reload_verified(None, "e1"))
    assert not ok and "läuft noch nicht" in sub and "Standort" in sub and "„Immer“" in sub and "cf06" not in sub
    assert "Home Assistant meldet" not in sub          # bekannte Ursache: nur der nächste Schritt, keine englische Meldung


def test_reload_timeout_is_not_an_error_if_it_loads(monkeypatch):
    reload_setup(monkeypatch, ["loaded"], slow=True)
    assert asyncio.run(server.reload_verified(None, "e1"))[0] is True
