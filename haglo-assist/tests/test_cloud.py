"""Assist PRO in Haglo Assist: Fernzugriff-Konfiguration und Backup-Integration (ohne Netz)."""

import asyncio
import json
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import cloud  # noqa: E402

RELAY = {"host": "relay.haglotech.com", "port": 7000, "auth_token": 'to"k'}


def test_frpc_config_points_to_local_proxy_not_ingress():
    c = tomllib.loads(cloud.frpc_config(RELAY, "a" * 32, "geheim", "ab3cd4ef5g"))
    assert c["auth"]["token"] == 'to"k' and c["metadatas"] == {"hub_id": "a" * 32, "token": "geheim"}
    p = c["proxies"][0]
    assert (p["type"], p["subdomain"], p["localPort"]) == ("http", "ab3cd4ef5g", 8098)
    assert cloud.LOCAL_PORT != 8099            # 8099 ist die Oberfläche von Haglo Assist


def test_proxy_name_is_unique_per_hub():
    """frps kennt Tunnelnamen nur einmal: Zwei Hubs mit demselben Namen sperren sich gegenseitig aus."""
    a = tomllib.loads(cloud.frpc_config(RELAY, "a" * 32, "x", "ab3cd4ef5g"))["proxies"][0]["name"]
    b = tomllib.loads(cloud.frpc_config(RELAY, "b" * 32, "y", "zz9yy8xx7w"))["proxies"][0]["name"]
    assert a != b and a != "homeassistant"


def test_nginx_strips_forward_headers():
    conf = cloud.nginx_config(cloud.local_target({"port": 80}), tmp=Path("/tmp/x"))
    assert "proxy_pass http://homeassistant:80;" in conf and "listen 127.0.0.1:8098;" in conf
    for h in ("X-Forwarded-For", "X-Real-IP", "Forwarded"):
        assert f'proxy_set_header {h} "";' in conf


def test_install_integration_with_brand(tmp_path):
    hub = {"hub_id": "h" * 32, "secret": "s"}
    assert cloud.install_integration("https://api.haglotech.com", hub, ha_config=tmp_path) is True
    dest = tmp_path / "custom_components" / "haglo_cloud"
    assert (dest / "brand" / "icon.png").exists() and (dest / "backup.py").exists()
    assert json.loads((dest / "connection.json").read_text())["hub_id"] == "h" * 32
    assert cloud.install_integration("https://api.haglotech.com", hub, ha_config=tmp_path) is False


class FakeBackend:
    def __init__(self, allowed):
        self.allowed, self.calls = allowed, []

    async def __call__(self, method, path, body=None):
        self.calls.append(path)
        if path == "/v1/remote/status":
            return {"remote": {"available": True, "allowed": self.allowed, "enabled": False, "url": None}}
        if path == "/v1/backup/status":
            return {"backup": {"available": True, "allowed": self.allowed}}
        raise AssertionError(path)


def test_remote_not_started_without_pro(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "STATE_FILE", tmp_path / "cloud.json")
    be = FakeBackend(False)

    async def sup(*a, **k):
        return {}
    c = cloud.Cloud(be, sup, lambda: {"hub_id": "h", "secret": "s"}, lambda: "https://api")
    info = asyncio.run(c.remote_set(True))
    assert info["allowed"] is False and not info["connected"] and "/v1/remote/enable" not in be.calls
    assert "Assist PRO" in c.note


def test_backup_setup_only_with_pro(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "HA_CONFIG", tmp_path)

    async def sup(*a, **k):
        return {"type": "create_entry"}
    c = cloud.Cloud(FakeBackend(False), sup, lambda: {"hub_id": "h", "secret": "s"}, lambda: "https://api")
    assert asyncio.run(c.backup_setup()) == "gesperrt" and not (tmp_path / "custom_components").exists()
    c.backend = FakeBackend(True)
    assert asyncio.run(c.backup_setup()) == "neustart"         # neu installiert → Neustart nötig
    assert asyncio.run(c.backup_setup()) == "bereit"           # danach Eintrag angelegt


