"""Wächter: Befunde aus dem Zustand von Home Assistant, nur lesen, einziger Eingriff = Integration neu laden."""

import asyncio
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import waechter  # noqa: E402

NOW = time.time()
OLD = datetime.fromtimestamp(NOW - 10 * 3600).astimezone().isoformat()
NEW = datetime.fromtimestamp(NOW - 600).astimezone().isoformat()


def st(eid, state, changed=OLD, **attrs):
    return {"entity_id": eid, "state": state, "last_changed": changed, "attributes": attrs}


def test_offline_counts_devices_once_and_skips_fresh_hidden_and_buttons():
    states = [st("sensor.flur_temp", "unavailable"), st("sensor.flur_feuchte", "unavailable"),
              st("sensor.neu", "unavailable", NEW), st("button.x", "unavailable"),
              st("sensor.versteckt", "unavailable"), st("light.kueche", "on")]
    reg = [{"entity_id": "sensor.flur_temp", "device_id": "d1"}, {"entity_id": "sensor.flur_feuchte", "device_id": "d1"},
           {"entity_id": "sensor.versteckt", "hidden_by": "user"}]
    r = waechter.analyse(states, reg, [{"id": "d1", "name": "Flur Sensor"}], [], [], NOW)
    off = [f for f in r["findings"] if f["kind"] == "offline"][0]
    assert off["items"] == ["Flur Sensor"] and off["title"].startswith("1 Gerät")


def test_low_batteries_sorted_and_threshold():
    states = [st("sensor.a_batterie", "15", device_class="battery", friendly_name="Fenster Batterie"),
              st("sensor.b", "80", device_class="battery"), st("sensor.c", "5", device_class="battery", friendly_name="Tür"),
              st("binary_sensor.d", "on", device_class="battery", friendly_name="Rauchmelder")]
    f = waechter.analyse(states, [], [], [], [], NOW)["findings"][0]
    assert f["kind"] == "battery" and f["items"] == ["Rauchmelder", "Tür · 5 %", "Fenster · 15 %"]


def test_broken_integrations_only_retry_and_error_get_reloaded():
    entries = [{"entry_id": "1", "title": "Shelly", "state": "setup_retry"},
               {"entry_id": "2", "title": "Alt", "state": "migration_error"},
               {"entry_id": "3", "title": "Aus", "state": "setup_error", "disabled_by": "user"},
               {"entry_id": "4", "title": "Gut", "state": "loaded"}]
    r = waechter.analyse([], [], [], entries, [], NOW)
    assert r["reload"] == [{"id": "1", "title": "Shelly"}]
    assert r["findings"][0]["items"] == ["Shelly", "Alt"]


def test_all_good_has_no_findings():
    assert waechter.analyse([st("light.a", "on", NEW)], [], [], [{"entry_id": "1", "state": "loaded"}], [], NOW)["findings"] == []


def test_run_never_calls_services_and_reports_fixed(tmp_path, monkeypatch):
    monkeypatch.setattr(waechter, "STATE_FILE", tmp_path / "w.json")
    calls, rest = [], []
    entries = [{"entry_id": "1", "title": "Shelly", "state": "setup_retry"}]

    async def ha(typ, **data):
        calls.append(typ)
        if typ == "config_entries/get":
            return entries
        return [] if typ != "repairs/list_issues" else {"issues": []}

    async def core(method, path):
        rest.append((method, path))
        entries[0]["state"] = "loaded"
        return 200, {}

    out = asyncio.run(waechter.run(ha, core, wait=0))
    assert out["fixed"] == ["Shelly"] and out["failed"] == [] and out["findings"] == []
    assert rest == [("POST", "/config/config_entries/entry/1/reload")]
    assert not any("call_service" in c or "execute" in c for c in calls)
    assert waechter.load_state()["last"]["fixed"] == ["Shelly"]


def test_due_once_per_night_and_respects_off():
    night = datetime(2026, 12, 10, 4, 45)
    assert waechter.due({}, night) and not waechter.due({}, datetime(2026, 12, 10, 3, 0))
    assert not waechter.due({"enabled": False}, night)
    assert not waechter.due({"last": {"ts": datetime(2026, 12, 10, 4, 41).timestamp()}}, night)
    assert waechter.due({"last": {"ts": datetime(2026, 12, 9, 4, 41).timestamp()}}, night)


def test_only_pro_plans():
    assert waechter.allowed("pro") and waechter.allowed("max") and not waechter.allowed("lite") and not waechter.allowed(None)
