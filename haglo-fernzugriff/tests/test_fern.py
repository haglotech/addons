import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import fern  # noqa: E402

RELAY = {"host": "relay.haglotech.com", "port": 7000, "auth_token": 'to"k'}


def parse():
    return tomllib.loads(fern.frpc_config(RELAY, "a" * 32, "geheim", "ab3cd4ef5g"))


def test_frpc_config():
    c = parse()
    assert c["serverAddr"] == "relay.haglotech.com" and c["serverPort"] == 7000
    assert c["auth"]["token"] == 'to"k'                      # Sonderzeichen sauber maskiert
    assert c["metadatas"] == {"hub_id": "a" * 32, "token": "geheim"}
    assert c["transport"]["heartbeatInterval"] == 300 and c["transport"]["tls"]["enable"] is True
    p = c["proxies"][0]
    assert (p["type"], p["subdomain"], p["localIP"], p["localPort"]) == ("http", "ab3cd4ef5g", "127.0.0.1", fern.LOCAL_PORT)


def test_nginx_strips_forward_headers_and_supports_websockets():
    conf = fern.nginx_config(fern.local_target({"port": 8123, "ssl": False}), tmp=Path("/tmp/x"))
    assert "proxy_pass http://homeassistant:8123;" in conf
    for h in ("X-Forwarded-For", "X-Real-IP", "Forwarded"):
        assert f'proxy_set_header {h} "";' in conf
    assert "proxy_set_header Upgrade $http_upgrade;" in conf and "proxy_ssl_verify" not in conf


def test_nginx_with_ha_ssl():
    conf = fern.nginx_config(fern.local_target({"port": 8443, "ssl": True}), tmp=Path("/tmp/x"))
    assert "proxy_pass https://homeassistant:8443;" in conf and "proxy_ssl_verify off;" in conf


def test_default_port():
    assert fern.local_target({}) == {"host": "homeassistant", "port": 8123, "ssl": False}


def test_backoff_grows_and_caps():
    assert [fern.backoff(i) for i in range(4)] == [30, 60, 120, 240]
    assert fern.backoff(50) == 3600


def test_hub_identity_is_stable(tmp_path, monkeypatch):
    monkeypatch.setattr(fern, "HUB_FILE", tmp_path / "hub.json")
    a = fern.load_hub()
    assert fern.load_hub() == a and len(a["hub_id"]) == 32


SRC = Path(__file__).resolve().parents[1] / "app" / "ha_integration" / "haglo_cloud"


def test_install_integration_copies_and_writes_connection(tmp_path):
    hub = {"hub_id": "h" * 32, "secret": "s3cr3t"}
    assert fern.install_integration("https://api.haglotech.com", hub, SRC, tmp_path) is True
    dest = tmp_path / "custom_components" / "haglo_cloud"
    assert (dest / "manifest.json").read_bytes() == (SRC / "manifest.json").read_bytes()
    con = __import__("json").loads((dest / "connection.json").read_text())
    assert con == {"api": "https://api.haglotech.com", "hub_id": "h" * 32, "secret": "s3cr3t"}
    assert (dest / "connection.json").stat().st_mode & 0o077 == 0
    # zweiter Lauf: nichts geändert → kein Neustart nötig
    assert fern.install_integration("https://api.haglotech.com", hub, SRC, tmp_path) is False


def test_setup_backup_only_when_allowed(tmp_path, monkeypatch):
    monkeypatch.setattr(fern, "HA_CONFIG", tmp_path)
    monkeypatch.setattr(fern, "supervisor", lambda *a, **k: {"type": "create_entry"})

    class Be:
        base = "https://api.haglotech.com"
        hub = {"hub_id": "h" * 32, "secret": "x"}
        allowed = False

        def call(self, method, path, body=None):
            return {"backup": {"available": True, "allowed": self.allowed}}

    be = Be()
    fern.setup_backup(be)
    assert not (tmp_path / "custom_components").exists()     # ohne Assist PRO wird nichts angelegt
    be.allowed = True
    fern.setup_backup(be)
    assert (tmp_path / "custom_components" / "haglo_cloud" / "backup.py").exists()


def test_integration_is_valid_python():
    import ast
    for f in SRC.glob("*.py"):
        ast.parse(f.read_text())
    m = __import__("json").loads((SRC / "manifest.json").read_text())
    assert m["domain"] == "haglo_cloud" and "backup" in m["dependencies"] and m["version"]


def test_supervisor_accepts_list_answers(monkeypatch):
    # Core-API (z. B. services/persistent_notification/create) antwortet mit einer Liste – Fund am Hub 09.12.2026
    monkeypatch.setattr(fern, "http", lambda *a, **k: (200, []))
    assert fern.supervisor("POST", "/core/api/services/x/y", {}) == {"result": []}