def test_testfassung_laesst_die_verbindung_des_normalen_add_ons_in_ruhe(tmp_path, monkeypatch):
    """Haglo Assist und Haglo Dev auf demselben Hub überschrieben sich gegenseitig die Hub-ID (Upload „nicht gefunden“)."""
    monkeypatch.setattr(cloud, "HA_CONFIG", tmp_path)
    con = tmp_path / "custom_components" / "haglo_cloud" / "connection.json"

    def add_on(hub_id, slug):
        async def sup(method, path, body=None):
            return {"slug": slug} if path == "/addons/self/info" else {"type": "create_entry"}
        return cloud.Cloud(FakeBackend(True), sup, lambda: {"hub_id": hub_id, "secret": "s"}, lambda: "https://api")
    dev, live = add_on("dev", "local_haglo-assist-dev"), add_on("live", "734d5aed_haglo-assist")
    assert asyncio.run(dev.backup_setup()) == "neustart"        # allein auf dem Hub: richtet ganz normal ein
    assert asyncio.run(live.backup_setup()) == "bereit"         # das normale Add-on darf übernehmen
    assert asyncio.run(dev.backup_setup()) == "nebenbei" and not dev.backup_restart
    assert json.loads(con.read_text())["hub_id"] == "live"


def test_cloud_url_trennt_test_server_vom_ki_backend(monkeypatch):
    import server
    monkeypatch.setattr(server, "load_options", lambda: {"backend_url": "https://api.haglotech.com"})
    assert server.cloud_url() == "https://api.haglotech.com"
    monkeypatch.setattr(server, "load_options",
                        lambda: {"backend_url": "https://api.haglotech.com/", "cloud_url": "http://192.168.68.111:18010/"})
    assert server.backend_url() == "https://api.haglotech.com"
    assert server.cloud_url() == "http://192.168.68.111:18010"


def test_voice_merkt_sich_die_gekoppelten_apps(tmp_path, monkeypatch):
    import voice
    monkeypatch.setattr(voice, "STATE_FILE", tmp_path / "voice.json")
    v = voice.Voice.__new__(voice.Voice)
    v.log, v.manual, v.qr, v.paired = [], "", "", False
    v._line("[notice] Commissioned fabric index 2 added on server node for Matterbridge: { fabricIndex: 2, rootVendorId: 4996, label: '' }")
    v._line("[notice] Commissioned fabric index 1 updated on server node for Matterbridge: { fabricIndex: 1, rootVendorId: 4937, label: 'M' }")
    assert v.paired and voice.paired_apps() == ["Apple Home"]
    v._line("Commissioned fabric index 3 added …: { rootVendorId: 4631 }")
    assert voice.paired_apps() == ["Apple Home", "Alexa"]


class FakeHA:
    def __init__(self, external):
        self.external, self.calls = external, []

    async def __call__(self, typ, **data):
        self.calls.append((typ, data))
        if typ == "get_config":
            return {"external_url": self.external}
        if typ == "config/core/update":
            self.external = data["external_url"]
            return None
        raise AssertionError(typ)


def _cloud_with(ha, tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "STATE_FILE", tmp_path / "cloud.json")

    async def sup(*a, **k):
        return {}
    return cloud.Cloud(FakeBackend(True), sup, lambda: {"hub_id": "h", "secret": "s"}, lambda: "https://api", ha=ha)


def test_external_url_set_and_cleared(tmp_path, monkeypatch):
    ha = FakeHA(None)
    c = _cloud_with(ha, tmp_path, monkeypatch)
    url = "https://ab3cd4ef5g.home.haglotech.com"
    assert asyncio.run(c.set_external_url(url)) is True and ha.external == url
    assert asyncio.run(c.set_external_url(url)) is True         # zweites Mal: nichts doppelt
    assert asyncio.run(c.restore_external_url()) is True and ha.external is None
    assert "external_set" not in cloud.load_state()


