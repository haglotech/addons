"""Neue Fassung der Nutzungsbedingungen (Fund 22.12.2026): Der Haglo-Server zählt seit 10.12. eine frühere Zustimmung
als „accepted“ und meldet die aktuelle Fassung in terms_current. Bis 1.2.3 las die App nur „accepted“ und fragte nie
nach – 23 Hubs mit Cloud-Backup scheiterten jede Nacht mit 403 consent_required, ohne Zustimmen-Knopf."""
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
import server  # noqa: E402

ALT = {"accepted": True, "terms_version": "2026-12-10", "consent_version": "2026-10-14",
       "terms_current": False, "terms_update": True}
NEU = {**ALT, "consent_version": "2026-12-10", "terms_current": True, "terms_update": False}


def _prefs(tmp_path, monkeypatch, start=None):
    f = tmp_path / "prefs.json"
    monkeypatch.setattr(server, "PREFS_FILE", f)
    if start is not None:
        server.write_prefs(start)
    return server.load_prefs


def test_fruehere_zustimmung_fragt_nach(tmp_path, monkeypatch):
    load = _prefs(tmp_path, monkeypatch, {"accepted_terms": "2026-10-14"})
    server.note_terms(ALT)
    assert load()["terms_update"] is True
    assert load()["accepted_terms"] == "2026-10-14"      # nicht fälschlich als aktuell gemerkt


def test_aktuelle_zustimmung_fragt_nicht(tmp_path, monkeypatch):
    load = _prefs(tmp_path, monkeypatch, {"accepted_terms": "2026-10-14", "terms_update": True})
    server.note_terms(NEU)
    assert load()["terms_update"] is False
    assert load()["accepted_terms"] == "2026-12-10"


def test_alter_server_ohne_terms_current(tmp_path, monkeypatch):
    load = _prefs(tmp_path, monkeypatch, {"accepted_terms": "2026-10-14"})
    server.note_terms({"accepted": True, "terms_version": "2026-12-10"})
    assert load()["terms_update"] is False


def test_hinweis_sperrt_den_chat_nicht():
    src = (APP / "server.py").read_text()
    assert '"error": "consent_required", "terms_update": True' not in src
    html = (APP / "static" / "index.html").read_text()
    body = html.split("function showTermsUpdate", 1)[1].split("\n}\n", 1)[0]
    assert "setInputs(false)" not in body and 'id="consentLater"' in html


def test_trial_info_gibt_terms_update_weiter():
    st = {**ALT, "days_left": None, "requests_left": 1, "expired": False, "plan": "lite", "plan_name": "Lite",
          "limit": 1, "subscription": None, "terms_url": "t", "privacy_url": "p", "booking_url": "b"}
    assert server.trial_info(st)["terms_update"] is True
