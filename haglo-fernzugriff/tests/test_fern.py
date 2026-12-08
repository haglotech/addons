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