def test_external_url_not_overwritten_if_user_changed_it(tmp_path, monkeypatch):
    ha = FakeHA(None)
    c = _cloud_with(ha, tmp_path, monkeypatch)
    asyncio.run(c.set_external_url("https://x.home.haglotech.com"))
    ha.external = "https://eigene.de"                            # Nutzer hat selbst etwas eingetragen
    asyncio.run(c.restore_external_url())
    assert ha.external == "https://eigene.de"


def test_external_url_skips_test_address(tmp_path, monkeypatch):
    ha = FakeHA(None)
    c = _cloud_with(ha, tmp_path, monkeypatch)
    assert asyncio.run(c.set_external_url("http://ab.localhost:18080")) is False and ha.calls == []


def test_external_url_keeps_own_domain(tmp_path, monkeypatch):
    ha = FakeHA("https://home.example.de")
    c = _cloud_with(ha, tmp_path, monkeypatch)
    assert asyncio.run(c.set_external_url("https://x.home.haglotech.com")) is False
    assert ha.external == "https://home.example.de" and cloud.load_state()["external_own"] == "https://home.example.de"


def test_external_url_skips_https_localhost(tmp_path, monkeypatch):
    ha = FakeHA(None)
    c = _cloud_with(ha, tmp_path, monkeypatch)
    assert asyncio.run(c.set_external_url("https://ab.localhost:18080")) is False and ha.calls == []


def test_voice_clears_stale_lock(tmp_path, monkeypatch):
    import voice
    monkeypatch.setattr(voice, "VOICE_DIR", tmp_path)
    d = tmp_path / "matterstorage"
    d.mkdir()
    (d / "matter.lock").write_text("")
    (d / "matter.pid").write_text("1 abcdef0123456789")   # PID 1 ist kein Matterbridge
    (d / "keys.json").write_text("{}")
    v = voice.Voice.__new__(voice.Voice)
    v.proc = None
    assert v.clear_stale_locks() == 1
    assert not (d / "matter.lock").exists() and not (d / "matter.pid").exists() and (d / "keys.json").exists()


def test_external_url_replace_own_on_request_and_restore(tmp_path, monkeypatch):
    ha = FakeHA("https://home.example.de")
    c = _cloud_with(ha, tmp_path, monkeypatch)
    url = "https://x.home.haglotech.com"
    assert asyncio.run(c.set_external_url(url)) is False and ha.external == "https://home.example.de"
    assert asyncio.run(c.set_external_url(url, replace=True)) is True and ha.external == url
    assert "external_own" not in cloud.load_state()
    assert asyncio.run(c.restore_external_url()) is True and ha.external == "https://home.example.de"


def test_keep_own_url_stops_asking(tmp_path, monkeypatch):
    c = _cloud_with(FakeHA("https://home.example.de"), tmp_path, monkeypatch)
    asyncio.run(c.keep_own_url())
    assert cloud.load_state()["external_keep"] is True


class FakeBackupHA:
    def __init__(self, cfg):
        self.cfg, self.updates = cfg, []

    async def __call__(self, typ, **data):
        if typ == "backup/config/info":
            return {"config": self.cfg}
        if typ == "backup/config/update":
            self.updates.append(data)
            return None
        raise AssertionError(typ)


def test_cloud_backup_on_fresh_hub_gets_schedule_cloud_and_key(tmp_path, monkeypatch):
    ha = FakeBackupHA({"create_backup": {"agent_ids": [], "password": None}, "schedule": {"recurrence": "never"}})
    c = _cloud_with(ha, tmp_path, monkeypatch)
    assert asyncio.run(c.set_cloud_backup(True)) is True
    u = ha.updates[0]
    assert u["schedule"]["recurrence"] == "daily"
    assert u["create_backup"]["agent_ids"] == ["hassio.local", cloud.AGENT_ID]
    key = u["create_backup"]["password"]
    assert len(key) == 34 and key.count("-") == 6 and cloud.load_state()["backup_key_new"] == key
    c.backup_key_saved()
    assert "backup_key_new" not in cloud.load_state()


def test_cloud_backup_on_keeps_existing_settings_and_key(tmp_path, monkeypatch):
    ha = FakeBackupHA({"create_backup": {"agent_ids": ["hassio.local"], "password": "MEIN-KEY"},
                       "schedule": {"recurrence": "daily", "time": "03:00"}})
    c = _cloud_with(ha, tmp_path, monkeypatch)
    asyncio.run(c.set_cloud_backup(True))
    assert ha.updates == [{"create_backup": {"agent_ids": ["hassio.local", cloud.AGENT_ID]}}]
    assert "backup_key_new" not in cloud.load_state()


def test_cloud_backup_off_removes_only_cloud(tmp_path, monkeypatch):
    ha = FakeBackupHA({"create_backup": {"agent_ids": ["hassio.local", cloud.AGENT_ID], "password": "K"},
                       "schedule": {"recurrence": "daily"}})
    c = _cloud_with(ha, tmp_path, monkeypatch)
    assert asyncio.run(c.set_cloud_backup(False)) is True
    assert ha.updates == [{"create_backup": {"agent_ids": ["hassio.local"]}}]


def test_backup_setup_does_not_switch_on_cloud_backup():
    import inspect
    src = inspect.getsource(cloud.Cloud.backup_setup) if hasattr(cloud, "Cloud") else open(cloud.__file__).read()
    assert "set_cloud_backup" not in src and "ensure_auto_backup" not in src


def test_remote_info_after_upgrade_clears_plan_note_and_starts(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud, "STATE_FILE", tmp_path / "s.json")
    cloud.save_state({"remote_on": True})

    async def backend(method, path, body=None):
        return {"remote": {"available": True, "allowed": True, "url": "https://x.home.haglotech.com"}}

    async def go():
        c = cloud.Cloud(backend, None, lambda: {"hub_id": "h"}, lambda: "")
        c.note = cloud.NOTE_PLAN
        started = []

        async def fake_start():
            started.append(1)
        c._start = fake_start
        info = await c.remote_info()
        await c._kick
        return info, started
    info, started = asyncio.run(go())
    assert info["note"] == "" and started == [1]


def test_frpc_harmlose_zeilen_raus_rest_bleibt():
    import cloud
    harmless = b"\x1b[1;31m2026-12-21 11:04:07.373 [E] [client/control.go:153] [ec59] StartWorkConn contains error: work connection pool is full, discarding\x1b[0m"
    assert cloud.frpc_line(harmless) is None
    assert cloud.frpc_line(b"\x1b[1;31m[E] login to server failed: x\x1b[0m") == "[E] login to server failed: x"


def test_nach_dem_neustart_gleich_nachsehen(monkeypatch):
    """„Einmal neu starten“ stand nach dem Neustart bis zu eine halbe Stunde weiter da (Fund am echten Home Assistant)."""
    c = cloud.Cloud(None, None, lambda: {"hub_id": "h", "secret": "s"}, lambda: "")
    states, waits = iter(["fehler", "neustart", "neustart", "bereit", "bereit"]), []

    async def setup():
        s = next(states)
        c.backup_restart = s == "neustart"
        return s

    async def sleep(sec):
        waits.append(sec)
        if len(waits) == 6:
            raise asyncio.CancelledError
    monkeypatch.setattr(c, "backup_setup", setup)
    monkeypatch.setattr(cloud.asyncio, "sleep", sleep)
    monkeypatch.setattr(cloud, "load_state", lambda: {})
    try:
        asyncio.run(c.run())
    except asyncio.CancelledError:
        pass
    assert waits == [20, 300, 60, 60, 300, 300]          # Server kurz weg: nach fünf Minuten noch einmal
    assert next(states) == "bereit"          # läuft alles, bleibt es bei einer halben Stunde
